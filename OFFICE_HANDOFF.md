# Office PC operating guide · 26 December 2026

## Test now

1. On the office PC open the windows folder in the deployment. The office_check.bat menu also provides these commands directly.
2. Already paired? Skip to step 3. Otherwise run `pair.bat`. In a private chat with **@Invoiceapp_tbot**, send the displayed command within 15 minutes. Keep the code private. A second pairing cannot replace the first.
3. Try `/menu`, `/latest`, `/status`, `/sales 2026-12-24`, `/dishes 2026-12-24`, then optionally send an approved sample JPEG or PDF. Use **Items** to check packs, quantities and discounts. OCR sends the supplied document to the configured Moonshot service. Confirm the date, invoice number, supplier and total. Tap **Original** or **Correct**. Use `/edit ID total 123.45` and check `/review`. Repeat the identical photo to check idempotency. A re-encoded photo with a matching supplier and invoice number should be flagged.
4. Run `verify_panda.bat`. Complete any human verification in the visible browser and close the account sidebar. Return to the console and press Enter. Check both outlet names and Today figures on screen. If an outlet cannot be confirmed, leave the reading missing. Never treat a missing report as zero.
5. For scanner rehearsal use a fresh sample in `C:\CODE\1.sevens_data\test_receipts\scanner_inbox\sevens` or `kuro_kare`. Wait at least 10 seconds. Send `/retry scan` or run `office.py scan`. The original stays in place.
6. On a trading day compare all four 21:00 readings against the actual portal screens, then reconcile both Eats365 emails. A closure-day zero only verifies the closed-store path.

The test assistant also supports `/today`, `/yesterday`, `/invoice ID`, `/supplier NAME`, `/price NAME`, `/retry gmail`, `/retry sales`, `/monthly` and `/whoami`. Only the paired private chat can access records. The ID command returns the sender's own Telegram ID for later staff enrolment. Test receipt search covers the local rehearsal records. It does not pull historical invoices from Neon.

## Scheduling and files

The rehearsal has four Windows tasks. **Sevens-Assistant-Test** runs at interactive logon. **Sevens-Test-gmail** imports at 22:00, **Sevens-Test-summary** sends at 22:15 after private pairing, and **Sevens-Test-late** checks again at 22:45 if reports are absent. Keep Windows awake and the office user signed in. Review `C:\CODE\1.sevens_data\logs`. Use `windows\check_all.bat` for a local report.

Legacy portal and Gmail tasks remain separate. Do not start the legacy receipt process while it shares the test token. A 21:00 production schedule and previous-month checks at 09:15 on days 5–10 are staged only. The existing monthly job was scheduled for 7 January. Resolve that overlap before activating its replacement.

Financial originals are kept outside the code. The Gmail reader uses read-only IMAP, preserves each Excel revision and saves JSON beside it. The daily parser treats bundle components as quantities only, skips category summaries and compares detail to the printed total. Revised amounts need review. A production insert checks old null-portal rows as well as explicit Eats365 rows. Dish and tender detail is stored in JSON. It does not populate child tables. BaseHall Foodpanda is already in Eats365.

Use `/monthly` only when ready to request platform exports. It targets the previous month, creates a separate timestamped attempt and requires all statements and payout checks before recording completion. For December use 5–10 January. Inspect Summary, Days, Deductions, Settlement checks and Checks. Keep raw files and each workbook for accounting. A missing day or mismatched payout needs review. The monthly job does not post entries into P&L. Bank statements and independent off-machine backup are future work.

## Production handoff

- Keep `C:\CODE\sevens_engine-main\sevens_engine-main` untouched. Refresh and compare the hash manifest before handoff if new receipts arrive. Never overwrite an existing original. The dashboard's Windows-only `data/receipt_roots.txt` points to the verified legacy copies and new originals. Receipt 327 retains the P&L operator decision. KLB and inventory remain parked.
- Separate the spare bot from production bot tokens. Keep the rehearsal console separate. Set staff ID lists per brand. Staff corrections use the submitting Telegram ID and the immutable file identity. Automatic review checks include totals, dates, missing data, repeated invoice numbers, quantity and discount arithmetic. Compare prices only within the same supplier, product, pricing unit, package and currency. Alerts require three earlier comparable lines. An increase above both 8% and three median absolute deviations or a HKD 300 order impact is flagged.
- Coordinate the database target and restricted roles with the P&L operator. Set the two restricted URLs locally and run `python -m operations.preflight --production` with the production settings. This is a configuration check only. Verify role grants and transaction behaviour against an authorised test target before live posting. Leave EATS_PUSH off until the old Gmail writer is retired. Never run schema changes, copy an owner URL or replay a migration snapshot.
- Before activating production, save a fresh scheduler snapshot, verify no existing process uses the same tokens or jobs, then disable only the reviewed overlapping tasks. The initial XML copies are in `C:\CODE\3.sevens_backup\office_pre_cutover_20261225`. Run the production scheduler script only at cutover. It registers tasks, so start intake explicitly after configuration. The separate private assistant is currently test-only.
- Roll back by stopping the new intake using its stop flag and disabling its new tasks. Confirm the poller is gone before re-enabling any previous process. Reconcile intervening receipts and sales before replay. Retain all source folders and the new archive. A same-drive archive does not protect against disk loss.
