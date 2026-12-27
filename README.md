# SEVENS office automation

When working in the shared Mac workspace, read and update [INTEGRATION.md](../INTEGRATION.md) for cross-project changes. Database & Integration coordinates Neon deployments.

The Windows rehearsal runs from `C:\CODE\2.sevens_26v2\sevens-office-bot`. The accounting dashboard is a sibling project. Read [the operating guide](OFFICE_HANDOFF.md) before starting any more tasks. See the [pilot release review](LAUNCH.md). For a fresh Windows installation use Python 3.12, run `windows/install.bat` and configure the private .env in test mode before pairing.

| Area | Entry point | Storage under `C:\CODE\1.sevens_data` |
|---|---|---|
| Paired private test chat | `office.py assistant` | `private`, `test_receipts` |
| Staff receipts and scanner | `intake/run.py` in production only | `receipts`, `scanner_inbox` |
| Gmail and dish detail | `office.py gmail` | `sales/gmail_attachments` |
| Keeta and Foodpanda | `office.py sales` | `sales/test` or `sales/production` |
| Monthly reconciliation | `office.py monthly` | `test_statements` or `statements` |
| Receipt archive | `operations/archive.py` | `migration/office_original`, `receipts/legacy` |

All database schema, permissions, shared review and P&L migration decisions remain with the P&L project. This deployment never initializes tables. The test assistant needs no database. Keep original invoices and images, the old installation, credentials and portal profiles outside source control.

## Check a deployment

Run these commands from the project directory in PowerShell. Tests with historical samples run on the Mac when its private reference folder is available.

```powershell
.\.venv\Scripts\python.exe -m operations.preflight
.\.venv\Scripts\python.exe office.py report
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe intake\tests\test_step1.py
```

The first command prints WAIT until a private Telegram account is paired. A successful import does not mean both reports arrived. Check dates and any review flags. Test receipts and portal results stay outside production posting.
# sevens-office-bot
