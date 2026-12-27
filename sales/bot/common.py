"""Small shared helpers: logging, browser, screenshots, feed capture, Gmail codes."""
import email
import imaplib
import json
import re
import sys
import time
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from . import config

# Windows writes redirected output as cp1252 -> emoji / Chinese would crash a
# print (v2's logs show the garbling). Force UTF-8 once, here.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def interactive():
    """False under Task Scheduler / pythonw — the bot never blocks there."""
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except Exception:
        return False


def hhmm_today(s):
    h, m = s.split(":")
    return datetime.now().replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def num(s):
    return float(str(s).replace(",", ""))


# ---------------- Browser ----------------

def open_browser(profile, headed):
    """Persistent Chromium profile — the saved login survives between runs."""
    from .resources import check_memory
    check_memory()
    from playwright.sync_api import sync_playwright
    path = config.PROFILES_DIR / profile
    if not path.exists():
        raise RuntimeError(f"browser profile not found: {path} (check PROFILES_DIR in .env)")
    pw = sync_playwright().start()
    try:
        ctx = pw.chromium.launch_persistent_context(
            str(path), headless=not headed,
            viewport={"width": 1440, "height": 900}, locale="en-US")
    except Exception:
        pw.stop()
        raise
    return pw, ctx


def shot(page, portal, name):
    p = config.SHOTS / f"{portal}_{slug(name)}_{datetime.now():%Y%m%d_%H%M%S}.png"
    try:
        page.screenshot(path=str(p), full_page=True)
    except Exception:
        try:
            page.screenshot(path=str(p))
        except Exception:
            return ""
    return p.name


def visible(page, selectors):
    for sel in selectors:
        try:
            loc = page.locator(sel)
            for i in range(min(loc.count(), 3)):
                if loc.nth(i).is_visible():
                    return loc.nth(i)
        except Exception:
            continue
    return None


def click_button(page, pattern):
    for role in ("button", "link"):
        try:
            loc = page.get_by_role(role, name=re.compile(pattern, re.I))
            if loc.count() and loc.first.is_visible() and loc.first.is_enabled():
                loc.first.click(timeout=5000)
                page.wait_for_timeout(3000)
                return True
        except Exception:
            continue
    return False


def body_text(page):
    try:
        return page.inner_text("body", timeout=5000) or ""
    except Exception:
        return ""


# Anything that looks like a security check: v3 stops, it never solves one.
RISK_RE = re.compile(
    r"captcha|robot|are you human|before we continue|press\s*&?\s*hold|"
    r"slide to|drag the slider|security check|"
    r"安全驗證|安全验证|滑動|滑动|拖動|拖动|風控|风控|"
    r"verify.{0,20}identity|unusual.{0,20}activity", re.I)


def risk_screen(page):
    m = RISK_RE.search(body_text(page))
    if m:
        return m.group(0)
    try:
        for frame in page.frames:
            try:
                if frame != page.main_frame and frame.frame_element().is_visible():
                    text = frame.locator("body").inner_text(timeout=700)
                    if RISK_RE.search(text) or "captcha" in frame.url.lower():
                        return "verification prompt"
            except Exception:
                continue
        fr = page.locator("#px-captcha iframe, iframe[title*='challenge' i], iframe[src*='captcha' i]")
        if fr.count() and fr.first.is_visible():
            return "px-captcha"
    except Exception:
        pass
    return ""


# ---------------- Data-feed capture (for a future feed-based reader) ----------------

class FeedRecorder:
    def __init__(self, ctx, patterns):
        self.patterns = [re.compile(p, re.I) for p in patterns]
        self.pending, self.items = [], []
        ctx.on("response", self._on)

    def _on(self, resp):
        if any(p.search(resp.url) for p in self.patterns):
            self.pending.append(resp)

    def flush(self):
        todo, self.pending = self.pending, []
        for r in todo:
            try:
                self.items.append({"url": r.url, "status": r.status, "json": r.json()})
            except Exception:
                continue

    def save(self, tag):
        if config.env("SAVE_DEBUG_FEEDS") != "1":
            return
        self.flush()
        if not self.items:
            return
        p = config.FEEDS / f"{tag}_{datetime.now():%Y%m%d_%H%M%S}.json"
        p.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")


def prune_feeds(days=14):
    cut = time.time() - days * 86400
    for p in config.FEEDS.glob("*.json"):
        try:
            if p.stat().st_mtime < cut:
                p.unlink()
        except Exception:
            pass


# ---------------- Gmail login codes ----------------

def email_code(sender_re, since, wait_s=90):
    """Newest 4-6 digit code from an email whose From/Subject matches
    sender_re and that arrived after `since` (never another site's code)."""
    addr, pwd = config.env("GMAIL_ADDRESS"), config.env("GMAIL_APP_PASSWORD")
    if not addr or not pwd:
        return None
    deadline = time.time() + wait_s
    while time.time() < deadline:
        try:
            M = imaplib.IMAP4_SSL("imap.gmail.com")
            M.login(addr, pwd)
            M.select("INBOX")
            _, data = M.search(None, f'(SINCE "{(since - timedelta(days=1)):%d-%b-%Y}")')
            for i in reversed(data[0].split()[-30:]):
                _, d2 = M.fetch(i, "(RFC822)")
                msg = email.message_from_bytes(d2[0][1])
                if not re.search(sender_re, f"{msg.get('From', '')} {msg.get('Subject', '')}", re.I):
                    continue
                try:
                    if parsedate_to_datetime(msg["Date"]).timestamp() < since.timestamp() - 60:
                        continue
                except Exception:
                    pass
                body = ""
                for p in (msg.walk() if msg.is_multipart() else [msg]):
                    if p.get_content_type() in ("text/plain", "text/html"):
                        body += (p.get_payload(decode=True) or b"").decode(errors="ignore")
                body = re.sub(r"<[^>]+>", " ", body)
                m = re.search(r"\b(\d{6})\b", body) or re.search(r"\b(\d{4})\b", body)
                if m:
                    M.logout()
                    return m.group(1)
            M.logout()
        except Exception as e:
            log(f"Gmail code read failed: {e}")
        time.sleep(10)
    return None
