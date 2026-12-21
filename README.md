# RiskVision AI

A machine learning project for loan default prediction and financial risk analysis.

RiskVision AI explores how borrower and loan characteristics relate to default risk. It uses a synthetic dataset of 60,000 loans, compares two classification models and presents the results through an offline HTML dashboard, SQLite and Power BI.

## What it does

- Cleans and preprocesses loan records.
- Trains logistic regression and histogram gradient boosting models.
- Evaluates predictions on a separate test period.
- Scores new loan applications from a CSV file.
- Generates an interactive browser dashboard and a five-page Power BI report.

**Tech stack:** Python, Pandas, NumPy, Scikit-learn, Joblib, SQLite, SQL, HTML and Power BI.

## Quick demo (no Python required)

1. Click **Code → Download ZIP** on GitHub and extract the downloaded folder.
2. Open the extracted project folder.
3. Open [outputs/dashboard.html](outputs/dashboard.html) in your browser.
4. Use the filters to explore the loan portfolio. Try selecting **2025** and **Auto**.

The dashboard displays precomputed results. You do not need to start a server or train a model just to view it.

## Run the project locally

### 1. Get the project

Download and extract the ZIP as described above, or clone the repository using Git:

```bash
git clone https://github.com/PremNSharma/RiskVisionAI.git
cd RiskVisionAI
```

### 2. Install the prerequisites

- [Python 3.12](https://www.python.org/downloads/) (64-bit recommended)
- A terminal or an editor such as [VS Code](https://code.visualstudio.com/) (optional)
- [Power BI Desktop](https://powerbi.microsoft.com/desktop/) (optional, Windows only)

Open a terminal inside the folder containing `riskvision.py` and `requirements.txt`.

### 3. Windows (PowerShell)

Check that Python 3.12 is available:

```powershell
py -3.12 --version
py -3.12 -m venv .venv
```

If `py` is not recognized, run `python --version`. If it reports Python 3.12, use `python -m venv .venv` instead. If it reports a different version, select or install Python 3.12 first.

Install the dependencies, train the model and score the example applications:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe riskvision.py train
.\.venv\Scripts\python.exe riskvision.py score --csv example_applications.csv
```

### 4. macOS or Linux

```bash
python3.12 --version
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python riskvision.py train
.venv/bin/python riskvision.py score --csv example_applications.csv
```

Run the commands one at a time. The virtual environment only needs to be created once. These commands use its Python executable directly, so activation is not required.

## View the results

| Output | How to open it |
|---|---|
| [HTML dashboard](outputs/dashboard.html) | Open locally in a browser and refresh after training. |
| [Power BI project](outputs/powerbi/RiskVision.pbip) | Open in Power BI Desktop with both companion folders beside it, then select Refresh. |
| [SQLite database](outputs/riskvision.sqlite) | Open in a SQLite client to explore the loan table and six reporting views. |

Training writes to `outputs/` by default. Close any open SQLite database before rebuilding it on Windows.

## Troubleshooting

| Problem | What to try |
|---|---|
| Python or py is not recognized | Install Python 3.12, enable PATH during setup and reopen your terminal. |
| Dependency installation fails | Check the Python version and recreate the virtual environment with Python 3.12 if necessary. |
| requirements.txt is not found | Open the terminal in the extracted project folder. |
| PowerShell blocks activation | Use the direct Python executable commands above; activation is unnecessary. |
| Dashboard shows old results | Run training again and refresh the browser. |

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

## Limitations

This is an educational project using simulated loan data, not a production credit scoring system. The reported metrics describe the bundled dataset and should not be treated as evidence of performance on real borrowers. Real-world use would require independent validation, fairness checks and calibration.

## Author

Prem Sharma — [GitHub](https://github.com/PremNSharma)
