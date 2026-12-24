"""MySQL schema, loading, and query execution helpers."""

import os
from pathlib import Path
import pandas as pd


def get_connection():
    import mysql.connector
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        autocommit=False,
    )


def execute_sql_file(connection, sql_path: Path):
    sql = sql_path.read_text(encoding="utf-8")
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    cursor = connection.cursor()
    try:
        for statement in statements:
            cursor.execute(statement)
        connection.commit()
    finally:
        cursor.close()


def execute_analysis(connection, sql_path: Path, output_dir: Path):
    """Execute each statement in a MySQL analysis file and export its result set."""
    import re

    output_dir.mkdir(parents=True, exist_ok=True)
    sql = sql_path.read_text(encoding="utf-8")
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    cursor = connection.cursor()
    try:
        for index, statement in enumerate(statements, start=1):
            comment_match = re.match(r"^--\s*(\d+)\.", statement)
            title = comment_match.group(1) if comment_match else str(index)
            cursor.execute(statement)
            if cursor.description:
                columns = [description[0] for description in cursor.description]
                rows = cursor.fetchall()
                frame = pd.DataFrame(rows, columns=columns)
                frame.to_csv(output_dir / f"q{int(title):02d}_mysql.csv", index=False)
    finally:
        cursor.close()


def load_processed(connection, processed_dir: Path):
    cursor = connection.cursor()
    try:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in ("orders", "experiment_assignment", "cost_rider_by_hour", "riders", "stores", "customers"):
            cursor.execute(f"TRUNCATE TABLE {table}")
        cursor.execute("TRUNCATE TABLE cost_sheet")
        cursor.execute("TRUNCATE TABLE data_quality_audit")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

        replacements = {
            "customers": "customers.csv",
            "stores": "stores.csv",
            "riders": "riders.csv",
            "experiment_assignment": "experiment_assignment.csv",
            "cost_rider_by_hour": "cost_rider_by_hour.csv",
        }
        for table, filename in replacements.items():
            df = pd.read_csv(processed_dir / filename)
            df = df.where(pd.notna(df), None)
            cols = list(df.columns)
            placeholders = ",".join(["%s"] * len(cols))
            names = ",".join(f"`{c}`" for c in cols)
            sql = f"INSERT INTO `{table}` ({names}) VALUES ({placeholders})"
            cursor.executemany(sql, [tuple(row) for row in df.itertuples(index=False, name=None)])

        cost = pd.read_csv(processed_dir / "cost_sheet.csv")
        cost = cost[["gross_margin_on_goods", "packaging_cost_per_order", "night_store_cost_per_store_per_night_inr"]]
        cursor.execute(
            "INSERT INTO cost_sheet (gross_margin_on_goods, packaging_cost_per_order, night_store_cost_per_store_per_night_inr) VALUES (%s,%s,%s)",
            tuple(cost.iloc[0]),
        )

        audit = pd.read_csv(processed_dir / "cleaning_audit.csv")
        cursor.executemany(
            "INSERT INTO data_quality_audit (metric, metric_value) VALUES (%s,%s)",
            [(str(r.metric), int(r.value)) for r in audit.itertuples(index=False)],
        )

        df = pd.read_csv(processed_dir / "orders_clean.csv")
        df = df.where(pd.notna(df), None)
        cols = [c for c in df.columns if c not in ("night", "since_launch")]
        cols = [c for c in cols if c in ("order_id","customer_id","store_id","rider_id","city","created_at","source_system","status","gmv","discount","delivery_fee","promo_code","promised_minutes","delivered_minutes","is_test","created_at_ist")]
        placeholders = ",".join(["%s"] * len(cols))
        names = ",".join(f"`{c}`" for c in cols)
        sql = f"INSERT INTO `orders` ({names}) VALUES ({placeholders})"
        cursor.executemany(sql, [tuple(row) for row in df[cols].itertuples(index=False, name=None)])
        connection.commit()
    finally:
        cursor.close()
