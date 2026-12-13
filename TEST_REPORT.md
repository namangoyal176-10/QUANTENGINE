# QuantEngine AI testing report

Audit date: 13 December 2026. The public HTTPS smoke tests used the existing Vercel release. Code and regression tests are on `codex/quantengine-qa`. The live site and the audit branch were checked separately.

## Automated tests and coverage

The [verified GitHub Actions run](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49079404452) succeeded on code commit `6dd7676`.

| Suite | Executed | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Pytest | 65 | 65 | 0 | 0 |
| Vitest | 7 | 7 | 0 | 0 |
| Playwright | 25 | 25 | 0 | 0 |
| **Total** | **97** | **97** | **0** | **0** |

The Playwright total comprises 17 desktop Chromium checks, 3 mobile/tablet guest journeys, 1 Firefox guest journey, 1 desktop recovery journey, and 3 mobile/tablet recovery journeys. Chromium on Pixel 7 and WebKit on iPhone 13 and iPad Mini were emulated. Counts exclude separately reported smoke requests, historical evaluations and load samples. CI logged one Starlette test-client deprecation warning and a GitHub Actions artifact runtime deprecation notice.

Python coverage across the API and engines was **74.22% of executable lines** (2,674 of 3,603) and **57.16% of branches** (583 of 1,020). Coverage.py reported a combined 70.45%. Vitest covered **4.55% of application lines** (51 of 1,120) and **4.11% of branches** (61 of 1,484). This reflects the narrow unit-suite scope. Browser execution is excluded from both coverage reports. Ruff lint and format checks, ESLint, TypeScript checking, the Next.js production build and Alembic migrations ran in CI. Reproduce the local unit suites with `coverage run --branch --source=engines,quantengine -m pytest -q` and `npm --prefix apps/web run test:coverage` after installing the repository's pinned test dependencies.

The [initial CI run](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49077990804) had 15 green desktop browser journeys and one failure in the newly added 502 recovery assertion. The assertion matched both the error and Next.js's route announcer. Scoping it to the displayed error resolved the ambiguity. The [next browser run](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49078352642) passed all 17 desktop journeys and exposed an iPad 429 after several suites shared one loopback limiter. A [coverage-enabled rerun](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49078517549) hit the same fixture limit. CI now restarts the local backend between browser suites and keeps the application limit intact. Automated totals above refer to the final run only. The first controlled load run required a retry after scratch disk space ran out. The Mac historical-model run required an OpenMP library path correction before both tree models could execute.

## Functional, integration and accessibility checks

- The public site served the landing, sign-in and registration pages over HTTPS. A registered restricted operator signed in and signed out. Two guest workspaces remained independent after a virtual INFY fill. Starting the demo from a signed-in operator session preserved that session. The health endpoint reported PostgreSQL.
- The live guest API exposed market search, both research modes, indicative stock candles, research and backtesting. NSE equities were marked as demo sources. The benchmark listing included a Sensex entry with an official external destination. That entry did not establish a licensed quote. The live news feed returned 10 RBI entries with the archive flag unset. This checked public news availability independently of real-time exchange quotes. A live guest logistic evaluation completed in 7.3 seconds and returned no prediction distribution.
- The isolated Playwright suite exercises registration, invalid and valid sign-in, logout, navigation and feature links, search, charts, indicators, watchlists, virtual orders and portfolio, both user modes, model research, backtests, replay, private data gates and the guest journey. Recovery tests cover delivery payloads through a test outbox, email verification, reset-token reuse rejection, session revocation, signing in with the replacement password and changing it again. Real production signups and live email delivery were outside the verified scope.
- Market-data integration includes an authorized historical Upstox request for RELIANCE and Nifty 50. CI covers source labels, stale data, rate limits, and upstream failures. The production smoke check verified that guests were denied private history and provider refresh. It did not verify a production Upstox WebSocket, all provider entitlements or live Sensex quotes.
- The review checked responsive navigation, readable controls, keyboard search, skip links and focus restoration. Browser projects use Linux Chromium, Firefox and WebKit according to the run matrix. Mobile and tablet profiles are emulated. Physical Android/iOS and Safari desktop, screen readers, all page states, and every individual control were not exhaustively tested.

