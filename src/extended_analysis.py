"""Extended unit-economics and experiment analyses for the project brief."""

from pathlib import Path
import math

import numpy as np
import pandas as pd

from data_cleaning import standardize_city


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")
HOUR_BANDS = (
    "00-03 Night",
    "04-07 Early morning",
    "08-11 Morning",
    "12-15 Afternoon",
    "16-19 Evening",
    "20-23 Late evening",
)


def _normal_p_value(effect, standard_error):
    if standard_error <= 0:
        return 1.0 if effect == 0 else 0.0
    return max(math.erfc(abs(effect / standard_error) / math.sqrt(2)), 1e-300)


def _mean_effect(metric, control, treatment, unit):
    control = np.asarray(control, dtype=float)
    treatment = np.asarray(treatment, dtype=float)
    control_mean = float(control.mean())
    treatment_mean = float(treatment.mean())
    standard_error = math.sqrt(
        float(control.var(ddof=1)) / len(control)
        + float(treatment.var(ddof=1)) / len(treatment)
    )
    effect = treatment_mean - control_mean
    return {
        "metric": metric,
        "control": control_mean,
        "free_delivery": treatment_mean,
        "effect_free_minus_control": effect,
        "ci95_low": effect - 1.96 * standard_error,
        "ci95_high": effect + 1.96 * standard_error,
        "p_value_normal_approx": _normal_p_value(effect, standard_error),
        "unit": unit,
    }


def _ratio_effect(metric, control_numerator, control_denominator,
                  treatment_numerator, treatment_denominator, unit):
    def estimate(numerator, denominator):
        denominator_mean = float(denominator.mean())
        ratio = float(numerator.sum() / denominator.sum())
        influence = (numerator - ratio * denominator) / denominator_mean
        standard_error = float(influence.std(ddof=1) / math.sqrt(len(influence)))
        return ratio, standard_error

    control_value, control_se = estimate(
        np.asarray(control_numerator, dtype=float),
        np.asarray(control_denominator, dtype=float),
    )
    treatment_value, treatment_se = estimate(
        np.asarray(treatment_numerator, dtype=float),
        np.asarray(treatment_denominator, dtype=float),
    )
    effect = treatment_value - control_value
    standard_error = math.sqrt(control_se ** 2 + treatment_se ** 2)
    return {
        "metric": metric,
        "control": control_value,
        "free_delivery": treatment_value,
        "effect_free_minus_control": effect,
        "ci95_low": effect - 1.96 * standard_error,
        "ci95_high": effect + 1.96 * standard_error,
        "p_value_normal_approx": _normal_p_value(effect, standard_error),
        "unit": unit,
    }


def _standardized_mean_difference(control, treatment):
    control = np.asarray(control, dtype=float)
    treatment = np.asarray(treatment, dtype=float)
    pooled_variance = (
        (len(control) - 1) * control.var(ddof=1)
        + (len(treatment) - 1) * treatment.var(ddof=1)
    ) / (len(control) + len(treatment) - 2)
    if pooled_variance == 0:
        return 0.0 if control.mean() == treatment.mean() else float("inf")
    return float((treatment.mean() - control.mean()) / math.sqrt(pooled_variance))


