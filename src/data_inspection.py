"""Read-only dataset profiling for the Zippto Night Owl project."""

from pathlib import Path
import json
import pandas as pd


def inspect_csv(path: Path) -> dict:
    df = pd.read_csv(path)
    out = {
        "file": path.name,
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": "|".join(df.columns),
        "missing_cells": int(df.isna().sum().sum()),
        "exact_duplicate_rows": int(df.duplicated().sum()),
    }
    if "order_id" in df.columns:
        out["duplicate_order_id_rows"] = int(df["order_id"].duplicated(keep=False).sum())
        out["unique_duplicate_order_ids"] = int(df.loc[df["order_id"].duplicated(keep=False), "order_id"].nunique())
    return out


def inspect_all(raw_dir: Path, report_path: Path) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    results = []
    detail_frames = []
    category_frames = []
    status_frames = []
    type_frames = []
    timestamp_frames = []

    for path in sorted(raw_dir.glob("*.csv")):
        df = pd.read_csv(path)
        results.append(inspect_csv(path))
        missing = df.isna().sum().rename("missing_count").to_frame()
        missing.insert(0, "file", path.name)
        missing.insert(1, "column", missing.index)
        missing["missing_pct"] = missing["missing_count"] / len(df) * 100
        detail_frames.append(missing.reset_index(drop=True))
        types = pd.DataFrame({
            "file": path.name,
            "column": df.columns,
            "pandas_dtype": [str(df[c].dtype) for c in df.columns],
        })
        type_frames.append(types)
        for column in df.columns:
            if df[column].nunique(dropna=True) <= 100:
                categories = df[column].value_counts(dropna=False).rename("count").to_frame()
                categories.insert(0, "file", path.name)
                categories.insert(1, "column", column)
                categories.insert(2, "value", categories.index.astype(str))
                category_frames.append(categories.reset_index(drop=True))
        if "status" in df.columns:
            status = df["status"].value_counts(dropna=False).rename("count").to_frame()
            status.insert(0, "file", path.name)
            status.insert(1, "status", status.index.astype(str))
            status_frames.append(status.reset_index(drop=True))
        if "created_at" in df.columns:
            utc_count = int(df["created_at"].astype(str).str.endswith("Z").sum())
            timestamp_frames.append(pd.DataFrame([{
                "file": path.name,
                "utc_z_rows": utc_count,
                "non_utc_rows": len(df) - utc_count,
                "null_rows": int(df["created_at"].isna().sum()),
            }]))

    for path in sorted(raw_dir.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            json.load(handle)
        results.append({"file": path.name, "rows": 1, "columns": 1, "missing_cells": 0, "exact_duplicate_rows": 0})

    summary = pd.DataFrame(results)
    summary.to_csv(report_path, index=False)
    if detail_frames:
        pd.concat(detail_frames, ignore_index=True).to_csv(
            report_path.with_name("data_quality_missing.csv"), index=False
        )
    if type_frames:
        pd.concat(type_frames, ignore_index=True).to_csv(report_path.with_name("column_information.csv"), index=False)
    if category_frames:
        pd.concat(category_frames, ignore_index=True).to_csv(report_path.with_name("unique_category_values.csv"), index=False)
    if status_frames:
        pd.concat(status_frames, ignore_index=True).to_csv(report_path.with_name("status_distribution.csv"), index=False)
    if timestamp_frames:
        pd.concat(timestamp_frames, ignore_index=True).to_csv(report_path.with_name("timestamp_format_analysis.csv"), index=False)
    return {"summary": summary, "missing": pd.concat(detail_frames, ignore_index=True) if detail_frames else pd.DataFrame()}
