# Advanced AI training report

**Completed 14 December 2026 IST. No model was approved or deployed.** This is a retrospective research audit. The strongest raw candidate accuracy was **44.77%** for next-session CatBoost. Its holdout baseline appears below. No candidate reached 50% overall accuracy. Next-session CatBoost reached 94.57% on only 129 above-80%-confidence decisions out of 50,388 (0.26% coverage), with 122 correct and 7 incorrect. At 90% confidence it recorded 73 of 75 correct (0.15% coverage). Its 44.77% overall accuracy is the relevant full-sample measure. CatBoost was an exploratory comparison, while the adaptive hybrid was frozen for the release assessment. [Protocol](docs/advanced-ai-research.md)

## Previous and new evidence

Earlier studies produced 35.90% pooled accuracy, followed by 43.13% five-session accuracy versus a 43.22% baseline. The most recent forest obtained 44.02% filtered accuracy at 27.00% coverage and −0.80% net paper return. The new cohort and years differ, so these are separate historical experiments.

| Sessions | Frozen model | Accuracy | Matched period baseline | Gain | Nominal 95% paired interval | Adjusted screen | Actionable coverage | Net return | Stress return |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Regime-adaptive hybrid | 43.64% | 42.26% | +1.38 pp | -1.06 pp to +3.52 pp | -1.60 pp to +3.99 pp | 3.28% | -0.17% | -0.23% |
| 5 | Regime-adaptive hybrid | 41.67% | 40.81% | +0.86 pp | -6.46 pp to +6.42 pp | -8.08 pp to +7.65 pp | 0.48% | -0.12% | -0.08% |
| 20 | Regime-adaptive hybrid | 41.66% | 41.77% | -0.12 pp | -13.40 pp to +11.12 pp | -16.34 pp to +13.61 pp | 34.57% | -0.97% | -1.61% |

The nominal intervals resample 20-session blocks and keep all stocks on each sampled date together. The across-horizon Bonferroni screen expands those interval widths using a normal approximation. This is an approximate multiplicity sensitivity check, with only three frozen release hypotheses. The other models, threshold bins and regime slices are exploratory. No primary release conclusion is based on selecting a replacement from the final test.

## Data and splits

