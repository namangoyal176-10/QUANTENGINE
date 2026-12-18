# QuantEngine AI

## Product overview

QuantEngine AI is a research and paper-trading workspace for Indian equities. Use it to study market data, test strategies against historical observations, and rehearse trades with virtual funds.

[Open QuantEngine AI](https://quantengine-sable.vercel.app/) · [Methodology](docs/methodology.md) · [Deployment guide](docs/deployment.md) · [Project status](PROJECT_STATUS.md)

## Problem statement

A learner following Indian equities may have to switch between charts, spreadsheets, backtesting tools, and a separate trading simulator. It is easy to lose track of the price source, the costs assumed in a backtest, or the difference between a historical result and a prediction. QuantEngine combines those steps in one workspace with labeled data sources, chronological evaluation, and a virtual ledger.

## Startup inspiration and funding reference

Zerodha Varsity is a product reference for accessible financial education in India. QuantEngine applies that educational approach to a workflow where students can inspect evidence, test a strategy, and rehearse a trade. [Zerodha Varsity](https://zerodha.com/varsity/)

Rainmatter by Zerodha is a funding reference for Indian startups. Its published investment approach is relevant as an example of support for early-stage fintech. QuantEngine has no publicly documented funding. [Rainmatter investment approach](https://rainmatter.com/about/)

## Repository and license

The source is available in the public QuantEngine AI repository. A project-wide open-source license has yet to be selected. The bundled Upstox protocol includes its own license notice. [GitHub repository](https://github.com/namangoyal176-10/QUANTENGINE) · [Upstox protocol license](engines/upstox_protocol/UPSTOX_LICENSE.txt)

## Features

| Feature | What it covers |
| --- | --- |
| Beginner Mode | Guided research and paper trading, an interactive chart lesson, and Academy quizzes |
| Professional Mode | Market charts and indicators, watchlists, opportunity scanning, and trade planning |
| Strategy Lab | Chronological backtests with explicit trading costs, development and holdout comparisons, and saved strategy settings |
| Paper trading | A virtual wallet starting at ₹1,00,000, conditional orders, positions, fills, and a trading journal |
| Market Replay | Practice decisions one candle at a time using synthetic data or a permitted historical dataset |
| Model evaluation | Historical validation and calibration reports for logistic regression, XGBoost, and LightGBM |

On the current release, select **Explore Live Demo** for an isolated guest workspace or **Sign in** for your saved account. Guest workspaces expire after two hours. The hosted site uses a restricted configuration for account signup and email recovery. [Local startup and dashboard reliability changes under review](https://github.com/namangoyal176-10/QUANTENGINE/pull/3)

Market observations are labeled as synthetic, historical, or provider data. Authorized CSV imports and Upstox data have separate access controls. The standard paper ledger executes against synthetic data. Experimental model forecasts stay in research mode, and all orders are virtual.

## Screenshots

### Landing page

![QuantEngine AI platform overview with a simulated Nifty 50 chart](docs/images/landing.png)

### Beginner and Professional workspaces

These dashboard screenshots were captured during browser testing of the maintenance branch using synthetic market data. [Browser test run](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49518681212)

![Beginner Mode dashboard with a learning roadmap and virtual wallet](docs/images/beginner-dashboard.png)

![Professional Mode dashboard with market research tools and a virtual portfolio](docs/images/professional-dashboard.png)

## Technology stack

| Layer | Tools |
| --- | --- |
| Frontend | Next.js App Router, React, TypeScript, Tailwind CSS, TanStack Query, Lightweight Charts |
| Backend | Python, FastAPI, SQLAlchemy, Alembic |
| Data storage | SQLite for local development and PostgreSQL for hosted workspaces |
| Quantitative research | NumPy, scikit-learn, XGBoost, LightGBM, Optuna |
| Testing and deployment | Pytest, Vitest, Playwright, GitHub Actions, Docker, Vercel, Render |

## AI implementation

1. **Inputs** use daily OHLCV from the selected source. The feature pipeline derives returns, moving-average distances, RSI, ATR, volatility, relative volume, and MACD. It adds benchmark-relative and sector returns where coverage is available.
2. **Target and models** classify the next 1, 5, or 20 trading sessions as bearish, sideways, or bullish. The evaluation supports logistic regression, XGBoost, and LightGBM and compares results with a historical class-frequency baseline.
3. **Validation** separates training, calibration, and holdout periods in chronological order. It excludes rows whose future outcome crosses a split boundary and uses walk-forward checks.
4. **Reporting** includes directional and per-class metrics, a confusion matrix, probability calibration, drift, and an example holdout trading policy with estimated costs. The public workspace withholds live predictions pending independent evidence. [Prediction engine](engines/prediction.py) · [Validation methodology](docs/methodology.md)

## Installation and local setup

Requires Node 22, npm and Python 3.14. From the repository root:

```bash
./scripts/setup.sh
./scripts/run-local.sh
```

- Landing page and terminal [http://127.0.0.1:3000](http://127.0.0.1:3000)
- API health [http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)

The launcher applies database migrations, builds the frontend, and starts both services. Keep it running while using the app. The default database is local SQLite. See [.env.example](.env.example) for optional PostgreSQL, email, and market-data settings.

If another application occupies either default port, choose a free pair and point the frontend at the matching API. For example:

```bash
QUANTENGINE_WEB_PORT=3200 QUANTENGINE_API_PORT=8201 \
QUANTENGINE_API_URL=http://127.0.0.1:8201 \
QUANTENGINE_ORIGINS=http://127.0.0.1:3200 \
./scripts/run-local.sh
```

Open [the alternate local address](http://127.0.0.1:3200/) after the frontend starts. Keep any matching values in your local `.env` consistent with these ports, since the launcher loads that file at startup.

For hot reload on a macOS environment where FSEvents is restricted, launch the frontend with `WATCHPACK_POLLING=true npm --prefix apps/web run dev -- --webpack`. The production build and startup do not require hot reload.

## Run in containers

Copy `.env.example` to `.env`, set a URL-safe `QUANTENGINE_POSTGRES_PASSWORD`, then run `docker compose up --build`. Compose starts an isolated PostgreSQL, applies Alembic migrations, starts FastAPI and exposes the Next.js terminal on localhost. See [deployment preparation](docs/deployment.md) for hosted service configuration.

## Connect a historical dataset

Set `QUANTENGINE_HISTORICAL_DIR` and `QUANTENGINE_HISTORICAL_SOURCE`. Supply permitted daily CSVs named by instrument, such as `RELIANCE.csv` and `NIFTY50.csv`, with columns `date,open,high,low,close,volume` and ordered ISO dates. Select **Authorized historical CSV** in the terminal. The application reports unavailable symbols explicitly. Paper trading and the exchange always use synthetic prices.

### Private Upstox market data

Use the [Upstox Analytics Token](https://upstox.com/developer/api-documentation/analytics-token/) from your own Upstox account. In QuantEngine, register and copy your **Workspace ID** from Settings. Set `QUANTENGINE_UPSTOX_OWNER_ID` to that ID and `QUANTENGINE_UPSTOX_ACCESS_TOKEN` to the token in your local `.env`, then restart. Only that existing account can select **Authorized Upstox daily and quote**. The setting is intended for the broker account holder's own private research. Review [Upstox's usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/) before enabling it. Other registered workspaces use the synthetic dataset or separately authorized data.

The adapter reads completed daily candles, timestamped quote snapshots, recent headlines and available key ratios. Provider quote snapshots can be delayed or stale. Candles always show their last completed session. The public Upstox NSE instrument master was used to verify the supported symbols. Search for `TATAMOTORS` redirects the symbol lookup to `TMPV`; `TMCV` is also available as a distinct instrument. See [NSE's symbol change notice](https://nsearchives.nseindia.com/corporate/vinodn_16102025185058_CML70875.pdf).

## Live deployment

Open the hosted workspace to explore the public demo or sign in to an existing account. [Live QuantEngine AI](https://quantengine-sable.vercel.app/)

The hosted frontend runs on Vercel and sends browser requests through same-origin `/api/*` routes to FastAPI on Render. The hosted API uses PostgreSQL. Continuous private streaming needs a separately configured worker. [Deployment guide](docs/deployment.md)

### Authentication and email delivery

For password recovery, email verification, welcome emails and password-change notifications, configure Resend on the backend.

1. Sign in to [Resend Domains](https://resend.com/domains), add a domain or subdomain you control, and publish the DNS records shown in Resend. Wait until the sender domain is verified. Turn off click tracking for this transactional sender so recovery links open directly in QuantEngine. [Resend domain setup](https://resend.com/docs/dashboard/domains/introduction)
2. Open [Resend API Keys](https://resend.com/api-keys). Click **Create API Key**, name it **QuantEngine AI**, choose **Sending access**, and restrict it to your verified domain. Copy the key when Resend displays it. Keep it in the backend secret environment. [Resend API key permissions](https://resend.com/changelog/new-api-key-permissions)
3. Set these variables in the ignored backend `.env` file at the repository root. For the local Desktop installation it is `~/Desktop/QUANTENGINE/.env`. For a hosted application, use its exact public HTTPS URL for `QUANTENGINE_PUBLIC_ORIGIN`.

   ```dotenv
   QUANTENGINE_RESEND_API_KEY=''
   QUANTENGINE_RESEND_FROM='QuantEngine AI <accounts@your-verified-domain.example>'
   QUANTENGINE_PUBLIC_ORIGIN='http://localhost:3000'
   ```

4. Paste your key between the first line's quotes and replace the sender address with one on the verified domain. Run `chmod 600 .env`, restart the app, then request a reset for an account whose mailbox you control. Check Resend **Emails** for status and open the link on a device that can reach the configured frontend. The `onboarding@resend.dev` test sender can only deliver to your Resend account's own email address. [Resend test sender restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain)

For local testing, set `QUANTENGINE_RESEND_FROM='QuantEngine AI <onboarding@resend.dev>'` and use a loopback frontend origin such as `http://127.0.0.1:3000`. Use the same email address that registered the Resend account. QuantEngine rejects the Resend test sender with a non-loopback origin.

**Production cutover.** Use a sender on the verified domain and a domain-scoped sending key from your host’s secret manager. Set `QUANTENGINE_PUBLIC_ORIGIN` and `QUANTENGINE_ORIGINS` to your frontend’s exact HTTPS origin and set `QUANTENGINE_SECURE_COOKIE=1`. Disable link tracking on the transactional domain, then test registration, login, and password recovery with a disposable account and confirm receipt. Monitor the Resend **Emails** dashboard for bounces or rejections. A sending-only key may be unable to read delivery status.

New password reset links expire in 15 minutes. Tokens are stored as SHA-256 digests, and a successful reset revokes outstanding links and all existing sessions. The request response is the same whether or not the account exists. A configured provider can accept a message and still fail delivery; confirm receipt in the mailbox or inspect the Resend event status. Verification links expire after 24 hours. Welcome email follows verified registration. A password reset or an authenticated password change triggers a security notice. When Resend is unconfigured, the recovery form displays that state and new password registrations follow the existing local setup flow.

The browser test suite runs a separate, test-only Resend HTTP fixture and follows the generated verification and reset links through the real application. It does not contact Resend or send mail.

Google and GitHub are optional. Create a Google Web OAuth client or a GitHub OAuth App and register the exact callback path for your frontend origin. For local use this is `http://localhost:3000/api/auth/oauth/google/callback` or `http://localhost:3000/api/auth/oauth/github/callback`. Set `QUANTENGINE_PUBLIC_ORIGIN` and the corresponding `QUANTENGINE_GOOGLE_CLIENT_ID` and `QUANTENGINE_GOOGLE_CLIENT_SECRET`, or `QUANTENGINE_GITHUB_CLIENT_ID` and `QUANTENGINE_GITHUB_CLIENT_SECRET`, on the backend. Hosted OAuth requires HTTPS and `QUANTENGINE_SECURE_COOKIE=1`. Password accounts continue signing in with email unless they were originally created with a provider. Social sign-up requires acceptance of the terms and a verified provider email. [Google OAuth configuration](https://developers.google.com/identity/protocols/oauth2/web-server) · [GitHub OAuth configuration](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)

Research pages and APIs require an active guest or registered session. Guests have two-hour cookies and an isolated portfolio; exiting erases the guest workspace. Expired guest workspaces are cleaned up when new ones are created. Guest accounts cannot read private CSVs or Upstox, refresh the shared catalogue, or start private forward evaluations. Hosted signup and recovery stay paused while the Resend sender is unverified. Passwords use Argon2, sessions use revocable HttpOnly cookies, and authenticated data responses disable caching. Select **Remember me** for a persistent 30-day cookie. Regular sessions expire after one day. Legal pages and authentication pages are public. Choose **Profile menu → Change password** to update a password and revoke other sessions. Strategy Lab saves presets to the current workspace.

### Prediction model runtime

The **AI Predictions** page runs Logistic Regression, XGBoost or LightGBM and saves historical evaluations. On macOS, XGBoost needs an ARM-compatible OpenMP library. Install Homebrew's `libomp` or set `QUANTENGINE_OPENMP_DIR` to an existing compatible library directory before startup. The local verification used the OpenMP library installed with Anaconda. For financial data, choose authorized historical CSV or private Upstox data when permitted. Synthetic tests exercise the pipeline only. Release of probabilities also requires independent prospective review.

### Conditional paper orders

Market tickets fill at the current synthetic settlement mark. Limit, stop, target and bracket tickets reserve cash or shares while open. Choose **Advance simulation** to reveal the next candle and evaluate triggers. A gap can fill a stop at a worse price. A bracket resolves ambiguous within-bar order in favor of the stop once opening prices are accounted for. Cancel an open order to release the reservation. The clock has 60 forward sessions, after which unfilled orders expire. An educational practice plan does not place an order until the paper ticket is confirmed.

## Architecture

```mermaid
flowchart LR
  Browser --> Next["Next.js App Router"]
  Next -->|"Same-origin API proxy"| API["FastAPI"]
  API --> Storage["SQLAlchemy and Alembic"]
  Storage --> DB["PostgreSQL or SQLite"]
  API --> Domain["Market, finance, strategy, ML and simulation engines"]
  Domain --> Data["Synthetic series or authorized daily CSV"]
```

- `apps/web` uses strict TypeScript, Tailwind, TradingView Lightweight Charts, TanStack Query, React Hook Form, Zod and Lucide.
- `apps/api` provides authentication, research and isolated paper workspaces. Accounts own sessions, holdings, fills and replays through foreign keys. Quiz progress and watchlists are stored on the owning account.
- `engines` uses Decimal, NumPy, scikit-learn and Optuna. See the [calculation methodology](docs/methodology.md) for formulas, execution policy and validation.
- Account passwords use Argon2id and opaque server-side session credentials are hashed in storage. Cookies are HTTP-only and same-site. Trusted origin and custom request headers gate browser writes. PostgreSQL locks each account during position changes. SQLite serializes writes using immediate transactions. Fill idempotency keys protect retries. Auth and expensive research requests are rate limited within each API process.

## Checks

```bash
.venv/bin/ruff check engines apps/api tests
.venv/bin/ruff format --check engines apps/api tests
.venv/bin/pytest -q
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web test
npm --prefix apps/web run build
cd apps/web
npx playwright install chromium webkit
npm run e2e
```

The browser checks expect the application to be running. For contributions, preserve provenance, precision, causal timing and user ownership. Add an independent fixture for each new financial calculation or execution rule. See [AGENTS.md](AGENTS.md) for project conventions.

## Set up your market data

1. Register or sign in, then open [Market Data Settings](http://localhost:3000/terminal/market-data). **Switch to demo data** is always available, including when the selected historical feed fails. QuantEngine never switches providers to fill a missing price.
2. Download the CSV template. Select a symbol, enter the licensed source label, and upload an authorized file with `date,open,high,low,close,volume`. Provide oldest-first, completed NSE weekday dates in `YYYY-MM-DD`. A private validated import replaces the prior upload for that symbol. Use **Test connection** and **Open historical chart** to verify it. Existing `QUANTENGINE_HISTORICAL_DIR` and `QUANTENGINE_HISTORICAL_SOURCE` settings remain available for administrator-provided datasets authorized for the workspace users.
3. Choose **Refresh instrument master** to sync documented public NSE beginning-of-day metadata into the local catalogue. Browse by symbol, name, and sector. An exchange identifier alone does not verify price coverage. The demo supplies a separate explicit set of synthetic instruments.
4. For Upstox, create an Analytics Token for your own authorized private use, use the workspace ID shown in the settings page, and set the existing `QUANTENGINE_UPSTOX_ACCESS_TOKEN` and `QUANTENGINE_UPSTOX_OWNER_ID` in the backend environment. Restart and test an instrument. Use `QUANTENGINE_UPSTOX_QUOTE_ENTITLEMENT=delayed` or `live` only if that describes the authorized feed. The default is a provider snapshot. Quote labels also depend on the upstream last-trade timestamp, so old data does not appear as live. Do not share this feed with other users. [Upstox usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)
5. In a private provider workspace, daily, weekly and monthly chart views use completed daily history. Upstox also supports 15-minute and hourly views over completed sessions. Technical indicators, forecasts and backtests remain daily. Corporate actions and the provider calendar can be viewed as context and do not automatically alter supplied candles.

The AI Predictions page compares logistic regression, XGBoost and LightGBM. Configure the documented OpenMP runtime locally on macOS for both tree models. Historical validation produces directional metrics, regime slices, drift and confusion matrices along with score calibration and a costed holdout policy. Private forward recording is gated by fresh, non-discontinuous authorized data, retrospective screening and drift. Resolve matured outcomes explicitly. Public forecasts remain withheld pending independent evidence and review.

## Workspace modes

- [Beginner Dashboard](http://localhost:3000/terminal/beginner) has a progress-based learning roadmap, an interactive chart lesson, a simpler market view and guided paper trading.
- [Professional Dashboard](http://localhost:3000/terminal/professional) opens the market terminal, with shortcuts to strategy verification, the financial calculation auditor and prediction performance.
- Choose a mode during onboarding, from the signed-in Platform overview, or with the dashboard selectors. The selected mode is saved on the account. Direct links to protected features preserve the destination through password sign-in.
- Switching mode keeps the same wallet, holdings, watchlist, saved strategies, fills and lessons. Both layouts use the same data-source selector, APIs and calculation engines.

## Continuous private market intelligence

Use **Live Market** in either workspace mode. With the synthetic source it shows demo observations. With authorized CSV it shows completed historical observations. With private Upstox it combines the exchange calendar, streamed quotes, available index and sector coverage, headlines, completed-session strategy research, and prospective prediction monitoring. Prices retain their provider timestamps. The API will only label a quote **Live Data** when the owner has declared a real-time entitlement, the market is open, the worker is connected, and a verified WebSocket trade update is fresh. Pre-open, missing feeds, disconnects, historical closes, and demo observations have distinct labels. The newest daily candle and its chart indicators may be provisional during trading. The strategy and model engines use completed, validated candles.

### Set up the owner account

1. Register and sign in to QuantEngine. Open **Market Data Settings → Configure private Upstox** and copy your workspace ID.
2. Go to [Upstox Developer Apps](https://account.upstox.com/developer/apps), select **Analytics**, and generate a read-only [Analytics Token](https://upstox.com/developer/api-documentation/analytics-token/). The token supports authorized market data and WebSocket APIs. This flow requires one Analytics Token. It requires no API key, API secret, OAuth callback URL, or trading permissions.
3. Set `QUANTENGINE_UPSTOX_ACCESS_TOKEN='your-token-here'` and `QUANTENGINE_UPSTOX_OWNER_ID='your-workspace-id'` in the local, ignored `.env` at the repository root, or in the API and worker services’ secret environment on your host. Set `QUANTENGINE_UPSTOX_QUOTE_ENTITLEMENT=live` only when the authorized feed supplies real-time quotes. The default is conservative. Restrict the local file with `chmod 600 .env`. Rotate the credential before its Upstox expiry and restart the API and worker after rotation.
4. Start the API and web app. Run a separate worker using the same PostgreSQL database and owner settings. In Market Data Settings, choose **Private Upstox**, test a covered symbol, and confirm the displayed date is an exchange session. A successful historical REST test confirms historical access. To verify real-time streaming, open Live Market during an exchange session and check the latest provider frame and individual quote timestamps.

Upstox allows personal research and private paper trading. Licensed observations and research are restricted to the configured broker account holder’s registered QuantEngine account. Other registered users can use the synthetic dataset. Keep the database and backups private and review the [Upstox API usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/) before deploying.

### Start the worker

For a native installation with PostgreSQL, `./scripts/run-local.sh` starts the web app, API, and market worker when the token and owner are configured. With a separately managed API, load the same `.env` and start the following worker command after applying migrations.

```bash
set -a
source ./.env
set +a
PYTHONPATH=.:apps/api .venv/bin/python -m quantengine.market_worker
```

For Compose, use `docker compose --profile live up --build -d`. PostgreSQL persists in the configured volume. For cloud hosting, run the API and web containers with managed PostgreSQL. Run one always-on worker from the API image with command `python -m quantengine.market_worker`. Give the API and worker the same database URL and Upstox configuration. Run `alembic upgrade head` before starting the worker. A PostgreSQL advisory lock prevents duplicate workers against that database. Enable TLS, set `QUANTENGINE_SECURE_COOKIE=1` and configure the exact HTTPS origin in `QUANTENGINE_ORIGINS`. Keep the API and database on your private network. Monitor reconnects and the last provider frame in Market Data Settings.

The worker refreshes metadata and the verified Nifty 50/100/500 constituent lists daily. It joins constituents to cash-equity identifiers by ISIN. If the publisher blocks downloads from your host, point `QUANTENGINE_INDEX_CONSTITUENTS_DIR` to authorized copies named `ind_nifty50list.csv`, `ind_nifty100list.csv`, and `ind_nifty500list.csv`. For containers, mount the directory read-only and pass that variable to the worker. Unavailable lists leave last verified membership intact and never imply historical membership or price coverage. [NSE Indices constituent downloads](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-500)

Streaming covers the verified available index members, selected sector indices, and supported watchlist instruments. The daily close job limits historical calls to 40 benchmark, core, and watchlist instruments per completed session. It runs after a 15-minute close buffer and retries incomplete observations. It generates in-app rule alerts and trade scenarios using the same indicator and cost engines as the rest of the application. Scenarios assume virtual capital, risk limits, and explicit estimated costs. The simulator continues using its separate synthetic order book and virtual ledger.

The worker attempts private five-session logistic-regression shadow forecasts only after chronological holdout, drift, data quality, and next-session cutoff checks. It scores actual bullish, bearish, or sideways outcomes only after the forecast horizon is present in completed exchange candles. The dashboard reports resolved counts, accuracy, Brier score, and log loss when available. It withholds current probabilities pending independent forward evidence and review. Real-money execution stays disabled.

## Live Market data and news

An account configured as the private Upstox owner opens on Upstox by default. An explicitly selected source is saved to that account. If the authorized provider fails, Live Market keeps the selected source and labels available cached observations with their original timestamps. It never fills missing private prices with synthetic values.

The overview resolves 15 benchmark and sector indices against the Upstox NSE and BSE instrument files. Cards show the actual observation time, point and percentage changes, prior close and available OHLC and 15-minute sparklines. Click a quoted card to open its historical chart. NSE and supported BSE cash equities can be searched; BSE listings use a `BSE.` prefix to avoid collisions. The movers, breadth, heatmap and estimated traded-value rankings cover only available observations from the verified Nifty constituent universe, core instruments and the owner's supported watchlist. Catalogue counts measure listed metadata, not current quote coverage.

Private news uses the same Analytics Token for Upstox's instrument-news endpoint. The worker also reads the official RBI press-release RSS feed. RBI feed timestamps without an explicit zone are interpreted as India local time. Search by headline, company, publisher or sector and filter by topic. Reported summaries come from Upstox; the separate sentiment label uses explainable text rules, not a predictive model. Sources refresh approximately every 15 minutes. The events panel shows provider exchange holidays and upcoming corporate actions for the tracked research sample. Complete NSE/BSE filing coverage, scheduled earnings and a global macro calendar would require separately authorized feeds.

The daily outlook uses completed candles and identifies observed index trends, volatility, sample breadth, sector strength and conditions for avoiding trades. Rule matches are research candidates subject to independent forward verification. Market Replay can simulate orders at the next revealed open using a frozen private Upstox or authorized CSV window and a separate ₹1,00,000 virtual balance. The standard paper ledger and simulated exchange continue to use labeled synthetic execution. Real-money execution remains disabled.

[Upstox News API](https://upstox.com/developer/api-documentation/get-news/) · [RBI RSS](https://rbi.org.in/Scripts/rss.aspx)

## Future scope

- Expand authorized NSE and BSE histories with documented corporate-action adjustments and point-in-time constituent records.
- Continue prospective paper-trading validation and publish confidence calibration and coverage alongside accuracy.
- Extend reproducible backtests across market conditions and show how costs and slippage affect results.
- Improve mobile accessibility and monitor production latency and stale-provider behavior as usage grows.
