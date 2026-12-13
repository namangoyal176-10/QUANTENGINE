# QuantEngine prediction accuracy report

**Audit date:** 13 December 2026. **Result:** No classifier beat the training-prevalence baseline at any of the three supported horizons on directional accuracy, log loss or multiclass Brier score. All nine confidence-filtered paper strategies earned negative net returns.

The three classifiers produced **27,247 correct and 48,641 incorrect** out-of-sample class decisions (35.90% accuracy vs **37.78%** for the prevalence baseline). The 55% audit confidence threshold withheld **66.75%** (50,652 decisions). Accuracy on the 25,236 retained decisions was 37.36%. This pooled count repeats some stock dates across models and horizons. It is descriptive and does not establish statistical independence.

## Coverage and walk-forward protocol

- Authorized Upstox NSE daily candle history was extracted on 13 December 2026 IST. All 24 equities, Nifty 50 and the seven available sector indexes had 748 completed sessions from 7 December 2023 through 11 December 2026. The 32 series matched the same session dates. No required equity was dropped and no synthetic history was used. [Upstox Historical Candle Data V3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- The cohort was chosen by sector before scoring. The latest possible signal date depends on the horizon. The 1-, 5- and 20-session runs ended on 10 December, 4 December and 12 November 2026 respectively. All start on 1 July 2025. Intraday charts exist, and the prediction API supports daily horizons only.
- The first 40 bars warm up the production features. Each stock and horizon has its own expanding fit, a separate trailing calibration window and six non-overlapping calendar-quarter test blocks. The fit resets at each quarter boundary. Features use completed bars through the signal close. The training and calibration slices each purge the horizon plus one session at their forward boundary. Every training and calibration label matures before the following partition begins.
- Calibration starts with a 100-observation trailing window. If a class is absent, it extends backwards in 20-observation increments using only data available before that fold. Two stock folds per model required that extension at the 20-session horizon. All 144 stock folds per model and horizon were scored. The model hyperparameters, probability calibrator and feature logic are shared with the existing application. No model, fit parameter or 55% cutoff was chosen using reported holdout scores.
- BUY, SELL and HOLD label bullish, bearish and sideways close-to-close outcomes. The neutral band is ±0.4% × √horizon. The baseline predicts the most frequent fit-partition outcome and uses training proportions for log loss and Brier score. The persistence baseline repeats the class of the trailing realized horizon under the same band. BUY and SELL are research classes.
- Rising, falling and range-bound market coverage is defined from trailing Nifty 50 returns available at the signal close. The current listed-stock sample excludes delisted names and carries survivorship bias. A point-in-time universe and the provider's corporate-action adjustment basis could not be independently established. Historical holdout predictions are retrospective and do not replace prospective validation.

| Sector | Equities | Sector benchmark feature |
| --- | --- | --- |
| Banking | HDFCBANK, ICICIBANK, SBIN | Nifty Bank |
| Technology | TCS, INFY, HCLTECH | Nifty IT |
| Automotive | MARUTI, M&M, BAJAJ-AUTO | Nifty Auto |
| Consumer staples | ITC, HINDUNILVR, BRITANNIA | Nifty FMCG |
| Healthcare | SUNPHARMA, CIPLA, DRREDDY | Nifty Pharma |
| Metals | TATASTEEL, JSWSTEEL, HINDALCO | Nifty Metal |
| Energy | RELIANCE, ONGC, NTPC | Nifty Energy |
| Industrials | LT, BEL, ADANIPORTS | Unavailable in the project mapping |

## Directional accuracy by model and horizon

The all-decision columns score every highest-probability class, including those below the confidence threshold. Retained accuracy and the matched-subset baseline use only the same above-threshold decisions. The application still withholds public release of unvalidated forecast distributions.

| Model | Sessions | Samples | Correct | Incorrect | Accuracy | Prevalence | Δ vs prevalence | Persistence | Withheld | Retained accuracy | Matched baseline |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 8,616 | 3,131 | 5,485 | 36.34% | 36.47% | -0.13 pp | 33.60% | 95.82% (8,256) | 41.94% (360) | 42.78% |
| XGBoost | 1 | 8,616 | 3,054 | 5,562 | 35.45% | 36.47% | -1.02 pp | 33.60% | 90.27% (7,778) | 38.78% (838) | 35.56% |
| LightGBM | 1 | 8,616 | 3,041 | 5,575 | 35.29% | 36.47% | -1.17 pp | 33.60% | 91.35% (7,871) | 38.52% (745) | 36.64% |
| Logistic regression | 5 | 8,520 | 3,057 | 5,463 | 35.88% | 37.30% | -1.42 pp | 35.49% | 70.48% (6,005) | 35.98% (2,515) | 35.31% |
| XGBoost | 5 | 8,520 | 3,104 | 5,416 | 36.43% | 37.30% | -0.87 pp | 35.49% | 71.50% (6,092) | 38.59% (2,428) | 37.07% |
| LightGBM | 5 | 8,520 | 3,027 | 5,493 | 35.53% | 37.30% | -1.77 pp | 35.49% | 70.29% (5,989) | 38.25% (2,531) | 38.72% |
| Logistic regression | 20 | 8,160 | 2,892 | 5,268 | 35.44% | 39.66% | -4.22 pp | 31.34% | 32.59% (2,659) | 36.58% (5,501) | 38.27% |
| XGBoost | 20 | 8,160 | 3,010 | 5,150 | 36.89% | 39.66% | -2.77 pp | 31.34% | 37.99% (3,100) | 37.49% (5,060) | 38.08% |
| LightGBM | 20 | 8,160 | 2,931 | 5,229 | 35.92% | 39.66% | -3.74 pp | 31.34% | 35.56% (2,902) | 37.01% (5,258) | 38.89% |

| Model across supported horizons | Decisions | Correct | Incorrect | Accuracy | Prevalence | Macro F1 (observation-weighted by horizon) |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 25,296 | 9,080 | 16,216 | 35.90% | 37.78% | 33.75% |
| XGBoost | 25,296 | 9,168 | 16,128 | 36.24% | 37.78% | 34.09% |
| LightGBM | 25,296 | 8,999 | 16,297 | 35.57% | 37.78% | 33.43% |

## BUY, SELL and HOLD performance

Class accuracy here means precision, the percentage of decisions labelled with that class that were correct. Recall divides by all observed outcomes of that class. F1 is the harmonic mean of precision and recall. Confusion matrices use observed rows and predicted columns in SELL, HOLD, BUY order.

| Class across models and horizons | Correct | Incorrect | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| BUY | 11,221 | 18,826 | 37.34% | 39.76% | 38.52% |
| SELL | 12,435 | 20,520 | 37.73% | 43.76% | 40.52% |
| HOLD | 3,591 | 9,295 | 27.87% | 18.66% | 22.35% |

| Model | Sessions | Class | Correct | Incorrect | Precision | Recall | F1 | Observed support |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | BUY | 1,167 | 1,947 | 37.48% | 37.67% | 37.57% | 3,098 |
| Logistic regression | 1 | SELL | 1,465 | 2,472 | 37.21% | 45.97% | 41.13% | 3,187 |
| Logistic regression | 1 | HOLD | 499 | 1,066 | 31.88% | 21.41% | 25.62% | 2,331 |
| XGBoost | 1 | BUY | 1,212 | 2,142 | 36.14% | 39.12% | 37.57% | 3,098 |
| XGBoost | 1 | SELL | 1,366 | 2,251 | 37.77% | 42.86% | 40.15% | 3,187 |
| XGBoost | 1 | HOLD | 476 | 1,169 | 28.94% | 20.42% | 23.94% | 2,331 |
| LightGBM | 1 | BUY | 1,228 | 2,216 | 35.66% | 39.64% | 37.54% | 3,098 |
| LightGBM | 1 | SELL | 1,361 | 2,242 | 37.77% | 42.70% | 40.09% | 3,187 |
| LightGBM | 1 | HOLD | 452 | 1,117 | 28.81% | 19.39% | 23.18% | 2,331 |
| Logistic regression | 5 | BUY | 1,218 | 2,113 | 36.57% | 39.08% | 37.78% | 3,117 |
| Logistic regression | 5 | SELL | 1,502 | 2,503 | 37.50% | 46.98% | 41.71% | 3,197 |
| Logistic regression | 5 | HOLD | 337 | 847 | 28.46% | 15.28% | 19.88% | 2,206 |
| XGBoost | 5 | BUY | 1,288 | 2,128 | 37.70% | 41.32% | 39.43% | 3,117 |
| XGBoost | 5 | SELL | 1,470 | 2,363 | 38.35% | 45.98% | 41.82% | 3,197 |
| XGBoost | 5 | HOLD | 346 | 925 | 27.22% | 15.68% | 19.90% | 2,206 |
| LightGBM | 5 | BUY | 1,350 | 2,275 | 37.24% | 43.31% | 40.05% | 3,117 |
| LightGBM | 5 | SELL | 1,338 | 2,273 | 37.05% | 41.85% | 39.31% | 3,197 |
| LightGBM | 5 | HOLD | 339 | 945 | 26.40% | 15.37% | 19.43% | 2,206 |
| Logistic regression | 20 | BUY | 1,217 | 2,042 | 37.34% | 38.13% | 37.73% | 3,192 |
| Logistic regression | 20 | SELL | 1,301 | 2,147 | 37.73% | 42.12% | 39.80% | 3,089 |
| Logistic regression | 20 | HOLD | 374 | 1,079 | 25.74% | 19.90% | 22.45% | 1,879 |
| XGBoost | 20 | BUY | 1,276 | 1,981 | 39.18% | 39.97% | 39.57% | 3,192 |
| XGBoost | 20 | SELL | 1,344 | 2,131 | 38.68% | 43.51% | 40.95% | 3,089 |
| XGBoost | 20 | HOLD | 390 | 1,038 | 27.31% | 20.76% | 23.59% | 1,879 |
| LightGBM | 20 | BUY | 1,265 | 1,982 | 38.96% | 39.63% | 39.29% | 3,192 |
| LightGBM | 20 | SELL | 1,288 | 2,138 | 37.59% | 41.70% | 39.54% | 3,089 |
| LightGBM | 20 | HOLD | 378 | 1,109 | 25.42% | 20.12% | 22.46% | 1,879 |

| Model | Sessions | Balanced accuracy | Macro F1 | Confusion matrix |
| --- | --- | --- | --- | --- |
| Logistic regression | 1 | 35.01% | 34.77% | [[1465, 559, 1163], [1048, 499, 784], [1424, 507, 1167]] |
| XGBoost | 1 | 34.13% | 33.89% | [[1366, 577, 1244], [957, 476, 898], [1294, 592, 1212]] |
| LightGBM | 1 | 33.91% | 33.60% | [[1361, 554, 1272], [935, 452, 944], [1307, 563, 1228]] |
| Logistic regression | 5 | 33.78% | 33.12% | [[1502, 429, 1266], [1022, 337, 847], [1481, 418, 1218]] |
| XGBoost | 5 | 34.33% | 33.72% | [[1470, 487, 1240], [972, 346, 888], [1391, 438, 1288]] |
| LightGBM | 5 | 33.51% | 32.93% | [[1338, 523, 1336], [928, 339, 939], [1345, 422, 1350]] |
| Logistic regression | 20 | 33.38% | 33.33% | [[1301, 508, 1280], [743, 374, 762], [1404, 571, 1217]] |
| XGBoost | 20 | 34.75% | 34.70% | [[1344, 510, 1235], [743, 390, 746], [1388, 528, 1276]] |
| LightGBM | 20 | 33.81% | 33.76% | [[1288, 564, 1237], [756, 378, 745], [1382, 545, 1265]] |

## Confidence calibration

ECE is the weighted absolute difference between mean top-class confidence and observed accuracy in ten fixed equal-width bins. Lower ECE, log loss and multiclass Brier score are better. No model-horizon pair beat the prevalence probabilities on either proper scoring rule.

| Model | Sessions | Mean confidence | Top-label ECE | Log loss | Prevalence log loss | Brier | Prevalence Brier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 42.71% | 6.37% | 1.1116 | 1.0961 | 0.6739 | 0.6646 |
| XGBoost | 1 | 44.81% | 9.36% | 1.1339 | 1.0961 | 0.6872 | 0.6646 |
| LightGBM | 1 | 44.79% | 9.50% | 1.1348 | 1.0961 | 0.6877 | 0.6646 |
| Logistic regression | 5 | 50.76% | 14.88% | 1.2100 | 1.1006 | 0.7250 | 0.6667 |
| XGBoost | 5 | 50.57% | 14.14% | 1.1909 | 1.1006 | 0.7153 | 0.6667 |
| LightGBM | 5 | 50.80% | 15.27% | 1.2030 | 1.1006 | 0.7212 | 0.6667 |
| Logistic regression | 20 | 65.02% | 29.58% | 1.6719 | 1.0957 | 0.8521 | 0.6652 |
| XGBoost | 20 | 62.67% | 25.79% | 1.4828 | 1.0957 | 0.8113 | 0.6652 |
| LightGBM | 20 | 63.64% | 27.72% | 1.5479 | 1.0957 | 0.8254 | 0.6652 |

<details><summary>Reliability bins with observations</summary>

| Model | Sessions | Confidence bin | Decisions | Mean confidence | Observed accuracy |
| --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 30.00%–40.00% | 3,071 | 37.44% | 35.04% |
| Logistic regression | 1 | 40.00%–50.00% | 4,667 | 43.71% | 36.32% |
| Logistic regression | 1 | 50.00%–60.00% | 700 | 53.33% | 41.29% |
| Logistic regression | 1 | 60.00%–70.00% | 154 | 64.10% | 38.96% |
| Logistic regression | 1 | 70.00%–80.00% | 21 | 74.24% | 47.62% |
| Logistic regression | 1 | 80.00%–90.00% | 3 | 83.76% | 33.33% |
| XGBoost | 1 | 30.00%–40.00% | 2,452 | 37.55% | 33.93% |
| XGBoost | 1 | 40.00%–50.00% | 4,424 | 44.21% | 35.28% |
| XGBoost | 1 | 50.00%–60.00% | 1,341 | 53.80% | 37.66% |
| XGBoost | 1 | 60.00%–70.00% | 327 | 63.69% | 41.59% |
| XGBoost | 1 | 70.00%–80.00% | 57 | 72.91% | 26.32% |
| XGBoost | 1 | 80.00%–90.00% | 15 | 83.01% | 33.33% |
| LightGBM | 1 | 30.00%–40.00% | 2,392 | 37.65% | 33.78% |
| LightGBM | 1 | 40.00%–50.00% | 4,584 | 44.34% | 35.21% |
| LightGBM | 1 | 50.00%–60.00% | 1,303 | 53.78% | 37.68% |
| LightGBM | 1 | 60.00%–70.00% | 256 | 63.88% | 39.84% |
| LightGBM | 1 | 70.00%–80.00% | 65 | 74.12% | 35.38% |
| LightGBM | 1 | 80.00%–90.00% | 16 | 84.51% | 18.75% |
| Logistic regression | 5 | 30.00%–40.00% | 1,268 | 37.44% | 35.25% |
| Logistic regression | 5 | 40.00%–50.00% | 3,486 | 44.95% | 34.25% |
| Logistic regression | 5 | 50.00%–60.00% | 2,186 | 54.46% | 40.26% |
| Logistic regression | 5 | 60.00%–70.00% | 985 | 64.14% | 32.39% |
| Logistic regression | 5 | 70.00%–80.00% | 419 | 73.94% | 33.17% |
| Logistic regression | 5 | 80.00%–90.00% | 140 | 83.87% | 42.14% |
| Logistic regression | 5 | 90.00%–100.00% | 36 | 92.76% | 52.78% |
| XGBoost | 5 | 30.00%–40.00% | 1,140 | 37.80% | 32.89% |
| XGBoost | 5 | 40.00%–50.00% | 3,678 | 44.87% | 35.51% |
| XGBoost | 5 | 50.00%–60.00% | 2,189 | 54.51% | 37.83% |
| XGBoost | 5 | 60.00%–70.00% | 1,019 | 64.38% | 39.25% |
| XGBoost | 5 | 70.00%–80.00% | 366 | 74.06% | 39.07% |
| XGBoost | 5 | 80.00%–90.00% | 123 | 83.10% | 39.84% |
| XGBoost | 5 | 90.00%–100.00% | 5 | 91.85% | 60.00% |
| LightGBM | 5 | 30.00%–40.00% | 1,198 | 37.83% | 33.89% |
| LightGBM | 5 | 40.00%–50.00% | 3,505 | 44.87% | 33.52% |
| LightGBM | 5 | 50.00%–60.00% | 2,257 | 54.51% | 36.29% |
| LightGBM | 5 | 60.00%–70.00% | 1,021 | 64.32% | 39.86% |
| LightGBM | 5 | 70.00%–80.00% | 390 | 74.14% | 42.82% |
| LightGBM | 5 | 80.00%–90.00% | 143 | 84.08% | 37.06% |
| LightGBM | 5 | 90.00%–100.00% | 6 | 92.15% | 0.00% |
| Logistic regression | 20 | 30.00%–40.00% | 264 | 38.08% | 34.47% |
| Logistic regression | 20 | 40.00%–50.00% | 1,431 | 45.59% | 32.49% |
| Logistic regression | 20 | 50.00%–60.00% | 1,854 | 54.86% | 34.68% |
| Logistic regression | 20 | 60.00%–70.00% | 1,621 | 64.85% | 37.20% |
| Logistic regression | 20 | 70.00%–80.00% | 1,365 | 74.86% | 36.34% |
| Logistic regression | 20 | 80.00%–90.00% | 849 | 84.71% | 41.34% |
| Logistic regression | 20 | 90.00%–100.00% | 776 | 95.78% | 31.31% |
| XGBoost | 20 | 30.00%–40.00% | 336 | 37.66% | 30.95% |
| XGBoost | 20 | 40.00%–50.00% | 1,715 | 45.54% | 34.81% |
| XGBoost | 20 | 50.00%–60.00% | 1,998 | 54.79% | 37.74% |
| XGBoost | 20 | 60.00%–70.00% | 1,514 | 64.84% | 33.09% |
| XGBoost | 20 | 70.00%–80.00% | 1,212 | 74.84% | 38.53% |
| XGBoost | 20 | 80.00%–90.00% | 879 | 84.57% | 42.21% |
| XGBoost | 20 | 90.00%–100.00% | 506 | 94.83% | 42.69% |
| LightGBM | 20 | 30.00%–40.00% | 290 | 37.55% | 28.97% |
| LightGBM | 20 | 40.00%–50.00% | 1,616 | 45.72% | 34.84% |
| LightGBM | 20 | 50.00%–60.00% | 1,949 | 54.91% | 33.50% |
| LightGBM | 20 | 60.00%–70.00% | 1,586 | 64.79% | 34.99% |
| LightGBM | 20 | 70.00%–80.00% | 1,202 | 74.85% | 37.94% |
| LightGBM | 20 | 80.00%–90.00% | 878 | 84.63% | 41.91% |
| LightGBM | 20 | 90.00%–100.00% | 639 | 94.62% | 39.44% |

</details>

## Market conditions, quarterly folds and stock results

Rising means trailing Nifty 50 20-session return greater than +2%. Falling means below −2%. Range-bound covers the interval in between.

| Model | Sessions | Market condition | Samples | Accuracy | Baseline | Δ vs prevalence |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | Falling | 2,256 | 36.88% | 37.23% | -0.35 pp |
| Logistic regression | 1 | Range-bound | 4,392 | 35.77% | 35.31% | +0.46 pp |
| Logistic regression | 1 | Rising | 1,968 | 36.99% | 38.16% | -1.17 pp |
| XGBoost | 1 | Falling | 2,256 | 36.52% | 37.23% | -0.71 pp |
| XGBoost | 1 | Range-bound | 4,392 | 34.54% | 35.31% | -0.77 pp |
| XGBoost | 1 | Rising | 1,968 | 36.23% | 38.16% | -1.93 pp |
| LightGBM | 1 | Falling | 2,256 | 37.28% | 37.23% | +0.04 pp |
| LightGBM | 1 | Range-bound | 4,392 | 33.83% | 35.31% | -1.48 pp |
| LightGBM | 1 | Rising | 1,968 | 36.28% | 38.16% | -1.88 pp |
| Logistic regression | 5 | Falling | 2,256 | 37.59% | 35.55% | +2.04 pp |
| Logistic regression | 5 | Range-bound | 4,368 | 35.58% | 38.39% | -2.82 pp |
| Logistic regression | 5 | Rising | 1,896 | 34.55% | 36.87% | -2.32 pp |
| XGBoost | 5 | Falling | 2,256 | 37.15% | 35.55% | +1.60 pp |
| XGBoost | 5 | Range-bound | 4,368 | 36.15% | 38.39% | -2.24 pp |
| XGBoost | 5 | Rising | 1,896 | 36.23% | 36.87% | -0.63 pp |
| LightGBM | 5 | Falling | 2,256 | 35.68% | 35.55% | +0.13 pp |
| LightGBM | 5 | Range-bound | 4,368 | 35.74% | 38.39% | -2.66 pp |
| LightGBM | 5 | Rising | 1,896 | 34.86% | 36.87% | -2.00 pp |
| Logistic regression | 20 | Falling | 2,256 | 36.21% | 43.62% | -7.40 pp |
| Logistic regression | 20 | Range-bound | 4,368 | 36.54% | 39.24% | -2.70 pp |
| Logistic regression | 20 | Rising | 1,536 | 31.18% | 35.03% | -3.84 pp |
| XGBoost | 20 | Falling | 2,256 | 37.85% | 43.62% | -5.76 pp |
| XGBoost | 20 | Range-bound | 4,368 | 37.13% | 39.24% | -2.11 pp |
| XGBoost | 20 | Rising | 1,536 | 34.77% | 35.03% | -0.26 pp |
| LightGBM | 20 | Falling | 2,256 | 35.51% | 43.62% | -8.11 pp |
| LightGBM | 20 | Range-bound | 4,368 | 36.40% | 39.24% | -2.84 pp |
| LightGBM | 20 | Rising | 1,536 | 35.16% | 35.03% | +0.13 pp |

<details><summary>Quarter-by-quarter results</summary>

| Model | Sessions | Quarter start | Samples | Accuracy | Baseline | Δ vs prevalence |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 2025-07-01 | 1,536 | 35.68% | 30.99% | +4.69 pp |
| Logistic regression | 1 | 2025-10-01 | 1,488 | 34.74% | 34.74% | +0.00 pp |
| Logistic regression | 1 | 2026-01-01 | 1,440 | 34.58% | 40.35% | -5.76 pp |
| Logistic regression | 1 | 2026-04-01 | 1,440 | 37.15% | 39.24% | -2.08 pp |
| Logistic regression | 1 | 2026-07-01 | 1,560 | 38.40% | 36.09% | +2.31 pp |
| Logistic regression | 1 | 2026-10-01 | 1,152 | 37.67% | 38.19% | -0.52 pp |
| XGBoost | 1 | 2025-07-01 | 1,536 | 34.05% | 30.99% | +3.06 pp |
| XGBoost | 1 | 2025-10-01 | 1,488 | 32.80% | 34.74% | -1.95 pp |
| XGBoost | 1 | 2026-01-01 | 1,440 | 34.58% | 40.35% | -5.76 pp |
| XGBoost | 1 | 2026-04-01 | 1,440 | 35.76% | 39.24% | -3.47 pp |
| XGBoost | 1 | 2026-07-01 | 1,560 | 38.14% | 36.09% | +2.05 pp |
| XGBoost | 1 | 2026-10-01 | 1,152 | 37.76% | 38.19% | -0.43 pp |
| LightGBM | 1 | 2025-07-01 | 1,536 | 32.88% | 30.99% | +1.89 pp |
| LightGBM | 1 | 2025-10-01 | 1,488 | 33.06% | 34.74% | -1.68 pp |
| LightGBM | 1 | 2026-01-01 | 1,440 | 35.42% | 40.35% | -4.93 pp |
| LightGBM | 1 | 2026-04-01 | 1,440 | 34.72% | 39.24% | -4.51 pp |
| LightGBM | 1 | 2026-07-01 | 1,560 | 37.76% | 36.09% | +1.67 pp |
| LightGBM | 1 | 2026-10-01 | 1,152 | 38.63% | 38.19% | +0.43 pp |
| Logistic regression | 5 | 2025-07-01 | 1,536 | 35.35% | 36.72% | -1.37 pp |
| Logistic regression | 5 | 2025-10-01 | 1,488 | 34.68% | 37.57% | -2.89 pp |
| Logistic regression | 5 | 2026-01-01 | 1,440 | 29.17% | 33.26% | -4.10 pp |
| Logistic regression | 5 | 2026-04-01 | 1,440 | 37.29% | 43.12% | -5.83 pp |
| Logistic regression | 5 | 2026-07-01 | 1,560 | 43.08% | 32.69% | +10.38 pp |
| Logistic regression | 5 | 2026-10-01 | 1,056 | 34.94% | 42.14% | -7.20 pp |
| XGBoost | 5 | 2025-07-01 | 1,536 | 34.05% | 36.72% | -2.67 pp |
| XGBoost | 5 | 2025-10-01 | 1,488 | 35.89% | 37.57% | -1.68 pp |
| XGBoost | 5 | 2026-01-01 | 1,440 | 32.64% | 33.26% | -0.62 pp |
| XGBoost | 5 | 2026-04-01 | 1,440 | 35.49% | 43.12% | -7.64 pp |
| XGBoost | 5 | 2026-07-01 | 1,560 | 40.71% | 32.69% | +8.01 pp |
| XGBoost | 5 | 2026-10-01 | 1,056 | 40.81% | 42.14% | -1.33 pp |
| LightGBM | 5 | 2025-07-01 | 1,536 | 34.51% | 36.72% | -2.21 pp |
| LightGBM | 5 | 2025-10-01 | 1,488 | 34.14% | 37.57% | -3.43 pp |
| LightGBM | 5 | 2026-01-01 | 1,440 | 34.93% | 33.26% | +1.67 pp |
| LightGBM | 5 | 2026-04-01 | 1,440 | 34.38% | 43.12% | -8.75 pp |
| LightGBM | 5 | 2026-07-01 | 1,560 | 39.10% | 32.69% | +6.41 pp |
| LightGBM | 5 | 2026-10-01 | 1,056 | 36.08% | 42.14% | -6.06 pp |
| Logistic regression | 20 | 2025-07-01 | 1,536 | 31.32% | 40.30% | -8.98 pp |
| Logistic regression | 20 | 2025-10-01 | 1,488 | 36.16% | 36.42% | -0.27 pp |
| Logistic regression | 20 | 2026-01-01 | 1,440 | 34.58% | 39.93% | -5.35 pp |
| Logistic regression | 20 | 2026-04-01 | 1,440 | 30.69% | 43.47% | -12.78 pp |
| Logistic regression | 20 | 2026-07-01 | 1,560 | 47.05% | 32.56% | +14.49 pp |
| Logistic regression | 20 | 2026-10-01 | 696 | 28.59% | 52.59% | -23.99 pp |
| XGBoost | 20 | 2025-07-01 | 1,536 | 33.27% | 40.30% | -7.03 pp |
| XGBoost | 20 | 2025-10-01 | 1,488 | 33.33% | 36.42% | -3.09 pp |
| XGBoost | 20 | 2026-01-01 | 1,440 | 36.67% | 39.93% | -3.26 pp |
| XGBoost | 20 | 2026-04-01 | 1,440 | 37.01% | 43.47% | -6.46 pp |
| XGBoost | 20 | 2026-07-01 | 1,560 | 45.90% | 32.56% | +13.33 pp |
| XGBoost | 20 | 2026-10-01 | 696 | 32.47% | 52.59% | -20.11 pp |
| LightGBM | 20 | 2025-07-01 | 1,536 | 33.20% | 40.30% | -7.10 pp |
| LightGBM | 20 | 2025-10-01 | 1,488 | 34.61% | 36.42% | -1.81 pp |
| LightGBM | 20 | 2026-01-01 | 1,440 | 35.28% | 39.93% | -4.65 pp |
| LightGBM | 20 | 2026-04-01 | 1,440 | 34.79% | 43.47% | -8.68 pp |
| LightGBM | 20 | 2026-07-01 | 1,560 | 43.01% | 32.56% | +10.45 pp |
| LightGBM | 20 | 2026-10-01 | 696 | 32.47% | 52.59% | -20.11 pp |

</details>

<details><summary>Accuracy by equity and model</summary>

Each cell shows model accuracy / its matched prevalence baseline.

| Stock | Logistic regression 1d | XGBoost 1d | LightGBM 1d | Logistic regression 5d | XGBoost 5d | LightGBM 5d | Logistic regression 20d | XGBoost 20d | LightGBM 20d |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ADANIPORTS | 35.38% / 38.72% | 33.43% / 38.72% | 37.60% / 38.72% | 26.48% / 36.62% | 35.21% / 36.62% | 32.11% / 36.62% | 41.18% / 47.65% | 42.35% / 47.65% | 40.00% / 47.65% |
| BAJAJ-AUTO | 35.38% / 39.55% | 35.38% / 39.55% | 31.48% / 39.55% | 40.56% / 40.00% | 43.66% / 40.00% | 44.23% / 40.00% | 43.53% / 47.94% | 41.47% / 47.94% | 33.53% / 47.94% |
| BEL | 40.67% / 38.16% | 43.45% / 38.16% | 39.83% / 38.16% | 31.83% / 35.49% | 38.87% / 35.49% | 33.80% / 35.49% | 40.00% / 40.59% | 41.47% / 40.59% | 45.29% / 40.59% |
| BRITANNIA | 37.33% / 34.82% | 32.31% / 34.82% | 32.87% / 34.82% | 35.77% / 32.11% | 34.37% / 32.11% | 35.49% / 32.11% | 40.29% / 30.59% | 40.88% / 30.59% | 40.00% / 30.59% |
| CIPLA | 33.15% / 35.93% | 34.54% / 35.93% | 30.92% / 35.93% | 29.01% / 34.93% | 33.52% / 34.93% | 32.11% / 34.93% | 17.65% / 30.29% | 27.94% / 30.29% | 25.29% / 30.29% |
| DRREDDY | 37.05% / 34.82% | 32.31% / 34.82% | 34.26% / 34.82% | 34.37% / 37.18% | 38.59% / 37.18% | 35.21% / 37.18% | 32.65% / 35.29% | 35.00% / 35.29% | 33.82% / 35.29% |
| HCLTECH | 35.10% / 38.44% | 33.43% / 38.44% | 31.48% / 38.44% | 43.94% / 40.56% | 36.34% / 40.56% | 35.21% / 40.56% | 25.59% / 39.71% | 36.76% / 39.71% | 30.88% / 39.71% |
| HDFCBANK | 35.38% / 30.64% | 32.87% / 30.64% | 35.38% / 30.64% | 34.08% / 30.14% | 37.75% / 30.14% | 38.87% / 30.14% | 36.18% / 23.24% | 38.24% / 23.24% | 34.71% / 23.24% |
| HINDALCO | 38.72% / 43.45% | 42.34% / 43.45% | 42.06% / 43.45% | 42.25% / 46.20% | 44.23% / 46.20% | 41.13% / 46.20% | 35.29% / 53.24% | 50.59% / 53.24% | 37.06% / 53.24% |
| HINDUNILVR | 39.28% / 39.28% | 32.31% / 39.28% | 37.60% / 39.28% | 37.46% / 43.94% | 40.85% / 43.94% | 45.35% / 43.94% | 39.71% / 22.35% | 39.41% / 22.35% | 41.18% / 22.35% |
| ICICIBANK | 37.33% / 25.35% | 33.70% / 25.35% | 33.70% / 25.35% | 36.90% / 34.93% | 33.24% / 34.93% | 35.21% / 34.93% | 34.71% / 37.06% | 38.82% / 37.06% | 38.53% / 37.06% |
| INFY | 39.83% / 39.00% | 43.18% / 39.00% | 40.39% / 39.00% | 38.87% / 34.93% | 39.72% / 34.93% | 40.85% / 34.93% | 30.00% / 38.53% | 25.88% / 38.53% | 31.47% / 38.53% |
| ITC | 35.38% / 34.54% | 36.49% / 34.54% | 34.82% / 34.54% | 31.27% / 31.55% | 27.61% / 31.55% | 27.61% / 31.55% | 32.94% / 21.47% | 34.71% / 21.47% | 37.06% / 21.47% |
| JSWSTEEL | 36.77% / 35.10% | 35.10% / 35.10% | 34.82% / 35.10% | 36.34% / 40.28% | 36.62% / 40.28% | 35.21% / 40.28% | 44.41% / 48.53% | 38.24% / 48.53% | 49.41% / 48.53% |
| LT | 33.15% / 34.26% | 34.26% / 34.26% | 35.65% / 34.26% | 36.90% / 37.46% | 29.30% / 37.46% | 29.30% / 37.46% | 42.35% / 42.35% | 40.88% / 42.35% | 37.65% / 42.35% |
| M&M | 34.82% / 37.60% | 35.65% / 37.60% | 36.49% / 37.60% | 41.69% / 34.65% | 42.82% / 34.65% | 40.56% / 34.65% | 38.82% / 43.53% | 37.65% / 43.53% | 35.88% / 43.53% |
| MARUTI | 37.60% / 36.49% | 34.82% / 36.49% | 36.21% / 36.49% | 32.96% / 36.34% | 32.39% / 36.34% | 33.80% / 36.34% | 45.00% / 44.71% | 37.94% / 44.71% | 27.94% / 44.71% |
| NTPC | 37.05% / 36.77% | 38.16% / 36.77% | 38.44% / 36.77% | 35.49% / 28.73% | 37.46% / 28.73% | 27.61% / 28.73% | 14.12% / 44.71% | 22.65% / 44.71% | 31.47% / 44.71% |
| ONGC | 32.59% / 33.70% | 30.08% / 33.70% | 28.69% / 33.70% | 34.93% / 35.77% | 26.20% / 35.77% | 30.99% / 35.77% | 37.35% / 41.76% | 33.53% / 41.76% | 30.00% / 41.76% |
| RELIANCE | 34.82% / 37.05% | 32.59% / 37.05% | 32.03% / 37.05% | 36.34% / 38.87% | 36.62% / 38.87% | 34.08% / 38.87% | 32.06% / 39.71% | 32.65% / 39.71% | 35.88% / 39.71% |
| SBIN | 34.26% / 38.44% | 36.21% / 38.44% | 35.93% / 38.44% | 40.00% / 44.51% | 37.75% / 44.51% | 38.03% / 44.51% | 37.65% / 53.24% | 34.71% / 53.24% | 39.12% / 53.24% |
| SUNPHARMA | 32.59% / 35.10% | 33.43% / 35.10% | 31.48% / 35.10% | 31.27% / 38.31% | 32.96% / 38.31% | 36.06% / 38.31% | 29.71% / 44.12% | 36.18% / 44.12% | 30.00% / 44.12% |
| TATASTEEL | 38.16% / 37.33% | 37.05% / 37.33% | 37.88% / 37.33% | 34.08% / 34.65% | 38.03% / 34.65% | 34.08% / 34.65% | 41.18% / 32.35% | 32.94% / 32.35% | 36.47% / 32.35% |
| TCS | 40.39% / 40.67% | 37.60% / 40.67% | 37.05% / 40.67% | 38.31% / 47.04% | 40.28% / 47.04% | 35.77% / 47.04% | 38.24% / 48.82% | 44.41% / 48.82% | 39.41% / 48.82% |

</details>

## Trading policy backtests

Each stock starts with a separate ₹100,000 sleeve, with up to 25% of sleeve cash per trade and a 1% prior-session volume cap. A confirmed BUY enters at the next open, then exits at the forecast-session close. Only one position per stock may be open. SELL and HOLD leave cash unchanged. Rates are scenario assumptions of 5 bps brokerage and 5 bps other transaction costs plus 5 bps slippage for each side. Taxes and fixed fees beyond the assumed transaction cost are unmodelled. Net return and maximum drawdown are measured on the summed daily marked-to-market equity. Win rate counts realized net-positive trades.

### Confidence-filtered model policies

| Model | Sessions | Trades | Wins | Win rate | Net return | Maximum drawdown |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 114 | 52 | 45.61% | -0.13% | 0.18% |
| XGBoost | 1 | 325 | 127 | 39.08% | -0.86% | 0.90% |
| LightGBM | 1 | 305 | 122 | 40.00% | -0.95% | 0.99% |
| Logistic regression | 5 | 267 | 115 | 43.07% | -0.87% | 1.22% |
| XGBoost | 5 | 332 | 151 | 45.48% | -1.44% | 1.87% |
| LightGBM | 5 | 393 | 180 | 45.80% | -1.56% | 2.03% |
| Logistic regression | 20 | 192 | 86 | 44.79% | -1.59% | 2.68% |
| XGBoost | 20 | 213 | 102 | 47.89% | -0.03% | 2.03% |
| LightGBM | 20 | 231 | 98 | 42.42% | -1.17% | 2.80% |

### Every BUY without confidence filtering

| Model | Sessions | Trades | Wins | Win rate | Net return | Maximum drawdown |
| --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 1 | 3,114 | 1,164 | 37.38% | -9.69% | 9.89% |
| XGBoost | 1 | 3,354 | 1,212 | 36.14% | -11.10% | 11.17% |
| LightGBM | 1 | 3,444 | 1,208 | 35.08% | -11.88% | 12.22% |
| Logistic regression | 5 | 827 | 363 | 43.89% | -2.78% | 3.70% |
| XGBoost | 5 | 927 | 411 | 44.34% | -2.51% | 3.95% |
| LightGBM | 5 | 1,018 | 449 | 44.11% | -3.16% | 4.55% |
| Logistic regression | 20 | 239 | 121 | 50.63% | -0.77% | 2.62% |
| XGBoost | 20 | 271 | 127 | 46.86% | -1.29% | 3.30% |
| LightGBM | 20 | 287 | 125 | 43.55% | -1.23% | 3.55% |

### Prevalence BUY policy

| Sessions | Trades | Wins | Win rate | Net return | Maximum drawdown |
| --- | --- | --- | --- | --- | --- |
| 1 | 4,902 | 1,825 | 37.23% | -13.83% | 13.88% |
| 5 | 1,329 | 607 | 45.67% | -2.75% | 4.46% |
| 20 | 301 | 149 | 49.50% | 0.80% | 2.28% |

### Existing rule strategies

These runs use QuantEngine's existing event-driven simulator from 1 July 2025 through 11 December 2026, without retuning. The default parameters use the same per-side costs and portfolio sleeves, a 3% stop, a 6% target and a 12-session expiry. Sector rotation was eligible for 21 stocks with matched sector references. The three other sleeves stayed in cash for that strategy. This rule comparison is separate from the model forecasts.

| Strategy | Trades | Wins | Win rate | Net return | Maximum drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Momentum breakout | 263 | 92 | 34.98% | -1.70% | 2.21% |
| EMA trend following | 501 | 193 | 38.52% | -2.30% | 2.98% |
| EMA crossover | 151 | 58 | 38.41% | -0.66% | 1.06% |
| Relative strength | 455 | 160 | 35.16% | -2.74% | 3.17% |
| Sector rotation | 300 | 122 | 40.67% | -1.09% | 1.62% |
| Multi-factor trend | 326 | 130 | 39.88% | -0.56% | 1.47% |
| Volume-confirmed breakout | 156 | 50 | 32.05% | -1.34% | 1.74% |
| Mean reversion | 350 | 124 | 35.43% | -1.65% | 2.80% |
| RSI reversal | 198 | 72 | 36.36% | -0.90% | 1.60% |
| MACD crossover | 314 | 126 | 40.13% | -0.31% | 1.10% |
| Bollinger reversal | 231 | 67 | 29.00% | -2.29% | 2.74% |
| Rolling VWAP reversal | 399 | 159 | 39.85% | -0.69% | 1.58% |

Gross buy-and-hold price references for 1 July 2025 through 11 December 2026 were 1.45% for Nifty 50 and 2.97% for the equal-weight stock cohort. The benchmarks use the first open and last close, without dividends or transaction costs.

## Dashboard and reproducibility

The methodology dashboard reads an aggregate snapshot from an owner-gated endpoint. It shows accuracy, counts, the training-prevalence baseline, the withheld rate, and above-threshold accuracy with the evaluation date and scope. Individual stock bars, trading records and credential values are excluded from the dashboard payload. This report includes aggregates only.

The reusable audit entry point is `PYTHONPATH=. python scripts/audit_predictions.py /private/path/prediction-metrics.json` with `QUANTENGINE_UPSTOX_ACCESS_TOKEN` set in the process environment. Run in the project's pinned Python environment with the applicable OpenMP runtime. Provider data or instrument mappings may be revised after extraction. Repeating the full classifier walk-forward run on the same extracted candles produced identical metric files. The reference calculation uses the same input chronology for models and baselines. No audited performance authorizes a live forecast or a profit claim.

Verification completed with 69 Pytest checks, 7 Vitest checks, Ruff, ESLint, TypeScript and a production frontend build. An isolated Next.js and FastAPI HTTP check rendered all nine rows for the configured owner. Anonymous, guest and other registered sessions could open the methodology page without receiving the private results.

## Expanded research and candidate evaluation

**Result.** No candidate cleared the release gate on the reserved year. The next-session ensemble improved log loss (1.0771 vs 1.0809) and Brier score (0.6541 vs 0.6555) over the best probability baseline, with lower directional accuracy and a −10.69% paper return. Five-session logistic regression gained 0.34 percentage points of accuracy, with a paired interval from −1.37 to +3.57 points and weaker probability scores. The production engine and existing methodology figures are unchanged. The earlier 24-stock study used different dates, stocks, models and costs.

The prior study measured **35.90%** pooled accuracy against **37.78%** for the prevalence baseline. BUY, SELL, and HOLD precision were **37.34%**, **37.73%**, and **27.87%**. All nine prior confidence-filtered strategies lost money after the tested costs. Those results remain above.

### Data and protocol

- Upstox V3 returned validated daily data for **52 NSE stocks across 11 sectors**. Nifty 50 supplied 2,105 benchmark sessions from 2017-01-02 to 2025-06-30. The development data had its own cutoff before 2024-07-01. The holdout was fetched and scored only after the executable and candidate manifest were frozen. Scoring verified the hash of the pre-holdout history for every series. [Upstox Historical Candle Data V3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- An equity needed 200 validated bars by 31 December 2019. The sample includes banks, technology, autos, consumer staples, healthcare, metals, energy, industrials, consumer discretionary, telecom and financial services. The current instrument master provides symbol mapping. IDEA's full-range response was unavailable after validation. An authorized date-range retry recovered 248 final bars. One invalid bar remained missing. The retry preserved the frozen development history and changed no model or selection rule. Delisted securities and verified historical membership were unavailable, so survivorship bias remains. Upstox's corporate-action adjustment basis could not be independently verified. The release gate fails closed on these gaps.
- Features use information available by each forecast close. The panel includes RSI, MACD, EMA, SMA, ATR, multi-window momentum and volume, trailing realized volatility, India VIX, Nifty trend and stock and sector relative strength. Support and resistance use highs and lows from preceding windows. Same-session cross-sectional ranks exclude later dates. Nifty Auto was unavailable as a validated reference. The three sectors without a usable sector reference retained missing values for those features. A reliable timestamped historical sentiment archive was unavailable, so sentiment was excluded.
- The development folds are March–August 2020, February–July 2021, January–June 2022, January–June 2023 and January–June 2024. Each fit uses up to 756 prior sessions before a separate 126-session calibration block. Analysis purges labels that mature on or after the next boundary and reserves one additional session. Fold-wise mean log loss picks between two parameter values per family. The lowest pooled development log loss picks one candidate per horizon. The final year has one locked fit and calibration. The five individual models, their equal-weight probability ensemble and three statistical baselines are all shown.
- The primary economic label remains the original ±0.4% × √horizon return band. Variable band widths were tested only in development with fixed logistic regression. Bullish, bearish and sideways regimes use Nifty 50 trailing 20-session returns above +2%, below −2% and inside that range. Missing point-in-time features stay missing. Imputation and scaling for logistic regression are fit inside each training block.
- Multinomial calibration uses held-back scores. The confidence and top-two margin grids are selected on development folds only, comparing accuracy on identical accepted observations. A threshold needs a positive matched-reference gain and at least 10% coverage. Otherwise a 55% threshold and 8 percentage-point margin are retained for diagnostic runs. A weak score, narrow margin or recent data-quality flag produces **NO TRADE**. A sufficiently supported sideways forecast remains **HOLD**.
- The reference rules predict fit-set prevalence, a Nifty-regime-conditioned fit prior shrunk by 500 prior observations, or a softened last realized class. Directional accuracy is measured over all evaluable class decisions. Confidence coverage and retained accuracy use the abstention rule. A timeline gap in an outcome is excluded from scoring, while the paper simulation uses no future return filter when deciding whether to open.

### Frozen selections and release gate

| Sessions | Frozen candidate | Final accuracy | Best final baseline | 95% paired gain interval | Coverage | Net return | Release |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Equal-weight ensemble | 37.69% | 37.96% (Fit prevalence) | -1.80 pp to +2.10 pp | 39.62% | -10.69% | Rejected |
| 5 | Logistic regression | 40.45% | 40.10% (Fit prevalence) | -1.37 pp to +3.57 pp | 12.23% | -0.27% | Rejected |
| 20 | Logistic regression | 40.18% | 40.24% (Fit prevalence) | -0.17 pp to +0.16 pp | 2.33% | -0.30% | Rejected |

Release requires ≥1 percentage point of raw accuracy gain over the best statistical baseline, a positive lower bound of the paired 20-session moving-block bootstrap interval, better log loss and Brier score, ≥10% coverage supported in development, positive returns under both cost scenarios, and verifiable point-in-time universe and adjustment coverage. The interval resamples time blocks of date-clustered stock observations. It is descriptive and does not correct for comparisons across horizons.

| Release check | 1 | 5 | 20 |
| --- | --- | --- | --- |
| Accuracy gain ≥1 pp | Fail | Fail | Fail |
| Positive paired gain interval | Fail | Fail | Fail |
| Best log loss | Pass | Fail | Fail |
| Best Brier score | Pass | Fail | Fail |
| Supported abstention and coverage | Pass | Fail | Fail |
| Positive net and stress returns | Fail | Fail | Fail |
| Verified universe and adjustments | Fail | Fail | Fail |

### Holdout metrics for all candidates and baselines

| Sessions | Model | Scored | Correct | Incorrect | Accuracy | Macro F1 | Log loss | Brier | ECE | Coverage | Retained accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 12,835 | 4,872 | 7,963 | 37.96% | 18.34% | 1.0809 | 0.6555 | 1.26% | 100.00% | 37.96% |
| 1 | Regime prior | 12,835 | 4,872 | 7,963 | 37.96% | 18.34% | 1.0815 | 0.6561 | 1.18% | 100.00% | 37.96% |
| 1 | Trailing-class persistence | 12,835 | 4,494 | 8,341 | 35.01% | 34.02% | 1.2989 | 0.8138 | 32.22% | 100.00% | 35.01% |
| 1 | Logistic regression | 12,835 | 4,826 | 8,009 | 37.60% | 25.43% | 1.0770 | 0.6538 | 3.45% | 31.23% | 42.73% |
| 1 | XGBoost | 12,835 | 4,819 | 8,016 | 37.55% | 25.91% | 1.0779 | 0.6548 | 4.54% | 39.69% | 41.95% |
| 1 | LightGBM | 12,835 | 4,871 | 7,964 | 37.95% | 27.56% | 1.0789 | 0.6555 | 4.00% | 31.76% | 42.84% |
| 1 | CatBoost | 12,835 | 4,875 | 7,960 | 37.98% | 27.15% | 1.0786 | 0.6553 | 4.65% | 37.86% | 42.44% |
| 1 | Random forest | 12,835 | 4,895 | 7,940 | 38.14% | 27.58% | 1.0781 | 0.6549 | 4.67% | 39.73% | 42.36% |
| 1 | Equal-weight ensemble | 12,835 | 4,837 | 7,998 | 37.69% | 26.54% | 1.0771 | 0.6541 | 4.27% | 39.62% | 42.05% |
| 5 | Fit prevalence | 12,627 | 5,064 | 7,563 | 40.10% | 19.08% | 1.0686 | 0.6486 | 3.45% | 100.00% | 40.10% |
| 5 | Regime prior | 12,627 | 5,064 | 7,563 | 40.10% | 19.08% | 1.0726 | 0.6517 | 3.19% | 100.00% | 40.10% |
| 5 | Trailing-class persistence | 12,627 | 4,239 | 8,388 | 33.57% | 31.84% | 1.3135 | 0.8264 | 34.14% | 100.00% | 33.57% |
| 5 | Logistic regression | 12,627 | 5,107 | 7,520 | 40.45% | 24.60% | 1.0740 | 0.6531 | 6.40% | 12.23% | 50.84% |
| 5 | XGBoost | 12,627 | 4,933 | 7,694 | 39.07% | 25.86% | 1.0744 | 0.6532 | 6.38% | 7.62% | 51.35% |
| 5 | LightGBM | 12,627 | 4,987 | 7,640 | 39.49% | 26.30% | 1.0723 | 0.6519 | 6.01% | 8.36% | 49.53% |
| 5 | CatBoost | 12,627 | 4,941 | 7,686 | 39.13% | 24.30% | 1.0803 | 0.6577 | 7.52% | 14.17% | 47.74% |
| 5 | Random forest | 12,627 | 4,948 | 7,679 | 39.19% | 24.82% | 1.0734 | 0.6529 | 6.64% | 3.26% | 52.18% |
| 5 | Equal-weight ensemble | 12,627 | 4,994 | 7,633 | 39.55% | 24.58% | 1.0719 | 0.6517 | 6.15% | 23.00% | 46.56% |
| 20 | Fit prevalence | 11,847 | 4,767 | 7,080 | 40.24% | 19.13% | 1.0734 | 0.6527 | 6.87% | 100.00% | 40.24% |
| 20 | Regime prior | 11,847 | 4,767 | 7,080 | 40.24% | 19.13% | 1.0785 | 0.6568 | 6.98% | 100.00% | 40.24% |
| 20 | Trailing-class persistence | 11,847 | 4,405 | 7,442 | 37.18% | 34.62% | 1.2748 | 0.7936 | 31.00% | 100.00% | 37.18% |
| 20 | Logistic regression | 11,847 | 4,760 | 7,087 | 40.18% | 19.39% | 1.0957 | 0.6676 | 10.51% | 2.33% | 43.12% |
| 20 | XGBoost | 11,847 | 4,765 | 7,082 | 40.22% | 19.14% | 1.0997 | 0.6736 | 12.09% | 26.98% | 39.08% |
| 20 | LightGBM | 11,847 | 4,763 | 7,084 | 40.20% | 19.16% | 1.1018 | 0.6742 | 11.88% | 27.98% | 39.67% |
| 20 | CatBoost | 11,847 | 4,766 | 7,081 | 40.23% | 19.13% | 1.0957 | 0.6693 | 11.39% | 24.17% | 43.61% |
| 20 | Random forest | 11,847 | 4,767 | 7,080 | 40.24% | 19.13% | 1.0883 | 0.6642 | 10.39% | 94.64% | 39.86% |
| 20 | Equal-weight ensemble | 11,847 | 4,767 | 7,080 | 40.24% | 19.13% | 1.0937 | 0.6682 | 11.19% | 13.92% | 41.12% |

ECE measures mean top-class confidence against observed accuracy in ten fixed probability bins. Statistical baseline rows report all decisions. A dash means the experiment produced no retained forecasts. Three-class macro F1 uses the original directional label and includes every decision.

<details><summary>BUY, SELL and HOLD precision, recall and F1 for each candidate and baseline</summary>

| Sessions | Model | Class | Precision | Recall | F1 | Observed support |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | BUY | 37.96% | 100.00% | 55.03% | 4,872 |
| 1 | Fit prevalence | SELL | — | 0.00% | 0.00% | 4,807 |
| 1 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | Regime prior | BUY | 37.96% | 100.00% | 55.03% | 4,872 |
| 1 | Regime prior | SELL | — | 0.00% | 0.00% | 4,807 |
| 1 | Regime prior | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | Trailing-class persistence | BUY | 37.33% | 37.40% | 37.36% | 4,872 |
| 1 | Trailing-class persistence | SELL | 38.29% | 38.22% | 38.25% | 4,807 |
| 1 | Trailing-class persistence | HOLD | 26.46% | 26.46% | 26.46% | 3,156 |
| 1 | Logistic regression | BUY | 38.50% | 80.56% | 52.10% | 4,872 |
| 1 | Logistic regression | SELL | 34.14% | 18.74% | 24.20% | 4,807 |
| 1 | Logistic regression | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | XGBoost | BUY | 38.72% | 78.10% | 51.78% | 4,872 |
| 1 | XGBoost | SELL | 33.70% | 21.09% | 25.95% | 4,807 |
| 1 | XGBoost | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | LightGBM | BUY | 39.25% | 70.67% | 50.47% | 4,872 |
| 1 | LightGBM | SELL | 35.14% | 29.71% | 32.19% | 4,807 |
| 1 | LightGBM | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | CatBoost | BUY | 39.25% | 73.71% | 51.23% | 4,872 |
| 1 | CatBoost | SELL | 34.83% | 26.71% | 30.23% | 4,807 |
| 1 | CatBoost | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | Random forest | BUY | 39.38% | 71.82% | 50.87% | 4,872 |
| 1 | Random forest | SELL | 35.34% | 29.04% | 31.88% | 4,807 |
| 1 | Random forest | HOLD | — | 0.00% | 0.00% | 3,156 |
| 1 | Equal-weight ensemble | BUY | 38.88% | 75.55% | 51.34% | 4,872 |
| 1 | Equal-weight ensemble | SELL | 34.32% | 24.05% | 28.28% | 4,807 |
| 1 | Equal-weight ensemble | HOLD | — | 0.00% | 0.00% | 3,156 |
| 5 | Fit prevalence | BUY | 40.10% | 100.00% | 57.25% | 5,064 |
| 5 | Fit prevalence | SELL | — | 0.00% | 0.00% | 4,831 |
| 5 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | Regime prior | BUY | 40.10% | 100.00% | 57.25% | 5,064 |
| 5 | Regime prior | SELL | — | 0.00% | 0.00% | 4,831 |
| 5 | Regime prior | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | Trailing-class persistence | BUY | 37.69% | 37.72% | 37.71% | 5,064 |
| 5 | Trailing-class persistence | SELL | 35.73% | 35.71% | 35.72% | 4,831 |
| 5 | Trailing-class persistence | HOLD | 22.11% | 22.11% | 22.11% | 2,732 |
| 5 | Logistic regression | BUY | 40.65% | 89.81% | 55.97% | 5,064 |
| 5 | Logistic regression | SELL | 38.87% | 11.57% | 17.83% | 4,831 |
| 5 | Logistic regression | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | XGBoost | BUY | 39.88% | 79.72% | 53.16% | 5,064 |
| 5 | XGBoost | SELL | 35.80% | 18.55% | 24.43% | 4,831 |
| 5 | XGBoost | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | LightGBM | BUY | 40.12% | 79.94% | 53.42% | 5,064 |
| 5 | LightGBM | SELL | 37.01% | 19.44% | 25.49% | 4,831 |
| 5 | LightGBM | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | CatBoost | BUY | 39.86% | 85.51% | 54.38% | 5,064 |
| 5 | CatBoost | SELL | 34.62% | 12.65% | 18.53% | 4,831 |
| 5 | CatBoost | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | Random forest | BUY | 39.72% | 84.04% | 53.94% | 5,064 |
| 5 | Random forest | SELL | 36.21% | 14.32% | 20.53% | 4,831 |
| 5 | Random forest | HOLD | — | 0.00% | 0.00% | 2,732 |
| 5 | Equal-weight ensemble | BUY | 40.07% | 86.33% | 54.73% | 5,064 |
| 5 | Equal-weight ensemble | SELL | 36.27% | 12.88% | 19.00% | 4,831 |
| 5 | Equal-weight ensemble | HOLD | — | 0.00% | 0.00% | 2,732 |
| 20 | Fit prevalence | BUY | 40.24% | 100.00% | 57.39% | 4,767 |
| 20 | Fit prevalence | SELL | — | 0.00% | 0.00% | 4,550 |
| 20 | Fit prevalence | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | Regime prior | BUY | 40.24% | 100.00% | 57.39% | 4,767 |
| 20 | Regime prior | SELL | — | 0.00% | 0.00% | 4,550 |
| 20 | Regime prior | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | Trailing-class persistence | BUY | 40.88% | 42.67% | 41.75% | 4,767 |
| 20 | Trailing-class persistence | SELL | 41.01% | 40.70% | 40.86% | 4,550 |
| 20 | Trailing-class persistence | HOLD | 22.04% | 20.51% | 21.25% | 2,530 |
| 20 | Logistic regression | BUY | 40.20% | 99.41% | 57.25% | 4,767 |
| 20 | Logistic regression | SELL | 36.21% | 0.46% | 0.91% | 4,550 |
| 20 | Logistic regression | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | XGBoost | BUY | 40.23% | 99.94% | 57.37% | 4,767 |
| 20 | XGBoost | SELL | 16.67% | 0.02% | 0.04% | 4,550 |
| 20 | XGBoost | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | LightGBM | BUY | 40.24% | 99.85% | 57.36% | 4,767 |
| 20 | LightGBM | SELL | 16.67% | 0.07% | 0.13% | 4,550 |
| 20 | LightGBM | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | CatBoost | BUY | 40.23% | 99.98% | 57.38% | 4,767 |
| 20 | CatBoost | SELL | 0.00% | 0.00% | 0.00% | 4,550 |
| 20 | CatBoost | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | Random forest | BUY | 40.24% | 100.00% | 57.39% | 4,767 |
| 20 | Random forest | SELL | — | 0.00% | 0.00% | 4,550 |
| 20 | Random forest | HOLD | — | 0.00% | 0.00% | 2,530 |
| 20 | Equal-weight ensemble | BUY | 40.24% | 100.00% | 57.39% | 4,767 |
| 20 | Equal-weight ensemble | SELL | — | 0.00% | 0.00% | 4,550 |
| 20 | Equal-weight ensemble | HOLD | — | 0.00% | 0.00% | 2,530 |

</details>

<details><summary>Final accuracy by Nifty regime</summary>

| Sessions | Model | Bearish | Sideways | Bullish |
| --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 39.19% (3,200) | 39.67% (4,717) | 35.52% (4,918) |
| 1 | Regime prior | 39.19% (3,200) | 39.67% (4,717) | 35.52% (4,918) |
| 1 | Trailing-class persistence | 36.75% (3,200) | 34.98% (4,717) | 33.92% (4,918) |
| 1 | Logistic regression | 40.62% (3,200) | 37.55% (4,717) | 35.69% (4,918) |
| 1 | XGBoost | 40.78% (3,200) | 36.89% (4,717) | 36.07% (4,918) |
| 1 | LightGBM | 39.84% (3,200) | 36.97% (4,717) | 37.66% (4,918) |
| 1 | CatBoost | 39.66% (3,200) | 38.16% (4,717) | 36.72% (4,918) |
| 1 | Random forest | 39.50% (3,200) | 37.40% (4,717) | 37.96% (4,918) |
| 1 | Equal-weight ensemble | 40.03% (3,200) | 37.06% (4,717) | 36.76% (4,918) |
| 5 | Fit prevalence | 41.91% (3,200) | 41.73% (4,613) | 37.35% (4,814) |
| 5 | Regime prior | 41.91% (3,200) | 41.73% (4,613) | 37.35% (4,814) |
| 5 | Trailing-class persistence | 32.66% (3,200) | 33.06% (4,613) | 34.67% (4,814) |
| 5 | Logistic regression | 44.53% (3,200) | 40.30% (4,613) | 37.87% (4,814) |
| 5 | XGBoost | 42.41% (3,200) | 42.19% (4,613) | 33.86% (4,814) |
| 5 | LightGBM | 42.59% (3,200) | 41.92% (4,613) | 35.11% (4,814) |
| 5 | CatBoost | 44.34% (3,200) | 40.65% (4,613) | 34.21% (4,814) |
| 5 | Random forest | 41.66% (3,200) | 41.75% (4,613) | 35.09% (4,814) |
| 5 | Equal-weight ensemble | 43.69% (3,200) | 41.43% (4,613) | 35.00% (4,814) |
| 20 | Fit prevalence | 38.31% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | Regime prior | 38.31% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | Trailing-class persistence | 41.72% (3,200) | 37.61% (3,938) | 33.74% (4,709) |
| 20 | Logistic regression | 38.50% (3,200) | 42.84% (3,938) | 39.10% (4,709) |
| 20 | XGBoost | 38.25% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | LightGBM | 38.19% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | CatBoost | 38.28% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | Random forest | 38.31% (3,200) | 42.81% (3,938) | 39.39% (4,709) |
| 20 | Equal-weight ensemble | 38.31% (3,200) | 42.81% (3,938) | 39.39% (4,709) |

</details>

### Confidence, tuning and class thresholds

| Sessions | Frozen model | Development accuracy | Development baseline | Development log loss | Threshold | Margin | Development supported | Final confidence coverage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Equal-weight ensemble | 40.19% | 39.37% | 1.0511 | 42.00% | 3.00% | Yes | 39.62% |
| 5 | Logistic regression | 40.12% | 43.29% | 1.0564 | 55.00% | 8.00% | No | 12.23% |
| 20 | Logistic regression | 47.54% | 48.80% | 1.0376 | 60.00% | 8.00% | Yes | 2.33% |

The development label experiment below changes the actual class target. Raw accuracy can rise simply because the most common outcome gets more frequent. Compare the logistic model against the regime baseline in the same row. The primary holdout remained on the legacy target. In development, the wider one-session band improved accuracy by 4.79 percentage points relative to that band's regime prior; the volatility band made HOLD dominant and produced almost no gain over its prior. The wider band remains an unverified hypothesis for a future study.

| Sessions | Band | SELL / HOLD / BUY | Logistic accuracy | Regime baseline | Δ | Macro F1 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | narrow | 13,487 / 3,576 / 14,397 | 44.39% | 44.47% | -0.08 pp | 29.86% |
| 1 | legacy | 11,878 / 6,822 / 12,760 | 39.29% | 39.37% | -0.08 pp | 30.32% |
| 1 | wide | 8,895 / 12,844 / 9,721 | 44.13% | 39.34% | +4.79 pp | 36.22% |
| 1 | volatility | 5,489 / 19,761 / 6,210 | 62.82% | 62.81% | +0.01 pp | 25.82% |
| 5 | narrow | 12,701 / 3,066 / 14,653 | 44.47% | 46.07% | -1.60 pp | 28.82% |
| 5 | legacy | 11,269 / 5,981 / 13,170 | 39.94% | 41.33% | -1.39 pp | 26.68% |
| 5 | wide | 8,522 / 11,575 / 10,323 | 39.94% | 36.94% | +3.00 pp | 35.04% |
| 5 | volatility | 5,336 / 18,223 / 6,861 | 59.54% | 59.90% | -0.36 pp | 25.98% |
| 20 | narrow | 10,047 / 2,323 / 14,150 | 50.95% | 44.33% | +6.62 pp | 27.92% |
| 20 | legacy | 8,879 / 4,699 / 12,942 | 47.54% | 39.95% | +7.59 pp | 26.12% |
| 20 | wide | 6,716 / 9,138 / 10,666 | 40.86% | 37.01% | +3.85 pp | 32.26% |
| 20 | volatility | 4,090 / 15,245 / 7,185 | 55.87% | 57.48% | -1.61 pp | 29.32% |

The narrow, legacy and wide bands use ±0.2%, ±0.4% and ±0.8% × √horizon. The volatility band uses ±max(0.4%, half of ATR as a fraction of price) × √horizon.

<details><summary>Grid search mean validation log loss (both parameter settings)</summary>

| Sessions | Family | Parameter candidates and fold-mean log loss | Chosen |
| --- | --- | --- | --- |
| 1 | Logistic regression | 0.05 = 1.05292; 0.5 = 1.05331 | 0.05 |
| 1 | XGBoost | 3 = 1.05401; 5 = 1.05616 | 3 |
| 1 | LightGBM | 7 = 1.05302; 15 = 1.05519 | 7 |
| 1 | CatBoost | 4 = 1.05443; 6 = 1.05246 | 6 |
| 1 | Random forest | 4 = 1.05450; 7 = 1.05437 | 7 |
| 5 | Logistic regression | 0.05 = 1.05658; 0.5 = 1.05657 | 0.5 |
| 5 | XGBoost | 3 = 1.08992; 5 = 1.07760 | 5 |
| 5 | LightGBM | 7 = 1.08481; 15 = 1.08311 | 15 |
| 5 | CatBoost | 4 = 1.08215; 6 = 1.06975 | 6 |
| 5 | Random forest | 4 = 1.06702; 7 = 1.07853 | 4 |
| 20 | Logistic regression | 0.05 = 1.03780; 0.5 = 1.03828 | 0.05 |
| 20 | XGBoost | 3 = 1.05513; 5 = 1.05641 | 3 |
| 20 | LightGBM | 7 = 1.05726; 15 = 1.05496 | 15 |
| 20 | CatBoost | 4 = 1.06128; 6 = 1.06870 | 4 |
| 20 | Random forest | 4 = 1.06220; 7 = 1.07345 | 4 |

</details>

<details><summary>Reliability by confidence bin for each frozen candidate</summary>

| Sessions | Candidate | Confidence bin | Count | Mean confidence | Observed accuracy |
| --- | --- | --- | --- | --- | --- |
| 1 | Equal-weight ensemble | 30–40% | 6,245 | 37.81% | 34.33% |
| 1 | Equal-weight ensemble | 40–50% | 5,414 | 44.14% | 39.51% |
| 1 | Equal-weight ensemble | 50–60% | 1,092 | 53.15% | 46.25% |
| 1 | Equal-weight ensemble | 60–70% | 81 | 63.26% | 59.26% |
| 1 | Equal-weight ensemble | 70–80% | 3 | 73.69% | 33.33% |
| 5 | Logistic regression | 30–40% | 2,134 | 38.89% | 37.96% |
| 5 | Logistic regression | 40–50% | 7,145 | 44.65% | 38.77% |
| 5 | Logistic regression | 50–60% | 2,609 | 53.75% | 42.78% |
| 5 | Logistic regression | 60–70% | 581 | 63.89% | 56.11% |
| 5 | Logistic regression | 70–80% | 126 | 74.15% | 50.79% |
| 5 | Logistic regression | 80–90% | 20 | 83.39% | 60.00% |
| 5 | Logistic regression | 90–100% | 12 | 94.43% | 75.00% |
| 20 | Logistic regression | 30–40% | 41 | 39.14% | 29.27% |
| 20 | Logistic regression | 40–50% | 5,309 | 46.84% | 37.92% |
| 20 | Logistic regression | 50–60% | 6,217 | 53.52% | 42.01% |
| 20 | Logistic regression | 60–70% | 271 | 62.06% | 43.91% |
| 20 | Logistic regression | 70–80% | 7 | 73.02% | 28.57% |
| 20 | Logistic regression | 80–90% | 2 | 82.70% | 100.00% |

</details>

### Paper strategy results after costs

Accepted BUY actions enter at the next session's open and exit at the horizon close. SELL and HOLD do not open shorts. Each stock starts with ₹100,000 and uses at most 25% of available cash and 1% of prior-session volume. Positions cannot overlap for the same stock. Win rate is the share of closed, net-positive trades. Sharpe uses daily sleeve-aggregated equity, a zero risk-free rate and 252 sessions. Drawdowns use the running account peak.

The cost model applies ₹20 delivery brokerage per side, intraday brokerage capped at ₹20 or 0.1%, STT, exchange and regulatory charges, buy-side stamp duty, GST and an assumed ₹20 delivery depository fee plus applicable GST. Base slippage is 10 bps per side and stress uses 20 bps. This reference scenario does not reproduce individual historical contract notes or market depth. [Upstox cost and brokerage schedules](https://upstox.com/brokerage-charges/)

Nifty 50 gross close-to-close return over the test window was 5.70%. This contextual reference carries full market exposure and differs from the policies' 25% sleeve allocation cap.

| Sessions | Model or baseline | Trades | Win rate | Net return | Sharpe | Max drawdown | Stress net return | Late/open exits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fit prevalence | 12,830 | 33.81% | -26.34% | -10.4568 | 26.34% | -34.52% | 0/0 |
| 1 | Regime prior | 12,830 | 33.81% | -26.34% | -10.4568 | 26.34% | -34.52% | 0/0 |
| 1 | Trailing-class persistence | 4,879 | 31.73% | -12.20% | -10.4640 | 12.20% | -16.06% | 0/0 |
| 1 | Logistic regression | 4,009 | 38.61% | -8.27% | -5.3711 | 8.48% | -11.45% | 0/0 |
| 1 | XGBoost | 5,094 | 37.93% | -10.66% | -6.3005 | 10.68% | -14.51% | 0/0 |
| 1 | LightGBM | 4,076 | 38.35% | -8.34% | -5.6749 | 8.38% | -11.56% | 0/0 |
| 1 | CatBoost | 4,859 | 37.29% | -10.50% | -6.4484 | 10.52% | -14.20% | 0/0 |
| 1 | Random forest | 5,099 | 37.62% | -10.77% | -6.5935 | 10.79% | -14.60% | 0/0 |
| 1 | Equal-weight ensemble | 5,085 | 37.70% | -10.69% | -6.3567 | 10.72% | -14.49% | 0/0 |
| 5 | Fit prevalence | 2,537 | 39.34% | -10.36% | -3.2438 | 10.77% | -12.47% | 0/0 |
| 5 | Regime prior | 2,537 | 39.34% | -10.36% | -3.2438 | 10.77% | -12.47% | 0/0 |
| 5 | Trailing-class persistence | 1,458 | 39.78% | -5.61% | -3.0297 | 5.85% | -6.90% | 0/0 |
| 5 | Logistic regression | 493 | 49.09% | -0.27% | -0.1807 | 2.32% | -0.72% | 0/0 |
| 5 | XGBoost | 379 | 53.83% | 0.45% | 0.4565 | 1.10% | 0.12% | 0/0 |
| 5 | LightGBM | 379 | 49.34% | 0.08% | 0.0891 | 1.13% | -0.27% | 1/0 |
| 5 | CatBoost | 516 | 45.54% | -0.91% | -0.7085 | 2.20% | -1.37% | 0/0 |
| 5 | Random forest | 170 | 54.12% | 0.65% | 0.7454 | 0.58% | 0.49% | 0/0 |
| 5 | Equal-weight ensemble | 786 | 45.93% | -1.55% | -0.9553 | 3.05% | -2.23% | 0/0 |
| 20 | Fit prevalence | 622 | 43.73% | -2.57% | -0.7490 | 6.01% | -3.13% | 0/0 |
| 20 | Regime prior | 622 | 43.73% | -2.57% | -0.7490 | 6.01% | -3.13% | 0/0 |
| 20 | Trailing-class persistence | 418 | 48.80% | -0.58% | -0.2287 | 4.08% | -0.96% | 0/0 |
| 20 | Logistic regression | 59 | 52.54% | -0.30% | -0.4306 | 0.77% | -0.35% | 0/0 |
| 20 | XGBoost | 411 | 46.23% | -1.56% | -0.6160 | 4.65% | -1.94% | 0/0 |
| 20 | LightGBM | 434 | 46.54% | -0.81% | -0.3091 | 3.98% | -1.21% | 0/0 |
| 20 | CatBoost | 286 | 49.65% | -0.04% | -0.0111 | 2.79% | -0.30% | 0/0 |
| 20 | Random forest | 622 | 45.98% | -2.07% | -0.5962 | 5.76% | -2.65% | 0/0 |
| 20 | Equal-weight ensemble | 240 | 46.25% | -0.57% | -0.3211 | 2.72% | -0.75% | 0/0 |

The highest five-session strategy return in the final comparison was random forest at +0.65% base and +0.49% stressed, with 3.26% decision coverage and 39.19% raw accuracy versus the 40.10% baseline. Five-session XGBoost returned +0.45% base and +0.12% stressed, with 7.62% coverage and 39.07% accuracy. These were secondary candidates. The frozen five-session selection was logistic regression. The table preserves the positive and negative secondary results without selecting a replacement on holdout.

### Outcome availability and reproducibility

| Sessions | First signal | Last signal | Unscorable due to missing future price | Observed |return| ≥35% |
| --- | --- | --- | --- | --- |
| 1 | 2024-07-01 | 2025-06-27 | 1 | 1 |
| 5 | 2024-07-01 | 2025-06-23 | 1 | 5 |
| 20 | 2024-07-01 | 2025-06-02 | 1 | 31 |

Equities evaluated: ABB, ADANIPORTS, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BAJFINANCE, BEL, BERGEPAINT, BHARTIARTL, BPCL, BRITANNIA, CHOLAFIN, CIPLA, DABUR, DIVISLAB, DRREDDY, EICHERMOT, HCLTECH, HDFCBANK, HEROMOTOCO, HINDALCO, HINDUNILVR, ICICIBANK, IDEA, INDUSINDBK, INFY, IOC, ITC, JSWSTEEL, KOTAKBANK, LT, LUPIN, M&M, MARUTI, MUTHOOTFIN, NESTLEIND, NMDC, NTPC, ONGC, POWERGRID, RELIANCE, SBIN, SIEMENS, SUNPHARMA, TATASTEEL, TCS, TECHM, TITAN, VEDL, VOLTAS, WIPRO. Missing requested provider reference: NIFTYAUTO. Large realized moves remain in scoring. The quality gate uses recent information available when issuing a signal. The data cannot establish prospective performance, adjustment quality, or execution at the scenario prices.

Run the research-only dependencies from `apps/api/requirements-research.txt`. With the authorized token in the process environment, run `PYTHONPATH=. python scripts/research_prediction_data.py /private/development.json --development`, then `PYTHONPATH=. python scripts/run_prediction_research.py tune /private/development.json /private/frozen.json`. Fetch the final dataset after the freeze with the same data command without `--development`. If a previously available series fails the full-range download, `PYTHONPATH=. python scripts/recover_research_history.py /private/development.json /private/final.json /private/repaired.json` retries only the holdout range and keeps the known prefix. Score the validated final artifact once with `PYTHONPATH=. python scripts/run_prediction_research.py final /private/final.json /private/frozen.json --output /private/results.json`. The executable creates a receipt and refuses a second score under the same manifest path. Store the licensed bar files and token securely outside Git.

Frozen manifest SHA-256 `75ca23154b4fb5721e11c05746a85f5a7dccc6430af9a6939c19d9384926aa52`. Final provider snapshot SHA-256 `d592148d21223f9d88bb0cb7d15c6b830ef874c2bb4b37610628dcbae1034234`.


Verification completed with 78 Pytest checks, 7 Vitest checks, Ruff, ESLint, TypeScript and the optimized frontend build. The research tests cover causality, purged folds, confidence-based abstention, blind feed recovery, fee-aware paper accounting and the exclusive holdout receipt. Existing runtime prediction behavior remains in place.

## Targeted five-session follow-up

**Completed 14 December 2026 IST. No candidate passed the release gate.** Production retains the existing models. The cohort, dates, metrics, models and promotion conditions were registered before training. [Targeted research protocol](docs/targeted-prediction-protocol.md)

The earlier 52-stock study's five-session Random Forest returned **0.65%** at **3.26%** coverage. The frozen forest in this follow-up returned **-0.80%** after costs, with **43.13% accuracy vs 43.22%** for fit prevalence. The paired interval on the accuracy difference was **-1.35 pp to +1.63 pp**. The studies use distinct eras, trading caps and gate settings.

### Data quality, membership and corporate actions

- Authorized development history runs from 2009 through 2014 with validation folds in 2012, 2013 and 2014. The reserved 1 January 2015–30 December 2016 period predates both earlier studies. It was downloaded and scored once after freezing the executable and development settings. An eligibility minimum of 200 validated bars by 31 December 2011 excluded MUTHOOTFIN before training and left **51 stocks across 11 sectors**. [Upstox Historical Candle Data V3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- There were 495 benchmark sessions and 24,990 scheduled stock opportunities. Both endpoint prices were present for 24,698 opportunities. The frozen rolling-feature rules excluded rows with insufficient lookback after data gaps, leaving 17,113 comparable model and baseline decisions. A further 146 feature-ready rows lacked an outcome. Nifty Auto returned 378 invalid bars. Malformed and duplicate bars remained missing, and the validation did not filter by future returns or forecast errors. The incomplete inputs constrain the inference.
- Official notices confirm IDEA entered CNX Nifty on 27 March 2015 and EICHERMOT entered while VEDL exited Nifty 50 on 1 April 2016. These dated events establish why current constituents cannot represent historical membership. Full point-in-time coverage including delistings remains unverified. [March 2015 notice](https://www.niftyindices.com/docs/default-source/press-release-upload/ind_prs20022015.pdf) and [April 2016 notice](https://www.niftyindices.com/Press_Release/ind_prs22022016_2.pdf)
- NSE documented the 10-for-1 SBIN split and Infosys documented a 1-for-1 June 2015 bonus. Upstox prices were continuous across both events. Older raw NSE archives for those exact pairs were unavailable. [SBIN exchange circular](https://archives.nseindia.com/content/circulars/FAOP28084.pdf) and [Infosys annual report](https://www.infosys.com/content/dam/infosys-web/en/investors/reports-filings/annual-report/annual/Documents/AR-2017/shareholder-information.html)
- Available raw exchange archives verified the exact 1.5× change in ITC's adjustment factor across its 1-for-2 bonus window. Over the sampled Infosys dividend window the price return matched raw NSE once both days were put on the same split-adjusted scale, so that window carries the dividend-related price move. The simulation focuses on price returns. A full corporate action and dividend ledger was unavailable. Timestamped point-in-time fundamental and sentiment features were also unavailable across the cohort and were excluded. [ITC release](https://itcportal.com/media-centre/press-releases/financial-results-for-the-quarter-and-year-ended-31st-march--2012.html), [Infosys book-closure notice](https://www.infosys.com/investors/reports-filings/annual-report/annual/documents/infosys-ar-16.pdf#page=212) and [NSE cash-equity archives](https://www.nseindia.in/static/resources/historical-reports-capital-market-daily-monthly-archives)

| Sample | Window | Upstox move | NSE raw move | Raw-to-provider factor change |
| --- | --- | --- | --- | --- |
| SBIN split | 2014-11-19 to 2014-11-20 | 2.08% | — | — |
| INFY bonus | 2015-06-12 to 2015-06-15 | 0.30% | — | — |
| INFY dividend | 2016-06-08 to 2016-06-09 | -4.25% | -4.25% | 1.0000 |
| ITC bonus | 2016-06-30 to 2016-07-01 | 2.75% | -31.50% | 1.5000 |

### Coverage and development-only threshold study

In the previous holdout, 8,865 of 12,627 forest decisions fell below 50% confidence. They could never pass the 55% cutoff. The previous 40–50% bin averaged 44.27% confidence with 36.18% actual accuracy. Applying both decision gates to the same new predictions isolates the coverage effect.

| Frozen forest gate | Coverage | Retained accuracy | Matched baseline | Confidence vetoes | Margin vetoes |
| --- | --- | --- | --- | --- | --- |
| 55% confidence and 8-point margin | 2.02% | 44.80% | 44.22% | 16,767 | 0 |
| 34% confidence and 12-point margin | 27.00% | 44.02% | 42.33% | 0 | 12,492 |

The new gate withheld 12,492 of 17,113 scored decisions. When missing rolling inputs are included in the denominator, 4,621 accepted, scorable decisions represent **18.71%** of endpoint-complete opportunities. The accepted decisions beat the matched prior by +1.69 pp, while the all-decision accuracy fell short of prevalence.

The band comparison uses development data and each band has its own labels. The untouched final test kept the original band.

| Band | SELL / HOLD / BUY | Forest accuracy | Fit prevalence | Regime prior | Macro F1 |
| --- | --- | --- | --- | --- | --- |
| legacy | 6,389 / 3,715 / 8,353 | 42.29% | 45.26% | 45.26% | 29.87% |
| wide | 4,876 / 6,863 / 6,718 | 39.03% | 36.00% | 37.39% | 31.56% |
| volatility | 2,908 / 11,113 / 4,436 | 60.16% | 60.21% | 60.21% | 25.16% |

The wide band beat both statistical baselines on the wider development label. The ATR band made HOLD dominant, so higher raw accuracy came with a dominant-class baseline that did slightly better. The wider label has no final estimate.

### Locked holdout metrics

| Model | Correct | Incorrect | Accuracy | Macro F1 | Log loss | Brier | ECE | Coverage | Retained accuracy | Matched prior |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Random Forest | 7,381 | 9,732 | 43.13% | 24.08% | 1.0603 | 0.6432 | 1.48% | 27.00% | 44.02% | 42.33% |
| Ridge return regression | 7,398 | 9,715 | 43.23% | 20.14% | 1.0587 | 0.6419 | 2.16% | 0.27% | 55.32% | 55.32% |
| Volatility-adjusted regression | 7,396 | 9,717 | 43.22% | 20.14% | 1.0599 | 0.6423 | 2.40% | 0.00% | — | — |
| LightGBM ranker | 7,397 | 9,716 | 43.22% | 20.12% | 1.0573 | 0.6408 | 1.68% | 11.21% | 48.05% | 48.05% |
| Fit prevalence | 7,397 | 9,716 | 43.22% | 20.12% | 1.0580 | 0.6410 | 0.51% | 100.00% | 43.22% | — |
| Regime prior | 6,539 | 10,574 | 38.21% | 27.77% | 1.0632 | 0.6453 | 5.18% | 100.00% | 38.21% | — |
| Trailing persistence | 5,815 | 11,298 | 33.98% | 31.95% | 1.3026 | 0.8206 | 34.07% | 100.00% | 33.98% | — |

The prevalence rule wins when directional probabilities cluster near the class mix. Lower calibration error alone does not show useful ranking or profitability. ECE is the weighted confidence-to-accuracy gap across ten bins.

<details><summary>BUY, SELL and HOLD precision, recall and F1</summary>

| Model | Class | Precision | Recall | F1 | Observed |
| --- | --- | --- | --- | --- | --- |
| Random Forest | BUY | 43.49% | 93.36% | 59.33% | 7,397 |
| Random Forest | SELL | 38.56% | 7.75% | 12.90% | 6,131 |
| Random Forest | HOLD | — | 0.00% | 0.00% | 3,585 |
| Ridge return regression | BUY | 43.23% | 99.99% | 60.36% | 7,397 |
| Ridge return regression | SELL | 50.00% | 0.03% | 0.07% | 6,131 |
| Ridge return regression | HOLD | — | 0.00% | 0.00% | 3,585 |
| Volatility-adjusted regression | BUY | 43.22% | 99.96% | 60.35% | 7,397 |
| Volatility-adjusted regression | SELL | 28.57% | 0.03% | 0.07% | 6,131 |
| Volatility-adjusted regression | HOLD | — | 0.00% | 0.00% | 3,585 |
| LightGBM ranker | BUY | 43.22% | 100.00% | 60.36% | 7,397 |
| LightGBM ranker | SELL | — | 0.00% | 0.00% | 6,131 |
| LightGBM ranker | HOLD | — | 0.00% | 0.00% | 3,585 |
| Fit prevalence | BUY | 43.22% | 100.00% | 60.36% | 7,397 |
| Fit prevalence | SELL | — | 0.00% | 0.00% | 6,131 |
| Fit prevalence | HOLD | — | 0.00% | 0.00% | 3,585 |
| Regime prior | BUY | 41.47% | 57.70% | 48.26% | 7,397 |
| Regime prior | SELL | 33.29% | 37.04% | 35.07% | 6,131 |
| Regime prior | HOLD | — | 0.00% | 0.00% | 3,585 |
| Trailing persistence | BUY | 40.16% | 40.44% | 40.30% | 7,397 |
| Trailing persistence | SELL | 33.08% | 32.88% | 32.98% | 6,131 |
| Trailing persistence | HOLD | 22.63% | 22.54% | 22.58% | 3,585 |

</details>

### Development settings and calibration

The selected forest used depth 4, 100 observations per leaf and the compact 21-feature input. Raw probabilities won the development calibration comparison. The other candidates used separate calibration data and multinomial mappings.

| Candidate | Parameters | Calibration | Develop. accuracy | Develop. coverage | Gate supported |
| --- | --- | --- | --- | --- | --- |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'core'} | raw | 42.29% | 31.65% | Yes |
| Ridge return regression | {'alpha': 300} | multinomial | 43.67% | 9.87% | No |
| Volatility-adjusted regression | {'leaves': 7} | multinomial | 43.96% | 8.44% | No |
| LightGBM ranker | {'leaves': 7} | multinomial | 43.54% | 67.24% | Yes |

<details><summary>All grid settings and mean forward-fold log losses</summary>

| Candidate | Parameters | Calibration | Mean loss |
| --- | --- | --- | --- |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'core'} | raw | 1.05940 |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'core'} | temperature | 1.05946 |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'core'} | multinomial | 1.07002 |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'full'} | raw | 1.08752 |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'full'} | temperature | 1.07032 |
| Random Forest | {'depth': 4, 'leaf': 100, 'group': 'full'} | multinomial | 1.06512 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'core'} | raw | 1.06755 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'core'} | temperature | 1.06426 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'core'} | multinomial | 1.07036 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'full'} | raw | 1.11651 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'full'} | temperature | 1.07617 |
| Random Forest | {'depth': 7, 'leaf': 65, 'group': 'full'} | multinomial | 1.07107 |
| Ridge return regression | {'alpha': 30} | multinomial | 1.10040 |
| Ridge return regression | {'alpha': 300} | multinomial | 1.09749 |
| Volatility-adjusted regression | {'leaves': 7} | multinomial | 1.08068 |
| Volatility-adjusted regression | {'leaves': 15} | multinomial | 1.08322 |
| LightGBM ranker | {'leaves': 7} | multinomial | 1.06342 |
| LightGBM ranker | {'leaves': 15} | multinomial | 1.06464 |