## Bugs discovered and fixed

| Finding | Fix and regression |
| --- | --- |
| Search opened without reliably moving focus to the input or containing keyboard focus | Focus enters search, cycles across visible controls, and returns to its origin when the dialog closes. Added keyboard checks to the guest browser journey. |
| Keyboard users had to traverse navigation before reaching content | Added visible-on-focus skip links on public pages and in the terminal. |
| The frontend proxy treated upstream timeouts and connection errors alike | Mapped timeouts to 504 and other transport errors to a sanitized 502. Added unit checks and a browser journey that recovers after a transient 502. |
| Authentication throttling did not provide a retry interval | Added `Retry-After` to 429 responses and tested against the actual limiter. |
| The authenticated terminal could repeat the server-supplied session request immediately | Applied a 30-second freshness window to the seeded session query. The isolated load baseline measures the stock endpoint, so it does not quantify the session-request improvement. |
| Production sent clickjacking and transport headers but lacked a content security policy | Added baseline CSP directives for frame embedding, objects, base URLs, and form destinations on the audit branch. A script-level policy remains open. |

Unit checks use independently calculated small-series references for RSI, MACD, SMA, EMA, ATR and Bollinger Bands. Existing engine tests and added reference cases cover fee-adjusted P&L, position sizing, risk and reward, portfolio math, invalid inputs and short price series.

## Security findings

- Verified production sends Secure, HttpOnly, SameSite=Lax guest cookies and HSTS, DENY framing, MIME sniffing protection and a strict referrer policy. Requests from an unrelated origin to guest creation returned 403. Unauthenticated portfolio access returned 401. Isolated browser tests exercised guest wallet isolation and confidential provider access controls.
- Reviewed database parameter binding and React text rendering. Regression checks use ordinary apostrophes, ampersands and markup-shaped names as literal input. The browser checks distinguish rendered text from inserted elements. Invalid negative candle counts returned 422. These checks cover the inspected surfaces.
- Reviewed session and recovery-token handling, expiry and server-side reuse rejection. Production registration and mailbox delivery still require a verified Resend domain. The browser fixture provides no evidence of live delivery.
- Checked that `.env` is ignored and that no environment file is tracked. Compared two configured local credential values against all 115 tracked files and 22 built client assets, with zero exact matches. No credentials or licensed candles were added to Git. The checked order routes update virtual balances and positions. No broker order execution path was exercised.
- Dependency audits use `pip-audit` for production Python requirements and an npm production audit with high severity as the job failure threshold. Both checks reported zero known vulnerabilities in the verified run. The checks cover advisories known to the registries at audit time.

## AI model evaluation

Authorized Upstox daily RELIANCE history contained 747 candles from 8 December 2023 to 11 December 2026. Evaluated a five-session bearish, sideways or bullish classifier on 155 chronological holdout observations from 23 April through 4 December 2026. The last label horizon ended 11 December. Training, validation, calibration and holdout were separate, with boundary purges for overlapping labels and training-only fit of transformations. This was a retrospective single-symbol audit.

| Model | Accuracy | Balanced accuracy | Macro F1 | Log loss | Brier score | Calibration gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Training class-prevalence baseline | 34.84% | — | — | 1.07434 | 0.65161 | — |
| Logistic regression | 35.48% | 32.26% | 0.2924 | 1.11574 | 0.67528 | 0.08462 |
| XGBoost | 26.45% | 25.08% | 0.2336 | 1.14762 | 0.69876 | 0.11592 |
| LightGBM | 17.42% | 19.68% | 0.1452 | 1.15784 | 0.70781 | 0.10896 |

