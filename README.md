# Zippto Night Owl dataset (v1.1)

India AI Open, Round 2, Data Analyst (Build).

- `orders.csv`: about 340,000 raw order rows over 16 weeks (from 3 August 2026), with promo codes, delivery fees, promised and delivered minutes, refunds (negative rows, status REFUNDED) and real-world mess: duplicates, city spellings, UTC and IST timestamps mixed (`source_system`), test orders.
- `customers.csv`, `stores.csv`, `riders.csv`: dimensions.
- `experiment_assignment.csv`: each customer's group (`free_delivery` or `control`) for the night free-delivery experiment.
- `cost_sheet.json`, `cost_rider_by_hour.csv`: margin, packaging, night store and rider costs.
- `questions.md`: the 12 business questions and the definitions to use.

v1.1 adds `questions.md` and this README. The data files are unchanged from v1.

## Executable analytics pipeline

The complete implementation is in `src/`, `sql/`, `data/processed/`, and `reports/`.
The pipeline also exports city/hour-band contribution margins and the extended experiment readout to `reports/extended_analysis/`.

### Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Run

```powershell
python src/main.py
```

This preserves `data/raw/`, writes cleaned data to `data/processed/`, validates it, and exports all 12 answers to `reports/business_analysis_results/`.
It also exports the M1, M2, and M4 supporting tables to `reports/extended_analysis/`.

### Optional MySQL loading

Set these environment variables before running:

```powershell
$env:MYSQL_HOST="localhost"
$env:MYSQL_PORT="3306"
$env:MYSQL_USER="<user>"
$env:MYSQL_PASSWORD="<password>"
$env:MYSQL_DATABASE="zippto_night_owl"
```

The database name is created by `sql/01_create_database.sql`. Credentials are never stored in source files.

### Business conventions

- Night: 00:00 to before 04:00 IST.
- Since launch: 28 September 2026 00:00 IST.
- Tests and cancelled orders are removed.
- Refund rows are preserved as separate negative rows.
- City variants are standardized to Bengaluru, Mumbai, Gurugram, and Hyderabad.
- Conflicting duplicate order IDs are quarantined and not silently overwritten.
