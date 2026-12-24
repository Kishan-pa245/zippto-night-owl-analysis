# Project Completion Report

## Execution status

The local pipeline was executed successfully on 22 December 2026. It inspected the raw inputs, created raw and processed data layers, cleaned and validated the data, calculated all 12 business answers, and exported 12 separate CSV result files.

Live MySQL loading was not executed because no MySQL server or credentials were available in the environment. The Python and SQL integration is complete and activates when all required `MYSQL_*` environment variables are set.

## Raw and cleaned counts

- Raw order rows: 340,249
- Exact duplicate order rows removed: 1,133
- Duplicate order rows removed across duplicate IDs: 3,702
- Raw UTC timestamp rows: 102,224
- Test rows removed: 911
- Cancelled rows removed: 8,725
- Refund rows after test/cancelled filtering and before order-ID de-duplication: 10,086
- Refund rows retained in the final cleaned dataset: 10,005 (81 duplicate-order refund rows were removed)
- Conflicting duplicate order IDs: 0 after cleaning investigation
- Final cleaned order rows: 326,986
- Final validation checks: all passed

## Data quality

City values are standardized to Bengaluru, Mumbai, Gurugram, and Hyderabad. Timestamp parsing completed with no null IST timestamps. The cleaned dataset contains no test or cancelled orders and no exact duplicate rows.

## Answers and SQL queries

The answer files are in `business_analysis_results/`; each linked query is in `sql/03_business_analysis.sql`.

| # | Answer | Query |
|---|---|---|
| 1 | 316,981 delivered orders | [Q1](../sql/03_business_analysis.sql#L1) |
| 2 | Bengaluru 32,119,888.75; Mumbai 29,161,024.59; Gurugram 17,013,914.02; Hyderabad 16,812,980.89 | [Q2](../sql/03_business_analysis.sql#L6) |
| 3 | 16.89% night orders (29,343 / 173,726) | [Q3](../sql/03_business_analysis.sql#L20) |
| 4 | Average GMV: night 475.08; day 575.30 | [Q4](../sql/03_business_analysis.sql#L31) |
| 5 | On-time: night 80.31%; day 66.58% | [Q5](../sql/03_business_analysis.sql#L39) |
| 6 | Fully loaded contribution/order: night -22.78; day 97.17 | [Q6](../sql/03_business_analysis.sql#L49) |
| 7 | Hyderabad, -53.96 per night order | [Q7](../sql/03_business_analysis.sql#L82) |
| 8 | 85.72% repeat (7,687 / 8,968 night customers) | [Q8](../sql/03_business_analysis.sql#L116) |
| 9 | Refund rate: night 3.71%; day 1.66% | [Q9](../sql/03_business_analysis.sql#L130) |
| 10 | 3,702 duplicate order rows removed | [Q10](../sql/03_business_analysis.sql#L143) |
| 11 | 102,224 raw UTC timestamp rows | [Q11](../sql/03_business_analysis.sql#L148) |
| 12 | Orders per assigned user: control 0.650129; free delivery 0.746706; lift 14.855% | [Q12](../sql/03_business_analysis.sql#L153) |

## M1: Data quality accounting

The issue-level counts and fixes are in [`extended_analysis/data_quality_issue_summary.csv`](extended_analysis/data_quality_issue_summary.csv). Key results: raw rows 340,249; cleaned rows 326,986; 13 city spellings/casings standardized to four cities; 102,224 UTC timestamps converted to IST; 917 raw test rows (911 removed after exact de-duplication) and 8,793 raw cancelled rows (8,725 removed after test filtering and exact de-duplication; 30 test-cancelled rows were already excluded as tests); 10,086 refund rows remained after test/cancelled filtering, and 10,005 are in final cleaned data after order-ID de-duplication. The 1,133 exact duplicates and 3,702 duplicate-order extra rows overlap; do not add them as separate removals.

## M2: Contribution margin by city and hour band

The detailed 24-row city/hour-band output is [`extended_analysis/contribution_margin_by_city_hour_band.csv`](extended_analysis/contribution_margin_by_city_hour_band.csv). Hour bands are four-hour blocks. Night store costs include 57 nights, 16 night-enabled stores, and store-nights with no orders.

| City | Night orders | Night store cost (INR) | Fully loaded night margin/order (INR) |
|---|---:|---:|---:|
| Bengaluru | 10,070 | 524,400 | -2.68 |
| Mumbai | 8,973 | 524,400 | -10.43 |
| Gurugram | 5,239 | 524,400 | -52.41 |
| Hyderabad | 5,061 | 524,400 | -53.96 |

Night orders are not fully loaded margin-positive overall: **-22.78 INR/order**. Day hour-band margins are positive in all four cities.

## M4: Experiment readout

Assignment was close to even: 20,902 control and 21,098 free-delivery users. City mix, pre-launch delivered order frequency, and pre-launch GMV had absolute standardized differences below 0.1 in the measured checks. The user-level effects and confidence intervals are in [`extended_analysis/experiment_effects.csv`](extended_analysis/experiment_effects.csv).

| Night outcome | Control | Free delivery | Free minus control (95% CI) | p-value |
|---|---:|---:|---:|---:|
| Conversion | 21.18% | 21.53% | +0.35 pp (-0.43, +1.14) | 0.377 |
| Orders per assigned user | 0.6501 | 0.7467 | +0.0966 (+0.0670, +0.1262) | <0.001 |
| AOV per night order (INR) | 474.54 | 475.54 | +0.99 (-4.21, +6.19) | 0.708 |
| Variable contribution per assigned user (INR) | 40.30 | 27.82 | -12.48 (-14.16, -10.80) | <0.001 |

Variable contribution uses 22% of (GMV minus discount), actual delivery fee, rider cost, and packaging; it excludes shared fixed night-store overhead. Fully loaded night economics, including that overhead, are reported under M2. P-values use large-sample normal approximations with user-level standard errors; AOV is estimated as a customer-clustered ratio.

Weekly lift is descriptive in [`extended_analysis/experiment_weekly_novelty.csv`](extended_analysis/experiment_weekly_novelty.csv): orders-per-user lift fell from 36.57% in week 1 to approximately zero in week 8. The week-8-minus-week-1 treatment effect on orders/user was -0.0291 (95% CI -0.0371 to -0.0210; p<0.001), consistent with a novelty effect. This is a first-to-last-week contrast, not a claim that every intermediate week declined monotonically.

## M5-M7: Dashboard and narrative deliverables

The CSV outputs support the answers and analysis, but the interactive dashboard and public share links still need to be created. Build the dashboard from cleaned order-level data and dimensions, not only from aggregated answer CSVs. The CFO recommendation and AI-verification note are provided separately in [`CFO_MEMO.md`](CFO_MEMO.md) and [`AI_JUDGMENT.md`](AI_JUDGMENT.md).
