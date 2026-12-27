"""Keeta merchant portal — TODAY's Est. earnings per brand account.

Keeta has no 'yesterday' view, so this runs the same evening and re-reads
until the store shows CLOSED (after CLOSE_AFTER) or STOP_AT is reached.
Login: proven auto-login (email -> password; Gmail code if ever asked).
Any captcha/slider -> stop and report `login_needed`. Never solved.
"""
import re
import time
from datetime import date, datetime, timedelta

from . import config
from .resources import close_browser
from .common import (FeedRecorder, body_text, click_button, email_code,
                     hhmm_today, log, num, open_browser, risk_screen, shot,
                     slug, visible)

URL = "https://merchant.mykeeta.com/"
EARN_RE = re.compile(r"(?:Est\.?\s*earnings|預計收入|预计收入)\s*\n?\s*(?:HK\$|\$)?\s*([\d,]+(?:\.\d+)?)", re.I)
ORDERS_RE = re.compile(r"(?:Est\.?\s*valid\s*orders|預計有效訂單|预计有效订单)\s*\n?\s*([\d,]+)", re.I)


def on_login(page):
    if re.search(r"login|signin|passport", page.url, re.I):
        return True
    try:
        if page.locator("input[type='password']").count():
            return True
        return page.get_by_text(re.compile(r"^\s*(log in|登入|登录)\s*$", re.I)).count() > 0
    except Exception:
        return False


