CREATE UNIQUE INDEX loan_id_idx ON loans (loan_id);
CREATE INDEX loan_segment_idx ON loans (origination_month, purpose);
CREATE INDEX loan_risk_idx ON loans (risk_band);

CREATE VIEW portfolio_overview AS
SELECT COUNT(*) AS loans, SUM(defaulted) AS defaults,
       AVG(defaulted) AS default_rate, SUM(loan_amount) AS principal,
       SUM(loan_amount * defaulted) AS defaulted_principal
FROM loans;

CREATE VIEW portfolio_by_purpose AS
SELECT purpose, COUNT(*) AS loans, SUM(defaulted) AS defaults,
       AVG(defaulted) AS default_rate, SUM(loan_amount) AS principal
FROM loans GROUP BY purpose;

CREATE VIEW monthly_performance AS
SELECT origination_month, COUNT(*) AS loans, SUM(defaulted) AS defaults,
       AVG(defaulted) AS default_rate, SUM(loan_amount) AS principal
FROM loans GROUP BY origination_month;

CREATE VIEW heldout_risk_bands AS
SELECT risk_band, COUNT(*) AS loans, SUM(defaulted) AS defaults,
       AVG(defaulted) AS default_rate, AVG(default_probability) AS mean_score,
       SUM(loan_amount) AS principal
FROM loans WHERE cohort = 'Test' GROUP BY risk_band;

CREATE VIEW heldout_confusion_matrix AS
SELECT defaulted AS actual, predicted_default AS predicted, COUNT(*) AS loans
FROM loans WHERE cohort = 'Test' GROUP BY defaulted, predicted_default;

CREATE VIEW preview_segments AS
SELECT origination_month, purpose, risk_band, COUNT(*) AS loans,
       SUM(defaulted) AS defaults, SUM(loan_amount) AS principal,
       SUM(loan_amount * defaulted) AS defaulted_principal
FROM loans GROUP BY origination_month, purpose, risk_band;
