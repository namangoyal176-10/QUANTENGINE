# QuantEngine AI project status

## Running milestone

The local release is a working research, education and simulation workspace. It implements core portions of roadmap phases 1–10. The specification remains in progress.

| Area | Implemented |
| --- | --- |
| Foundation | Next.js terminal and landing, FastAPI, PostgreSQL/SQLite migrations, Argon2id credentials, revocable sessions, demo, onboarding, preferences and account deletion |
| Market research | NSE instrument search, candles and volume, data provenance, watchlist, heatmap, scanner filters and indicator/regime analysis on labeled synthetic or explicitly supplied historical CSV data |
| Trade research | Pre-trade refusal when evidence is insufficient, long-side hypothetical planning, transaction and adverse execution assumptions, expiry expectancy, expandable audits |
| Strategy research | Seven causal rules, daily event-based backtests, trade history and equity curves, development/holdout comparisons, validation issues and cost sensitivity, bounded Optuna search |
| Models | Three-horizon calibrated logistic baseline, chronological purging, walk-forward and separate holdout metrics, reliability bins, output withheld pending validation |
| Learning | Eight foundational lessons with exercises and scored persistent quiz progress, beginner/professional preference, deterministic curriculum mentor |
| Simulation | Isolated virtual cash and holdings, market-style synthetic fills and idempotency, fill ledger, replay with a private price path and one-candle reveal, synthetic price-time book and cancellation |
| Risk | Cash and sector exposure, correlation, volatility, stress and deterministic resampling for current synthetic paper holdings |
| Delivery | Native startup, Compose and CI configuration, OpenAPI, engineering and financial methodology documentation |

## Verification

- Backend calculation, engine and API suite passed 26 tests, including the required ₹449.50 expectancy fixture, property-based sizing, concurrent idempotency, account isolation and replay cursor isolation.
- Three frontend unit tests, strict TypeScript, ESLint, Ruff and the Next.js production build passed locally.
- Applied Alembic migration `0001_workspace` to local SQLite and a dedicated PostgreSQL database. The local app is serving the PostgreSQL-backed API on port 8001 through the Next.js proxy on port 3000.
- npm and Python runtime dependency audits returned no known vulnerabilities at the time of the check.
- Local Playwright browser runs were blocked before page execution: Chromium could not register its macOS Mach rendezvous port and Firefox aborted on launch. The in-app browser connection timed out. All four Chromium browser journeys passed on GitHub Actions after scoping the command-palette selector.
- A live HTTP smoke test passed through the Next.js proxy into PostgreSQL for sessions, charts, the financial fixture, paper reconciliation, quiz persistence, replay, strategy comparison, predictions, optimization, exchange and mentor.
- Docker is unavailable on this host. Compose configuration is provided for an environment with Docker.

## Pending scope and constraints

- Authorized live and intraday provider adapters, fundamentals, news, exchange-session calendars, and corporate actions. CSV sources must be supplied and licensed by their operator.
- OAuth, email verification/recovery, optional two-factor login, operational admin screens and audit log.
- Complete technical-indicator catalog, advanced portfolio and journal analytics, full scanner configuration, full curriculum assessment depth, and evidence-backed live market mentor responses.
- XGBoost/LightGBM challengers, validated trade-outcome models, independent forward validation, drift monitoring, prediction records and experiment/model registry. No validated probabilities or actionable recommendations are exposed.
- Full strategy catalog, corporate-action handling, date-versioned broker/exchange charges, advanced limit/stop execution and portfolio-level historical simulation. Current fees and impact are illustrative. Optimization uses chronological development windows and an independent holdout within one run, with no persistent multi-run experiment registry.
- Paper limit/stop/target orders and reservations, licensed historical replay, live notifications, shared rate limiting, Redis worker queue, WebSockets, and production monitoring.
- Public deployment requires approval and production identity, licensing, regulatory and operational review.

Next milestone is completing venue-aware data contracts and production authentication.
