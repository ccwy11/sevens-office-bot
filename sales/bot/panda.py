"""Foodpanda partner portal — TODAY's Revenue per outlet (run after close).

One login, two outlets. Store selection = the side-menu store dropdown
(ported from v2, the path that worked in the 2026-12-12 test).
A number is accepted only when:
  * the dropdown shows the selected store's name (verified), and
  * the Today tab is selected, and
  * Revenue reads the same value twice, 2 s apart (no stale/loading value).
Human check (PerimeterX "Before we continue") -> stop, report. Never solved.
"""
import re
from datetime import date, datetime

from . import config
from .resources import close_browser
from .common import (FeedRecorder, click_button, email_code,
                     interactive, log, num, open_browser, risk_screen, shot,
                     visible)

URL = "https://partner.foodpanda.com/"
BRAND_DROPDOWN = "brand-view-selection"
STORE_ROW = "store-select-list-item"
REV_RE = re.compile(r"Revenue\s*\n?\s*\$\s*([\d,]+(?:\.\d+)?)")
ORD_RE = re.compile(r"Orders\s*\n?\s*([\d,]+)\s*\n")


def _short(outlet):
    return re.split(r"\s*\(", outlet)[0].strip()


def on_login(page):
    if re.search(r"login|signin|sign-in", page.url, re.I):
        return True
    try:
        return page.locator("input[type='password']").count() > 0
    except Exception:
        return False


def close_popups(page):
    """Survey modal / banners. Every step optional."""
    for _ in range(2):
        for step in (
            lambda: page.get_by_test_id("close-button").first.click(timeout=2000),
            lambda: page.get_by_role("button", name=re.compile(r"skip for now", re.I)).first.click(timeout=2000),
        ):
            try:
                step()
                page.wait_for_timeout(800)
            except Exception:
                pass
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        for sel in ('[role="dialog"] button[aria-label*="close" i]',
                    '[role="dialog"] [data-testid*="close" i]',
                    'button[aria-label*="close" i]'):
            try:
                loc = page.locator(sel)
                for i in range(min(loc.count(), 3)):
                    if loc.nth(i).is_visible():
                        loc.nth(i).click(timeout=2000)
                        page.wait_for_timeout(800)
            except Exception:
                pass
        page.wait_for_timeout(600)


