# Technical design and limits

## Time and lifecycle

All persisted timestamps are UTC ISO 8601. Daily identifiers use the Europe/Rome calendar date and the cycle ID. The 21:00 local schedule maps to 20:00 UTC in winter and 19:00 UTC in summer, using Python's IANA zone data. GitHub cron wakes at 19/20/21 UTC with retries at minute 20 and 40. Python exits before the configured local due time or if that day's report already exists.

The first successful initialization records both scheduled start and actual execution time. Partial initialization admits only wallets with a positive verified balance; others remain pending. A failed registration import prevents first initialization. If a valid, complete registration import is empty, the cycle can activate with zero wallets and undefined Loyalty metrics. No history is invented to compensate for a delayed initial execution.

The first positive verification awards a full snapshot-day's points immediately, as explicitly agreed. Late registration alone earns nothing: the first actual evening admission earns the first points. There is no intraday proration or retroactive credit before admission.

Program end stops points and bans. Reports can still be generated to preserve the final record. The current default stores no end date; the administrator chooses one. At the exact configured end instant the program is completed, so to include that evening's check set the end later than its scheduled execution and allow for execution delay.

Operational phase and technical health are separate. A running program can have DEGRADED data. FAILED refers to an update that could not publish a complete new report. Coming Soon, Registration Open/Closed, Initializing, Active, Paused and Completed are derived from configuration and actual state.

## Balance verification and bans

`getTokenAccountsByOwner` with the official mint filter retrieves the complete owner-wide token-account set in one RPC result (no client pagination). Requests use `jsonParsed`, `finalized`, and `minContextSlot` at least equal to the last verified slot. Every returned account must have a recognized token-program owner, the requested wallet owner and mint, valid initialized/frozen account data, matching decimals, a digit-only raw amount, and a distinct valid public key.

Missing JSON, missing fields, stale slots, errors, duplicate accounts, wrong owners, mismatched decimals and invalid amounts are errors, never zero. A valid empty account array is a zero balance observation; a ban still requires confirmation.

A decrease requires:

1. A valid owner-wide first observation below the previous verified balance.
2. A second owner-wide observation through the same provider at a strictly newer finalized slot.
3. Exactly matching aggregate balances in both observations. Movement during the check makes the result unresolved and produces fallback.
4. If a backup is configured, an additional matching finalized observation at a slot no older than the second.
5. Previously known accounts omitted from the latest owner response are checked with `getMultipleAccounts`. A still-owned positive NUMMUS account invalidates the apparent decrease.

Each confirmation and slot is recorded. Failed confirmation never replaces the last verified baseline. With one Helius provider, these are independent requests, **not independent data providers**. A consistently wrong but structurally valid provider response cannot be ruled out absolutely. There is no honest absolute guarantee against all provider faults. Conflicting or unverifiable data results in fallback; backup support is ready but disabled.

A decrease is attributed to the observation interval, not an invented transaction time. Following a confirmed ban, bounded forensic queries inspect wallet and known token-account signatures and transactions within that interval. Parsed transfer instructions support an outgoing-transfer label. Net decreases without enough instruction detail remain balance movements. No swap is labeled a sale without proof. Lookup limits and lookup errors are recorded separately and do not reverse a valid ban.

## Retries and budget

Default: five attempts per provider, 30-second initial delay, exponential backoff, positive jitter, 240-second maximum base delay. HTTP Retry-After can exceed the base cap but never the remaining global budget. Requests are throttled to two per second; each HTTP call times out after 20 seconds. The updater has a 2,400-second RPC budget, below the Action timeout. There are no infinite retries.

A total outage may exhaust the global budget before all wallets receive five attempts. Remaining wallets still receive explicit fallback/PENDING rows and zero fictitious observations. This preserves report completeness and point continuity. The reports state the actual attempt counts. Ban evidence is processed after all wallet balance checks to avoid consuming the balance-check budget first.

## Publication, idempotency and recovery

GitHub writer workflows share one concurrency group and never cancel a running writer. An OS advisory lock also prevents concurrent local updates. Each cycle/day has one immutable directory. Reports are generated in a staging directory and moved into place only after all three formats succeed. The immutable snapshot contains enough state to repair current public projections after a local interruption. Git publishes the complete batch as one commit, giving remote readers a consistent repository version. Deployment packages only committed public files.

If a push conflicts with an administrator's simultaneous commit, the workflow fails without force-pushing. Re-run against current main. Nothing unpublished is treated as an authoritative award. The next execution recomputes from published history. A repeated ordinary daily run does not revise an existing report or award again.

Missed days are recovered only by the explicit manual recovery option. Recovery runs chronologically before current on-chain reads and uses the prior verified balance. No current observation is backdated. Wallets not registered on a missed date are absent from that historical registry; wallets without admission are pending and receive no points. No points accrue before launch, after end or inside recorded pause intervals.

