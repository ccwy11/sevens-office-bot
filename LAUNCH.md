# SEVENS Office Bot v1.0.0-rc.1 · 26 December 2026

**Private pilot.** The paired Telegram account can test the office PC with no database URL. Keep the old invoice poller stopped. Keep the office user signed in and the machine awake after SSH disconnects. See [operations and rollback](OFFICE_HANDOFF.md).

## What's in the pilot

| Tool | Purpose | Evidence and limitations |
|---|---|---|
| Telegram and Windows Task Scheduler | Private menu, receipt review, job retries, scheduled Gmail updates | Try /menu, /latest, /review and /status. Latest dishes shows the ten highest quantities per brand on the latest available day within 32 days. Check the date and any missing brand. |
| Moonshot, Pillow and PDFium | Read images and rendered invoice pages | The prompt separates billed weight from pack count, unit prices from line totals and discount amounts from percentages. Check Items and Original before correcting. The API can take several minutes. |
| Receipt archive and scanner | Preserve originals, match hashes and detect possible repeated supplier invoice numbers | The archive comparison found 555 distinct files among 1,589 entries and covered all 443 Mac files. 577 legacy filenames were available for lookup. This is a snapshot. An independent backup is still needed. |
| Read-only Gmail IMAP, xlrd and openpyxl | Eats365 daily totals and dishes | Eight reports from 21–24 December contained 769 dish rows. Missing reports remain pending. |
| Playwright | Keeta and Foodpanda delivery totals | Four assisted holiday zero readings. Confirm on a trading day. Foodpanda may require human verification. |
| Monthly exports, pypdf and openpyxl | Preserve statements and compare payouts in Excel | Two October Foodpanda payouts matched at HKD 28,907.55 and 3,675.04. The archive was incomplete. Test December exports on 5–10 January 2027. |
| PostgreSQL adapter | Future guarded posting | Disabled in the pilot. Coordinate migration 004, restricted roles and review history with the P&L operator. |

## Evidence and next steps

Historical replay used saved readings for 219 invoices and 934 lines. All 87 checked photos matched the saved total, date and normalised supplier. Review flags covered 105 invoices, including all 29 with recorded operator changes. Investigate excessive alerts before relaxing checks. Five identical replays reused existing records and five altered-byte variants triggered duplicate warnings. These tests do not measure fresh OCR accuracy.

Keeta Reports → Item data was visible for Meat Devil with item ID, name, sales, volume and average price. Request one trading-day sample for each outlet before implementing imports. The five existing Keeta order files and Foodpanda Appendix A lacked dish names. Complete Foodpanda verification and inspect available report formats. Keep platform item counts separate from booked sales to avoid double counting Eats365.

Superseded setup notes, the unused Drive helper, legacy cleanup and ad hoc test scripts, duplicate dependency list and old scheduling instructions were excluded from this release. The separate legacy installation remains untouched. Preserve previous task definitions until cutover. Bank reconciliation, KLB and inventory remain separate work.

## Release checks

Run the tests in README.md and run `python -m operations.release` to verify the curated source against release.json. Only maintainers rebuilding after reviewed edits should use `python -m operations.release build`. Keep credentials, reports, profiles and private examples outside Git. Before production follow every gate in OFFICE_HANDOFF.md, including staff permissions and scheduler overlap.

## Launch verification

The Mac suite covers 28 tests. Two depend on private samples and skip in a clean checkout. Run the separate intake step-one check as well. For the next trading day compare actual portal totals, report dates and outlet names with Telegram before relying on the summary. If a report is missing, check verification and Gmail first. Never substitute a zero.

A separate live Moonshot check used only the five approved historical images. The corrected single unit at HKD 117.10, 30% line discount, 91.219 billed weight and 14-line invoice were read as expected. Three of those four readings still required confidence review. Two requests hit read timeouts and one had a TLS failure on the first pass. The pilot now allows longer response times and tells the sender to wait. Keep manual review enabled.

All five matched the reference date, supplier and total. Four matched the complete invoice number. After a gateway error the fifth succeeded with reasoning disabled for that request. It captured both percentage discounts and rounding but missed a leading S despite high confidence. The pilot now flags possible missing prefixes when matching another local review with the same supplier, date, currency and amount. It never invents a prefix. This cannot catch a first occurrence in isolation. The final prompt clarification has not been remeasured on live images.
