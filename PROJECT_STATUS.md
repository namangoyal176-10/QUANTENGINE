# QuantEngine AI project status

## Current release

- The landing page opens every advertised feature through a corresponding workspace route. Logged-out visitors can open a demo and remain on that feature. Registration and sign-in redirect to the dashboard.
- PostgreSQL and SQLite migrations preserve the existing user, session, position and fill tables. The new migrations add conditional orders, the synthetic clock, password reset tokens and model evaluation history.
- The dashboard shows Nifty 50 daily candles, market observations, watchlist, positions, portfolio P&L, fills and trading research links. The Academy includes persistent quizzes and interactive chart examples.
- Ten executable strategy rules use chronological holdouts and explicit costs. Pre-trade reports explain the matching rule, historical metrics and reasons for withholding a recommendation. A synthetic practice draft transfers to the editable calculator and requires confirmation in the paper ticket.
- The scanner supports trend, volume, momentum, breakout and relative strength, with horizon, regime, liquidity and volatility filters. The validated-strategies filter returns no matches without independent evidence.
- The model page runs logistic regression and CPU XGBoost with purged chronological train/calibration/test periods, a prevalence baseline and persistent evaluation metrics. Forecast probabilities remain withheld pending independent forward validation.
- Paper orders support market, limit, stop, target and stop/target brackets, with cancellation, cash and share reservations, and idempotent processing. Wallet figures reconcile to immutable fills. The demo and registered accounts are isolated.
- Optional SMTP recovery and private Upstox data are wired to environment configuration. Historical CSV and synthetic data continue to work without external credentials.

## Verification and constraints

See [GitHub Actions](https://github.com/namangoyal176-10/QUANTENGINE/actions/workflows/ci.yml) for backend, frontend, build, dependency and Chromium browser results. The local host uses a production Next.js build and a separate PostgreSQL database. External SMTP delivery and an authenticated Upstox feed require credentials. Their application behavior is exercised with stand-ins in automated tests. The NSE instrument symbols were checked against the public provider instrument master. Public live data distribution requires a separate authorized data source and applicable licensing review.

Public actionable trade recommendations, unvalidated probability releases, real-money execution and public deployment remain unavailable. External provider news does not imply an independently validated sentiment score. Docker is configured but unavailable on this host.
