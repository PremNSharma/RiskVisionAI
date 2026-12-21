# RiskVision AI

**Financial risk analysis · Prem Sharma**

Which loan segment accounts for the most defaults, and which has the highest default rate? In this portfolio, debt consolidation has the most defaults (3,548), while business loans have the highest rate (17.82%). The difference comes down to volume. The portfolio includes 22,772 debt consolidation loans and 5,495 business loans.

RiskVision explores these patterns using **60,000 synthetic loans**. A Python pipeline compares two classifiers, scores later loans and exports the results to SQLite, a browser dashboard and a five-page Power BI report. The simulation defines the outcomes, so the results describe this dataset only.

## Open the reports

- For a quick demo, open `outputs/dashboard.html` in a browser. Select **2025** and **Auto** to see 1,368 loans and 225 defaults. Model validation always covers the entire test period.
- In Power BI Desktop, open `outputs/powerbi/RiskVision.pbip` with both companion folders beside it. Select **Refresh** to load the embedded summaries. Changes to the model or source data require running the Python pipeline again.
- In a SQLite client, open `outputs/riskvision.sqlite` and query the loan table or any of the six views.

## Reproduce the analysis

From this folder, run the following in Windows PowerShell with Python 3.12 installed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe riskvision.py train
.\.venv\Scripts\python.exe riskvision.py score --csv example_applications.csv
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` for the remaining commands.

Training writes to `outputs/` by default. For experiments, supply `--output practice` and score with `--model practice/model.joblib --output practice/predictions.csv`. Close an open SQLite database before rebuilding it on Windows.

## Model selection

Both classifiers fit the same 39,770 loans from 2020–2023. The preprocessing pipeline learns numeric medians and scaling parameters from the training data. Missing text becomes `Unknown` before one-hot encoding. Dates, identifiers and outcomes stay outside the feature matrix.

On 10,129 validation loans from 2024, logistic regression achieved the higher average precision (0.8025 versus 0.7993). Each model gets its own threshold by maximizing validation F1. The table shows the final results on 10,101 loans from 2025.

| Model | Accuracy | ROC AUC | Precision | Recall | F1 | Average precision |
|---|---:|---:|---:|---:|---:|---:|
| Logistic regression | 90.64% | 0.9439 | 74.49% | 71.35% | 0.7288 | 0.8156 |
| Histogram gradient boosting | 90.30% | 0.9421 | 72.10% | 73.31% | 0.7270 | 0.8092 |

The majority-class baseline achieved 82.38% accuracy. At the selected threshold of 31.61%, logistic regression caught 1,270 of 1,780 defaults and flagged 435 loans that did not default. The reporting bands use fixed cutoffs of 10% and 30%, so a high-band loan can still fall below the classification threshold.

## Project files

| Path | Purpose |
|---|---|
| `dataset.py` | Simulate the bundled portfolio, parse columns and validate data |
| `riskvision.py` | Train, compare and save models, or score an application CSV |
| `powerbi.py` | Build the Power BI model, DAX measures and five report pages |
| `sql/reporting.sql` | Create indexes, portfolio summaries and evaluation views |
| `templates/dashboard.html` | Source template for the offline report |
| `example_applications.csv` | Three applications to score |
| `outputs/` | Reproducible sample data, model, metrics and reports |

## Use a labeled CSV

Place the source in `local_data/loans.csv`. Choose split dates that give each period both outcome classes. Use a consistent observation window for the label and a single currency for all amounts.

```powershell
.\.venv\Scripts\python.exe riskvision.py train --csv local_data/loans.csv --validation-start 2024-01-01 --test-start 2025-01-01 --output practice
```

The ten model inputs appear in `example_applications.csv`. Rates and debt-to-income ratios are fractions. For example, 12% is `0.12`. Historical data also needs a unique `loan_id`, an `origination_date` in YYYY-MM-DD format and a `defaulted` outcome of 0 or 1. The reporting views require a loan amount and purpose. New application rows can use an optional `application_id`.

## Check the results in SQL

```sql
SELECT purpose, loans, defaults, ROUND(default_rate * 100, 2) AS default_pct
FROM portfolio_by_purpose
ORDER BY default_rate DESC;

SELECT risk_band, loans, ROUND(mean_score, 3) AS mean_score,
       ROUND(default_rate, 3) AS observed_rate
FROM heldout_risk_bands
ORDER BY mean_score;
```

In the high band, the mean score is 64.84% and the observed default rate is 73.04%. That gap is a reason to examine calibration before interpreting a score as an exact probability. Defaulted principal measures the original funded amount associated with defaults. Estimating realised losses would also require repayments and recoveries.
