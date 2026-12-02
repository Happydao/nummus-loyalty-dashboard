# Acceptance and deployment record

## Current status

Implementation is available locally. The initial local suite passes 66 Python and 15 JavaScript tests; the counts may increase as additional regressions are added. This is **not** evidence that production integrations work. The public data directory contains no fabricated wallets or valuations.

The development environment could not access GitHub through the terminal (network restrictions), could not write the Git staging index (filesystem policy), and browser control returned `browser access host unavailable`. Therefore the following live gates are not yet completed:

- GitHub repository synchronization and Actions permissions verification.
- Private Google Sheet creation/selection and web-app deployment.
- Cross-origin embedded form behavior in a real browser.
- Live HMAC registration import.
- Actual Helius balance/decimals/confirmation responses.
- Actual one-time Telegram delivery.
- Successful public Pages deployment and mobile/desktop visual QA.
- Full real-address registration → import → verification → reports → public Pages sequence.

Do not label the project operational or complete until these gates pass.

## Automated coverage

`tests/test_core.py` exercises configuration gates, immutable safety settings, lifecycle phases, dates, DST, Base58 addresses, first-day awards, unchanged/increased balances, confirmed and unconfirmed decreases, permanent bans, fallback and recovery, internal account aggregation, stale slots, missing/invalid RPC fields, duplicate accounts, provider disagreement, rate limiting, retry/backup, total-outage reports, exact allocations, zero/undefined metrics, report parity and spreadsheet formula-injection protection, wallet-error messages, idempotency, missed-day recovery, registration-sync separation and cycle archives.

`tests/apps-script.test.mjs` runs Code.gs server logic in a mocked Apps Script environment, including saved confirmations, duplicate idempotency, lock contention, closed windows, invalid requests and configuration failure. This does not substitute for testing Google LockService and deployments on Google.

`tests/math.test.mjs` checks browser-side exact integer conversion and metric/reward formulas, undefined ratios and banned-wallet behavior.

## Isolated integration environment

Create a separate **private staging repository**, private Sheet and Apps Script deployment. The code must be adjusted in that staging copy so Code.gs `CONFIG_URL` points to a publicly readable staging configuration endpoint; do not expose credentials in that endpoint. If using a private staging repository, GitHub raw URLs are not anonymous, so instead use a public staging repository containing only test code/data with a clear TEST label, or host just its non-sensitive configuration publicly. The production dashboard must never load staging JSON.

Use a distinct `programId` beginning with `test-`, a distinct registration-sync secret, and small voluntary real test balances. Private-repository Actions quotas differ from public-repository quotas. A public staging registry should contain only addresses explicitly authorized for public testing, not invented production participants.

Run automated mock fault tests locally in temporary directories. Do not disable or corrupt the live Helius endpoint to provoke a fallback.

## Live gate checklist

1. **Google configuration:** save a genuine small test-wallet registration in staging. Confirm exactly one row. Send the same address twice and concurrently; still one row. Close registrations server-side and confirm direct requests are rejected. Set an unavailable config URL in staging; registration must fail closed.
2. **Export:** configure identical HMAC secrets in staging Script Properties and GitHub Secrets. Run sync; the same address appears PENDING. Wrong/missing HMAC must fail without exposing rows.
3. **RPC:** check the mint decimals and sum all official-mint token accounts for the test wallet. Compare with Solscan/manual independently observed totals. Verify recorded finalized slots.
4. **Lifecycle:** set a real staging launch aligned to an evening check. Confirm zero points before launch and points equal to the first positive verified balance at admission. Record scheduled and actual timestamps.
5. **Daily updater:** compare unchanged/increased balances, re-run the workflow and verify identical totals and immutable report bytes. Verify all JSON/CSV/XLSX rows agree.
6. **Fault behavior:** automated isolated tests must cover missing fields, timeout, 429, conflicting confirmations and all-provider outage. No real wallet transactions are executed automatically.
7. **Telegram:** run the one-time test and confirm receipt. Confirm unresolved-wallet notification behavior using staging only; production sends errors only. Re-run the same notification key to verify deduplication.
8. **Publication:** verify Pages after a bot-generated data commit. Confirm report downloads, source timestamps, stale indicators, copy buttons, filtering, pagination, sorting and 0/50/100% calculations in desktop/mobile browsers.
9. **Watchdog:** run it manually; confirm it detects stale/unavailable staging deployment. Restore the staging condition and verify green status. Enable GitHub failure emails separately.
10. **Production:** configure the production Google endpoint, deploy, activate the five-day countdown and register a real voluntarily supplied address. Complete the first actual evening cycle. Record workflow URLs and snapshot IDs here with a normal commit.

## Workbook visual acceptance

Automated tests open generated workbooks and check sheet names, panes, filters, rows, blank unknown balances, exact JSON values and absence of injected formulas. Before production, open one staging report in Excel or LibreOffice at normal zoom and check every sheet for clipped headers, useful widths, links, status colors and numeric/text precision. No visual workbook verification has been claimed in the current environment.