def _write_quality_issue_summary(raw_dir: Path, processed_dir: Path, output_dir: Path):
    raw = pd.read_csv(raw_dir / "orders.csv")
    cleaned = pd.read_csv(processed_dir / "orders_clean.csv")
    audit = pd.read_csv(processed_dir / "cleaning_audit.csv").set_index("metric")["value"]
    standardized_city = raw["city"].map(standardize_city)
    raw_exact_duplicates = int(raw.duplicated().sum())
    raw_duplicate_id_rows = int(len(raw) - raw["order_id"].nunique())
    raw_utc = int(raw["created_at"].astype(str).str.endswith("Z").sum())
    cleaned_utc_parse_failures = int(cleaned["created_at_ist"].isna().sum())
    raw_refunds = int(raw["status"].eq("REFUNDED").sum())
    clean_refunds = cleaned.loc[cleaned["status"].eq("REFUNDED"), "gmv"]
    exact_deduped = raw.drop_duplicates()
    test_rows_after_exact_dedup = int(
        exact_deduped["is_test"].fillna(False).astype(bool).sum()
    )
    cancelled_rows_after_exact_dedup = int(
        exact_deduped["status"].eq("CANCELLED").sum()
    )
    summary = [
        {
            "issue": "Exact duplicate rows",
            "raw_rows_before": len(raw),
            "affected_or_converted_rows": raw_exact_duplicates,
            "rows_removed_by_cleaning": int(audit["exact_duplicate_rows_removed"]),
            "final_issue_rows": int(cleaned.duplicated().sum()),
            "fix": "Remove exact duplicate rows before order-level cleaning.",
        },
        {
            "issue": "Repeated order IDs",
            "raw_rows_before": int(raw["order_id"].nunique()),
            "affected_or_converted_rows": raw_duplicate_id_rows,
            "rows_removed_by_cleaning": int(audit["duplicate_order_rows_removed"]),
            "final_issue_rows": int(cleaned["order_id"].duplicated().sum()),
            "fix": "Keep one cleaned row per order ID; quarantine conflicting IDs.",
        },
        {
            "issue": "City spelling and casing variants",
            "raw_rows_before": int(raw["city"].nunique()),
            "affected_or_converted_rows": int(
                raw["city"].astype(str).ne(standardized_city.astype(str)).sum()
            ),
            "rows_removed_by_cleaning": 0,
            "final_issue_rows": int(cleaned["city"].nunique()),
            "fix": "Standardize city names to Bengaluru, Mumbai, Gurugram, and Hyderabad.",
        },
        {
            "issue": "UTC timestamps mixed with IST",
            "raw_rows_before": len(raw),
            "affected_or_converted_rows": raw_utc,
            "rows_removed_by_cleaning": 0,
            "final_issue_rows": cleaned_utc_parse_failures,
            "fix": "Convert UTC/legacy POS timestamps to IST before night classification.",
        },
        {
            "issue": "Test orders",
            "raw_rows_before": int(
                raw["is_test"].fillna(False).astype(bool).sum()
            ),
            "affected_or_converted_rows": test_rows_after_exact_dedup,
            "rows_removed_by_cleaning": int(audit["test_rows_removed"]),
            "final_issue_rows": int(
                cleaned["is_test"].fillna(False).astype(bool).sum()
            ),
            "fix": "Exclude test orders from cleaned analysis data.",
        },
        {
            "issue": "Cancelled orders",
            "raw_rows_before": int(raw["status"].eq("CANCELLED").sum()),
            "affected_or_converted_rows": cancelled_rows_after_exact_dedup,
            "rows_removed_by_cleaning": int(audit["cancelled_rows_removed"]),
            "final_issue_rows": int(cleaned["status"].eq("CANCELLED").sum()),
            "fix": "Exclude cancelled orders from cleaned analysis data.",
        },
        {
            "issue": "Refund rows",
            "raw_rows_before": raw_refunds,
            "affected_or_converted_rows": raw_refunds,
            "rows_removed_by_cleaning": raw_refunds - len(clean_refunds),
            "final_issue_rows": int((clean_refunds >= 0).sum()),
            "fix": "Retain deduplicated refunds as negative GMV rows linked to orders.",
        },
        {
            "issue": "Overall cleaned dataset",
            "raw_rows_before": len(raw),
            "affected_or_converted_rows": len(raw) - len(cleaned),
            "rows_removed_by_cleaning": len(raw) - len(cleaned),
            "final_issue_rows": len(cleaned),
            "fix": "Use the validated, cleaned order dataset for analysis.",
        },
    ]
    pd.DataFrame(summary).to_csv(
        output_dir / "data_quality_issue_summary.csv",
        index=False,
    )