Configuration observations are journaled by daily/hourly jobs. For precisely recoverable pauses, use explicit UTC `pauseIntervals`. A transient `paused` flag changed twice between automated observations cannot be reconstructed; record such intervals explicitly before recovering missing days. The software does not claim to know unobserved administrative changes. Existing historical pause intervals cannot be modified after a published snapshot covers them.

Append-only audit annotations have unique revision IDs, reasons and timestamps. They preserve original points, balances and bans. An economic correction requires a reviewed, explicit correction plan with complete replay of affected later records; automatic arbitrary rewriting is deliberately unavailable. Starting a new cycle is available without deleting the old cycle.

## Notifications

Only unresolved wallet errors are sent to Telegram, per the final agreed scope. Each wallet has its own message, including actual attempts, provider names without URLs, baseline date, fallback balance, awarded points, status, run link and report link. Repeated fallback is marked urgent from day three. Infrastructure-only errors use public health and GitHub workflow failures, not Telegram. There is no daily summary or routine ban notification.

Before sending, a notification key is durably reserved in a committed ledger. Re-runs skip reserved/sent keys. Delivery failure is recorded as DELIVERY_UNCERTAIN and requires inspection rather than blind automatic retry. Telegram has no idempotency key for sendMessage: exactly-once delivery across network failures is impossible. This design favors no duplicate sends; a process failure after reservation can result in a missing message. The one-time test has its own permanent key.

## Registration security

HtmlService provides the form and `google.script.run` for confirmed server responses, avoiding opaque cross-origin POST success assumptions. The form can be embedded or opened directly. Server-side validation enforces 32-byte Base58 addresses, public-history consent, the current cycle, registration window, pause/end conditions and duplicate protection under a ScriptLock.

The Google Sheet stays private. Export requires HMAC-SHA256 with a timestamp valid for five minutes and a shared secret stored only in Apps Script Properties and GitHub Secrets. No anonymous export, update or delete API exists. Export authorization is read-only. Signatures can be replayed within the validity window but do not modify data.

Without CAPTCHA, account signatures or reliable client IP, the endpoint cannot prevent determined attackers registering third-party addresses or exhausting Google quotas. It uses a honeypot, a global minute-rate limit and a configurable per-cycle capacity. Cache-based throttling is best effort; server-side locking and capacity are authoritative. Ownership remains unverified. Quota exhaustion fails closed.

Future ownership verification should be a separate signed challenge protocol; historical ownership-unverified entries must not be retroactively presented as verified. Future point migration would need signed authorization, provenance, replay protection and a separate specification. Neither is implemented.

## Free-tier capacity estimate

At 100 registered wallets and 30 daily checks, normal owner-balance reads are about 3,000 requests/month, plus mint metadata. Banned wallets remain in this budget. Retry worst-case balance attempts alone are around 15,000 requests/month, before confirmation and evidence calls. Forensic lookup is bounded to 15 addresses, 50 signatures per address and 30 transactions per new ban. Actual credits differ by RPC method, especially archival calls.

Helius advertises 1M monthly credits and 10 RPC requests/sec for Free. The local limit is 2/sec. This is comfortably within the nominal budget for 100 wallets under ordinary conditions, but the quota is shared with the user's other projects. Check the real Helius usage panel weekly; no quota availability is inferred from possessing a key. No extra accounts or keys are used to bypass quotas.

Registration sync is hourly. Ordinary admission traffic at this scale is modest relative to Apps Script quotas, but abuse can exhaust them. Public GitHub Actions standard runners and Pages can support this design without a server; free service limits and terms still apply. GitHub cron is best effort and may be late or dropped. Public repository schedules can be disabled after 60 days without activity. Automatic commits normally keep this project active.

The watchdog compares daily reports, recorded registration import health (26-hour freshness allowance), and published Pages state. Calendar-day reports receive the full local day plus a two-hour grace period. It reserves deduplicated Telegram alerts in the shared notification ledger before sending; all ledger writers use the same workflow concurrency group. It cannot run during a total GitHub Actions outage. GitHub email notifications also depend on GitHub.

## Source references

- [Original NAV data methodology](https://github.com/Happydao/nummus-nav-dashboard/blob/main/DATA_SOURCES.md)
- [Solana getTokenAccountsByOwner](https://solana.com/docs/rpc/http/gettokenaccountsbyowner)
- [Helius pricing and credits](https://www.helius.dev/pricing)
- [Apps Script HTML server communication](https://developers.google.com/apps-script/guides/html/communication)
- [Apps Script quotas](https://developers.google.com/apps-script/guides/services/quotas)
- [GitHub schedule limitations](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [GitHub Pages custom deployment](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)


The ordered update entry point is `scripts/cycle.py`, under one workflow concurrency lock. A successful registration import is consumed by the daily engine without another Sheets request. Import failure defers the daily snapshot entirely; RPC failures retain their per-wallet fallback behavior. After commit and deployment, the watchdog receives step outcomes and reports current-cycle failures immediately, even when the daily report deadline has not expired. Legacy sync dispatches invoke the same reusable workflow. Only the main cycle retains scheduled execution.
