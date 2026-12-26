"""Do the jobs the dashboard (sevens-pnl, on the Mac) asks for through the Neon jobs table.

The dashboard cannot read receipts itself: the photos live on this PC (receipts/)
and the Moonshot key lives here. So its "Retry all failed" button only inserts a
job row; this loop picks it up within a minute and writes the result back.
"""

import os
import time
import traceback

from database import (
    claim_job,
    finish_job,
    get_invoice,
    update_invoice_fields,
    mark_if_duplicate,
)
from extraction import extract_invoice, finalize_extraction

RETRY_JOB = "retry_failed_receipts"
POLL_SECONDS = 60


def retry_failed(invoice_ids):
    fixed = still = missing = 0
    for iid in invoice_ids:
        if int(iid) == 327:
            continue
        r = get_invoice(int(iid))
        # skip anything already fixed or edited by hand since the button was pressed
        if not r or r["status"] != "needs_review" or r.get("total") is not None:
            continue
        from operations.jobs import RECEIPTS

        name = r["source_file"] or ""
        if os.path.basename(name) != name:
            missing += 1
            continue
        path = next(
            (
                p
                for p in (RECEIPTS / "originals" / name, RECEIPTS / "legacy" / name)
                if p.is_file()
            ),
            "",
        )
        if not r["source_file"] or not os.path.exists(path):
            missing += 1
            continue
        try:
            with open(path, "rb") as f:
                data = finalize_extraction(
                    extract_invoice(
                        f.read(), brand_code=r["brand_code"], brand_name=r["brand_name"]
                    ),
                    r["created_at"],
                )
        except Exception as e:
            print(f"[Jobs] #{iid}: {e}")
            still += 1
            continue
        if data.get("_rate_limited") or data.get("total") is None:
            still += 1
            continue
        update_invoice_fields(
            r["id"],
            {
                "date": data.get("date"),
                "invoice_no": data.get("invoice_no"),
                "vendor": data.get("vendor"),
                "total": data.get("total"),
                "tax": data.get("tax"),
                "category": data.get("category"),
                "sub_category": data.get("sub_category"),
                "confidence": data.get("confidence"),
                "notes": data.get("notes"),
                "status": "pending"
                if data.get("confidence") == "high"
                else "needs_review",
            },
        )
        mark_if_duplicate(r["id"])
        fixed += 1
    return {"fixed": fixed, "still_failing": still, "missing_file": missing}


def run_jobs_forever():
    print(f"[Jobs] Watching Neon for '{RETRY_JOB}' jobs every {POLL_SECONDS}s.")
    while True:
        try:
            job = claim_job(RETRY_JOB)
            if job:
                print(f"[Jobs] Job #{job['id']} started")
                try:
                    res = retry_failed((job["payload"] or {}).get("invoice_ids", []))
                    finish_job(job["id"], result=res)
                    print(f"[Jobs] Job #{job['id']} done: {res}")
                except Exception as e:
                    finish_job(job["id"], error=f"{type(e).__name__}: {e}"[:500])
                    traceback.print_exc()
                continue  # look for the next one straight away
        except Exception as e:  # Neon unreachable etc. — never kill the bots
            print(f"[Jobs] poll error: {e}")
        time.sleep(POLL_SECONDS)
