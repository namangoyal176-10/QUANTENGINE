# QuantEngine AI project status

## Current release

- The public landing page offers guest access without credentials. Visitors get a two-hour isolated paper wallet and can switch workspace modes. Registered accounts retain the existing sign-in and onboarding flows.
- PostgreSQL and SQLite migrations preserve the existing user, session, position and fill tables. The new migrations add conditional orders, the synthetic clock, password reset tokens and model evaluation history.
- The dashboard shows Nifty 50 daily candles, market observations, watchlist, positions, portfolio P&L, fills and trading research links. The Academy includes persistent quizzes and interactive chart examples.
- Ten executable strategy rules use chronological holdouts and explicit costs. Pre-trade reports explain the matching rule, historical metrics and reasons for withholding a recommendation. A synthetic practice draft transfers to the editable calculator and requires confirmation in the paper ticket.
- The scanner supports trend, volume, momentum, breakout and relative strength, with horizon, regime, liquidity and volatility filters. The validated-strategies filter returns no matches without independent evidence.
- The model page runs logistic regression and CPU XGBoost with purged chronological train/calibration/test periods, a prevalence baseline and persistent evaluation metrics. Forecast probabilities remain withheld pending independent forward validation.
- Paper orders support market, limit, stop, target and stop/target brackets, with cancellation, cash and share reservations, and idempotent processing. Wallet figures reconcile to immutable fills. Paper trading records and wallets are isolated per workspace.
- Optional Resend recovery and private Upstox data are wired to environment configuration. Historical CSV and synthetic data continue to work without external credentials.

## Verification and constraints

