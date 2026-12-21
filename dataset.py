"""Generate and validate the canonical RiskVision loan dataset."""

import numpy as np
import pandas as pd

NUMERIC = {
    "annual_income": (1, None),
    "loan_amount": (1, None),
    "credit_score": (300, 850),
    "debt_to_income": (0, 2),
    "interest_rate": (0, 1),
    "term_months": (1, 360),
    "employment_years": (0, 65),
    "prior_delinquencies": (0, None),
}
CATEGORICAL = ["purpose", "home_ownership"]
FEATURES = [*NUMERIC, *CATEGORICAL]
COLUMNS = ["loan_id", "origination_date", *FEATURES, "defaulted"]


def generate(n=60_000, seed=42):
    rng = np.random.default_rng(seed)
    stress = rng.normal(size=n) + 1.1 * rng.binomial(1, 0.15, n)
    income = np.exp(11.0 - 0.18 * stress + rng.normal(0, 0.44, n)).round()
    amount = np.clip(np.exp(9.15 + 0.14 * stress + rng.normal(0, 0.66, n)), 800, 55_000).round()
    credit = np.clip(706 - 53 * stress + rng.normal(0, 28, n), 300, 850).round()
    dti = np.clip(0.25 + 0.105 * stress + rng.normal(0, 0.072, n), 0.01, 0.95)
    rate = np.clip(0.103 + 0.043 * stress + rng.normal(0, 0.026, n), 0.035, 0.34)
    term = np.where(rng.random(n) < 0.28, 60, 36)
    employment = np.clip(7 - 1.4 * stress + rng.normal(0, 3, n), 0, 32).round(1)
    prior = rng.poisson(np.exp(-1.7 + 0.64 * stress))
    purpose = rng.choice(
        ["Auto", "Business", "Debt consolidation", "Home improvement", "Personal"],
        n,
        p=[0.14, 0.09, 0.38, 0.15, 0.24],
    )
    home = rng.choice(["Mortgage", "Own", "Rent"], n, p=[0.46, 0.14, 0.40])
    dates = pd.Timestamp("2020-01-01") + pd.to_timedelta(rng.integers(0, 2192, n), unit="D")
    # The simulation sets the label. No outcome is provided to the model as an input.
    log_odds = (
        -4.8
        + 1.10 * (700 - credit) / 55
        + 0.95 * (dti - 0.25) / 0.1
        + 0.82 * (rate - 0.10) / 0.05
        + 0.55 * np.log(amount / income * 6)
        + 0.34 * prior
        + 0.35 * (term == 60)
        + 0.42 * (purpose == "Business")
        + 0.13 * (dates.year - 2020)
        + rng.normal(0, 0.55, n)
    )
    defaulted = rng.binomial(1, 1 / (1 + np.exp(-log_odds)))
    records = pd.DataFrame(
        {
            "loan_id": [f"RV-{i:06d}" for i in range(1, n + 1)],
            "origination_date": dates,
            "annual_income": income,
            "loan_amount": amount,
            "credit_score": credit,
            "debt_to_income": dti.round(4),
            "interest_rate": rate.round(4),
            "term_months": term,
            "employment_years": employment,
            "prior_delinquencies": prior,
            "purpose": purpose,
            "home_ownership": home,
            "defaulted": defaulted,
        }
    )
    for column in ["annual_income", "credit_score", "employment_years", "home_ownership"]:
        records.loc[rng.random(n) < 0.025, column] = np.nan
    return records[COLUMNS]


def clean_features(records):
    if missing := set(FEATURES) - set(records):
        raise ValueError("Missing feature columns: " + ", ".join(sorted(missing)))
    cleaned = pd.DataFrame(index=records.index)
    for name, (minimum, maximum) in NUMERIC.items():
        original = records[name].replace(r"^\s*$", np.nan, regex=True)
        values = pd.to_numeric(original, errors="coerce").astype(float)
        invalid = original.notna() & (~np.isfinite(values) | (values < minimum))
        if maximum is not None:
            invalid |= values > maximum
        if name in {"term_months", "prior_delinquencies", "credit_score"}:
            invalid |= values.notna() & (values % 1 != 0)
        if invalid.any():
            raise ValueError(f"{name} contains {invalid.sum()} invalid value(s)")
        cleaned[name] = values
    for name in CATEGORICAL:
        values = records[name].astype("string").str.strip()
        values = values.mask(values == "")
        cleaned[name] = values.astype(object).where(values.notna(), np.nan)
    return cleaned[FEATURES]


def clean_loans(records):
    if missing := set(COLUMNS) - set(records):
        raise ValueError("Missing loan columns: " + ", ".join(sorted(missing)))
    clean = clean_features(records)
    clean["loan_id"] = records["loan_id"].astype("string").str.strip()
    clean["origination_date"] = pd.to_datetime(
        records["origination_date"], format="%Y-%m-%d", errors="raise"
    )
    clean["defaulted"] = pd.to_numeric(records["defaulted"], errors="raise")
    clean = clean[COLUMNS].drop_duplicates().reset_index(drop=True)
    if (
        clean["loan_id"].isna().any()
        or clean["loan_id"].eq("").any()
        or clean["loan_id"].duplicated().any()
    ):
        raise ValueError("Each loan_id must be nonempty and unique after removing identical rows")
    if clean["origination_date"].isna().any() or not clean["defaulted"].isin([0, 1]).all():
        raise ValueError("Each row needs a valid date and a defaulted label of 0 or 1")
    if clean[["loan_amount", "purpose"]].isna().any().any():
        raise ValueError("Loan amount and purpose are required for portfolio reporting")
    clean["defaulted"] = clean["defaulted"].astype(int)
    return clean.sort_values(["origination_date", "loan_id"]).reset_index(drop=True)
