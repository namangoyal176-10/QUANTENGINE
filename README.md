# QuantEngine AI

Can a trading rule still work after costs and on data it did not see during development? QuantEngine is an educational research terminal for Indian equities. Compare a rule across time periods, inspect the assumptions and practice placing a virtual order.

**Python · FastAPI · SQLAlchemy · Next.js · TypeScript · scikit-learn**

[Open the live demo](https://quantengine-sable.vercel.app/) · [Run locally](#run-natively) · [Methodology](docs/methodology.md) · [Deployment preparation](docs/deployment.md) · [Verification and known gaps](PROJECT_STATUS.md)

![QuantEngine AI Platform overview with the simulated Nifty 50 chart](docs/images/landing.png)

## Evaluate the demo

The public demo uses simulated prices and virtual fills. Its results demonstrate the research workflow and provide no evidence of real-world profitability or predictive accuracy.

1. Open the public landing page and select **Explore Live Demo**. The app opens an isolated workspace with ₹1,00,000 in virtual cash and labeled simulated prices. Switch between **Beginner Mode** and **Professional Mode** without creating an account.
2. Search for an instrument, inspect candles or try **Analyze before trading**. The planner opens with a worked example. Enable hypothetical probabilities to calculate its illustrative expectancy.
3. Open **Strategy lab** for identical-assumption comparisons on development and holdout data. **Model evaluation** shows validation metrics while withholding predictive probabilities.
4. Complete an Academy quiz, book a paper fill, reconcile the journal, or try replay and the synthetic order book.
5. For a synthetic long research report, choose **Practice this strategy**, recalculate the editable plan, then explicitly confirm the order in the paper ticket. The research report and paper order stay separate.

First-time registration leads to experience selection. Sign-in returns to the requested feature or the saved dashboard. The [login](http://127.0.0.1:3000/login), [registration](http://127.0.0.1:3000/register), [paper wallet](http://127.0.0.1:3000/terminal/paper), [strategy analysis](http://127.0.0.1:3000/terminal/strategies) and [pre-trade report](http://127.0.0.1:3000/terminal/pretrade) are direct routes.

### Public demo data and evidence

Prices, paper fills and guest backtests use the labeled simulation dataset. The guest Market page compares daily returns, shows technical indicators and explains a practice-only buy, sell or hold rule. Model evaluation presents held-out metrics, including average calibrated confidence, withholds new forecast probabilities, and separates simulated evidence from real-market validation. The Live Market tab includes official RBI releases with a dated archive when the feed is unavailable and links to the official Sensex page when no licensed quote is available. User-provided historical prices and licensed broker feeds stay outside the public demo.

## Run natively

Use Node.js 22, npm and Python 3.14. The setup script calls `python3`. Check that it selects the intended interpreter before creating the virtual environment. For model evaluation on macOS, see the [OpenMP notes](docs/operations.md#prediction-model-runtime).

From the repository root in a Bash shell:

```bash
python3 --version
node --version
./scripts/setup.sh
./scripts/run-local.sh
```

- Landing page and terminal [http://127.0.0.1:3000](http://127.0.0.1:3000)
- API health [http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)

Native setup defaults to a persistent SQLite database. To use PostgreSQL, create a dedicated database and set `QUANTENGINE_DATABASE_URL` before running migrations and starting the services. `.env.example` lists settings. Use `QUANTENGINE_API_PORT` for a different API port and `QUANTENGINE_WEB_PORT` for a different frontend port, with matching URL and allowed origin settings if specified.

For hot reload on a macOS environment where FSEvents is restricted, launch the frontend with `WATCHPACK_POLLING=true npm --prefix apps/web run dev -- --webpack`. The production build and startup do not require hot reload.

## Run in containers

Copy `.env.example` to `.env`, set a URL-safe `QUANTENGINE_POSTGRES_PASSWORD`, then run `docker compose up --build`. Compose starts an isolated PostgreSQL, applies Alembic migrations, starts FastAPI and exposes the Next.js terminal on localhost. See [deployment preparation](docs/deployment.md) for hosted service configuration.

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

## Check the evidence

The [engine tests](tests/test_engines.py) check that changing future observations leaves earlier features unchanged. Another test verifies that synthetic evaluation returns holdout metrics while withholding forecast probabilities. Run both from the root after setup.

```bash
.venv/bin/python -m pytest -q tests/test_engines.py -k "feature_rows_are_unchanged or baseline_withholds"
```

## Full checks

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

## Optional integrations

See [configuration and operations](docs/operations.md) for private datasets, provider connections, authentication, email, background processing and model evaluation. For assumptions and remaining limitations, read the [methodology](docs/methodology.md) and [project status](PROJECT_STATUS.md).
