# Community BETA testing

This experiment uses real balances. Rewards are simulated. No wallet connection, signature, staking, deposit or treasury transfer is needed. Public registration does not prove ownership. Addresses, participation, points and bans remain in public GitHub history.

Use small voluntary amounts and wallets you control. A ban is permanent for the current BETA cycle. The software does not execute trades or transfers for you. Network fees, market conditions and trading losses are your responsibility; the BETA does not reimburse them.

## Before testing

Wait for registrations to open. Register your public Solana address, accept the public-history notice, and wait for an actual saved confirmation. The public registry is synchronized approximately hourly. Your wallet remains PENDING until the daily verification after launch.

Checks are scheduled at **21:00 Europe/Rome**. The UI displays **20:00 UTC in winter / 19:00 UTC in summer**. GitHub may execute late; use the actual published snapshot timestamp to understand observations. The first verified positive balance earns its first day's points immediately.

| Test | Voluntary action | Expected result at the next actual snapshot |
| --- | --- | --- |
| A — Hold | Keep the same aggregate NUMMUS balance | Eligible; daily points equal the balance |
| B — Buy | Add NUMMUS to the participating wallet | More daily points from the snapshot that detects the increase |
| C — Partial sale | Sell a small amount and leave the balance lower | Permanent ban only after a confirmed decrease; reward weight becomes zero |
| D — Transfer out | Move a small amount to another wallet | Same decrease rule; the recipient does not inherit points |
| E — Sell and replenish | Restore the entire previous aggregate balance before the actual check | No ban when the next verified balance is unchanged or higher |
| F — Repurchase after ban | Add NUMMUS to an already banned wallet | Remains banned; new balances update the Current Model simulation only |
| G — Internal transfer | Move tokens between token accounts owned by the same wallet | No ban if the owner's aggregate NUMMUS balance remains unchanged |
| H — RPC failure | Maintainer runs isolated mock tests, never disrupts public RPC | Retry/fallback, no technical ban, daily points retained and full reports |

For C/D/F, use a wallet whose permanent BETA exclusion you accept. Do not execute a transfer to the treasury as part of testing: no redemption exists in this BETA.

## What to inspect

1. Search your full address in **Participants** and compare eligibility with technical verification status. ELIGIBLE + FALLBACK is a valid combination.
2. In **Vault Reward Simulator**, compare Current Model and Loyalty Model at the same slider percentage. Look at the balance date and Vault date.
3. In **Daily Audit Reports**, select the date and inspect previous verified balance, today's observed balance, effective balance, points added and total points.
4. If fallback is used, today's on-chain field must be blank; the last verified balance is separately shown.
5. If banned, verify the decrease and confirmation slots. Solscan evidence may be incomplete; a transfer is not automatically a sale.
6. Download JSON, CSV or XLSX to compare the same result independently.

## Reporting a problem

Provide the cycle ID, snapshot date, public address, expected behavior and observed report fields. Never share a seed phrase, private key, API key or bot token. For a suspected incorrect ban, preserve the snapshot and public transaction evidence; do not re-register in an attempt to reset the record. Administrators can append a public audit note and investigate without deleting history.
