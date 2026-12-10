# Calculation and data methodology

## Data

`synthetic` selects a deterministic daily OHLCV generator. Its dates are labels attached to weekday observations. They are not an exchange holiday calendar or historical NSE quotes. Replay uses a private independent random seed per workspace session and reveals its own candles sequentially.

`historical` reads explicitly authorized daily CSVs when the directory and source label are configured. The engine rejects missing files, invalid candles, future dates, and unordered or duplicate dates. It never falls back to the demo when historical data is requested. The trailing observation date and content digest appear alongside research. Missing market sessions, corporate actions, redistribution rights, and delayed or intraday feeds require additional provider integration. News, company valuation, and fundamentals are unavailable in these two providers. Daily volume and close provide traded-value proxies, not order-book liquidity.

## Daily indicators

- SMA is the arithmetic mean of the latest N closes. EMA starts at the mean of its first N closes and updates by `2/(N+1)` times the difference from the new close.
- RSI uses Wilder-smoothed 14-period gains and absolute losses and returns `100−100/(1+gain/loss)`. Unchanged prices return 50 and positive gains with zero losses return 100.
- MACD is EMA(12) minus EMA(26). Its signal is the 9-period EMA of that difference and its histogram subtracts the signal from MACD. Bollinger Bands use SMA(20) plus or minus twice the sample close standard deviation.
- ATR uses a 14-period Wilder average of the maximum of the high-low range, high relative to prior close, and low relative to prior close. Wilder smoothing starts at a simple mean and updates by `1/N` of the difference.
- ADX smooths the absolute difference between positive and negative directional movement relative to their sum. Both movements and the final directional index use Wilder smoothing over 14 observations. Stochastic %K places the close inside the recent 14-bar range and %D averages the latest three %K observations. Flat stochastic ranges remain undefined.
- Volatility is the trailing 20 daily log return sample standard deviation multiplied by √252. Values below 15% are low and at least 35% are high. This is an explicit daily annualization convention.
- Support and resistance use the extrema of the 20 complete bars preceding the current candle. A breakout closes above that prior high. The trend category uses a ±1.5% band around SMA(20).
- Relative volume compares the latest volume to the preceding 20-day mean. Relative strength divides the 20 matched-observation instrument gross return by benchmark gross return, then subtracts one.
- The rolling VWAP proxy volume-weights each daily typical price, `(high+low+close)/3`, over 20 observations. It is distinct from a trade-level session VWAP.
- Metrics without enough warm-up data and undefined denominators return null. Indicators and model features use floating-point arithmetic. All time windows consume visible rows only.

## Cash and expectancy

Entry, stop and target are hypothetical long-side prices. Reward is `target−entry`. Planned risk includes `entry−stop`, adverse stop execution and assumed per-share costs. Applicable fixed costs reduce each quantity budget before shares are sized and are charged once per campaign. The modeled affordability calculation reserves round-trip costs up front. The final quantity is the minimum of available cash, exposure and risk quantities, each floored to whole shares. Monetary values use Decimal with half-up paise rounding. The risk budget and exposure allowances round down before sizing.

Each outcome has a unique mutually exclusive label and the supplied probabilities must sum exactly to one. Expected value is `shares × sum(probability × conditional net per-share P&L) − fixed costs`. An expiry outcome requires a conditional exit price. A model-free scenario can use manual probabilities, which are identified as hypothetical. The two-outcome break-even win rate assumes only model target and stop payments; it is separate from the three-outcome expectancy.

Paper orders use integer paise. Buys add quantity and fees to cumulative cost basis. Sells release proportional basis rounded down to whole paise, with all remaining basis released on the last sale. The immutable fill sequence and signed cash deltas reconcile to starting cash. Wallet marks derive from synthetic closes. The synthetic exchange runs separate from both the paper ledger and research backtester.

## Backtesting and model review