def run_extended_analysis(raw_dir: Path, processed_dir: Path, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_quality_issue_summary(raw_dir, processed_dir, output_dir)
    orders = pd.read_csv(
        processed_dir / "orders_clean.csv",
        parse_dates=["created_at_ist"],
    )
    stores = pd.read_csv(processed_dir / "stores.csv")
    customers = pd.read_csv(
        processed_dir / "customers.csv",
        parse_dates=["signup_date"],
    )
    assignment = pd.read_csv(
        processed_dir / "experiment_assignment.csv",
        parse_dates=["assigned_at"],
    )
    rider_cost = pd.read_csv(processed_dir / "cost_rider_by_hour.csv")
    cost = pd.read_csv(processed_dir / "cost_sheet.csv").iloc[0]

    since_launch = orders.loc[
        orders["created_at_ist"].ge(LAUNCH)
        & orders["status"].eq("DELIVERED")
    ].copy()
    since_launch["hour"] = since_launch["created_at_ist"].dt.hour
    since_launch["hour_band_id"] = since_launch["hour"] // 4
    since_launch["hour_band"] = since_launch["hour_band_id"].map(
        dict(enumerate(HOUR_BANDS))
    )
    since_launch = since_launch.merge(rider_cost, on="hour", how="left")
    if since_launch["rider_cost_per_order"].isna().any():
        raise ValueError("A delivered order is missing its hourly rider cost")
    since_launch["variable_contribution_inr"] = (
        cost["gross_margin_on_goods"]
        * (since_launch["gmv"] - since_launch["discount"])
        + since_launch["delivery_fee"]
        - since_launch["rider_cost_per_order"]
        - cost["packaging_cost_per_order"]
    )

    end_date = orders.loc[
        orders["created_at_ist"].ge(LAUNCH), "created_at_ist"
    ].dt.normalize().max()
    store_nights = int((end_date - LAUNCH.normalize()).days + 1)
    enabled_stores = stores.loc[stores["night_enabled"].astype(bool)]
    fixed_cost_by_city = (
        enabled_stores.groupby("city").size()
        * store_nights
        * cost["night_store_cost_per_store_per_night_inr"]
    )
    night_orders_by_city = (
        since_launch.loc[since_launch["hour_band_id"].eq(0)]
        .groupby("city").size()
    )

    unit_economics = []
    for (city, band_id), group in since_launch.groupby(
        ["city", "hour_band_id"], sort=True
    ):
        fixed_cost = (
            float(fixed_cost_by_city.get(city, 0))
            if band_id == 0 else 0.0
        )
        variable_contribution = float(group["variable_contribution_inr"].sum())
        total_contribution = variable_contribution - fixed_cost
        unit_economics.append({
            "city": city,
            "hour_band": HOUR_BANDS[int(band_id)],
            "delivered_orders": len(group),
            "variable_contribution_inr": variable_contribution,
            "night_store_cost_inr": fixed_cost,
            "fully_loaded_contribution_inr": total_contribution,
            "contribution_margin_per_order_inr": total_contribution / len(group),
            "store_nights_in_period": store_nights if band_id == 0 else 0,
        })
    pd.DataFrame(unit_economics).to_csv(
        output_dir / "contribution_margin_by_city_hour_band.csv",
        index=False,
    )

    pre_launch = orders.loc[
        orders["created_at_ist"].lt(LAUNCH)
        & orders["status"].eq("DELIVERED")
    ].groupby("customer_id").agg(
        pre_launch_delivered_orders=("order_id", "count"),
        pre_launch_gmv_inr=("gmv", "sum"),
    )
    baseline = (
        assignment.merge(customers, on="customer_id", how="left")
        .merge(pre_launch, on="customer_id", how="left")
        .fillna({
            "pre_launch_delivered_orders": 0,
            "pre_launch_gmv_inr": 0,
        })
    )
    if baseline["customer_id"].duplicated().any():
        raise ValueError("Experiment assignment contains duplicate customers")

    balance_rows = []
    for feature in ("pre_launch_delivered_orders", "pre_launch_gmv_inr"):
        control_values = baseline.loc[
            baseline["experiment_group"].eq("control"), feature
        ]
        treatment_values = baseline.loc[
            baseline["experiment_group"].eq("free_delivery"), feature
        ]
        balance_rows.append({
            "feature": feature,
            "control_mean": control_values.mean(),
            "free_delivery_mean": treatment_values.mean(),
            "standardized_mean_difference": _standardized_mean_difference(
                control_values, treatment_values
            ),
        })
    for city in sorted(baseline["city"].dropna().unique()):
        indicator = baseline["city"].eq(city).astype(int)
        control_values = indicator.loc[
            baseline["experiment_group"].eq("control")
        ]
        treatment_values = indicator.loc[
            baseline["experiment_group"].eq("free_delivery")
        ]
        balance_rows.append({
            "feature": "customer_city:" + city,
            "control_mean": control_values.mean(),
            "free_delivery_mean": treatment_values.mean(),
            "standardized_mean_difference": _standardized_mean_difference(
                control_values, treatment_values
            ),
        })
    balance = pd.DataFrame(balance_rows)
    balance["abs_smd_below_0_1"] = (
        balance["standardized_mean_difference"].abs() < 0.1
    )
    balance.to_csv(output_dir / "experiment_randomization_check.csv", index=False)
    pd.DataFrame([{
        "control_assigned_users": int(
            baseline["experiment_group"].eq("control").sum()
        ),
        "free_delivery_assigned_users": int(
            baseline["experiment_group"].eq("free_delivery").sum()
        ),
        "free_delivery_assignment_share": float(
            baseline["experiment_group"].eq("free_delivery").mean()
        ),
    }]).to_csv(output_dir / "experiment_assignment_overview.csv", index=False)

    night_orders = since_launch.loc[
        since_launch["hour_band_id"].eq(0)
    ].copy()
    order_metrics = night_orders.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv_inr=("gmv", "sum"),
        night_variable_contribution_inr=("variable_contribution_inr", "sum"),
    )
    user_metrics = (
        baseline.merge(order_metrics, on="customer_id", how="left")
        .fillna({
            "night_orders": 0,
            "night_gmv_inr": 0,
            "night_variable_contribution_inr": 0,
        })
    )
    user_metrics["night_converted"] = user_metrics["night_orders"].gt(0).astype(int)
    control = user_metrics.loc[user_metrics["experiment_group"].eq("control")]
    treatment = user_metrics.loc[
        user_metrics["experiment_group"].eq("free_delivery")
    ]
    effects = [
        _mean_effect(
            "night_conversion_rate",
            control["night_converted"],
            treatment["night_converted"],
            "percentage_points",
        ),
        _mean_effect(
            "night_orders_per_assigned_user",
            control["night_orders"],
            treatment["night_orders"],
            "orders_per_user",
        ),
        _ratio_effect(
            "night_average_order_value",
            control["night_gmv_inr"],
            control["night_orders"],
            treatment["night_gmv_inr"],
            treatment["night_orders"],
            "INR_per_night_order",
        ),
        _mean_effect(
            "night_variable_contribution_per_assigned_user",
            control["night_variable_contribution_inr"],
            treatment["night_variable_contribution_inr"],
            "INR_per_user",
        ),
        _ratio_effect(
            "night_variable_contribution_per_order",
            control["night_variable_contribution_inr"],
            control["night_orders"],
            treatment["night_variable_contribution_inr"],
            treatment["night_orders"],
            "INR_per_night_order",
        ),
    ]
    effects_frame = pd.DataFrame(effects)
    effects_frame.loc[
        effects_frame["metric"].eq("night_conversion_rate"),
        ["control", "free_delivery", "effect_free_minus_control",
         "ci95_low", "ci95_high"],
    ] *= 100
    effects_frame.to_csv(
        output_dir / "experiment_effects.csv",
        index=False,
    )

    night_orders["week"] = (
        (night_orders["created_at_ist"].dt.normalize() - LAUNCH).dt.days // 7 + 1
    )
    week_rows = []
    assignment_counts = baseline.groupby("experiment_group").size()
    for week in range(1, 9):
        week_orders = night_orders.loc[night_orders["week"].eq(week)]
        week_user = week_orders.groupby("customer_id").agg(
            night_orders=("order_id", "count"),
            night_gmv_inr=("gmv", "sum"),
            variable_contribution_inr=("variable_contribution_inr", "sum"),
        )
        row = {"week": week}
        for group_name, output_prefix in (
            ("control", "control"),
            ("free_delivery", "free_delivery"),
        ):
            assigned_users = int(assignment_counts[group_name])
            assigned_ids = baseline.loc[
                baseline["experiment_group"].eq(group_name), "customer_id"
            ]
            values = (
                assigned_ids.to_frame()
                .merge(week_user, left_on="customer_id", right_index=True, how="left")
                .fillna({
                    "night_orders": 0,
                    "night_gmv_inr": 0,
                    "variable_contribution_inr": 0,
                })
            )
            total_orders = int(values["night_orders"].sum())
            active_users = int(values["night_orders"].gt(0).sum())
            row[output_prefix + "_assigned_users"] = assigned_users
            row[output_prefix + "_night_orders"] = total_orders
            row[output_prefix + "_conversion_rate_pct"] = (
                active_users / assigned_users * 100
            )
            row[output_prefix + "_orders_per_assigned_user"] = (
                total_orders / assigned_users
            )
            row[output_prefix + "_aov_inr"] = (
                float(values["night_gmv_inr"].sum() / total_orders)
                if total_orders else np.nan
            )
            row[output_prefix + "_variable_contribution_per_user_inr"] = (
                float(values["variable_contribution_inr"].sum() / assigned_users)
            )
        row["orders_per_user_lift_pct"] = (
            row["free_delivery_orders_per_assigned_user"]
            / row["control_orders_per_assigned_user"] - 1
        ) * 100
        row["conversion_lift_percentage_points"] = (
            row["free_delivery_conversion_rate_pct"]
            - row["control_conversion_rate_pct"]
        )
        week_rows.append(row)
    pd.DataFrame(week_rows).to_csv(
        output_dir / "experiment_weekly_novelty.csv",
        index=False,
    )

    assigned_users = baseline[["customer_id", "experiment_group"]].copy()
    weekly_customer_orders = night_orders.groupby(
        ["week", "customer_id"]
    ).size()
    week1_orders = weekly_customer_orders.reindex(
        pd.MultiIndex.from_product(
            [[1], assigned_users["customer_id"]]
        ),
        fill_value=0,
    ).to_numpy()
    week8_orders = weekly_customer_orders.reindex(
        pd.MultiIndex.from_product(
            [[8], assigned_users["customer_id"]]
        ),
        fill_value=0,
    ).to_numpy()
    assigned_users["week1_orders"] = week1_orders
    assigned_users["week8_orders"] = week8_orders
    assigned_users["order_change_week8_minus_week1"] = (
        assigned_users["week8_orders"] - assigned_users["week1_orders"]
    )
    assigned_users["week1_converted"] = assigned_users["week1_orders"].gt(0).astype(int)
    assigned_users["week8_converted"] = assigned_users["week8_orders"].gt(0).astype(int)
    assigned_users["conversion_change_week8_minus_week1"] = (
        assigned_users["week8_converted"] - assigned_users["week1_converted"]
    )
    novelty_control = assigned_users.loc[
        assigned_users["experiment_group"].eq("control")
    ]
    novelty_treatment = assigned_users.loc[
        assigned_users["experiment_group"].eq("free_delivery")
    ]
    novelty_effects = pd.DataFrame([
        _mean_effect(
            "change_in_night_orders_per_user_week8_vs_week1",
            novelty_control["order_change_week8_minus_week1"],
            novelty_treatment["order_change_week8_minus_week1"],
            "orders_per_user",
        ),
        _mean_effect(
            "change_in_night_conversion_week8_vs_week1",
            novelty_control["conversion_change_week8_minus_week1"],
            novelty_treatment["conversion_change_week8_minus_week1"],
            "percentage_points",
        ),
    ])
    conversion_row = novelty_effects["metric"].eq(
        "change_in_night_conversion_week8_vs_week1"
    )
    novelty_effects.loc[
        conversion_row,
        ["control", "free_delivery", "effect_free_minus_control",
         "ci95_low", "ci95_high"],
    ] *= 100
    novelty_effects.to_csv(
        output_dir / "experiment_novelty_test.csv",
        index=False,
    )