See [GitHub Actions](https://github.com/namangoyal176-10/QUANTENGINE/actions/workflows/ci.yml) for backend, frontend, build, dependency and Chromium browser results. The local host uses a production Next.js build and a separate PostgreSQL database. External Resend delivery and an authenticated Upstox feed require credentials. Their application behavior is exercised with stand-ins in automated tests. The NSE instrument symbols were checked against the public provider instrument master. Public live data distribution requires a separate authorized data source and applicable licensing review.

The public demo is hosted on Vercel and uses labeled simulated prices. Public actionable trade recommendations, unvalidated probability releases and real-money execution remain unavailable. External provider news does not imply an independently validated sentiment score. Docker is configured but unavailable on this host.

## Market data and prediction upgrade

- The previous historical error came from absent `QUANTENGINE_HISTORICAL_DIR` and `QUANTENGINE_HISTORICAL_SOURCE` settings. Market Data Settings now accepts account-private CSV uploads, validates the source and rows, shows data quality and provider tests, and offers an explicit demo switch.
- The local catalogue contains 2,813 identifiers verified against the public Upstox NSE instrument master, including 2,796 equities and 17 indices. Metadata coverage is distinct from verified candles. No authorized real historical CSV, usable Upstox credential or live quotation was supplied for this development workspace. The credential-free demo has 11 synthetic instruments.
- Private Upstox V3 daily, 15-minute and hourly data handlers, quote freshness, and provider event/calendar displays are wired. Only the configured owner can access the licensed feed. Live authentication remains unverified. Kite and Dhan adapters remain pending.
- Logistic Regression, XGBoost and LightGBM run with chronological fitting, calibration, embargo and a final holdout. Metrics include accuracy, balanced accuracy, class precision/recall/F1, log loss, Brier score, regime groups, drift, and an illustrative policy net of assumed costs. Qualifying private predictions can be recorded before their horizon and resolved later. Published probabilities remain withheld.
- Reliance’s five-session **synthetic** evaluation produced 158 held-out examples. Log loss was 1.1246, 1.2514, and 1.2239 for Logistic Regression, XGBoost, and LightGBM respectively, versus 1.1126 for the prevalence baseline. Brier values were 0.6844, 0.7646, and 0.7524 versus 0.6769. None passed the holdout screen.
- Added sector-rotation and multifactor research rules, regime and neighboring-stop sensitivity reports, a methodology calculator, and market-data configuration recovery. Historical index membership, adjustment of raw corporate-action events, prediction intervals, validated trade outcome probabilities, and point-in-time company and news training inputs remain pending. Public actionable recommendations stay disabled.

## Beginner and Professional modes

- Clickable landing mode cards persist the selected mode through sign-in or registration. The cards are available from the authenticated Platform overview, and signed-in users open the selected dashboard directly.
- The Beginner dashboard shows learning progress and resumes the next lesson, with a getting-started guide, plain-language analytics and guided paper trading. The Professional dashboard adds direct routes to strategy verification, audited trade calculations and model diagnostics.
- Header and sidebar selectors update only the account's saved workspace mode. They reuse the existing session, wallet, watchlist, trades, portfolio, provider selection and learning records.
- Protected feature links preserve their intended destination through authentication. Both modes use the same validated backend and continue withholding unvalidated forecasts. Authorized live prices and independently validated trade probabilities remain subject to the existing data and evidence requirements.

## Continuous private market intelligence

- Both workspace modes share Live Market, including exchange status, index levels, observed gainers and losers, sector coverage, licensed news, freshness timestamps, and daily hypothetical strategy research.
- Dedicated PostgreSQL-backed worker uses Upstox exchange timings and holidays, V3 binary WebSocket frames, bounded reconnect backoff, and a read-only Analytics Token. It keeps quote timestamps through reconnects and never publishes stale, historical, or synthetic data as live.
- Daily completed candles drive strategy-rule alerts, audited hypothetical trade levels, model drift checks, and gated prospective records. Accuracy remains empty until enough completed candles exist to resolve recorded trials. Current probabilities remain withheld pending independent evidence.
- The expanded catalogue records verified Nifty 50, Nifty 100, and Nifty 500 memberships where constituent files and identifiers are available. Compose includes an opt-in persistent worker; the live feed and all associated observations remain owner-only. The synthetic dataset and virtual order engine are available to signed-in users.


## Mandatory authentication

- Server-rendered page checks and API dependencies require a registered session. Legacy guest cookies are rejected. Logout revokes the server session and clears the browser’s workspace state.
- New accounts accept terms and select Beginner or Professional mode. Wallet initialization is fixed at ₹1,00,000 for new accounts. Existing balances, data, and mode preferences are preserved.
- The profile menu includes account details, mode switching, password change, and logout. Strategy presets and new model evaluation histories are scoped per account.
- Email verification and recovery use configured Resend. Google and GitHub use verified identities and a one-time browser-bound authorization flow with PKCE when their backend credentials are set. Live Resend delivery and third-party OAuth providers still require deployment configuration and a live acceptance check.

## Live Market index and news repair

- Corrected owner source selection. A newly signed-in configured owner defaults to private Upstox, while explicit source preferences are saved per account. Provider failure keeps the selected source and shows freshness and availability explicitly.
- Expanded Live Market to 15 index cards resolved from the Upstox NSE and BSE masters, added intraday sparklines and chart links, and added sample breadth, heatmap, volume-ranked views, a watchlist and venue catalogue filters.
- Authorized Upstox headlines and official RBI press releases refresh periodically with deduplication, search and category filters. Article facts and rule-based sentiment interpretations appear separately. Exchange holidays and tracked company actions are listed when supplied.
- Daily research shows its source date, generated time, index trends, volatility and research limitations. Uploaded historical CSV and owner-authorized Upstox candles can drive isolated virtual replay without affecting the existing synthetic paper ledger.


## Password recovery and transactional email

Password reset requests use privacy-preserving responses, per-IP and per-address limits, 15-minute hashed one-time tokens, and session revocation. The Resend integration sends reset and verification links, verified-registration welcomes, and security notifications after password changes. Browser tests use a test-only outbound HTTP fixture; live delivery requires a Resend sending key and a verified sender.