The event-driven simulator evaluates strategy signals after close and enters at the following open. It caps order size using 1% of the previous completed candle's reported volume as an execution constraint; full prior daily volume is an assumed order-size limit. The simulator handles stops, targets, maximum holding, adverse gaps and modeled fees and impact. A candle touching both target and stop uses the stop when sequencing is unknown. A stop gap uses the opening price and a target gap uses the target price. Final positions are closed at sample end. Position cash and fees use Decimal; equity figures and return statistics use floating point.

Cumulative net performance is final equity divided by starting capital minus one. Peak-to-trough drawdown is the maximum of `1−equity/high-water mark`. Benchmark return uses the same instrument's opening-to-final-close buy-and-hold proxy. Sharpe uses mean divided by the sample standard deviation of daily equity returns times √252 at zero risk-free rate. Sortino uses the zero-target downside root mean square for its denominator and the same annualization. CAGR uses the 252-session annualization of cumulative growth and is available for samples at least 252 sessions long. Win rate is profitable closed trades divided by all completed trades. Profit factor is positive P&L divided by absolute negative P&L. Expectancy is mean net P&L per trade. Monthly changes use the prior month-end mark (or starting capital for month one).

Strategy comparison uses the final 30% holdout, double-fee sensitivity, a minimum trade count, and a buy-and-hold comparison. It always withholds validated status until independent forward testing and corporate-action evidence are available. The Optuna optimizer limits trials with a fixed seed, uses chronological validation windows before the final 25%, compares the default configuration and doubled fees, and checks an adjacent stop setting. Reusing observed holdouts to make further choices weakens independence.

The model baseline is scikit-learn multinomial logistic regression with feature scaling and multiclass logistic recalibration on a later calibration segment. Its scenarios threshold closing returns at ±`0.004 × sqrt(horizon)` for 1, 5 and 20 sessions. Walk-forward evaluation and the separate final holdout purge the horizon length at fit/calibration boundaries. The multiclass Brier score sums squared probability error over classes, then averages observations. Log loss uses multiclass cross-entropy. The reference baseline uses training-period class proportions. Reliability tables compare mean predicted class probability with frequency per bin. Candidate probabilities are withheld. The system has no independent forward or trade-outcome validation.

## Portfolio risk

Current synthetic holdings are applied as fixed weights to 120 aligned daily returns. The sample standard deviation is annualized with √252. Pairwise Pearson correlation uses overlapping synthetic daily returns. The bootstrap independently samples 500 10-session paths with a fixed seed and compounds each path. Historical paths and stress results are hypothetical. They omit serial dependence, changing allocations and actual executable liquidity.

## Additional research and execution rules

EMA crossover detects a completed-session crossover of EMA(12) above EMA(26). The MACD rule detects a crossover of the MACD line above its 9-period signal EMA. RSI reversal requires RSI(14) to move back above 35. The relative-strength rule compares the gross 20-session return against Nifty 50 on aligned dates and requires a relative gain above 2% and a close above SMA(20). Volume-confirmed breakout adds a 1.5× relative-volume threshold to the momentum breakout.

Both model algorithms use the same feature, label and chronological boundary policy. XGBoost uses a fixed shallow-tree configuration and raw multiclass margins for separate logistic calibration. The historical screening criteria require at least 100 holdout rows, at least 15 observations of each class, two viable walk-forward evaluations and lower holdout Brier and log losses than training prevalence. Independent prospective review remains a separate requirement, so model probabilities are withheld regardless of the retrospective result.

Scanner horizon risk is 20-session annualized close volatility scaled by the square root of the selected sessions divided by 252. This is a volatility proxy under constant independent variance, rather than a forecast or drawdown bound. Liquidity is the trailing average of daily close multiplied by volume.

Conditional orders reserve their maximum purchase cash plus fee or the shares to be sold. Within a new synthetic candle, opening-price gaps are resolved first. If a bracket hits both prices later inside a bar, the stop is applied. Paper advances require the current simulation cursor so repeating an advance after an uncertain network response cannot reveal two sessions or duplicate fills.
