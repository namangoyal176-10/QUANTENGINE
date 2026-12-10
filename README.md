# QuantEngine AI

**Understand the market before you enter it.** QuantEngine AI is an education and research terminal for NSE cash equities. It combines source-aware market charts, auditable trade planning, chronological strategy research, and a long-only paper ledger.

[Repository](https://github.com/namangoyal176-10/QUANTENGINE) · [Methodology](docs/methodology.md) · [Deployment preparation](docs/deployment.md) · [Verification and known gaps](PROJECT_STATUS.md)

![QuantEngine AI landing with the synthetic Nifty 50 chart](docs/images/landing.png)

## Explore

1. Open the landing page and choose **Explore demo**. A private session starts with ₹1,00,000 virtual cash and labeled synthetic quotes.
2. Search for an instrument, inspect candles or try **Analyze before trading**. The planner opens with a worked example. Enable hypothetical probabilities to calculate its illustrative expectancy.
3. Open **Strategy lab** for identical-assumption comparisons on development and holdout data. **Model evaluation** shows validation metrics while withholding predictive probabilities.
4. Complete an Academy quiz, book a paper fill, reconcile the journal, or try replay and the synthetic order book.

## Run natively

Requires Node 22, npm and Python 3.14. From the repository root:

```bash
./scripts/setup.sh
./scripts/run-local.sh
```

- Landing page and terminal [http://127.0.0.1:3000](http://127.0.0.1:3000)
- API health [http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)
- OpenAPI documentation [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs)

Native setup defaults to a persistent SQLite database. To use PostgreSQL, create a dedicated database and set `QUANTENGINE_DATABASE_URL` before running migrations and starting the services. `.env.example` lists settings. Use `QUANTENGINE_API_PORT` for a different API port and `QUANTENGINE_WEB_PORT` for a different frontend port, with matching URL and allowed origin settings if specified.

For hot reload on a macOS environment where FSEvents is restricted, launch the frontend with `WATCHPACK_POLLING=true npm --prefix apps/web run dev -- --webpack`. The production build and startup do not require hot reload.

## Run in containers

Copy `.env.example` to `.env`, set a URL-safe `QUANTENGINE_POSTGRES_PASSWORD`, then run `docker compose up --build`. Compose starts an isolated PostgreSQL, applies Alembic migrations, starts FastAPI and exposes the Next.js terminal on localhost. See [deployment preparation](docs/deployment.md) for hosted service configuration.

## Connect a historical dataset

Set `QUANTENGINE_HISTORICAL_DIR` and `QUANTENGINE_HISTORICAL_SOURCE`. Supply permitted daily CSVs named by instrument, such as `RELIANCE.csv` and `NIFTY50.csv`, with columns `date,open,high,low,close,volume` and ordered ISO dates. Select **Authorized historical CSV** in the terminal. The application reports unavailable symbols explicitly. Paper trading and the exchange always use synthetic prices. OAuth, broker connectivity and email delivery are unavailable in the current build.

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
npx playwright install chromium
npm run e2e
```

The browser checks expect the application to be running. For contributions, preserve provenance, precision, causal timing and user ownership. Add an independent fixture for each new financial calculation or execution rule. See [AGENTS.md](AGENTS.md) for project conventions.
