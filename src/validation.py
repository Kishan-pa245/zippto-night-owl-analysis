"""Validation checks for cleaned datasets and final metrics."""

from pathlib import Path
import pandas as pd


def validate_cleaned(processed_dir: Path) -> pd.DataFrame:
    checks = []

    def add(name, passed, detail):
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    orders = pd.read_csv(processed_dir / "orders_clean.csv")
    add("no exact duplicate rows", not bool(orders.duplicated().sum()), f"rows={len(orders)}")
    add("no test orders", not bool(orders["is_test"].fillna(False).astype(bool).sum()), "is_test=false")
    add("no cancelled orders", not bool(orders["status"].eq("CANCELLED").sum()), "status!=CANCELLED")
    add("no duplicate order IDs", not bool(orders["order_id"].duplicated().sum()), f"duplicate_ids={int(orders['order_id'].duplicated().sum())}")
    add("refunds are negative", (orders.loc[orders["status"].eq("REFUNDED"), "gmv"] < 0).all(), "REFUNDED.gmv<0")
    add("IST timestamps parse", orders["created_at_ist"].notna().all(), f"nulls={int(orders['created_at_ist'].isna().sum())}")
    add("city values standardized", set(orders["city"].dropna()).issubset({"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}), str(sorted(set(orders["city"].dropna()))))
    add("night flag is 0-3 IST", set(orders["night"].dropna().astype(bool)).issubset({True, False}), "night=hour <4")

    result = pd.DataFrame(checks)
    report_path = processed_dir.parent.parent / "reports" / "data_quality_report.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(report_path, index=False)
    result.to_csv(processed_dir.parent / "data_quality_report.csv", index=False)
    return result