</details>

### Regression, stock ranking and regimes

| Return forecast | MAE | RMSE |
| --- | --- | --- |
| Ridge return regression | 3.14% | 4.28% |
| Volatility-adjusted regression | 3.12% | 4.26% |
| Zero return | 3.10% | 4.23% |
| Fit mean | 3.09% | 4.21% |

| Rank score | Sessions | Mean daily Spearman | Gross top 3 minus bottom 3 |
| --- | --- | --- | --- |
| Random Forest | 328 | 0.0452 | 0.34% |
| Ridge return regression | 328 | 0.0343 | 0.12% |
| Volatility-adjusted regression | 328 | 0.0309 | 0.32% |
| LightGBM ranker | 328 | 0.0287 | 0.37% |
| Sector-relative momentum | 328 | -0.0218 | -0.19% |

Market regime is assigned from the trailing Nifty 50 20-session return at the forecast close. Readings above +2% are bullish, below −2% bearish, and the rest sideways. The adaptive return target scales the five-session return by signal-time ATR. The comparison measures gross five-session return separation on dates with enough scored names. The paper policy is long-only and uses the cost model below. The regressors did not beat the fit-mean return baseline on either MAE or RMSE.

| Forest Nifty regime | Scored | Raw accuracy | Coverage | Retained accuracy |
| --- | --- | --- | --- | --- |
| Bearish | 3,409 | 45.59% | 47.46% | 46.79% |
| Sideways | 6,821 | 45.59% | 20.80% | 44.89% |
| Bullish | 6,883 | 39.47% | 23.01% | 40.40% |