def goto_home(page):
    page.goto(URL, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_timeout(5000)


def auto_login(page, acc):
    user = config.env(f"{acc['env']}_USER")
    pwd = config.env(f"{acc['env']}_PASS")
    if not user or not pwd:
        return False, f"{acc['env']}_USER / _PASS missing in .env"
    started = datetime.now().astimezone()
    steps = []

    def snap(step):
        steps.append(step)
        shot(page, "keeta_login", f"{acc['profile']}_{len(steps)}_{step}")

    r = risk_screen(page)
    if r:
        snap("risk")
        return False, f"security check shown ({r}) — not attempted"
    box = visible(page, ["input[type='email']", "input[name*='email' i]",
                         "input[placeholder*='email' i]", "input[type='text']"])
    if box is None:
        snap("no_email_box")
        return False, "email box not found"
    box.fill(user)
    if not click_button(page, r"^\s*(continue|next|繼續|继续|下一步)\s*$"):
        page.keyboard.press("Enter")
        page.wait_for_timeout(3000)
    snap("after_email")

    if visible(page, ["input[type='password']"]) is None:
        click_button(page, r"password|密碼|密码")
    pw_box = visible(page, ["input[type='password']"])
    if pw_box is not None:
        pw_box.fill(pwd)
        if not click_button(page, r"^\s*(log in|login|sign in|continue|登入|登录|繼續|继续)\s*$"):
            page.keyboard.press("Enter")
        page.wait_for_timeout(6000)
        snap("after_password")

    r = risk_screen(page)
    if r:
        snap("risk")
        return False, f"security check shown ({r}) — stopped"
    code_box = visible(page, ["input[autocomplete*='one-time' i]", "input[inputmode='numeric']",
                              "input[name*='code' i]", "input[placeholder*='code' i]",
                              "input[placeholder*='驗證碼']", "input[placeholder*='验证码']"])
    if code_box is not None:
        click_button(page, r"send|get code|發送|发送|獲取|获取")
        code = email_code(r"keeta|meeta", started)
        if not code:
            snap("code_not_found")
            return False, "verification code not found in Gmail"
        code_box.fill(code)
        if not click_button(page, r"^\s*(verify|confirm|log in|continue|確認|确认|登入|登录)\s*$"):
            page.keyboard.press("Enter")
        page.wait_for_timeout(6000)
        snap("after_code")

    goto_home(page)
    if on_login(page):
        snap("still_login")
        return False, f"still on login page after: {' > '.join(steps)}"
    return True, "re-logged in automatically"


def store_status(page):
    for pat, st in ((r"^\s*(closed|close until further notice|休息中|已打烊|暫停營業|暂停营业)\s*$", "closed"),
                    (r"^\s*(open|營業中|营业中)\s*$", "open")):
        try:
            if page.get_by_text(re.compile(pat, re.I)).count():
                return st
        except Exception:
            pass
    return "unknown"


def read_numbers(page, wait_s=25):
    """Wait for the Est. earnings card, then read earnings + orders."""
    try:
        page.get_by_text(re.compile(r"est\.?\s*earnings|預計收入|预计收入", re.I)).first.wait_for(
            timeout=wait_s * 1000)
    except Exception:
        return None, None
    page.wait_for_timeout(2500)  # the number animates in after the label
    txt = body_text(page)
    m, o = EARN_RE.search(txt), ORDERS_RE.search(txt)
    return (num(m.group(1)) if m else None), (int(num(o.group(1))) if o else None)


def read_once(acc, headed):
    """One visit. Returns dict with kind: reading | login_needed | error."""
    try:
        pw, ctx = open_browser(acc["profile"], headed)
    except Exception as e:  # missing profile / browser: a failed row, never a crash
        return {"kind": "error", "note": f"browser: {type(e).__name__}: {str(e)[:150]}", "shot": ""}
    rec = FeedRecorder(ctx, [r"merchant\.mykeeta\.com/api/data/"])
    try:
        page = ctx.new_page()
        goto_home(page)
        note = ""
        if on_login(page):
            log(f"Keeta {acc['brand']}: session expired — auto-login")
            ok, why = auto_login(page, acc)
            if not ok:
                return {"kind": "login_needed", "note": why, "shot": shot(page, "keeta", acc["brand"])}
            note = why
        sales, orders = read_numbers(page)
        st = store_status(page)
        s = shot(page, "keeta", acc["brand"])
        if sales is None:
            return {"kind": "error", "note": f"Est. earnings not found; store={st}", "shot": s}
        return {"kind": "reading", "sales": sales, "orders": orders, "store": st,
                "shot": s, "at": datetime.now(), "note": note}
    except Exception as e:
        return {"kind": "error", "note": f"{type(e).__name__}: {str(e)[:150]}", "shot": ""}
    finally:
        try:
            rec.save(f"keeta_{slug(acc['brand'])}")
        except Exception:
            pass
        close_browser(pw, ctx)


def collect(headed=False, once=False, on_result=None):
    """Re-read every EVERY_MIN until each store is CLOSED after CLOSE_AFTER,
    or STOP_AT. Calls on_result(result_row) as soon as each brand finishes."""
    today = date.today()
    close_t, stop_t = hhmm_today(config.CLOSE_AFTER), hhmm_today(config.STOP_AT)
    pending = {a["brand"]: a for a in config.KEETA_ACCOUNTS}
    last, errors, out = {}, {}, []

    def finish(acc, status, sales="", orders="", note="", s="", at=None, store=""):
        row = {"date": today.isoformat(), "portal": "keeta", "brand": acc["brand"],
               "brand_id": acc["brand_id"], "outlet": acc["brand"],
               "sales": "" if sales in ("", None) else f"{float(sales):.2f}",
               "orders": "" if orders in ("", None) else str(orders),
               "currency": "HKD", "status": status,
               "read_at": f"{(at or datetime.now()):%Y-%m-%d %H:%M}",
               "screenshot": s,
               "note": f"metric={config.METRIC_NOTE}; store={store or '-'}; {note}".strip("; ")}
        out.append(row)
        pending.pop(acc["brand"], None)
        if on_result:
            on_result(row)

    while pending:
        for name, acc in list(pending.items()):
            res = read_once(acc, headed)
            if res["kind"] == "login_needed":
                finish(acc, "login_needed", note=res["note"], s=res["shot"])
                continue
            if res["kind"] == "error":
                errors[name] = errors.get(name, 0) + 1
                log(f"Keeta {name}: {res['note']} (error #{errors[name]})")
                if errors[name] >= 3 and name not in last:
                    finish(acc, "failed", note=res["note"], s=res["shot"])
                continue
            errors[name] = 0
            last[name] = res
            final = res["store"] == "closed" and datetime.now() >= close_t
            log(f"Keeta {name}: {res['sales']:,.2f} orders={res['orders']} "
                f"store={res['store']}{' -> FINAL' if final else ''}")
            if final or once:
                finish(acc, "ok" if final else "partial", res["sales"], res["orders"],
                       res["note"] + ("" if final else "; not final (store open / before close time)"),
                       res["shot"], res["at"], res["store"])
        if not pending or once or datetime.now() + timedelta(minutes=config.EVERY_MIN) > stop_t:
            break
        log(f"Keeta: waiting {config.EVERY_MIN} min (stop {config.STOP_AT}) for {', '.join(pending)}")
        time.sleep(config.EVERY_MIN * 60)

    for name, acc in list(pending.items()):
        r = last.get(name)
        if r:
            finish(acc, "partial", r["sales"], r["orders"],
                   f"{r['note']}; not confirmed CLOSED after {config.CLOSE_AFTER} by {config.STOP_AT}",
                   r["shot"], r["at"], r["store"])
        else:
            finish(acc, "failed", note=f"no successful read by {config.STOP_AT}")
    return out


def login_status(headed=True, try_login=False):
    """For check.py: is each Keeta profile logged in?"""
    res = []
    for acc in config.KEETA_ACCOUNTS:
        pw, ctx = open_browser(acc["profile"], headed)
        try:
            page = ctx.new_page()
            goto_home(page)
            if not on_login(page):
                res.append((True, f"Keeta {acc['brand']}: logged in"))
            elif try_login:
                ok, why = auto_login(page, acc)
                res.append((ok, f"Keeta {acc['brand']}: {why}"))
            else:
                res.append((False, f"Keeta {acc['brand']}: LOGGED OUT (run check.py --login)"))
        except Exception as e:
            res.append((False, f"Keeta {acc['brand']}: {e}"))
        finally:
            close_browser(pw, ctx)
    return res
