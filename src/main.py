"""Entry point for the complete local analytics and optional MySQL pipeline."""

from pathlib import Path
import os
import sys
import logging

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data_inspection import inspect_all
from data_cleaning import clean_orders, clean_dimensions
from extended_analysis import run_extended_analysis
from validation import validate_cleaned
from database import get_connection, execute_sql_file, load_processed, execute_analysis


ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
RESULTS = REPORTS / "business_analysis_results"
SQL = ROOT / "sql"
LOGS = ROOT / "logs"

LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def setup_logging():
    LOGS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(LOGS / "pipeline.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def export_metric(name, frame):
    RESULTS.mkdir(parents=True, exist_ok=True)
    frame.to_csv(RESULTS / name, index=False)


def calculate_business_results():
    orders = pd.read_csv(PROCESSED / "orders_clean.csv")
    orders["created_at_ist"] = pd.to_datetime(orders["created_at_ist"], errors="coerce")
    customers = pd.read_csv(PROCESSED / "customers.csv")
    stores = pd.read_csv(PROCESSED / "stores.csv")
    riders = pd.read_csv(PROCESSED / "riders.csv")
    experiment = pd.read_csv(PROCESSED / "experiment_assignment.csv")
    rider_cost = pd.read_csv(PROCESSED / "cost_rider_by_hour.csv")
    cost = pd.read_csv(PROCESSED / "cost_sheet.csv").iloc[0]

    since = orders["created_at_ist"].ge(LAUNCH)
    delivered = orders["status"].eq("DELIVERED")
    delivered_all = orders.loc[delivered].copy()
    delivered_since = orders.loc[delivered & since].copy()
    delivered_since["night"] = delivered_since["created_at_ist"].dt.hour.lt(4)

    export_metric("q01_delivered_orders.csv", pd.DataFrame({"delivered_orders": [len(delivered_all)]}))

    net_gmv = (
        orders.loc[since]
        .assign(gmv_signed=orders.loc[since].apply(
            lambda r: r["gmv"] if r["status"] == "DELIVERED" else r["gmv"] if r["status"] == "REFUNDED" else 0,
            axis=1,
        ))
        .groupby("city", as_index=False)["gmv_signed"].sum()
        .rename(columns={"gmv_signed": "net_gmv"})
        .sort_values("net_gmv", ascending=False)
        .reset_index(drop=True)
    )
    net_gmv["rank"] = net_gmv["net_gmv"].rank(method="dense", ascending=False).astype(int)
    export_metric("q02_net_gmv_by_city.csv", net_gmv)

    night_count = int(delivered_since["night"].sum())
    night_share = pd.DataFrame({"night_order_count":[night_count], "total_delivered_orders":[len(delivered_since)],
                                "night_order_pct":[round(100.0*night_count/len(delivered_since),2) if len(delivered_since) else 0]})
    export_metric("q03_night_share.csv", night_share)

    aov = delivered_since.groupby("night", as_index=False)["gmv"].mean()
    aov["period"] = np.where(aov["night"], "night", "day")
    aov = aov[["period","gmv"]].rename(columns={"gmv":"average_gmv"}).round(2)
    export_metric("q04_average_order_value.csv", aov)

    on_time = delivered_since.assign(on_time=delivered_since["delivered_minutes"].le(delivered_since["promised_minutes"]))
    on_time = on_time.groupby("night", as_index=False)["on_time"].mean()
    on_time["on_time_pct"] = on_time["on_time"] * 100
    on_time["period"] = np.where(on_time["night"], "night", "day")
    export_metric("q05_on_time_pct.csv", on_time[["period","on_time_pct"]].round(2))

    delivered_since = delivered_since.merge(rider_cost, left_on=delivered_since["created_at_ist"].dt.hour, right_on="hour", how="left")
    delivered_since["net_revenue"] = cost["gross_margin_on_goods"] * (delivered_since["gmv"] - delivered_since["discount"]) + delivered_since["delivery_fee"]
    delivered_since["packaging_cost"] = cost["packaging_cost_per_order"]

    end_date = orders.loc[since, "created_at_ist"].dt.normalize().max()
    night_count_days = int((end_date - LAUNCH.normalize()).days + 1)
    enabled_night_stores = stores.loc[stores["night_enabled"].astype(bool)].copy()
    total_night_store_cost = len(enabled_night_stores) * night_count_days * cost["night_store_cost_per_store_per_night_inr"]

    margin = delivered_since.assign(
        order_contribution=delivered_since["net_revenue"] - delivered_since["rider_cost_per_order"] - delivered_since["packaging_cost"]
    )
    cm = []
    for period, is_night in (("night", True), ("day", False)):
        subset = margin.loc[margin["night"].eq(is_night)]
        store_cost = total_night_store_cost if is_night else 0
        value = (subset["order_contribution"].sum() - store_cost) / len(subset) if len(subset) else 0
        cm.append({"period":period, "contribution_margin_per_order":round(value,2)})
    export_metric("q06_contribution_margin.csv", pd.DataFrame(cm))

    city_rows = []
    for city in sorted(delivered_since["city"].unique()):
        subset = margin.loc[(margin["night"]) & (margin["city"].eq(city))]
        enabled = enabled_night_stores.loc[enabled_night_stores["city"].eq(city)]
        city_store_cost = len(enabled) * night_count_days * cost["night_store_cost_per_store_per_night_inr"]
        value = (subset["order_contribution"].sum() - city_store_cost) / len(subset) if len(subset) else 0
        city_rows.append({"city":city, "cm_per_night_order":round(value,2), "night_orders":len(subset)})
    city_cm = pd.DataFrame(city_rows).sort_values("cm_per_night_order")
    export_metric("q07_most_negative_city.csv", city_cm.head(1))

    night_customers = delivered_since.loc[delivered_since["night"]].groupby("customer_id").size()
    repeat = pd.DataFrame({
        "customers_with_night_orders":[len(night_customers)],
        "repeat_customers":[int(night_customers.ge(2).sum())],
        "night_repeat_rate_pct":[round(100.0*night_customers.ge(2).mean(),2) if len(night_customers) else 0],
    })
    export_metric("q08_night_repeat_rate.csv", repeat)

    refund = orders.loc[since & orders["status"].isin(["DELIVERED","REFUNDED"])].copy()
    refund["night"] = refund["created_at_ist"].dt.hour.lt(4)
    refund_rows = []
    for period, is_night in (("night", True), ("day", False)):
        subset = refund.loc[refund["night"].eq(is_night)]
        gmv = subset.loc[subset["status"].eq("DELIVERED"), "gmv"].sum()
        refunded_gmv = subset.loc[subset["status"].eq("REFUNDED"), "gmv"].abs().sum()
        refund_rows.append({"period":period, "gmv":round(gmv,2), "refunded_gmv":round(refunded_gmv,2),
                            "refund_rate_pct":round(100.0*refunded_gmv/gmv,2) if gmv else 0})
    export_metric("q09_refund_rate.csv", pd.DataFrame(refund_rows))

    audit = pd.read_csv(PROCESSED / "cleaning_audit.csv")
    duplicate_removed = int(audit.loc[audit["metric"].eq("duplicate_order_rows_removed"), "value"].iloc[0])
    export_metric("q10_duplicate_order_rows_removed.csv", pd.DataFrame({"duplicate_order_rows_removed":[duplicate_removed]}))

    raw_orders = pd.read_csv(RAW / "orders.csv")
    utc_count = int(raw_orders["created_at"].astype(str).str.endswith("Z").sum())
    export_metric("q11_raw_utc_timestamp_rows.csv", pd.DataFrame({"raw_utc_timestamp_rows":[utc_count]}))

    night_delivered = delivered_since.loc[delivered_since["night"]].groupby("customer_id").size()
    experiment_counts = experiment.assign(night_orders=experiment["customer_id"].map(night_delivered).fillna(0))
    exp = experiment_counts.groupby("experiment_group", as_index=False).agg(
        assigned_users=("customer_id","count"),
        night_orders=("night_orders","sum"),
    )
    exp["night_orders_per_assigned_user"] = exp["night_orders"] / exp["assigned_users"]
    control = exp.loc[exp["experiment_group"].eq("control"), "night_orders_per_assigned_user"]
    free = exp.loc[exp["experiment_group"].eq("free_delivery"), "night_orders_per_assigned_user"]
    lift = (float(free.iloc[0]/control.iloc[0]-1)*100) if len(control) and len(free) and control.iloc[0] else 0
    exp["lift_pct"] = lift
    export_metric("q12_experiment_lift.csv", exp)


def run_mysql():
    if not all(os.getenv(k) for k in ("MYSQL_HOST","MYSQL_USER","MYSQL_PASSWORD","MYSQL_DATABASE")):
        logging.warning("MySQL credentials are not fully configured; live database loading skipped")
        return
    try:
        connection = get_connection()
        execute_sql_file(connection, SQL / "01_create_database.sql")
        execute_sql_file(connection, SQL / "02_create_tables.sql")
        load_processed(connection, PROCESSED)
        execute_analysis(connection, SQL / "03_business_analysis.sql", RESULTS)
        logging.info("MySQL tables created and processed datasets loaded")
        connection.close()
    except Exception as exc:
        logging.exception("MySQL phase failed: %s", exc)


def main():
    setup_logging()
    logging.info("Phase 1: inspecting datasets")
    inspect_all(RAW, REPORTS / "data_inspection.csv")
    logging.info("Phase 2: cleaning datasets")
    clean_orders(RAW / "orders.csv", PROCESSED)
    clean_dimensions(RAW, PROCESSED)
    logging.info("Phase 3: validating cleaned data")
    validation = validate_cleaned(PROCESSED)
    if not validation["passed"].all():
        raise RuntimeError("Cleaned-data validation failed")
    logging.info("Phase 4-5: calculating and exporting 12 business answers")
    calculate_business_results()
    logging.info("Phase 6: calculating extended unit economics and experiment results")
    run_extended_analysis(RAW, PROCESSED, REPORTS / "extended_analysis")
    run_mysql()
    logging.info("Pipeline completed")


if __name__ == "__main__":
    main()