### Paper trading and cost sensitivity

Up to three qualifying BUY signals per day enter at the next open and exit after five sessions. The simulator uses delivery brokerage, taxes, exchange charges and 10 bps slippage per side. Provider-adjusted historical bars cannot establish the original share counts, depth or broker contract costs for every order. Stress doubles slippage. Sharpe is annualized from daily marked equity at a zero risk-free rate. [Upstox brokerage and charges](https://upstox.com/brokerage-charges/)

| Strategy | Closed trades | Win rate | Net return | Sharpe | Max drawdown | Stressed net return |
| --- | --- | --- | --- | --- | --- | --- |
| Random Forest | 342 | 45.03% | -0.80% | -0.9946 | 1.13% | -1.12% |
| Ridge return regression | 15 | 60.00% | -0.07% | -0.2455 | 0.22% | -0.08% |
| Volatility-adjusted regression | 0 | — | 0.00% | — | 0.00% | 0.00% |
| LightGBM ranker | 359 | 42.34% | -0.84% | -0.9225 | 1.60% | -1.18% |
| Fit prevalence | 277 | 39.71% | -1.15% | -2.0948 | 1.25% | -1.39% |
| Regime prior | 210 | 38.57% | -0.98% | -1.9474 | 1.09% | -1.16% |
| Trailing persistence | 423 | 43.74% | -1.06% | -1.2097 | 1.46% | -1.46% |
| Sector-relative momentum | 360 | 42.22% | -1.34% | -1.6719 | 1.67% | -1.67% |

The forest cleared the coverage rule. It failed the raw accuracy and paired interval requirement, proper scores, positive cost-adjusted performance and the point-in-time data audit. The adaptive-return policy held cash because its confidence rule generated no trades.

### Retraining, versions and reproduction

A historical monthly worker run wrote research-only version ddf93664d3bf0b4d072b with four private candidate artifacts. A repeat in the same month skipped training. The registry records fit and calibration cutoffs, cohort features, data and executable hashes, library versions and artifact checksums. The worker can watch private snapshot updates hourly and register at most one version per month and manifest.

Use the scripts targeted_research_data.py development, run_targeted_research.py tune, targeted_research_data.py holdout with --freeze, and run_targeted_research.py final in that order. Set PYTHONPATH=. and supply the authorized token only in the process environment. The final receipt prevents a repeat under the same manifest path. The candidate_retrain_worker.py command accepts the private snapshot, manifest and registry paths. Pass --watch for an hourly check or --as-of for a historical run. Candidate storage remains outside production serving.

Frozen manifest SHA-256 30217691b216cc178397bc824333affc0a212bf2f3362283fae747cadd1ec577. Final snapshot SHA-256 6499d34a24add42e6e593b7d3ecc6585a5a373066f279de7803f8f5782f35467.


Verification passed with 82 Pytest checks, 7 Vitest checks, Ruff, ESLint, TypeScript and the optimized frontend build. An attempted second score under the same receipt was rejected before evaluation. The monthly worker published a private version and skipped a repeat run.