- A separate ten-year 2016–2026 archive returned 508,700 valid daily bars across **240 equities**. This archive measured authorized coverage and was excluded from the training and final test. [Upstox daily history limits](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- The older development pull returned 109,169 equity bars for 128 of 240 requested symbols. The untouched 2007–2008 holdout supplied 68,731 equity bars for 145 symbols. Predeclared minimum history after the initial feasibility check left **102 eligible equities across 29 sector labels**. The older source includes 495 Nifty sessions. Recent constituent and master files give legal instrument mappings, with incomplete historical delisting and membership coverage. [Nifty 500 constituent source](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-500)
- The study uses 2004–2006 nested development folds, a separated probability-calibration window, horizon purges, one-session embargo, and a separate 2007–2008 acquisition after freeze. All label cutoffs are chronological. The code includes partially missing features after warm-up and records unavailable labels. Reference inputs below can be missing before an index existed.
- The authorized intraday availability check retrieved 480 distinct 15-minute candles each for RELIANCE, INFY and HDFCBANK across 20 exchange sessions in November 2026. No intraday model was evaluated. There was no licensed point-in-time macro, company fundamentals, institutional-flow or timestamped news archive aligned to the untouched study. Currency, global, rate and CPI feeds would need timestamped release and revision data before use.
- Prior exchange audits verified sampled membership changes and some split/bonus factors. Full historical constituent membership, delisted cash outcomes, dividends and split-adjustment coverage remain unverified. No affected sample was discarded based on its subsequent directional outcome.

| Reference | Development bars | Final bars |
| --- | --- | --- |
| NIFTYENERGY | 1,508 | 495 |
| NIFTYFMCG | 1,758 | 495 |
| NIFTYBANK | 1,758 | 495 |
| NIFTYFINANCIAL | 755 | 495 |
| NIFTYMETAL | 755 | 495 |
| NIFTY50 | 1,758 | 495 |
| NIFTYDURABLES | 440 | 495 |
| NIFTYPHARMA | 1,508 | 495 |
| NIFTYIT | 1,756 | 495 |
| NIFTYAUTO | 755 | 495 |
| INDIAVIX | 0 | 0 |
| SENSEX | 1,758 | 495 |

## Model and baseline results

The CPU sweep evaluated logistic regression, Random Forest, Extra Trees, XGBoost, LightGBM, CatBoost, Linear SVM and ridge return regression. Ensemble variants are equal weighted, regularized stacked OOF probabilities and an adaptive regime mix. Feature inputs combine technical, volatility and sector-relative cross-sectional information. No separate fundamental, sentiment, neural sequence or transformer model was fitted.

| Sessions | Model | Correct | Incorrect | Accuracy | Balanced accuracy | Macro F1 | Log loss | Brier | ECE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 19,870 | 30,518 | 39.43% | 33.33% | 18.85% | 1.0304 | 0.6262 | 1.55% |
| 1 | Regime prior | 20,488 | 29,900 | 40.66% | 32.67% | 29.51% | 1.0281 | 0.6257 | 3.37% |
| 1 | Persistence | 21,294 | 29,094 | 42.26% | 39.64% | 39.64% | 1.1679 | 0.7339 | 26.14% |
| 1 | Logistic regression | 21,808 | 28,580 | 43.28% | 36.90% | 35.59% | 1.0015 | 0.6122 | 2.58% |
| 1 | Random Forest | 22,464 | 27,924 | 44.58% | 38.51% | 37.98% | 0.9931 | 0.6065 | 2.13% |
| 1 | Extra Trees | 22,096 | 28,292 | 43.85% | 37.79% | 36.74% | 0.9984 | 0.6115 | 4.46% |
| 1 | XGBoost | 21,838 | 28,550 | 43.34% | 37.37% | 36.72% | 1.0039 | 0.6161 | 5.13% |
| 1 | LightGBM | 22,054 | 28,334 | 43.77% | 37.88% | 37.08% | 1.0007 | 0.6134 | 4.11% |
| 1 | CatBoost | 22,559 | 27,829 | 44.77% | 38.49% | 37.93% | 0.9961 | 0.6098 | 3.28% |
| 1 | Linear SVM | 21,944 | 28,444 | 43.55% | 36.97% | 35.71% | 1.0005 | 0.6110 | 2.94% |
| 1 | Ridge return | 19,916 | 30,472 | 39.53% | 33.06% | 23.76% | 1.0405 | 0.6317 | 0.91% |
| 1 | Equal-weight hybrid | 21,893 | 28,495 | 43.45% | 37.58% | 35.93% | 0.9951 | 0.6077 | 2.73% |
| 1 | OOF stack | 21,930 | 28,458 | 43.52% | 37.62% | 36.34% | 0.9941 | 0.6084 | 3.61% |
| 1 | Regime-adaptive hybrid | 21,988 | 28,400 | 43.64% | 37.72% | 36.39% | 0.9928 | 0.6073 | 3.29% |
| 5 | Fit prevalence | 20,195 | 29,785 | 40.41% | 33.33% | 19.19% | 1.0195 | 0.6234 | 6.20% |
| 5 | Regime prior | 20,195 | 29,785 | 40.41% | 33.33% | 19.19% | 1.0157 | 0.6214 | 6.43% |
| 5 | Persistence | 20,396 | 29,584 | 40.81% | 37.43% | 37.43% | 1.1806 | 0.7480 | 28.13% |
| 5 | Logistic regression | 20,762 | 29,218 | 41.54% | 36.24% | 25.51% | 1.0237 | 0.6305 | 9.02% |
| 5 | Random Forest | 21,299 | 28,681 | 42.62% | 36.97% | 30.42% | 0.9938 | 0.6086 | 6.06% |
| 5 | Extra Trees | 21,435 | 28,545 | 42.89% | 37.03% | 31.38% | 1.0412 | 0.6455 | 10.89% |
| 5 | XGBoost | 21,738 | 28,242 | 43.49% | 37.67% | 32.22% | 1.0059 | 0.6174 | 6.73% |
| 5 | LightGBM | 22,065 | 27,915 | 44.15% | 37.89% | 34.43% | 1.0113 | 0.6187 | 5.60% |
| 5 | CatBoost | 21,046 | 28,934 | 42.11% | 36.49% | 30.80% | 1.0196 | 0.6318 | 10.56% |
| 5 | Linear SVM | 20,802 | 29,178 | 41.62% | 36.05% | 24.61% | 1.0182 | 0.6292 | 9.93% |
| 5 | Ridge return | 20,469 | 29,511 | 40.95% | 33.52% | 22.88% | 1.0589 | 0.6489 | 8.61% |
| 5 | Equal-weight hybrid | 20,862 | 29,118 | 41.74% | 36.56% | 25.32% | 1.0059 | 0.6194 | 8.63% |
| 5 | OOF stack | 20,934 | 29,046 | 41.88% | 36.67% | 26.86% | 1.0012 | 0.6166 | 8.23% |
| 5 | Regime-adaptive hybrid | 20,826 | 29,154 | 41.67% | 36.37% | 27.30% | 0.9995 | 0.6153 | 8.20% |
| 20 | Fit prevalence | 19,698 | 28,752 | 40.66% | 33.33% | 19.27% | 1.0481 | 0.6543 | 15.72% |
| 20 | Regime prior | 19,698 | 28,752 | 40.66% | 33.33% | 19.27% | 1.0559 | 0.6607 | 16.88% |
| 20 | Persistence | 20,239 | 28,211 | 41.77% | 36.75% | 36.71% | 1.1831 | 0.7464 | 27.53% |
| 20 | Logistic regression | 20,227 | 28,223 | 41.75% | 35.32% | 32.02% | 1.0942 | 0.6768 | 16.88% |
| 20 | Random Forest | 20,214 | 28,236 | 41.72% | 36.31% | 24.88% | 1.1202 | 0.6895 | 17.97% |
| 20 | Extra Trees | 20,198 | 28,252 | 41.69% | 36.06% | 24.83% | 1.1059 | 0.6878 | 20.52% |
| 20 | XGBoost | 20,181 | 28,269 | 41.65% | 36.48% | 25.25% | 1.1316 | 0.6943 | 17.21% |
| 20 | LightGBM | 20,251 | 28,199 | 41.80% | 36.38% | 25.36% | 1.1427 | 0.6988 | 18.20% |
| 20 | CatBoost | 20,119 | 28,331 | 41.53% | 36.13% | 25.16% | 1.0992 | 0.6872 | 19.43% |
| 20 | Linear SVM | 20,196 | 28,254 | 41.68% | 36.24% | 24.77% | 1.0722 | 0.6743 | 19.04% |
| 20 | Ridge return | 19,698 | 28,752 | 40.66% | 33.33% | 19.27% | 1.0817 | 0.6737 | 16.31% |
| 20 | Equal-weight hybrid | 20,201 | 28,249 | 41.69% | 36.25% | 24.79% | 1.0811 | 0.6729 | 17.45% |
| 20 | OOF stack | 20,208 | 28,242 | 41.71% | 36.30% | 24.88% | 1.0717 | 0.6675 | 16.61% |
| 20 | Regime-adaptive hybrid | 20,182 | 28,268 | 41.66% | 36.19% | 24.73% | 1.0773 | 0.6707 | 16.83% |

<details><summary>BUY, SELL and HOLD precision, recall and F1</summary>

| Sessions | Model | Class | Precision | Recall | F1 | Observed |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | BUY | 39.43% | 100.00% | 56.56% | 19,870 |
| 1 | Fit prevalence | SELL | — | 0.00% | 0.00% | 22,211 |
| 1 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 8,307 |
| 1 | Regime prior | BUY | 39.40% | 54.81% | 45.85% | 19,870 |
| 1 | Regime prior | SELL | 42.19% | 43.21% | 42.69% | 22,211 |
| 1 | Regime prior | HOLD | — | 0.00% | 0.00% | 8,307 |
| 1 | Persistence | BUY | 42.15% | 42.19% | 42.17% | 19,870 |
| 1 | Persistence | SELL | 47.07% | 47.02% | 47.04% | 22,211 |
| 1 | Persistence | HOLD | 29.69% | 29.70% | 29.69% | 8,307 |
| 1 | Logistic regression | BUY | 41.47% | 65.67% | 50.84% | 19,870 |
| 1 | Logistic regression | SELL | 44.60% | 36.10% | 39.90% | 22,211 |
| 1 | Logistic regression | HOLD | 78.27% | 8.93% | 16.03% | 8,307 |
| 1 | Random Forest | BUY | 41.39% | 65.22% | 50.64% | 19,870 |
| 1 | Random Forest | SELL | 47.85% | 38.31% | 42.55% | 22,211 |
| 1 | Random Forest | HOLD | 76.91% | 11.99% | 20.75% | 8,307 |
| 1 | Extra Trees | BUY | 41.39% | 67.59% | 51.34% | 19,870 |
| 1 | Extra Trees | SELL | 46.01% | 34.98% | 39.74% | 22,211 |
| 1 | Extra Trees | HOLD | 85.09% | 10.79% | 19.15% | 8,307 |
| 1 | XGBoost | BUY | 40.69% | 64.07% | 49.77% | 19,870 |
| 1 | XGBoost | SELL | 45.63% | 36.81% | 40.75% | 22,211 |
| 1 | XGBoost | HOLD | 78.54% | 11.23% | 19.65% | 8,307 |
| 1 | LightGBM | BUY | 41.17% | 66.67% | 50.91% | 19,870 |
| 1 | LightGBM | SELL | 46.22% | 35.27% | 40.01% | 22,211 |
| 1 | LightGBM | HOLD | 76.98% | 11.71% | 20.33% | 8,307 |
| 1 | CatBoost | BUY | 41.72% | 64.25% | 50.59% | 19,870 |
| 1 | CatBoost | SELL | 47.74% | 39.84% | 43.43% | 22,211 |
| 1 | CatBoost | HOLD | 75.36% | 11.38% | 19.77% | 8,307 |
| 1 | Linear SVM | BUY | 41.61% | 64.41% | 50.56% | 19,870 |
| 1 | Linear SVM | SELL | 45.05% | 37.99% | 41.22% | 22,211 |
| 1 | Linear SVM | HOLD | 78.99% | 8.51% | 15.37% | 8,307 |
| 1 | Ridge return | BUY | 39.06% | 88.71% | 54.24% | 19,870 |
| 1 | Ridge return | SELL | 43.86% | 10.22% | 16.57% | 22,211 |
| 1 | Ridge return | HOLD | 23.53% | 0.24% | 0.48% | 8,307 |
| 1 | Equal-weight hybrid | BUY | 41.02% | 71.66% | 52.17% | 19,870 |
| 1 | Equal-weight hybrid | SELL | 46.16% | 30.51% | 36.74% | 22,211 |
| 1 | Equal-weight hybrid | HOLD | 87.81% | 10.58% | 18.89% | 8,307 |
| 1 | OOF stack | BUY | 41.01% | 69.34% | 51.54% | 19,870 |
| 1 | OOF stack | SELL | 46.08% | 32.64% | 38.21% | 22,211 |
| 1 | OOF stack | HOLD | 85.35% | 10.87% | 19.28% | 8,307 |
| 1 | Regime-adaptive hybrid | BUY | 41.11% | 69.84% | 51.76% | 19,870 |
| 1 | Regime-adaptive hybrid | SELL | 46.28% | 32.46% | 38.16% | 22,211 |
| 1 | Regime-adaptive hybrid | HOLD | 85.17% | 10.86% | 19.26% | 8,307 |
| 5 | Fit prevalence | BUY | 40.41% | 100.00% | 57.56% | 20,195 |
| 5 | Fit prevalence | SELL | — | 0.00% | 0.00% | 22,541 |
| 5 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 7,244 |
| 5 | Regime prior | BUY | 40.41% | 100.00% | 57.56% | 20,195 |
| 5 | Regime prior | SELL | — | 0.00% | 0.00% | 22,541 |
| 5 | Regime prior | HOLD | — | 0.00% | 0.00% | 7,244 |
| 5 | Persistence | BUY | 40.40% | 40.80% | 40.60% | 20,195 |
| 5 | Persistence | SELL | 46.02% | 45.61% | 45.82% | 22,541 |
| 5 | Persistence | HOLD | 25.89% | 25.90% | 25.89% | 7,244 |
| 5 | Logistic regression | BUY | 41.08% | 98.08% | 57.91% | 20,195 |
| 5 | Logistic regression | SELL | 43.11% | 1.21% | 2.35% | 22,541 |
| 5 | Logistic regression | HOLD | 60.25% | 9.41% | 16.28% | 7,244 |
| 5 | Random Forest | BUY | 41.04% | 90.77% | 56.53% | 20,195 |
| 5 | Random Forest | SELL | 50.42% | 9.87% | 16.50% | 22,541 |
| 5 | Random Forest | HOLD | 82.28% | 10.26% | 18.24% | 7,244 |
| 5 | Extra Trees | BUY | 41.42% | 88.58% | 56.45% | 20,195 |
| 5 | Extra Trees | SELL | 47.52% | 12.52% | 19.82% | 22,541 |
| 5 | Extra Trees | HOLD | 84.96% | 9.98% | 17.86% | 7,244 |
| 5 | XGBoost | BUY | 41.56% | 89.07% | 56.68% | 20,195 |
| 5 | XGBoost | SELL | 51.84% | 13.19% | 21.03% | 22,541 |
| 5 | XGBoost | HOLD | 80.54% | 10.74% | 18.95% | 7,244 |
| 5 | LightGBM | BUY | 41.67% | 82.82% | 55.44% | 20,195 |
| 5 | LightGBM | SELL | 51.22% | 20.29% | 29.07% | 22,541 |
| 5 | LightGBM | HOLD | 83.99% | 10.57% | 18.78% | 7,244 |
| 5 | CatBoost | BUY | 40.90% | 87.66% | 55.78% | 20,195 |
| 5 | CatBoost | SELL | 44.77% | 11.53% | 18.34% | 22,541 |
| 5 | CatBoost | HOLD | 83.13% | 10.27% | 18.28% | 7,244 |
| 5 | Linear SVM | BUY | 40.94% | 99.58% | 58.02% | 20,195 |
| 5 | Linear SVM | SELL | 50.49% | 0.46% | 0.91% | 22,541 |
| 5 | Linear SVM | HOLD | 90.88% | 8.12% | 14.90% | 7,244 |
| 5 | Ridge return | BUY | 40.45% | 93.60% | 56.49% | 20,195 |
| 5 | Ridge return | SELL | 48.15% | 6.95% | 12.14% | 22,541 |
| 5 | Ridge return | HOLD | — | 0.00% | 0.00% | 7,244 |
| 5 | Equal-weight hybrid | BUY | 40.98% | 99.73% | 58.09% | 20,195 |
| 5 | Equal-weight hybrid | SELL | 40.00% | 0.01% | 0.02% | 22,541 |
| 5 | Equal-weight hybrid | HOLD | 87.38% | 9.94% | 17.85% | 7,244 |
| 5 | OOF stack | BUY | 40.97% | 97.35% | 57.67% | 20,195 |
| 5 | OOF stack | SELL | 46.71% | 2.33% | 4.44% | 22,541 |
| 5 | OOF stack | HOLD | 86.29% | 10.34% | 18.47% | 7,244 |
| 5 | Regime-adaptive hybrid | BUY | 40.81% | 95.42% | 57.17% | 20,195 |
| 5 | Regime-adaptive hybrid | SELL | 43.27% | 3.68% | 6.78% | 22,541 |
| 5 | Regime-adaptive hybrid | HOLD | 86.33% | 10.02% | 17.96% | 7,244 |
| 20 | Fit prevalence | BUY | 40.66% | 100.00% | 57.81% | 19,698 |
| 20 | Fit prevalence | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 5,854 |
| 20 | Regime prior | BUY | 40.66% | 100.00% | 57.81% | 19,698 |
| 20 | Regime prior | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Regime prior | HOLD | — | 0.00% | 0.00% | 5,854 |
| 20 | Persistence | BUY | 40.50% | 41.07% | 40.78% | 19,698 |
| 20 | Persistence | SELL | 48.43% | 47.52% | 47.97% | 22,898 |
| 20 | Persistence | HOLD | 21.12% | 21.66% | 21.39% | 5,854 |
| 20 | Logistic regression | BUY | 40.42% | 78.05% | 53.26% | 19,698 |
| 20 | Logistic regression | SELL | 44.08% | 18.89% | 26.45% | 22,898 |
| 20 | Logistic regression | HOLD | 87.13% | 9.02% | 16.35% | 5,854 |
| 20 | Random Forest | BUY | 41.13% | 99.95% | 58.27% | 19,698 |
| 20 | Random Forest | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Random Forest | HOLD | 91.00% | 8.99% | 16.36% | 5,854 |
| 20 | Extra Trees | BUY | 41.10% | 99.33% | 58.14% | 19,698 |
| 20 | Extra Trees | SELL | 46.39% | 0.67% | 1.33% | 22,898 |
| 20 | Extra Trees | HOLD | 93.36% | 8.17% | 15.02% | 5,854 |
| 20 | XGBoost | BUY | 41.14% | 99.46% | 58.21% | 19,698 |
| 20 | XGBoost | SELL | 36.36% | 0.03% | 0.07% | 22,898 |
| 20 | XGBoost | HOLD | 71.76% | 9.94% | 17.46% | 5,854 |
| 20 | LightGBM | BUY | 41.15% | 99.32% | 58.19% | 19,698 |
| 20 | LightGBM | SELL | 51.74% | 0.65% | 1.29% | 22,898 |
| 20 | LightGBM | HOLD | 86.89% | 9.17% | 16.59% | 5,854 |
| 20 | CatBoost | BUY | 41.02% | 98.75% | 57.96% | 19,698 |
| 20 | CatBoost | SELL | 34.24% | 0.61% | 1.19% | 22,898 |
| 20 | CatBoost | HOLD | 84.64% | 9.04% | 16.33% | 5,854 |
| 20 | Linear SVM | BUY | 41.08% | 99.91% | 58.22% | 19,698 |
| 20 | Linear SVM | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Linear SVM | HOLD | 94.84% | 8.80% | 16.10% | 5,854 |
| 20 | Ridge return | BUY | 40.66% | 100.00% | 57.81% | 19,698 |
| 20 | Ridge return | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Ridge return | HOLD | — | 0.00% | 0.00% | 5,854 |
| 20 | Equal-weight hybrid | BUY | 41.11% | 99.93% | 58.25% | 19,698 |
| 20 | Equal-weight hybrid | SELL | — | 0.00% | 0.00% | 22,898 |
| 20 | Equal-weight hybrid | HOLD | 91.83% | 8.83% | 16.11% | 5,854 |
| 20 | OOF stack | BUY | 41.11% | 99.91% | 58.25% | 19,698 |
| 20 | OOF stack | SELL | 25.00% | 0.00% | 0.01% | 22,898 |
| 20 | OOF stack | HOLD | 92.44% | 8.99% | 16.38% | 5,854 |
| 20 | Regime-adaptive hybrid | BUY | 41.08% | 99.83% | 58.21% | 19,698 |
| 20 | Regime-adaptive hybrid | SELL | 25.93% | 0.03% | 0.06% | 22,898 |
| 20 | Regime-adaptive hybrid | HOLD | 92.22% | 8.71% | 15.92% | 5,854 |

</details>

## Confidence thresholds

Confidence is the largest calibrated class probability. Each row reports realized accuracy of that selected subset. Zero accepted decisions produce an undefined accuracy. Candidate release additionally requires a class margin and data-quality check. Any isolated small-subset high score is a conditional observation.

| Sessions | Frozen model | Confidence cut | Accepted | Correct | Incorrect | Coverage | Conditional accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Regime-adaptive hybrid | 60.00% | 1,655 | 1,029 | 626 | 3.28% | 62.18% |
| 1 | Regime-adaptive hybrid | 70.00% | 202 | 191 | 11 | 0.40% | 94.55% |
| 1 | Regime-adaptive hybrid | 80.00% | 92 | 89 | 3 | 0.18% | 96.74% |
| 1 | Regime-adaptive hybrid | 90.00% | 16 | 16 | 0 | 0.03% | 100.00% |
| 5 | Regime-adaptive hybrid | 60.00% | 242 | 165 | 77 | 0.48% | 68.18% |
| 5 | Regime-adaptive hybrid | 70.00% | 86 | 68 | 18 | 0.17% | 79.07% |
| 5 | Regime-adaptive hybrid | 80.00% | 48 | 39 | 9 | 0.10% | 81.25% |
| 5 | Regime-adaptive hybrid | 90.00% | 2 | 2 | 0 | 0.00% | 100.00% |
| 20 | Regime-adaptive hybrid | 60.00% | 16,748 | 7,011 | 9,737 | 34.57% | 41.86% |
| 20 | Regime-adaptive hybrid | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime-adaptive hybrid | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime-adaptive hybrid | 90.00% | 0 | 0 | 0 | 0.00% | — |

<details><summary>Threshold tests for all candidate families and baselines</summary>

| Sessions | Model | Confidence cut | Accepted | Correct | Incorrect | Coverage | Conditional accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Fit prevalence | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Fit prevalence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Fit prevalence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Regime prior | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Regime prior | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Regime prior | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Regime prior | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Persistence | 60.00% | 42,076 | 18,827 | 23,249 | 83.50% | 44.75% |
| 1 | Persistence | 70.00% | 19,887 | 8,383 | 11,504 | 39.47% | 42.15% |
| 1 | Persistence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Persistence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Logistic regression | 60.00% | 558 | 321 | 237 | 1.11% | 57.53% |
| 1 | Logistic regression | 70.00% | 80 | 50 | 30 | 0.16% | 62.50% |
| 1 | Logistic regression | 80.00% | 15 | 9 | 6 | 0.03% | 60.00% |
| 1 | Logistic regression | 90.00% | 3 | 3 | 0 | 0.01% | 100.00% |
| 1 | Random Forest | 60.00% | 538 | 392 | 146 | 1.07% | 72.86% |
| 1 | Random Forest | 70.00% | 415 | 330 | 85 | 0.82% | 79.52% |
| 1 | Random Forest | 80.00% | 286 | 259 | 27 | 0.57% | 90.56% |
| 1 | Random Forest | 90.00% | 96 | 92 | 4 | 0.19% | 95.83% |
| 1 | Extra Trees | 60.00% | 3,438 | 1,918 | 1,520 | 6.82% | 55.79% |
| 1 | Extra Trees | 70.00% | 787 | 558 | 229 | 1.56% | 70.90% |
| 1 | Extra Trees | 80.00% | 260 | 218 | 42 | 0.52% | 83.85% |
| 1 | Extra Trees | 90.00% | 64 | 61 | 3 | 0.13% | 95.31% |
| 1 | XGBoost | 60.00% | 6,116 | 3,034 | 3,082 | 12.14% | 49.61% |
| 1 | XGBoost | 70.00% | 1,682 | 1,029 | 653 | 3.34% | 61.18% |
| 1 | XGBoost | 80.00% | 277 | 254 | 23 | 0.55% | 91.70% |
| 1 | XGBoost | 90.00% | 155 | 141 | 14 | 0.31% | 90.97% |
| 1 | LightGBM | 60.00% | 4,233 | 2,188 | 2,045 | 8.40% | 51.69% |
| 1 | LightGBM | 70.00% | 623 | 485 | 138 | 1.24% | 77.85% |
| 1 | LightGBM | 80.00% | 279 | 261 | 18 | 0.55% | 93.55% |
| 1 | LightGBM | 90.00% | 146 | 136 | 10 | 0.29% | 93.15% |
| 1 | CatBoost | 60.00% | 3,287 | 1,737 | 1,550 | 6.52% | 52.84% |
| 1 | CatBoost | 70.00% | 479 | 353 | 126 | 0.95% | 73.70% |
| 1 | CatBoost | 80.00% | 129 | 122 | 7 | 0.26% | 94.57% |
| 1 | CatBoost | 90.00% | 75 | 73 | 2 | 0.15% | 97.33% |
| 1 | Linear SVM | 60.00% | 424 | 216 | 208 | 0.84% | 50.94% |
| 1 | Linear SVM | 70.00% | 25 | 12 | 13 | 0.05% | 48.00% |
| 1 | Linear SVM | 80.00% | 2 | 0 | 2 | 0.00% | 0.00% |
| 1 | Linear SVM | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Ridge return | 60.00% | 7 | 0 | 7 | 0.01% | 0.00% |
| 1 | Ridge return | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Ridge return | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Ridge return | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | Equal-weight hybrid | 60.00% | 759 | 538 | 221 | 1.51% | 70.88% |
| 1 | Equal-weight hybrid | 70.00% | 90 | 87 | 3 | 0.18% | 96.67% |
| 1 | Equal-weight hybrid | 80.00% | 14 | 14 | 0 | 0.03% | 100.00% |
| 1 | Equal-weight hybrid | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 1 | OOF stack | 60.00% | 2,485 | 1,477 | 1,008 | 4.93% | 59.44% |
| 1 | OOF stack | 70.00% | 227 | 210 | 17 | 0.45% | 92.51% |
| 1 | OOF stack | 80.00% | 92 | 88 | 4 | 0.18% | 95.65% |
| 1 | OOF stack | 90.00% | 14 | 14 | 0 | 0.03% | 100.00% |
| 1 | Regime-adaptive hybrid | 60.00% | 1,655 | 1,029 | 626 | 3.28% | 62.18% |
| 1 | Regime-adaptive hybrid | 70.00% | 202 | 191 | 11 | 0.40% | 94.55% |
| 1 | Regime-adaptive hybrid | 80.00% | 92 | 89 | 3 | 0.18% | 96.74% |
| 1 | Regime-adaptive hybrid | 90.00% | 16 | 16 | 0 | 0.03% | 100.00% |
| 5 | Fit prevalence | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Fit prevalence | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Fit prevalence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Fit prevalence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Regime prior | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Regime prior | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Regime prior | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Regime prior | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Persistence | 60.00% | 42,724 | 18,519 | 24,205 | 85.48% | 43.35% |
| 5 | Persistence | 70.00% | 20,393 | 8,239 | 12,154 | 40.80% | 40.40% |
| 5 | Persistence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Persistence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Logistic regression | 60.00% | 1,577 | 754 | 823 | 3.16% | 47.81% |
| 5 | Logistic regression | 70.00% | 49 | 35 | 14 | 0.10% | 71.43% |
| 5 | Logistic regression | 80.00% | 20 | 15 | 5 | 0.04% | 75.00% |
| 5 | Logistic regression | 90.00% | 1 | 1 | 0 | 0.00% | 100.00% |
| 5 | Random Forest | 60.00% | 126 | 85 | 41 | 0.25% | 67.46% |
| 5 | Random Forest | 70.00% | 96 | 68 | 28 | 0.19% | 70.83% |
| 5 | Random Forest | 80.00% | 93 | 68 | 25 | 0.19% | 73.12% |
| 5 | Random Forest | 90.00% | 88 | 66 | 22 | 0.18% | 75.00% |
| 5 | Extra Trees | 60.00% | 11,641 | 4,669 | 6,972 | 23.29% | 40.11% |
| 5 | Extra Trees | 70.00% | 4,286 | 1,732 | 2,554 | 8.58% | 40.41% |
| 5 | Extra Trees | 80.00% | 1,233 | 557 | 676 | 2.47% | 45.17% |
| 5 | Extra Trees | 90.00% | 4 | 0 | 4 | 0.01% | 0.00% |
| 5 | XGBoost | 60.00% | 2,597 | 1,204 | 1,393 | 5.20% | 46.36% |
| 5 | XGBoost | 70.00% | 191 | 143 | 48 | 0.38% | 74.87% |
| 5 | XGBoost | 80.00% | 170 | 127 | 43 | 0.34% | 74.71% |
| 5 | XGBoost | 90.00% | 104 | 72 | 32 | 0.21% | 69.23% |
| 5 | LightGBM | 60.00% | 1,189 | 624 | 565 | 2.38% | 52.48% |
| 5 | LightGBM | 70.00% | 180 | 136 | 44 | 0.36% | 75.56% |
| 5 | LightGBM | 80.00% | 143 | 105 | 38 | 0.29% | 73.43% |
| 5 | LightGBM | 90.00% | 93 | 68 | 25 | 0.19% | 73.12% |
| 5 | CatBoost | 60.00% | 8,246 | 3,582 | 4,664 | 16.50% | 43.44% |
| 5 | CatBoost | 70.00% | 947 | 469 | 478 | 1.89% | 49.52% |
| 5 | CatBoost | 80.00% | 72 | 59 | 13 | 0.14% | 81.94% |
| 5 | CatBoost | 90.00% | 46 | 37 | 9 | 0.09% | 80.43% |
| 5 | Linear SVM | 60.00% | 4,931 | 2,169 | 2,762 | 9.87% | 43.99% |
| 5 | Linear SVM | 70.00% | 185 | 70 | 115 | 0.37% | 37.84% |
| 5 | Linear SVM | 80.00% | 3 | 0 | 3 | 0.01% | 0.00% |
| 5 | Linear SVM | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Ridge return | 60.00% | 1,655 | 516 | 1,139 | 3.31% | 31.18% |
| 5 | Ridge return | 70.00% | 20 | 1 | 19 | 0.04% | 5.00% |
| 5 | Ridge return | 80.00% | 4 | 0 | 4 | 0.01% | 0.00% |
| 5 | Ridge return | 90.00% | 2 | 0 | 2 | 0.00% | 0.00% |
| 5 | Equal-weight hybrid | 60.00% | 1,131 | 494 | 637 | 2.26% | 43.68% |
| 5 | Equal-weight hybrid | 70.00% | 26 | 24 | 2 | 0.05% | 92.31% |
| 5 | Equal-weight hybrid | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | Equal-weight hybrid | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 5 | OOF stack | 60.00% | 644 | 334 | 310 | 1.29% | 51.86% |
| 5 | OOF stack | 70.00% | 83 | 64 | 19 | 0.17% | 77.11% |
| 5 | OOF stack | 80.00% | 40 | 34 | 6 | 0.08% | 85.00% |
| 5 | OOF stack | 90.00% | 1 | 1 | 0 | 0.00% | 100.00% |
| 5 | Regime-adaptive hybrid | 60.00% | 242 | 165 | 77 | 0.48% | 68.18% |
| 5 | Regime-adaptive hybrid | 70.00% | 86 | 68 | 18 | 0.17% | 79.07% |
| 5 | Regime-adaptive hybrid | 80.00% | 48 | 39 | 9 | 0.10% | 81.25% |
| 5 | Regime-adaptive hybrid | 90.00% | 2 | 2 | 0 | 0.00% | 100.00% |
| 20 | Fit prevalence | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Fit prevalence | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Fit prevalence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Fit prevalence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime prior | 60.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime prior | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime prior | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime prior | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Persistence | 60.00% | 42,420 | 18,964 | 23,456 | 87.55% | 44.71% |
| 20 | Persistence | 70.00% | 19,963 | 8,089 | 11,874 | 41.20% | 40.52% |
| 20 | Persistence | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Persistence | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Logistic regression | 60.00% | 23,344 | 9,442 | 13,902 | 48.18% | 40.45% |
| 20 | Logistic regression | 70.00% | 2,350 | 971 | 1,379 | 4.85% | 41.32% |
| 20 | Logistic regression | 80.00% | 1,032 | 443 | 589 | 2.13% | 42.93% |
| 20 | Logistic regression | 90.00% | 76 | 13 | 63 | 0.16% | 17.11% |
| 20 | Random Forest | 60.00% | 9,960 | 4,985 | 4,975 | 20.56% | 50.05% |
| 20 | Random Forest | 70.00% | 42 | 21 | 21 | 0.09% | 50.00% |
| 20 | Random Forest | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Random Forest | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Extra Trees | 60.00% | 30,514 | 14,312 | 16,202 | 62.98% | 46.90% |
| 20 | Extra Trees | 70.00% | 2,220 | 1,185 | 1,035 | 4.58% | 53.38% |
| 20 | Extra Trees | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Extra Trees | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | XGBoost | 60.00% | 17,059 | 5,453 | 11,606 | 35.21% | 31.97% |
| 20 | XGBoost | 70.00% | 103 | 53 | 50 | 0.21% | 51.46% |
| 20 | XGBoost | 80.00% | 53 | 25 | 28 | 0.11% | 47.17% |
| 20 | XGBoost | 90.00% | 3 | 0 | 3 | 0.01% | 0.00% |
| 20 | LightGBM | 60.00% | 22,161 | 7,681 | 14,480 | 45.74% | 34.66% |
| 20 | LightGBM | 70.00% | 75 | 46 | 29 | 0.15% | 61.33% |
| 20 | LightGBM | 80.00% | 44 | 28 | 16 | 0.09% | 63.64% |
| 20 | LightGBM | 90.00% | 5 | 4 | 1 | 0.01% | 80.00% |
| 20 | CatBoost | 60.00% | 30,162 | 12,668 | 17,494 | 62.25% | 42.00% |
| 20 | CatBoost | 70.00% | 8 | 5 | 3 | 0.02% | 62.50% |
| 20 | CatBoost | 80.00% | 3 | 3 | 0 | 0.01% | 100.00% |
| 20 | CatBoost | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Linear SVM | 60.00% | 27,637 | 11,745 | 15,892 | 57.04% | 42.50% |
| 20 | Linear SVM | 70.00% | 922 | 481 | 441 | 1.90% | 52.17% |
| 20 | Linear SVM | 80.00% | 5 | 3 | 2 | 0.01% | 60.00% |
| 20 | Linear SVM | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Ridge return | 60.00% | 2,769 | 675 | 2,094 | 5.72% | 24.38% |
| 20 | Ridge return | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Ridge return | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Ridge return | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Equal-weight hybrid | 60.00% | 17,156 | 7,475 | 9,681 | 35.41% | 43.57% |
| 20 | Equal-weight hybrid | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Equal-weight hybrid | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Equal-weight hybrid | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | OOF stack | 60.00% | 16,315 | 6,548 | 9,767 | 33.67% | 40.13% |
| 20 | OOF stack | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | OOF stack | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | OOF stack | 90.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime-adaptive hybrid | 60.00% | 16,748 | 7,011 | 9,737 | 34.57% | 41.86% |
| 20 | Regime-adaptive hybrid | 70.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime-adaptive hybrid | 80.00% | 0 | 0 | 0 | 0.00% | — |
| 20 | Regime-adaptive hybrid | 90.00% | 0 | 0 | 0 | 0.00% | — |

</details>

## Tuning, ablation and interpretation

Optuna evaluates exactly two settings per estimator per nested search, with no test feedback. Final model selection uses development log loss. The raw stacked scores are development diagnostics because the outer predictions also train the ensemble weights. Regime-specific weights shrink toward global weights. Linear SVM was chosen for CPU tractability. Neural sequence and transformer training were deferred given the effective sample, fresh cohort constraints and local compute budget.

| Sessions | Family | Frozen setting | Final tuning fold means |
| --- | --- | --- | --- |
| 1 | Logistic regression | 0.5 | 0.05=1.03511, 0.5=1.03493 |
| 1 | Random Forest | 4 | 4=1.02716, 7=1.02870 |
| 1 | Extra Trees | 8 | 5=1.02969, 8=1.02565 |
| 1 | XGBoost | 5 | 3=1.02477, 5=1.02421 |
| 1 | LightGBM | 15 | 7=1.02412, 15=1.02254 |
| 1 | CatBoost | 4 | 4=1.02343, 6=1.02357 |
| 1 | Linear SVM | 0.1 | 0.01=1.03729, 0.1=1.03670 |
| 1 | Ridge return | 300 | 30=1.05286, 300=1.05266 |
| 5 | Logistic regression | 0.05 | 0.05=1.02118, 0.5=1.02171 |
| 5 | Random Forest | 7 | 4=1.01797, 7=1.01254 |
| 5 | Extra Trees | 8 | 5=1.03014, 8=1.02485 |
| 5 | XGBoost | 5 | 3=1.01509, 5=1.00869 |
| 5 | LightGBM | 15 | 7=1.01104, 15=1.00925 |
| 5 | CatBoost | 6 | 4=1.01252, 6=1.00646 |
| 5 | Linear SVM | 0.01 | 0.01=1.02447, 0.1=1.02464 |
| 5 | Ridge return | 300 | 30=1.03500, 300=1.03442 |
| 20 | Logistic regression | 0.5 | 0.05=0.96420, 0.5=0.96377 |
| 20 | Random Forest | 7 | 4=0.98212, 7=0.95646 |
| 20 | Extra Trees | 8 | 5=1.10764, 8=1.03084 |
| 20 | XGBoost | 5 | 3=0.97640, 5=0.97198 |
| 20 | LightGBM | 15 | 7=0.98902, 15=0.95780 |
| 20 | CatBoost | 4 | 4=0.97906, 6=0.98053 |
| 20 | Linear SVM | 0.01 | 0.01=0.96187, 0.1=0.96234 |
| 20 | Ridge return | 30 | 30=0.98299, 300=0.98338 |

| Sessions | Development ablation or label | Accuracy | Same-label prevalence | Log loss | Class counts |
| --- | --- | --- | --- | --- | --- |
| 1 | full | 43.03% | 40.48% | 1.0281 | 10,072/4,627/9,997 |
| 1 | reduced | 41.42% | 40.48% | 1.0348 | 10,072/4,627/9,997 |
| 1 | wide | 38.56% | 33.79% | 1.0810 | 8,219/8,132/8,345 |
| 1 | volatility | 69.23% | 69.21% | 0.8292 | 3,435/17,093/4,168 |
| 5 | full | 46.49% | 44.92% | 1.0251 | 9,389/3,988/10,911 |
| 5 | reduced | 43.97% | 44.92% | 1.0357 | 9,389/3,988/10,911 |
| 5 | wide | 38.68% | 38.03% | 1.0981 | 7,687/7,364/9,237 |
| 5 | volatility | 66.02% | 66.00% | 0.8658 | 3,407/16,031/4,850 |
| 20 | full | 51.18% | 51.84% | 1.0097 | 7,713/3,248/11,797 |
| 20 | reduced | 51.22% | 51.84% | 1.0366 | 7,713/3,248/11,797 |
| 20 | wide | 44.27% | 45.26% | 1.0921 | 6,398/6,059/10,301 |
| 20 | volatility | 61.60% | 62.65% | 0.9140 | 2,775/14,258/5,725 |

Reduced removes Fibonacci distances, selected texture features and additional benchmark columns. Wider and ATR-dependent thresholds were scored only in development against their own class prevalence. Their accuracy is not comparable across label definitions. TreeSHAP values below are development sample mean absolute XGBoost contributions across classes, not causal effects.

| Sessions | Feature | Mean absolute contribution |
| --- | --- | --- |
| 1 | volatility_20 | 0.0412 |
| 1 | high_low_range | 0.0372 |
| 1 | nifty_1 | 0.0334 |
| 1 | index_NIFTYMETAL | 0.0315 |
| 1 | atr_14 | 0.0306 |
| 1 | index_NIFTYPHARMA | 0.0218 |
| 1 | index_NIFTYBANK | 0.0204 |
| 1 | nifty_60 | 0.0191 |
| 5 | index_NIFTYMETAL | 0.0784 |
| 5 | atr_14 | 0.0533 |
| 5 | volatility_20 | 0.0532 |
| 5 | index_NIFTYBANK | 0.0486 |
| 5 | index_NIFTYENERGY | 0.0431 |
| 5 | index_NIFTYFMCG | 0.0351 |
| 5 | nifty_60 | 0.0329 |
| 5 | index_NIFTYIT | 0.0298 |
| 20 | index_NIFTYMETAL | 0.1098 |
| 20 | nifty_volatility | 0.1006 |
| 20 | volatility_20 | 0.0772 |
| 20 | index_NIFTYBANK | 0.0650 |
| 20 | volatility_60 | 0.0314 |
| 20 | low_vol | 0.0270 |
| 20 | index_NIFTYENERGY | 0.0267 |
| 20 | index_NIFTYPHARMA | 0.0237 |

Market regimes combine trailing Nifty trend, trailing higher/lower volatility, strong momentum and correction windows. Groups overlap for trend and volatility.

| Sessions | Frozen model | Market condition | Scored | Accuracy |
| --- | --- | --- | --- | --- |
| 1 | Regime-adaptive hybrid | Bearish | 19,074 | 43.41% |
| 1 | Regime-adaptive hybrid | Sideways | 8,568 | 42.11% |
| 1 | Regime-adaptive hybrid | Bullish | 22,746 | 44.40% |
| 1 | Regime-adaptive hybrid | high_vol | 21,420 | 44.15% |
| 1 | Regime-adaptive hybrid | low_vol | 10,506 | 42.40% |
| 1 | Regime-adaptive hybrid | strong_momentum | 20,808 | 44.06% |
| 1 | Regime-adaptive hybrid | correction | 22,236 | 43.88% |
| 5 | Regime-adaptive hybrid | Bearish | 19,074 | 39.46% |
| 5 | Regime-adaptive hybrid | Sideways | 8,568 | 43.31% |
| 5 | Regime-adaptive hybrid | Bullish | 22,338 | 42.93% |
| 5 | Regime-adaptive hybrid | high_vol | 21,420 | 43.64% |
| 5 | Regime-adaptive hybrid | low_vol | 10,506 | 37.81% |
| 5 | Regime-adaptive hybrid | strong_momentum | 20,706 | 40.79% |
| 5 | Regime-adaptive hybrid | correction | 21,828 | 41.64% |
| 20 | Regime-adaptive hybrid | Bearish | 18,462 | 42.20% |
| 20 | Regime-adaptive hybrid | Sideways | 8,364 | 45.15% |
| 20 | Regime-adaptive hybrid | Bullish | 21,624 | 39.84% |
| 20 | Regime-adaptive hybrid | high_vol | 20,706 | 51.85% |
| 20 | Regime-adaptive hybrid | low_vol | 10,506 | 28.38% |
| 20 | Regime-adaptive hybrid | strong_momentum | 19,890 | 43.68% |
| 20 | Regime-adaptive hybrid | correction | 20,298 | 41.08% |

## Costed virtual trading

The Nifty 50 price-only full-investment benchmark returned -26.16%; cash returned 0%. Algorithmic tables compare against the same statistical model policies and a diagnostic ungated version. All use the same position/stop limits. The fee scenario accounts for assumed brokerage, STT, stamp duty, exchange and depository fees, GST, and base slippage. Stress doubles slippage plus a one-session extra order delay. Trading estimates from adjusted bars are scenarios with incomplete historical tariff, depth and dividend coverage.

| Sessions | Model | Trades | Win rate | Net return | Sharpe | Sortino | Drawdown | Profit factor | Stress | Ungated net return |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.69% |
| 1 | Regime prior | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.07% |
| 1 | Persistence | 1,468 | 33.72% | -1.85% | -4.7944 | -6.1593 | 1.85% | 0.5853 | -2.57% | -1.85% |
| 1 | Logistic regression | 213 | 23.00% | -0.43% | -1.7238 | -2.4564 | 0.45% | 0.6367 | -0.50% | -2.54% |
| 1 | Random Forest | 15 | 13.33% | -0.10% | -1.6263 | -1.6195 | 0.10% | 0.0731 | -0.07% | -1.81% |
| 1 | Extra Trees | 257 | 37.35% | -0.20% | -0.8088 | -1.1860 | 0.40% | 0.8174 | -0.32% | -1.50% |
| 1 | XGBoost | 321 | 29.28% | -0.68% | -2.2412 | -3.0543 | 0.74% | 0.5837 | -0.51% | -2.16% |
| 1 | LightGBM | 323 | 30.34% | -0.63% | -2.2672 | -2.9434 | 0.68% | 0.6020 | -0.93% | -2.23% |
| 1 | CatBoost | 184 | 36.41% | 0.09% | 0.3373 | 0.6638 | 0.21% | 1.1260 | -0.19% | -1.42% |
| 1 | Linear SVM | 191 | 21.99% | -0.44% | -1.9429 | -2.5738 | 0.46% | 0.5915 | -0.45% | -2.55% |
| 1 | Ridge return | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.86% |
| 1 | Equal-weight hybrid | 98 | 30.61% | -0.04% | -0.1842 | -0.3093 | 0.17% | 0.9274 | -0.07% | -2.11% |
| 1 | OOF stack | 176 | 30.11% | -0.24% | -0.9559 | -1.4051 | 0.37% | 0.7379 | -0.29% | -2.00% |
| 1 | Regime-adaptive hybrid | 171 | 30.41% | -0.17% | -0.7153 | -1.1322 | 0.33% | 0.7982 | -0.23% | -1.96% |
| 5 | Fit prevalence | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.47% |
| 5 | Regime prior | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.47% |
| 5 | Persistence | 788 | 23.35% | -2.33% | -3.9336 | -4.6920 | 2.34% | 0.5002 | -2.82% | -2.33% |
| 5 | Logistic regression | 290 | 12.07% | -0.92% | -1.3628 | -1.8164 | 0.99% | 0.5831 | -0.81% | -2.23% |
| 5 | Random Forest | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -2.87% |
| 5 | Extra Trees | 399 | 18.30% | -1.09% | -2.0583 | -2.5683 | 1.18% | 0.5794 | -1.31% | -2.27% |
| 5 | XGBoost | 108 | 14.81% | -0.33% | -1.4249 | -1.7771 | 0.39% | 0.5110 | -0.29% | -1.57% |
| 5 | LightGBM | 87 | 16.09% | -0.16% | -0.6223 | -0.8855 | 0.23% | 0.7102 | -0.17% | -1.76% |
| 5 | CatBoost | 436 | 17.43% | -1.11% | -2.0784 | -2.7018 | 1.34% | 0.6118 | -1.35% | -2.40% |
| 5 | Linear SVM | 542 | 14.76% | -1.51% | -1.7624 | -2.4189 | 1.52% | 0.6199 | -1.95% | -2.49% |
| 5 | Ridge return | 179 | 20.11% | -0.43% | -1.1282 | -1.5237 | 0.53% | 0.6079 | -0.55% | -3.09% |
| 5 | Equal-weight hybrid | 78 | 15.38% | -0.21% | -0.5996 | -0.7717 | 0.37% | 0.6693 | -0.16% | -3.03% |
| 5 | OOF stack | 84 | 10.71% | -0.28% | -0.9614 | -1.2980 | 0.35% | 0.5458 | -0.20% | -2.72% |
| 5 | Regime-adaptive hybrid | 52 | 11.54% | -0.12% | -0.2588 | -0.3545 | 0.39% | 0.6809 | -0.08% | -2.24% |
| 20 | Fit prevalence | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.09% |
| 20 | Regime prior | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% | -1.09% |
| 20 | Persistence | 437 | 10.76% | -1.48% | -2.1451 | -2.7821 | 1.88% | 0.5369 | -1.90% | -1.48% |
| 20 | Logistic regression | 664 | 10.39% | -2.13% | -2.0662 | -2.5952 | 2.14% | 0.5717 | -2.07% | -2.26% |
| 20 | Random Forest | 435 | 13.56% | -0.67% | -1.1254 | -1.5794 | 1.02% | 0.7154 | -0.69% | -1.99% |
| 20 | Extra Trees | 744 | 11.29% | -2.65% | -2.2391 | -2.8772 | 2.65% | 0.5066 | -2.66% | -3.05% |
| 20 | XGBoost | 621 | 12.88% | -2.40% | -2.4890 | -2.9885 | 2.44% | 0.4776 | -2.61% | -1.84% |
| 20 | LightGBM | 731 | 12.59% | -2.24% | -2.3357 | -2.9565 | 2.36% | 0.5599 | -2.33% | -2.62% |
| 20 | CatBoost | 892 | 10.20% | -3.47% | -2.8900 | -3.6008 | 3.54% | 0.4633 | -3.58% | -4.03% |
| 20 | Linear SVM | 652 | 9.97% | -1.68% | -1.2640 | -1.7441 | 1.72% | 0.6765 | -1.88% | -1.68% |
| 20 | Ridge return | 198 | 11.11% | -0.40% | -0.7082 | -1.0009 | 0.58% | 0.6947 | -0.93% | -2.56% |
| 20 | Equal-weight hybrid | 644 | 15.22% | -1.51% | -1.2974 | -1.7264 | 1.68% | 0.6886 | -2.07% | -2.51% |
| 20 | OOF stack | 666 | 14.26% | -0.76% | -0.5731 | -0.7902 | 1.58% | 0.8494 | -1.79% | -2.08% |
| 20 | Regime-adaptive hybrid | 667 | 13.94% | -0.97% | -0.7826 | -1.0483 | 1.59% | 0.8116 | -1.61% | -2.16% |

## Publication and operational limits

| Criterion | 1 | 5 | 20 |
| --- | --- | --- | --- |
| credible accuracy gain | Fail | Fail | Fail |
| proper scores | Pass | Pass | Fail |
| coverage | Fail | Fail | Pass |
| net and stress positive | Fail | Fail | Fail |
| verified historical universe and adjustments | Fail | Fail | Fail |
| prospective validation | Fail | Fail | Fail |

The private research dashboard shows this measured snapshot, previous accuracy, target, thresholds, model comparison, feature attribution and rejected gates. Existing forward logging and drift checks remain active where configured. The monthly private worker from the prior phase and the gated champion/challenger registry are available. The advanced experiment runs as an external command and has no Vercel training endpoint. Automated advanced provider ingestion, recurrent advanced challenger fitting, and prospective independent execution are unverified. The tested registry can quarantine a champion and roll its private metadata back after persistent drift in qualified windows. It has no model-serving deployment hook.

Further research needs an authorized historical membership file including delisted securities and effective dates, a complete dated corporate-action and dividend ledger, calendared exchange sessions, release-vintage macro data, and licensed point-in-time company disclosures and news including publication and availability timestamps. Modern prospective shadow trading on an always-on private worker should precede model approval. Larger deep models need a separately budgeted compute runner and an independent modern holdout. No paid compute is necessary to reproduce this CPU experiment.

To reproduce locally, install the pinned research requirements, use the authorized token in the process environment, and run the advanced_market_archive and run_advanced_study scripts in development, tune, frozen holdout and final order. Keep private input and model artifacts outside Git. The exclusive receipt disallows a second score for the same manifest.

Frozen manifest SHA-256 e4fc5c81ba4259c2a5bd2dcc1cffb76cb8f29c8ad687e5928e8441ea69746013. Holdout snapshot SHA-256 1ab8a4df4f31d5e3912f4e35b4dd79c6e7b62314292d8bde4d3aa307eb791626.


Verification completed with 87 Pytest and 7 Vitest checks, Ruff, ESLint, TypeScript, and the optimized Next.js build.

## Independent CatBoost confidence replication

**14 December 2026 IST. The 94.57% result reproduced exactly on the original data and did not generalize to the independent cohort.** It was conditional on the frozen 80% confidence threshold and represented 129 of 50,388 scored predictions. All 129 were HOLD. A trailing-class persistence baseline matched all 122 correct decisions. No actionable signal qualified at that threshold on either historical test.

### Original result and chronology audit

Verified the original executable hashes and archived 2007–2008 inputs against the recorded one-time holdout receipt. The follow-up replay was a forensic check. It did not select model parameters, set a confidence rule or replace the published original results. The fit and calibration use the same historical CatBoost setting, input schema, fixed seed and calibrated probabilities.

| Partition fact | First feature date | Last feature date | Last label plus embargo |
| --- | --- | --- | --- |
| Final estimator fit | 2003-07-04 | 2006-06-28 | 2006-06-30 |
| Separate probability calibration | 2006-07-03 | 2006-12-27 | 2006-12-29 |
| Original independent date evaluation | 2007-01-01 | 2008-12-31 | Training and calibration were complete before this partition |

The model used only signal-close features, including same-date benchmark and cross-sectional information. Future returns and maturity columns were not model inputs. Current listings and historical adjustments still limit the old cohort. CatBoost was an exploratory family alongside other models, and the original 80% result was one of several inspected confidence bins. That test does not establish the reported selective accuracy for another population.

| Original confidence | Scored | Wrong | Coverage | Accuracy | 95% date-block interval | Prevalence | Regime prior | Persistence | Predicted SELL/HOLD/BUY |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 80.00% | 129 | 7 | 0.26% | 94.57% | 89.69% to 98.09% | 3.10% | 1.55% | 94.57% | 0/129/0 |
| 90.00% | 75 | 2 | 0.15% | 97.33% | 90.48% to 100.00% | 1.33% | 1.33% | 97.33% | 0/75/0 |

At 80%, BAJFINANCE supplied 125 accepted rows and TRIDENT supplied four. All 129 had zero intraday range, with valid positive reported volume under the original quality rule. The next close was exactly unchanged on 122. A descriptive sensitivity check requiring a positive range leaves zero decisions in this original subset. These bars may reflect liquidity, quote granularity or provider history artifacts. Three targeted raw NSE archive requests returned HTTP 403, so the underlying prices could not be independently reconciled. Their correctness cannot establish skill in actionable BUY or SELL calls.

The leading mean absolute CatBoost TreeSHAP contributions to the predicted raw class margin were candle body, high–low range, ATR, upper wick, and one-session momentum. Candle body and wick use a zero-range missing-data branch. Similar leading attributions appeared on the seven errors. SHAP describes model usage and does not prove these features caused the correct decisions.

| Original regime at acceptance | Accepted | Correct |
| --- | --- | --- |
| Bearish | 18 | 15 |
| Sideways | 28 | 28 |
| Bullish | 83 | 79 |

| Feature | Attribution among correct rows | Attribution among wrong rows |
| --- | --- | --- |
| candle_body | 0.4807 | 0.4743 |
| high_low_range | 0.3654 | 0.3579 |
| atr_14 | 0.1382 | 0.1009 |
| upper_wick | 0.1196 | 0.1104 |
| momentum_1 | 0.0930 | 0.0918 |

### Development-only confidence and coverage sweep

The ten thresholds below use the two original outer development folds, with settings chosen inside the earlier folds. Coverage divides by all 37,042 scored development decisions. Counts use SELL/HOLD/BUY order. Intervals are 95% moving-block bootstrap estimates across entire NSE dates, preserving same-session stock dependence. Comparisons use identical accepted observations. Sparse or ticker-concentrated samples remain unsuitable for population claims even with a narrow estimated interval.

![Development accuracy versus coverage](docs/catboost-accuracy-coverage.png)

| Minimum confidence | Accepted | Correct | Wrong | Coverage | Accuracy | 95% interval | Predicted S/H/B | Observed S/H/B | Prevalence | Regime | Persistence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50.00% | 5,662 | 2,826 | 2,836 | 15.29% | 49.91% | 46.11% to 54.32% | 2,962/297/2,403 | 2,382/944/2,336 | 41.26% | 41.26% | 46.22% |
| 55.00% | 772 | 511 | 261 | 2.08% | 66.19% | 61.09% to 74.16% | 403/258/111 | 274/289/209 | 27.07% | 27.07% | 61.79% |
| 60.00% | 244 | 214 | 30 | 0.66% | 87.70% | 79.91% to 93.64% | 9/223/12 | 17/207/20 | 8.20% | 8.20% | 89.75% |
| 65.00% | 192 | 176 | 16 | 0.52% | 91.67% | 86.03% to 95.83% | 0/190/2 | 4/176/12 | 6.25% | 6.25% | 92.71% |
| 70.00% | 148 | 138 | 10 | 0.40% | 93.24% | 87.10% to 97.40% | 0/148/0 | 3/138/7 | 4.73% | 4.73% | 93.24% |
| 75.00% | 121 | 115 | 6 | 0.33% | 95.04% | 87.34% to 98.36% | 0/121/0 | 2/115/4 | 3.31% | 3.31% | 95.04% |
| 80.00% | 96 | 92 | 4 | 0.26% | 95.83% | 87.10% to 99.07% | 0/96/0 | 2/92/2 | 2.08% | 2.08% | 95.83% |
| 85.00% | 71 | 69 | 2 | 0.19% | 97.18% | 88.24% to 100.00% | 0/71/0 | 1/69/1 | 1.41% | 1.41% | 97.18% |
| 90.00% | 54 | 52 | 2 | 0.15% | 96.30% | 71.43% to 100.00% | 0/54/0 | 1/52/1 | 1.85% | 1.85% | 96.30% |
| 95.00% | 38 | 37 | 1 | 0.10% | 97.37% | 75.00% to 100.00% | 0/38/0 | 0/37/1 | 2.63% | 2.63% | 97.37% |

A promotion-oriented threshold needed 80% at the lower interval bound, at least 100 accepted decisions across 20 sessions, at least 5% coverage and positive matched-baseline performance. No threshold met that gate. The 80% confidence rule was frozen for replication, and the 50% threshold was separately frozen as the diagnostic for the 5% and 10% coverage goals. The 20% and 30% coverage floors had no qualifying threshold in the prespecified grid, so no test results were generated for those settings.

### Independent historical verification

The same frozen 2006-era model was scored on fresh authorized 2009–2010 outcomes from 65 equities, with all names from the earlier 52-stock study excluded. Historical 2007–2008 rows supplied causal feature warm-up only. The chosen model and confidence rules were fixed before the 2009–2010 bars were acquired. The final receipt is exclusive. There were 31,854 scored observations and **41.97% overall accuracy** versus **40.97%** for the training-prevalence baseline. This later historical check remains retrospective.

| Frozen rule | Accepted | Correct | Wrong | Coverage | Accuracy | 95% interval | Predicted S/H/B | Observed S/H/B | Prevalence | Regime | Persistence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50.00% | 4,219 | 1,988 | 2,231 | 13.24% | 47.12% | 43.01% to 54.72% | 2,706/101/1,412 | 1,727/492/2,000 | 47.40% | 46.31% | 43.16% |
| 80.00% | 3 | 2 | 1 | 0.01% | 66.67% | 0.00% to 100.00% | 0/3/0 | 0/2/1 | 33.33% | 0.00% | 66.67% |

At 50% confidence, the gain against matched prevalence was −0.28 percentage points, with a paired 95% interval of −7.50 to +9.72 points. The 80% rule again produced only HOLD, matching persistence on two correct decisions out of three. Neither result supports 80% actionable accuracy at a meaningful coverage.

Trades are long-only paper simulations with a maximum of three accepted BUY entries per date, next-open execution, 25% sleeve allocation, 1% prior volume cap and a 3% stop. They include brokerage, taxes, transaction charges and 10 bps per-side slippage. Stress combines 20 bps and one further session of entry delay, so the order set can change.

| Frozen rule | Paper fills | Win rate | Net return | Sharpe | Sortino | Maximum drawdown | Profit factor | Stress net |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50.00% | 189 | 38.10% | -0.16% | -0.61 | -0.91 | 0.27% | 0.82 | -0.12% |
| 80.00% | 0 | — | 0.00% | — | — | 0.00% | — | 0.00% |

### Prospective paper validation

The frozen 80% model logged **102 forecasts for 2026-12-14 IST**, using the completed 2026-12-11 NSE close. The ledger recorded issuance at 00:49 IST, before the 09:00 IST pre-open cutoff verified by the provider. The first batch had **0 accepted signals and 0 virtual orders**. No prospective outcomes have matured yet.

The monitor requires 90 matured sessions with timely forecasts, at least 100 resolved accepted decisions, and acceptance on at least 20 sessions. It extends automatically while evidence is insufficient. Decisions are journaled before the opening cutoff, duplicate batches are rejected, and outcomes are recorded separately after a verified exchange close. The monitor reports matched baseline results, coverage, realized paper P&L and outstanding outcomes. A December 2026 challenger was trained and versioned privately after the initial batch. Challenger retraining does not replace the fixed prospective model.

A detached Mac worker completed its initial scheduled check. A LaunchAgent file was installed and validated. macOS rejected immediate LaunchAgent activation with error 5, so automatic recovery after logout or reboot is unverified. The running worker needs the Mac awake and authorized history available. No 90-session prospective accuracy is claimed.

The study scripts are catboost_replication.py and catboost_shadow_worker.py. The chart and report contain aggregate measurements. Licensed bar data, credentials, predictions and fitted model artifacts stay in the private study directory outside Git.

Threshold freeze SHA-256 08e595ec2b19b40c6a8725e34444b7475e7220b91eed7bc895f3f4d7b9524615. Independent history SHA-256 7c2fc0c2bbda98af010098ba3b73eff41850b66a96e5f0d647cec1c8c47756d7.


Verification passed with 91 Pytest checks, 7 Vitest checks, Ruff, ESLint, TypeScript, and the optimized frontend build.

## Prospective cloud automation and first matured session

**14 December 2026 IST.** The local private worker settled the 14 December NSE session and issued its next batch for 15 December at 15:51 IST, before the verified 09:00 IST pre-open cutoff. The frozen model and threshold were unchanged. No historical optimization was run.

| Measured prospective outcome | Value |
| --- | ---: |
| Timely logged sessions with matured outcomes | 1 of 90 |
| Resolved forecasts | 102 |
| Correct / incorrect | 32 / 70 |
| Overall accuracy | 31.37% |
| Matched baseline accuracy | 31.37% |
| Accepted forecasts / coverage | 0 / 0% |
| Accepted BUY/SELL accuracy and HOLD accuracy | Unavailable |
| Net paper P&L / fills | ₹0 / 0 |
| Next-session forecasts awaiting outcomes | 102 |

The same-day historical endpoint initially had no Nifty 50 or INFY candle. An authenticated provider probe confirmed dated daily candles through the intraday endpoint. The worker now uses this fallback after its exchange has officially closed plus 15 minutes and validates the session date. No synthetic candles or backdated batch were used.

The external worker is packaged separately from Vercel. It keeps authorized inputs in private storage, records forecasts and outcomes in a protected PostgreSQL journal, exposes aggregate metrics through the owner-only API, and can train a monthly challenger without changing the prospective model. The SQL schema was exercised against a PostgreSQL WASM runtime. A loopback psycopg test also imported both real local batches and 102 outcomes, tested a fixture issue and worker heartbeat under the writer role, and recovered the same aggregate counts through the dashboard query. That temporary database was discarded. The test covered closed cutoffs, delayed additions to an already committed batch, UPDATE/DELETE/TRUNCATE protection, and read-only role enforcement. Tests also covered scheduled-worker overlap, same-day exchange validation, archive idempotency, and accepted-class metrics. Native PostgreSQL startup in the agent shell was blocked at shared-memory allocation. Render and cloud storage were not provisioned, so hosted cycles remain unverified.

The LaunchAgent plist validated. A minimal plist containing only /usr/bin/true failed with the same launchd error 5 before any application command ran. System logs are unavailable from the sandbox, so the underlying launchd denial remains unconfirmed. [Hosting and activation steps](docs/prospective-cloud.md)

Local verification passed with 96 Pytest and 7 Vitest checks, Ruff, ESLint, TypeScript and the optimized frontend build.
