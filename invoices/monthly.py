"""Monthly statements. Each download attempt has its own immutable source directory."""

from sales.bot import keeta, panda, config
from sales.bot.common import open_browser, slug, shot, risk_screen
import calendar
import csv
import io
import re
import sys
import warnings
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from openpyxl import Workbook, load_workbook

warnings.filterwarnings("ignore", module="openpyxl")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BASE = Path(__file__).resolve().parent
HK = timezone(timedelta(hours=8))
KEETA_FINANCE = "https://merchant.mykeeta.com/m/web/app/finance#/main/download"
PANDA_FINANCE = "https://partner.foodpanda.com/finance"
MD, WEMP = "Meat Devil", "When Egg Meets Patty"
BRAND_ID = {MD: 223, WEMP: 230}
VENDOR = {"I22Q": MD, "DWX8": WEMP}  # code printed in Foodpanda files
CSV_BRAND = {
    "Meat Devil": MD,
    "Meat Devil (Central)": MD,
    "When Egg Meets Patty": WEMP,
    "Pork Patty & Egg (Central)": WEMP,
}
PDF, EXCEL = 6, 3  # Keeta downloadTaskType

checks = []


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def check(ok, msg):
    """ok: True = PASS, False = FAIL, None = SKIPPED / for information."""
    checks.append((ok, msg))
    log(f"{ {True: 'PASS', False: 'FAIL', None: 'INFO'}[ok] }  {msg}")


def f(x):
    try:
        return float(str(x).replace(",", "") or 0)
    except ValueError:
        if x is None or x == "-":
            return 0.0
        raise


def month_days(month):
    y, m = map(int, month.split("-"))
    return [date(y, m, d) for d in range(1, calendar.monthrange(y, m)[1] + 1)]


# ----------------------------------------------------------------- Keeta ----

# Same signed calls the portal page makes (from keeta_test/keeta_monthly.py).
JS_EXPORT = """
async ({ startMs, endMs, taskType }) => {
  const c = {};
  document.cookie.split('; ').forEach(s => {
    const i = s.indexOf('='); if (i > -1) c[s.slice(0, i)] = decodeURIComponent(s.slice(i + 1));
  });
  const headers = {
    'content-type': 'application/json', 'm-appkey': 'fe_com.sankuai.sailorfe.b.pc',
    'accountid': c.accountId || '', 'shopid': c.shopId || '', 'region': c.region || '',
    'cityid': c.cityId || '', 'bizline': 'kfood', 'clienttype': 'b_pc', 'platform': '1',
    'locale': 'zh-HK', 'syslocale': 'zh-HK', 'timezone': 'GMT+08:00'
  };
  async function api(method, url, body) {
    const data = body ? JSON.stringify(body) : '';
    const cfg = await window.H5guard.sign({ url, method, headers, data });
    const res = await fetch(url, { method, credentials: 'include',
      headers: cfg.headers || headers, body: body ? data : undefined });
    const j = await res.json();
    if (j.code !== 0) throw new Error('Keeta said code=' + j.code + ' ' + (j.message || j.msg || ''));
    return j.data;
  }
  const made = await api('POST', '/api/settlement/statement/v2/w/download/task/create',
    { periodStartDateStamp: startMs, periodEndDateStamp: endMs, type: 1,
      inputIds: [Number(c.shopId)], downloadTaskType: taskType });
  for (let i = 0; i < 24; i++) {
    const t = await api('GET', '/api/settlement/statement/v2/r/download/task?taskViewId=' + made.taskViewId);
    if (t.taskStatus === 30) return { shopId: c.shopId, name: t.taskName, url: t.downloadUrl };
    await new Promise(r => setTimeout(r, 7500));
  }
  throw new Error('file still being generated after 3 minutes');
}
"""


