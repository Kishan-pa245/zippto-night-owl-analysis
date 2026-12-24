"""Reusable cleaning and ETL logic. Raw files are never modified."""

from pathlib import Path
import json
import pandas as pd

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")


def standardize_city(value):
    if pd.isna(value):
        return value
    key = str(value).strip().lower()
    return CITY_MAP.get(key, str(value).strip())


def parse_ist(created_at, source_system):
    text = created_at.astype(str).str.strip()
    utc_mask = text.str.endswith("Z") | source_system.astype(str).str.lower().eq("legacy_pos")
    result = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    utc_values = pd.to_datetime(text.loc[utc_mask], utc=True, errors="coerce")
    result.loc[utc_mask] = utc_values.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ist_values = pd.to_datetime(text.loc[~utc_mask], errors="coerce")
    if getattr(ist_values.dt, "tz", None) is not None:
        ist_values = ist_values.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    result.loc[~utc_mask] = ist_values
    return result


def clean_orders(raw_path: Path, processed_dir: Path) -> tuple:
    df = pd.read_csv(raw_path)
    audit = []
    raw_count = len(df)
    audit.append(("raw_rows", raw_count))

    raw_utc_count = int(df["created_at"].astype(str).str.endswith("Z").sum())
    audit.append(("raw_utc_timestamps", raw_utc_count))

    raw_exact_duplicate_count = int(df.duplicated().sum())
    exact_duplicates = df.loc[df.duplicated(keep=False)].copy()
    df = df.drop_duplicates().copy()
    audit.append(("exact_duplicate_rows_removed", raw_exact_duplicate_count))

    df["city"] = df["city"].map(standardize_city)
    df["created_at_ist"] = parse_ist(df["created_at"], df["source_system"])
    df["night"] = df["created_at_ist"].dt.hour.between(0, 4, inclusive="left")
    df["since_launch"] = df["created_at_ist"] >= LAUNCH_IST


    # Remove test orders and cancelled orders before order-level de-duplication.
    test_count = int(df["is_test"].fillna(False).astype(bool).sum())
    df = df.loc[~df["is_test"].fillna(False).astype(bool)].copy()
    audit.append(("test_rows_removed", test_count))

    cancelled_count = int(df["status"].eq("CANCELLED").sum())
    df = df.loc[~df["status"].eq("CANCELLED")].copy()
    audit.append(("cancelled_rows_removed", cancelled_count))

    refund_mask = df["status"].eq("REFUNDED")
    refunds = df.loc[refund_mask].copy()
    delivered = df.loc[~refund_mask].copy()
    audit.append(("refund_rows_preserved", len(refunds)))

    dup_mask = delivered["order_id"].duplicated(keep=False)
    duplicated = delivered.loc[dup_mask].copy()
    conflict_ids = []
    for order_id, group in duplicated.groupby("order_id"):
        comparable = group.drop(columns=["order_id", "source_system", "created_at"])
        if comparable.drop_duplicates().shape[0] > 1:
            conflict_ids.append(order_id)

    conflicts = delivered.loc[delivered["order_id"].isin(conflict_ids)].copy()
    safe = delivered.loc[~delivered["order_id"].isin(conflict_ids)].copy()
    quarantine_count = len(conflicts)

    safe = safe.sort_values(["order_id", "source_system"], ascending=[True, False])
    safe = safe.drop_duplicates("order_id", keep="first")
    audit.append(("conflicting_duplicate_ids_quarantined", len(set(conflict_ids))))
    audit.append(("conflicting_duplicate_rows_preserved", quarantine_count))
    duplicate_extra_rows = int(raw_count - pd.read_csv(raw_path)["order_id"].nunique())
    audit.append(("duplicate_order_rows_removed", duplicate_extra_rows))

    cleaned = pd.concat([safe, refunds], ignore_index=True)
    cleaned = cleaned.drop_duplicates("order_id", keep="first")
    cleaned = cleaned.sort_values(["created_at_ist", "order_id"]).reset_index(drop=True)

    processed_dir.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(processed_dir / "orders_clean.csv", index=False)
    conflicts.to_csv(processed_dir / "conflicting_order_duplicates.csv", index=False)
    exact_duplicates.to_csv(processed_dir / "exact_duplicate_audit.csv", index=False)
    pd.DataFrame(audit, columns=["metric", "value"]).to_csv(processed_dir / "cleaning_audit.csv", index=False)

    return cleaned, refunds, conflicts, pd.DataFrame(audit, columns=["metric", "value"])


def clean_dimensions(raw_dir: Path, processed_dir: Path):
    processed_dir.mkdir(parents=True, exist_ok=True)
    for name in ("customers", "stores", "riders", "experiment_assignment", "cost_rider_by_hour"):
        df = pd.read_csv(raw_dir / f"{name}.csv")
        if "city" in df.columns:
            df["city"] = df["city"].map(standardize_city)
        if name == "customers" and "signup_date" in df:
            df["signup_date"] = pd.to_datetime(df["signup_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if name == "experiment_assignment" and "assigned_at" in df:
            df["assigned_at"] = pd.to_datetime(df["assigned_at"], errors="coerce").dt.strftime("%Y-%m-%d")
        df.to_csv(processed_dir / f"{name}.csv", index=False)

    with (raw_dir / "cost_sheet.json").open("r", encoding="utf-8") as handle:
        cost_sheet = json.load(handle)
    pd.DataFrame([cost_sheet]).to_csv(processed_dir / "cost_sheet.csv", index=False)