| Model | Bearish P/R/F1 | Sideways P/R/F1 | Bullish P/R/F1 |
| --- | --- | --- | --- |
| Logistic regression | .389 / .318 / .350 | .333 / .057 / .098 | .337 / .593 / .429 |
| XGBoost | .524 / .167 / .253 | .071 / .086 / .078 | .293 / .500 / .370 |
| LightGBM | undefined / 0 / 0 | .113 / .257 / .157 | .240 / .333 / .279 |

Calibration gap is the weighted absolute class-bin gap computed for the held-out set. Lower log loss, Brier score and calibration gap are better. Logistic regression slightly exceeded the baseline on raw accuracy, but all three models scored worse than the baseline on both probabilistic metrics. Every model also flagged seven drifting features. Mean top-class confidence was 38.72% for logistic regression, 40.91% for XGBoost and 39.49% for LightGBM. All candidates failed publication checks and withheld their probability distributions. The classifiers provide no continuous-price target for MAE or RMSE. Multi-symbol, prospective and external validation remain open.

## Strategy backtesting

Used the same historical RELIANCE feed, with evaluation from 14 January to 11 December 2026. Starting capital was ₹100,000, with 25% allocation, a 3% stop, 6% target, 12-session maximum holding time and a volume cap of 1% of prior session volume. The engine applied 10 basis points in fees and 5 basis points in slippage per side. Repeating the backtests with the same inputs produced identical results.

| Strategy | Trades | Net return | Maximum drawdown | Sharpe ratio | Win rate | Profit factor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Breakout | 3 | -0.17% | 1.66% | -0.10 | 33.33% | 0.890 |
| EMA crossover | 4 | -0.50% | 2.72% | -0.36 | 25.00% | 0.729 |
| RSI | 7 | -2.23% | 2.33% | -0.90 | 28.57% | 0.153 |

The same-date gross open-to-close reference earned -11.03% for RELIANCE and +1.07% for the Nifty 50 price index. Both reference returns exclude dividends, fees and slippage. Corporate action adjustments could not be independently verified. The trade counts and single instrument limit inference about strategy performance.

## API performance

Timings are end to end from the audit client. The controlled load test ran on an isolated Next.js and FastAPI instance with SQLite. The live requests were sequential. The production sample is small.

| Surface | Requests | HTTP status | Median | p95 | Maximum |
| --- | ---: | --- | ---: | ---: | ---: |
| Isolated stock history, four concurrent clients | 60 | 200 | 12.45 ms | 41.30 ms | 44.0 ms |
| Production landing page | 5 | 200 | 288.0 ms | 564.3 ms | 623.6 ms |
| Production health | 5 | 200 | 520.2 ms | 953.3 ms | 1,055.0 ms |
| Production auth integrations | 5 | 200 | 497.7 ms | 526.9 ms | 532.9 ms |

The isolated load check gives a reproducible small-load baseline. It does not measure production capacity, cold starts at scale or PostgreSQL query plans.

## Lighthouse

Lighthouse 13.8.0 tested the built homepage on the isolated Linux CI server. Both measurements completed without a Lighthouse runtime error. Public PageSpeed Insights requests returned HTTP 429, so production Lighthouse scores are unavailable.

| Profile | Performance | Accessibility | Best practices | SEO | LCP | Total blocking time | CLS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mobile | 100 | 100 | 100 | 100 | 757 ms | 74 ms | 0 |
| Desktop | 100 | 100 | 100 | 100 | 209 ms | 0 ms | 0 |

The scores describe one route in a controlled environment. Full dashboard accessibility and real-user performance remain open. [Lighthouse JSON reports](https://github.com/namangoyal176-10/QUANTENGINE/actions/runs/49079404452/artifacts/16661762957)

## Production readiness

The hosted guest research and virtual trading journey passed its HTTPS smoke test. The audit branch passed the broader browser and recovery matrix. The fixes await production review and release. General registration and real recovery delivery still need a verified Resend sender and a hosted round trip. Continuous live provider readiness requires a separate authenticated market-hours worker check. The audited models and strategies did not support production predictions or trading claims.

Live release tested at [QuantEngine](https://quantengine-sable.vercel.app/).