def save_keeta_file(body, stem, out):
    """Save by real content type. Returns the saved paths."""
    if body[:5] == b"%PDF-":
        p = out / f"{stem}.pdf"
        p.write_bytes(body)
        return [p]
    if body[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            if "xl/workbook.xml" in z.namelist():
                p = out / f"{stem}.xlsx"
                p.write_bytes(body)
                return [p]
            saved = []
            for i, n in enumerate(
                x for x in z.namelist() if x.lower().endswith((".xlsx", ".pdf"))
            ):
                p = out / f"{stem}_{i + 1}{Path(n).suffix.lower()}"
                p.write_bytes(z.read(n))
                saved.append(p)
            if saved:
                return saved
    raise RuntimeError(f"unexpected file content: {body[:40]!r}")


def keeta_download(month, out):
    days = month_days(month)
    shops = {}

    def ms(d, end=False):
        t = datetime(d.year, d.month, d.day, tzinfo=HK)
        return int(t.timestamp() * 1000) + (86400000 - 1 if end else 0)

    for acc in config.KEETA_ACCOUNTS:
        name = acc["brand"]
        brand = CSV_BRAND.get(name)
        if not brand:
            check(None, f"Keeta account '{name}' is not one of the two brands; skipped")
            continue
        pw = ctx = None
        try:
            pw, ctx = open_browser(acc["profile"], False)
            page = ctx.new_page()
            keeta.goto_home(page)
            if keeta.on_login(page) or risk_screen(page):
                raise RuntimeError("Keeta login or verification needed")
            page.goto(KEETA_FINANCE, wait_until="domcontentloaded", timeout=90000)
            frame = None
            for _ in range(40):
                page.wait_for_timeout(1500)
                for fr in page.frames:
                    try:
                        if (
                            frame is None
                            and "/web/app/finance" in fr.url
                            and fr.evaluate(
                                "() => !!(window.H5guard && window.H5guard.sign)"
                            )
                        ):
                            frame = fr
                    except Exception:
                        continue
                if frame:
                    break
            if frame is None:
                shot(page, "invoice_test", f"{slug(name)}_finance")
                check(
                    False,
                    f"Keeta {name}: finance page did not load (see data/screenshots)",
                )
                continue

            def export(kind, a, b, stem):
                log(f"Keeta {name}: asking for {stem} ({a} to {b})")
                r = frame.evaluate(
                    JS_EXPORT,
                    {"startMs": ms(a), "endMs": ms(b, True), "taskType": kind},
                )
                resp = ctx.request.get(r["url"], timeout=120000)
                if not resp.ok:
                    raise RuntimeError(f"file download HTTP {resp.status}")
                shops[name] = str(r["shopId"])
                if shops[name] != {MD: "721532385", WEMP: "721525370"}[brand]:
                    raise RuntimeError("Keeta account does not match expected shop")
                return save_keeta_file(resp.body(), stem, out)

            tag = "keeta_" + slug(brand)
            try:
                export(PDF, days[0], days[-1], f"{tag}_invoice")
                check(True, f"Keeta {name}: monthly PDF downloaded")
            except Exception as e:
                check(False, f"Keeta {name}: monthly PDF - {str(e)[:200]}")
            try:
                export(EXCEL, days[0], days[-1], f"{tag}_excel_month")
                check(True, f"Keeta {name}: order Excel for the whole month downloaded")
            except Exception as e:
                check(
                    None,
                    f"Keeta {name}: whole-month Excel refused ({str(e)[:150]}); trying week by week",
                )
                a, n = days[0], 0
                try:
                    while a <= days[-1]:
                        b = min(a + timedelta(days=6 - a.weekday()), days[-1])
                        n += 1
                        export(EXCEL, a, b, f"{tag}_excel_week{n}")
                        a = b + timedelta(days=1)
                    check(
                        True,
                        f"Keeta {name}: order Excel downloaded in {n} weekly files",
                    )
                except Exception as e2:
                    check(False, f"Keeta {name}: weekly Excel {n} - {str(e2)[:200]}")
        except Exception as e:
            check(False, f"Keeta {name}: {type(e).__name__}: {str(e)[:200]}")
        finally:
            if ctx:
                ctx.close()
            if pw:
                pw.stop()
    if len(shops) == 2:
        check(
            len(set(shops.values())) == 2,
            "Keeta: the two logins are two different stores",
        )


def parse_keeta(out, month, days, docs):
    for brand in (MD, WEMP):
        tag = "keeta_" + re.sub(r"[^a-z0-9]+", "_", brand.lower())
        total, seen, payout_xlsx = set(), {}, 0.0
        promos = commissions = 0.0
        for p in sorted(out.glob(f"{tag}_excel*.xlsx")):
            wb = load_workbook(p, data_only=True)
            rows = list(wb["賬單數據彙總"].iter_rows(values_only=True))
            ix = {str(h).strip(): i for i, h in enumerate(rows[0]) if h}
            imported = set()
            for r in rows[1:]:
                d = keeta_date(r[ix["交易日期"]])
                if not d or f"{d:%Y-%m}" != month:
                    continue
                if d in seen:
                    check(
                        False, f"Keeta {brand}: {d} is in both {seen[d]} and {p.name}"
                    )
                    continue
                imported.add(d)
                seen[d] = p.name
                gross = f(r[ix["商品原價總計"]]) + f(r[ix["最低消費差價總計"]])
                promo = f(r[ix["商家承擔的活動支出總計"]])
                comm = f(r[ix["佣金費用總計"]]) + f(r[ix["無人機平台費總計"]])
                v = days[("keeta", brand, d)]
                v["gross"] += gross
                v["after_promo"] += gross - promo
                v["after_comm"] += gross - promo - comm
                promos += promo
                commissions += comm
                payout_xlsx += f(r[ix["應付商户款總計"]])
                total.add(d)
            od = list(wb["詳細訂單數據"].iter_rows(values_only=True))
            oi = {str(h).strip(): i for i, h in enumerate(od[0]) if h}
            for r in od[1:]:
                d = keeta_date(r[oi["交易日期"]])
                if d in imported and r[oi["交易類型"]] in ("外賣訂單", "自取訂單"):
                    days[("keeta", brand, d)]["orders"] += 1
        pdf = out / f"{tag}_invoice.pdf"
        payout_pdf = pdf_payout(pdf, "keeta") if pdf.exists() else None
        if not total and payout_pdf is None:
            check(False, f"Keeta {brand}: no invoice files for {month}")
            continue
        docs.append(
            {
                "portal": "keeta",
                "brand": brand,
                "invoice": "monthly",
                "promotions": promos,
                "commission": commissions,
                "file_total": payout_xlsx if total else None,
                "pdf_total": payout_pdf,
            }
        )
        missing = [d for d in month_days(month) if d not in total]
        if missing:
            check(
                False,
                f"Keeta {brand}: Excel has no row for {len(missing)} day(s): "
                + ", ".join(f"{d:%d}" for d in missing),
            )
        elif total:
            check(True, f"Keeta {brand}: Excel covers every day of {month}")


def keeta_date(s):
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", str(s or ""))
    return date(*map(int, m.groups())) if m else None


# ------------------------------------------------------------- Foodpanda ----


def panda_download(month, out):
    pw = ctx = None

    def grab(page, stem):
        btn = page.get_by_test_id("download-bulk-button")
        btn.first.wait_for(timeout=45000)
        page.wait_for_timeout(2500)
        with page.expect_download(timeout=120000) as dl:
            btn.first.click()
        z = out / f"{stem}.zip"
        dl.value.save_as(str(z))
        with zipfile.ZipFile(z) as zf:
            n = 0
            for name in zf.namelist():
                base = Path(name).name
                if re.fullmatch(r"\d{8}_\d+\.(xlsx|pdf)", base, re.I):
                    (out / f"panda_{base}").write_bytes(zf.read(name))
                    n += 1
        log(f"Foodpanda: {z.name} holds {n} invoice files")

    def dates_for(brand):
        got = set()
        for p in out.glob("panda_*.xlsx"):
            if panda_brand(p) == brand:
                got.add(panda_file_date(p))
        return got

    try:
        pw, ctx = open_browser(config.PANDA_PROFILE, False)
        page = ctx.new_page()
        page.goto(panda.URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(6000)
        if panda.on_login(page) or risk_screen(page):
            raise RuntimeError("Foodpanda login or verification needed")
        for account in config.PANDA_OUTLETS:
            outlet = account["outlet"]
            brand = CSV_BRAND.get(outlet, outlet)
            try:
                page.goto(panda.URL, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(5000)
                panda.close_popups(page)
                ok = panda.select_store(page, outlet)
                page.goto(PANDA_FINANCE, wait_until="domcontentloaded", timeout=90000)
                page.wait_for_timeout(5000)
                if risk_screen(page):
                    raise RuntimeError("human check still showing")
                panda.close_popups(page)
                kept = panda._selected_is(page, outlet)
                log(
                    f"Foodpanda {outlet}: store chosen={ok}, still chosen on Finance={kept}"
                )
                if not ok or not kept:
                    raise RuntimeError("Finance outlet unverified")
                grab(page, f"panda_{slug(outlet)}_archive")
                want = set(panda_invoice_dates(month))
                got = dates_for(brand)
                check(
                    want <= got,
                    f"Foodpanda {outlet}: invoices dated "
                    + ", ".join(
                        f"{d} {'found' if d in got else 'MISSING'}"
                        for d in sorted(want)
                    ),
                )
            except Exception as e:
                shot(page, "invoice_test", f"panda_{slug(outlet)}")
                check(False, f"Foodpanda {outlet}: {type(e).__name__}: {str(e)[:200]}")
    except Exception as e:
        check(False, f"Foodpanda: {type(e).__name__}: {str(e)[:200]}")
    finally:
        if ctx:
            ctx.close()
        if pw:
            pw.stop()


def panda_invoice_dates(month):
    """Foodpanda invoices twice a month: the 15th and the last day."""
    d = month_days(month)
    return [d[14], d[-1]]


def panda_file_date(p):
    m = re.search(r"panda_(\d{4})(\d{2})(\d{2})_", p.name)
    return date(*map(int, m.groups())) if m else None


def panda_rows(p):
    wb = load_workbook(p, data_only=True)
    rows = list(wb["Appendix A"].iter_rows(values_only=True))
    ix = {str(h).strip(): i for i, h in enumerate(rows[0]) if h}
    return wb, ix, [r for r in rows[1:] if r[ix["Invoice Number"]]]


def panda_brand(p):
    _, ix, rows = panda_rows(p)
    return VENDOR.get(str(rows[0][ix["Vendor Code"]]).upper()) if rows else None


def parse_panda(out, month, days, docs):
    found = defaultdict(set)
    for p in sorted(out.glob("panda_*.xlsx")):
        if panda_file_date(p) not in panda_invoice_dates(month):
            continue  # archive also holds other months
        wb, ix, rows = panda_rows(p)
        brand = VENDOR.get(str(rows[0][ix["Vendor Code"]]).upper()) if rows else None
        if not brand:
            check(False, f"Foodpanda {p.name}: unknown vendor code")
            continue
        found[brand].add(panda_file_date(p))
        rev = comm = box = gfv = 0.0
        for r in rows:
            if str(r[ix["Customer Cancelled"]]).upper() == "Y":
                continue  # paid back as "Food Reimbursement"
            dd, mm, yy = map(int, str(r[ix["Delivery Date"]]).split("."))
            g, a = (
                f(r[ix["Products Total Value / GFV"]]),
                f(r[ix["Restaurant revenue"]]),
            )
            c, b = f(r[ix["Total commission"]]), f(r[ix["Pandabox Fee"]])
            gfv += g
            rev, comm, box = rev + a, comm + c, box + b
            if date(yy, mm, dd).strftime("%Y-%m") != month:
                check(False, f"Outside period in {p.name}")
                continue
            v = days[("foodpanda", brand, date(yy, mm, dd))]
            v["gross"] += g
            v["after_promo"] += a
            v["after_comm"] += a - c - b
            if str(r[ix["Reversal"]] or "").upper() != "X":
                v["orders"] += 1
        fees = 0.0
        if "Appendix B" in wb.sheetnames:
            br = list(wb["Appendix B"].iter_rows(values_only=True))
            bi = {str(h).strip(): i for i, h in enumerate(br[0]) if h}
            fees = sum(f(r[bi["Net total"]]) for r in br[1:] if r[bi["Invoice Number"]])
        pdf = p.with_suffix(".pdf")
        docs.append(
            {
                "portal": "foodpanda",
                "brand": brand,
                "invoice": p.stem.split("_")[-1],
                "promotions": gfv - rev,
                "commission": comm,
                "pandabox": box,
                "appendix_b": fees,
                "file_total": rev - comm - box - fees,
                "pdf_total": pdf_payout(pdf, "foodpanda") if pdf.exists() else None,
            }
        )
    for brand in (MD, WEMP):
        miss = set(panda_invoice_dates(month)) - found[brand]
        if miss:
            check(
                False,
                f"Foodpanda {brand}: no invoice dated "
                + ", ".join(map(str, sorted(miss))),
            )


def pdf_payout(path, portal):
    """The payout printed on the PDF, or None."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        txt = " ".join(
            " ".join(p.extract_text() for p in PdfReader(str(path)).pages).split()
        )
    except Exception as e:
        log(f"{path.name}: PDF not readable ({e})")
        return None
    pat = (
        r"\[1\]\s*\+\s*\[2\]\s*-\s*\[5\]\s*\$?\s*(-?[\d,]+\.\d{2})"
        if portal == "keeta"
        else r"Total amount to be settled \[[^\]]*\]\s*(-?[\d,]+\.\d{2})"
    )
    m = re.search(pat, txt)
    return f(m.group(1)) if m else None


# ------------------------------------------------- daily figures and Neon ----


def daily_from_csv(month):
    got, p = {}, config.LEDGER
    if not p.exists():
        return got
    with open(p, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            b = CSV_BRAND.get((r.get("brand") or "").strip())
            if (
                b
                and r["date"].startswith(month)
                and r.get("status") == "ok"
                and r.get("sales")
            ):
                got[(r["portal"], b, date.fromisoformat(r["date"]))] = (
                    f(r["sales"]),
                    "daily ledger",
                )
    return got  # last good read of the day wins


def pct(a, b):
    return round(a / b * 100, 1) if b else None


def build_result(month, days, daily, docs, out):
    for d in docs:
        if d["file_total"] is None or d["pdf_total"] is None:
            check(
                None,
                f"{d['portal']} {d['brand']} {d['invoice']}: payout not compared "
                "(Excel or PDF missing, or pypdf not installed)",
            )
        else:
            check(
                abs(d["file_total"] - d["pdf_total"]) < 0.05,
                f"{d['portal']} {d['brand']} {d['invoice']}: Excel payout {d['file_total']:,.2f}, "
                f"PDF payout {d['pdf_total']:,.2f}",
            )

    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    s.append(
        [
            "Portal",
            "Brand",
            "Invoice gross",
            "After promotions",
            "After commission",
            "Final payout",
            "Orders",
            "Days with a daily figure",
            "Days from invoice only",
            "Daily sales (those days)",
            "Daily as % of gross",
            "Daily as % of after promotions",
            "Daily as % of after commission",
            "Closest basis",
            "Average day-to-day gap on that basis %",
        ]
    )
    dd = wb.create_sheet("Days")
    dd.append(
        [
            "Date",
            "Portal",
            "Brand",
            "Invoice gross",
            "After promotions",
            "After commission",
            "Orders",
            "Daily sales",
            "Daily from",
            "% of gross",
            "% of after promotions",
            "% of after commission",
        ]
    )
    bases = (
        ("gross", "gross"),
        ("after_promo", "after promotions"),
        ("after_comm", "after commission"),
    )
    text = []
    for portal in ("keeta", "foodpanda"):
        for brand in (MD, WEMP):
            inv = {k[2]: v for k, v in days.items() if k[0] == portal and k[1] == brand}
            mine = [d for d in docs if d["portal"] == portal and d["brand"] == brand]
            if not inv:
                continue
            for d in sorted(set(inv) | set(month_days(month))):
                v, dly = inv.get(d), daily.get((portal, brand, d))
                z = v or {"gross": 0, "after_promo": 0, "after_comm": 0, "orders": 0}
                dd.append(
                    [d, portal, brand]
                    + [round(z[b], 2) for b, _ in bases]
                    + [z["orders"]]
                    + ([dly[0], dly[1]] if dly else [None, "invoice only"])
                    + [pct(dly[0], z[b]) if dly else None for b, _ in bases]
                )
            both = [
                d for d in inv if (portal, brand, d) in daily and inv[d]["gross"] > 0
            ]
            tot = {b: sum(v[b] for v in inv.values()) for b, _ in bases}
            base = {b: sum(inv[d][b] for d in both) for b, _ in bases}
            dsum = sum(daily[(portal, brand, d)][0] for d in both)
            gap = {
                b: sum(abs(daily[(portal, brand, d)][0] - inv[d][b]) for d in both)
                / base[b]
                * 100
                for b, _ in bases
                if base[b]
            }
            best = min(gap, key=gap.get) if gap else None
            pay = [
                x["pdf_total"] if x["pdf_total"] is not None else x["file_total"]
                for x in mine
            ]
            payout = round(sum(pay), 2) if pay and None not in pay else None
            only = sum(1 for d in inv if d not in both and inv[d]["gross"] > 0)
            s.append(
                [portal, brand]
                + [round(tot[b], 2) for b, _ in bases]
                + [
                    payout,
                    sum(v["orders"] for v in inv.values()),
                    len(both),
                    only,
                    round(dsum, 2),
                ]
                + [pct(dsum, base[b]) for b, _ in bases]
                + [
                    dict(bases)[best] if best else None,
                    round(gap[best], 1) if best else None,
                ]
            )
            line = f"{portal:<10}{brand:<22} gross {tot['gross']:>11,.2f}   payout " + (
                f"{payout:>11,.2f}" if payout is not None else "          ?"
            )
            if best:
                line += (
                    f"\n{'':<32} daily figure on {len(both)} days = "
                    + ", ".join(f"{pct(dsum, base[b])}% of {n}" for b, n in bases)
                    + f"\n{'':<32} closest to: {dict(bases)[best]} (average gap {gap[best]:.1f}%)"
                )
            else:
                line += f"\n{'':<32} no daily figures to compare; invoice only"
            text.append(line)
    fees = wb.create_sheet("Deductions")
    fees.append(
        [
            "Portal",
            "Brand",
            "Invoice",
            "Gross less merchant revenue",
            "Commission and platform fees",
            "Pandabox",
            "Appendix B",
        ]
    )
    for d in docs:
        fees.append(
            [
                d.get(k)
                for k in (
                    "portal",
                    "brand",
                    "invoice",
                    "promotions",
                    "commission",
                    "pandabox",
                    "appendix_b",
                )
            ]
        )
    detail = wb.create_sheet("Settlement checks")
    detail.append(["Portal", "Brand", "Invoice", "Excel payout", "PDF payout", "Gap"])
    for doc in docs:
        a, b = doc["file_total"], doc["pdf_total"]
        detail.append(
            [
                doc["portal"],
                doc["brand"],
                doc["invoice"],
                a,
                b,
                None if None in (a, b) else round(a - b, 2),
            ]
        )
    c = wb.create_sheet("Checks")
    c.append(["Result", "Check"])
    for ok, m in checks:
        c.append([{True: "PASS", False: "FAIL", None: "INFO"}[ok], m])
    for ws in wb:
        ws.freeze_panes = "A2"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(
                60, max(len(str(x.value or "")) for x in col) + 2
            )
    res = out / f"result_{month}.xlsx"
    try:
        wb.save(res)
    except PermissionError:  # open in Excel
        res = out / f"result_{month}_{datetime.now():%H%M%S}.xlsx"
        wb.save(res)
    return res, text


def reconcile(out, month, download=False):
    checks.clear()
    if download:
        out.mkdir(parents=True, exist_ok=False)
        keeta_download(month, out)
        panda_download(month, out)
    days = defaultdict(
        lambda: dict(gross=0.0, after_promo=0.0, after_comm=0.0, orders=0)
    )
    docs = []
    for parse in (parse_keeta, parse_panda):
        try:
            parse(out, month, days, docs)
        except Exception as exc:
            check(False, f"{parse.__name__}: {type(exc).__name__} {str(exc)[:100]}")
    res, lines = build_result(month, days, daily_from_csv(month), docs, out)
    complete = (
        len(docs) >= 6
        and all(
            d["pdf_total"] is not None and d["file_total"] is not None for d in docs
        )
        and not any(ok is False for ok, _ in checks)
    )
    print(res.name, len(docs), "complete" if complete else "incomplete")
    return complete
