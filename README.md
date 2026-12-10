# NUMMUS Loyalty Observatory

Public BETA dashboard for the proposed NUMMUS Long-Term Holder Program. Real Solana balances and the existing NUMMUS NAV source drive simulated ZEC rewards. No funds are transferred, wallets are not connected, and ownership is not verified.

**Deployment status:** source implementation and local automated tests are available. Live Google Apps Script, Helius, Telegram and GitHub Pages acceptance tests must be completed before the BETA is considered operational. See [ACCEPTANCE.md](ACCEPTANCE.md).

## Agreed rules

- Mint: `9JK2U7aEkp3tWaFNuaJowWRgNys5DVaKGxWk73VT5ray`.
- Initial publication keeps registrations closed and the countdown unset. Opening registration and starting the countdown require explicit administrator authorization. Once authorized, the default countdown is five calendar days, ending at 21:00 Europe/Rome. Late registration is enabled after opening.
- All balances are checked at the daily run, scheduled for 21:00 Europe/Rome (20:00 UTC in winter; 19:00 UTC in summer). The UI displays UTC.
- Positive first verified balance admits a wallet and earns its first day's points immediately. One token per credited daily snapshot equals one point. This is a discrete snapshot convention, not a claim of 24 hours of prior possession.
- Unchanged or increased aggregate balance earns points. A confirmed decrease permanently bans that wallet for the cycle. Repurchase does not restore eligibility.
- RPC errors never produce zero balances or bans. Admitted wallets earn fallback points using the last verified balance. Missing first balances remain PENDING.
- Missed daily executions can be recovered explicitly, once each, using prior verified balances and clearly labeled historical fallback reports.
- An administrative pause stops checks, points and bans. On resume, balances are compared with the last verified pre-pause balance (policy B).
- Distribution defaults to 100%; the browser slider affects only that visitor. Banned points have zero reward weight.
- Telegram sends unresolved wallet verification errors only. No routine summary or new-ban messages. There is a one-time manual test.
- No CAPTCHA, signatures, deposits, staking, transfers or point migrations in this BETA.

## Architecture

```text
Public registration form (Google HtmlService)
  -> private Google Sheet (append only, cycle-specific, server-side lock)
  -> HMAC-authenticated export to GitHub Actions
  -> registrations.json / PENDING registry

Daily GitHub Action (single serialized writer)
  -> finalized Solana owner balances -> confirmations or fallback
  -> exact integer point engine
  -> existing NAV JSON (retry / stale preservation)
  -> immutable JSON + CSV + XLSX audit snapshot
  -> Git commit -> explicit GitHub Pages deployment
  -> wallet-error Telegram notifications with delivery ledger

Browser -> public JSON only -> comparisons, simulator, registry, charts, audit downloads
```

The original NAV project is read only. Its `data/history.json` provides ZEC amount, ZEC pricing, NUMMUS pricing and current mint supply. “Current supply” follows that dashboard's `getTokenSupply` methodology, without new treasury exclusions. NAV-source official metrics are separately labeled from slider-adjusted comparison metrics.

## Files

- `config.json`: public administration without secrets.
- `scripts/`: Python updater, RPC checks, exact metrics, reports, notifications, cycle administration.
- `google-apps-script/`: complete Google endpoint and HTML registration form.
- `assets/`: static UI and exact BigInt rational arithmetic.
- `data/history/<programId>/<YYYY-MM-DD>/`: immutable audit JSON, CSV and XLSX.
- `data/cycles/<programId>/`: administrative archives on explicit new-cycle actions.
- `data/config-journal.json`: configuration observations for missed-day recovery.
- `data/notification-ledger.json`: at-most-once notification reservations and outcomes.
- `data/revisions-index.json`: explicit append-only audit annotations, if any.
- `.github/workflows/`: validation, daily updates, registration sync, deployment, independent watchdog and administration.

## Local verification

Python 3.11+ and Node.js 22+ are recommended.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/validate.py
.venv/bin/python -m unittest discover -s tests -v
npm test
npm run check
python3 scripts/build_site.py
python3 -m http.server 8080 --directory .site
```

There are no frontend packages to install. Tests use disposable directories and mocked RPC/Google services; they never add fictional wallets to public `data/`. The public checkout contains no sample participants or fabricated valuation data.

## Safety and precision

Raw token balances and all point totals are decimal integer **strings** in JSON. Token decimals come from the mint at runtime. Python uses integer operations and high-precision Decimal calculations; the UI uses BigInt rational arithmetic. Chart coordinates alone use floating point.

Published ZEC rewards use eight-decimal units and largest-remainder allocation, with deterministic address tie-breaking. Any sub-satoshi remainder is recorded in `distributionRoundingZec`. When eligible points exist, the allocated total equals the whole-satoshi distributable amount. The interactive simulator shows the mathematical proportional estimate, rounded for display; report allocations can differ by one satoshi because of conservation rounding.

XLSX uses numeric cells for quantities that fit Excel's 15 significant digits. Larger exact values remain text; the JSON retains all raw integers. CSV/Excel external text is neutralized against formula injection. Reports are fixed audit observations, not editable forecasting workbooks.

See [TECHNICAL_DESIGN.md](TECHNICAL_DESIGN.md) for confirmation criteria, durability, quota estimates and limitations. See [ADMIN_GUIDE.md](ADMIN_GUIDE.md) for setup and operations, and [COMMUNITY_TEST_GUIDE.md](COMMUNITY_TEST_GUIDE.md) for voluntary real-wallet tests.


Operational updates use one workflow: **Loyalty cycle - Sync, Daily, Watchdog**. It imports registrations once, computes a missing daily report only after a successful import, publishes the site, then checks the result and sends deduplicated Telegram error alerts. VaultDAO dispatches this single workflow; two backup schedules remain in Loyalty. Registration and points processing times vary throughout the day.


DAO treasury exception: from the 11 December 2026 Italian reporting day, only `EKjb5grMX19c3cAZa5LQjqksDpqqVLTGZrswh79WkPdD` is exempt from balance-decrease bans. Its points participate in simulated rewards. A previously banned treasury is reinstated through a one-time adjustment in a new report, using documented historical balances without rewriting past reports. See ADMIN_GUIDE.md for the recovery evidence and accounting fields.


Pending registrations expire after five days only when an active daily check verifies a zero NUMMUS balance. Expired registrations are hidden from current dashboard lists and no longer monitored; audit history is retained. RPC errors never expire a registration. Updated Apps Script code allows a genuinely expired registration to renew, while banned wallets remain excluded.