def auto_login(page):
    """Best effort: email + password (+ Gmail code). Not yet seen in a test —
    any unexpected screen means `login_needed`."""
    user, pwd = config.env("PANDA_USER"), config.env("PANDA_PASS")
    if not user or not pwd:
        return False, "PANDA_USER / PANDA_PASS missing in .env"
    started = datetime.now().astimezone()
    if risk_screen(page):
        return False, "human check shown — not attempted"
    box = visible(page, ["input[type='email']", "input[name*='email' i]",
                         "input[name*='user' i]", "input[type='text']"])
    if box is not None:
        box.fill(user)
        if visible(page, ["input[type='password']"]) is None:
            click_button(page, r"^\s*(continue|next)\s*$")
    pw_box = visible(page, ["input[type='password']"])
    if pw_box is None:
        return False, "password box not found"
    pw_box.fill(pwd)
    if not click_button(page, r"^\s*(log ?in|sign ?in|continue)\s*$"):
        page.keyboard.press("Enter")
    page.wait_for_timeout(7000)
    if risk_screen(page):
        return False, "human check shown after login — stopped"
    code_box = visible(page, ["input[autocomplete*='one-time' i]", "input[inputmode='numeric']",
                              "input[name*='code' i]", "input[placeholder*='code' i]"])
    if code_box is not None:
        code = email_code(r"foodpanda|deliveryhero|restaurant", started)
        if not code:
            return False, "2FA code not found in Gmail"
        code_box.fill(code)
        page.keyboard.press("Enter")
        page.wait_for_timeout(7000)
    page.goto(URL, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(6000)
    return (not on_login(page)), ("re-logged in automatically" if not on_login(page)
                                  else "still on login page")


# ---------------- store selection (ported from v2 foodpanda.py) ----------------

def _dropdown_open(page):
    rows = page.get_by_test_id(STORE_ROW)
    for i in range(min(rows.count(), 10)):
        try:
            if rows.nth(i).is_visible():
                return True
        except Exception:
            continue
    return False


def _open_dropdown(page):
    if _dropdown_open(page):
        return True
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
    except Exception:
        pass
    det = page.get_by_test_id(BRAND_DROPDOWN)
    if det.count():
        try:
            det.first.locator("summary").first.click(timeout=4000)
            page.wait_for_timeout(1200)
            if _dropdown_open(page):
                return True
        except Exception:
            pass
    trig = page.locator("summary").filter(has_text=re.compile(r"stores?", re.I))
    for i in range(trig.count()):
        try:
            if trig.nth(i).is_visible():
                trig.nth(i).click(timeout=3000)
                page.wait_for_timeout(1200)
                if _dropdown_open(page):
                    return True
        except Exception:
            continue
    return False


def _close_dropdown(page):
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
    except Exception:
        pass
    if _dropdown_open(page):
        try:
            page.get_by_test_id(BRAND_DROPDOWN).first.locator("summary").first.click(timeout=3000)
            page.wait_for_timeout(500)
        except Exception:
            pass


def _selected_is(page, outlet):
    want = _short(outlet).lower()
    det = page.get_by_test_id(BRAND_DROPDOWN)
    try:
        return det.count() > 0 and want in (det.first.locator("summary").first.inner_text() or "").lower()
    except Exception:
        return False


def select_store(page, outlet):
    """Returns True only when the dropdown shows this store's name."""
    want = _short(outlet).lower()
    for attempt in (1, 2):
        close_popups(page)
        if not _open_dropdown(page):
            log(f"Panda: store dropdown did not open (attempt {attempt})")
            continue
        rows = page.get_by_test_id(STORE_ROW)
        for i in range(rows.count()):
            try:
                if rows.nth(i).is_visible() and want in (rows.nth(i).inner_text() or "").lower():
                    rows.nth(i).click(timeout=3000)
                    page.wait_for_timeout(3000)
                    break
            except Exception:
                continue
        _close_dropdown(page)
        if _selected_is(page, outlet):
            return True
        log(f"Panda: select {outlet} not verified (attempt {attempt})")
    return False


def read_today(page, timeout_s=30):
    """Today tab; Revenue must read the same twice, 2 s apart."""
    tab = page.get_by_test_id("tab-today")
    try:
        tab.first.click(timeout=8000)
    except Exception:
        pass
    prev = None
    for _ in range(timeout_s):
        page.wait_for_timeout(1000)
        try:
            selected = tab.first.get_attribute("aria-selected", timeout=1200) == "true"
            txt = page.locator('article[data-testid="widget-outlet"]').first.inner_text(timeout=2000)
        except Exception:
            continue
        m = REV_RE.search(txt)
        if not (selected and m):
            continue
        o = ORD_RE.search(txt + "\n")
        cur = (num(m.group(1)), int(num(o.group(1))) if o else None)
        if cur == prev:
            return cur[0], cur[1], True
        prev = cur
        page.wait_for_timeout(1000)
    return None, None, False


def collect(headed=False, on_result=None):
    today = date.today()
    out = []

    def finish(o, status, sales="", orders="", note="", s=""):
        row = {"date": today.isoformat(), "portal": "foodpanda", "brand": o["brand"],
               "brand_id": o["brand_id"], "outlet": o["outlet"],
               "sales": "" if sales in ("", None) else f"{float(sales):.2f}",
               "orders": "" if orders in ("", None) else str(orders),
               "currency": "HKD", "status": status,
               "read_at": f"{datetime.now():%Y-%m-%d %H:%M}", "screenshot": s,
               "note": f"metric={config.METRIC_NOTE}; {note}"}
        out.append(row)
        if on_result:
            on_result(row)

    try:
        pw, ctx = open_browser(config.PANDA_PROFILE, headed)
    except Exception as e:
        for o in config.PANDA_OUTLETS:
            finish(o, "failed", note=f"browser: {e}")
        return out
    rec = FeedRecorder(ctx, [r"vagw-api", r"restaurant-partners\.com/api"])
    try:
        page = ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(7000)
        blocker = ""
        if on_login(page):
            ok, why = auto_login(page)
            if not ok:
                blocker = f"login: {why}"
        r = risk_screen(page)
        if r and not blocker:
            if interactive():
                print(f"\n>>> Foodpanda human check ({r}). Complete it in the browser, then press ENTER.")
                input()
                page.wait_for_timeout(3000)
            if risk_screen(page):
                blocker = f"human check shown ({r}) — not solved by the bot"
        if blocker:
            s = shot(page, "panda", "blocked")
            for o in config.PANDA_OUTLETS:
                finish(o, "login_needed", note=blocker, s=s)
            return out
        close_popups(page)
        for o in config.PANDA_OUTLETS:
            try:
                if risk_screen(page):
                    finish(o, "login_needed", note="Foodpanda verification required")
                    continue
                verified = select_store(page, o["outlet"])
                if not verified:
                    finish(o, "login_needed" if risk_screen(page) else "failed",
                           note="Outlet selection not verified", s=shot(page, "panda", o["outlet"]))
                    continue
                close_popups(page)
                sales, orders, stable = read_today(page)
                s = shot(page, "panda", o["outlet"])
                rec.flush()
                if sales is None:
                    finish(o, "failed", note=f"Revenue not read; store_verified={verified}", s=s)
                else:
                    finish(o, "ok" if verified else "needs_check", sales, orders,
                           f"src=Today tab; store_verified={verified}; stable={stable}", s)
                log(f"Panda {o['outlet']}: {sales} orders={orders} verified={verified}")
            except Exception as e:
                finish(o, "failed", note=f"{type(e).__name__}: {str(e)[:150]}",
                       s=shot(page, "panda", o["outlet"]))
    finally:
        try:
            rec.save("foodpanda")
        except Exception:
            pass
        close_browser(pw, ctx)
    return out


def login_status(headed=True, try_login=False):
    try:
        pw, ctx = open_browser(config.PANDA_PROFILE, headed)
    except Exception as e:
        return [(False, f"Foodpanda: {e}")]
    try:
        page = ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(7000)
        r = risk_screen(page)
        if r:
            if interactive():
                print(f"\n>>> Foodpanda human check ({r}). Complete it in the browser, then press ENTER.")
                input()
            if risk_screen(page):
                return [(False, f"Foodpanda: human check showing ({r})")]
        if not on_login(page):
            return [(True, "Foodpanda: logged in")]
        if try_login:
            ok, why = auto_login(page)
            if not ok and interactive():
                print("\n>>> Foodpanda: please log in in the browser window, then press ENTER.")
                input()
                page.goto(URL, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(6000)
                ok, why = (not on_login(page)), "logged in by hand"
            return [(ok, f"Foodpanda: {why}")]
        return [(False, "Foodpanda: LOGGED OUT (run check.py --login)")]
    finally:
        close_browser(pw, ctx)
