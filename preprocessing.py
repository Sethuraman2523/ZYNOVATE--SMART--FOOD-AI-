"""Data preprocessing and validation module using Pandas for FreshPulse AI.

Handles missing values, duplicate records, numeric type validation, and negative
or out-of-range anomalies, saving the cleaned output to `cleaned_sales_dataset.csv`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RAW_DATASET_PATH = BASE_DIR / "sales_dataset.csv"
CLEANED_DATASET_PATH = BASE_DIR / "cleaned_sales_dataset.csv"

NUMERIC_COLUMNS: List[str] = [
    "stock_quantity",
    "selling_price",
    "hour",
    "day_of_week",
    "sales_last_1h",
    "sales_last_24h",
    "hours_to_expiry",
    "demand_next_6h",
]

INTEGER_COLUMNS: List[str] = [
    "stock_quantity",
    "hour",
    "day_of_week",
    "sales_last_1h",
    "sales_last_24h",
    "demand_next_6h",
]


def audit_dataset(df: pd.DataFrame) -> Dict[str, Any]:
    """Inspect raw dataframe quality without mutating it."""
    missing_by_col = {col: int(df[col].isna().sum()) for col in df.columns}
    missing_total = int(sum(missing_by_col.values()))
    duplicate_count = int(df.duplicated().sum())

    invalid_by_col: Dict[str, int] = {}
    checks = {
        "stock_quantity": lambda s: s < 0,
        "selling_price": lambda s: s <= 0,
        "hour": lambda s: (s < 0) | (s > 23),
        "day_of_week": lambda s: (s < 0) | (s > 6),
        "sales_last_1h": lambda s: s < 0,
        "sales_last_24h": lambda s: s < 0,
        "hours_to_expiry": lambda s: s < 0,
        "demand_next_6h": lambda s: s < 0,
    }
    for col, predicate in checks.items():
        if col in df.columns:
            numeric_series = pd.to_numeric(df[col], errors="coerce")
            invalid_mask = predicate(numeric_series) & numeric_series.notna()
            non_numeric_mask = df[col].notna() & numeric_series.isna()
            invalid_by_col[col] = int(invalid_mask.sum() + non_numeric_mask.sum())

    return {
        "original_records": int(len(df)),
        "missing_values_count": missing_total,
        "missing_by_column": missing_by_col,
        "duplicate_records_count": duplicate_count,
        "invalid_values_count": int(sum(invalid_by_col.values())),
        "invalid_by_column": invalid_by_col,
    }


def clean_dataset(raw_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Clean raw retail sales data using Pandas and return the audit report."""
    if raw_df.empty:
        raise ValueError("Cannot clean an empty dataset.")

    audit = audit_dataset(raw_df)
    df = raw_df.copy()
    actions_taken: List[str] = []

    # 1. Strip whitespace in string identifier/category columns
    for text_col in ("product_id", "product_category"):
        if text_col in df.columns:
            df[text_col] = df[text_col].astype("string").str.strip()

    # 2. Drop exact duplicate records
    before_dedup = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    dups_removed = before_dedup - len(df)
    if dups_removed > 0:
        actions_taken.append(f"Removed {dups_removed} exact duplicate record(s).")

    # 3. Validate numeric columns and convert invalid entries to NaN for clean handling
    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    invalid_rules = {
        "stock_quantity": ("< 0", lambda s: s < 0),
        "selling_price": ("<= 0", lambda s: s <= 0),
        "hour": ("outside 0-23", lambda s: (s < 0) | (s > 23)),
        "day_of_week": ("outside 0-6", lambda s: (s < 0) | (s > 6)),
        "sales_last_1h": ("< 0", lambda s: s < 0),
        "sales_last_24h": ("< 0", lambda s: s < 0),
        "hours_to_expiry": ("< 0", lambda s: s < 0),
    }
    for col, (label, predicate) in invalid_rules.items():
        if col in df.columns:
            mask = predicate(df[col]) & df[col].notna()
            count = int(mask.sum())
            if count > 0:
                df.loc[mask, col] = np.nan
                actions_taken.append(
                    f"Flagged {count} invalid value(s) in '{col}' ({label}) for imputation."
                )

    # 4. Drop rows missing or having negative target demand_next_6h
    target_dropped = 0
    if "demand_next_6h" in df.columns:
        bad_target = df["demand_next_6h"].isna() | (df["demand_next_6h"] < 0)
        target_dropped = int(bad_target.sum())
        if target_dropped > 0:
            df = df.loc[~bad_target].reset_index(drop=True)
            actions_taken.append(
                f"Dropped {target_dropped} row(s) with missing or negative 'demand_next_6h'."
            )

    # 5. Impute missing categorical values with mode
    if "product_category" in df.columns and df["product_category"].isna().any():
        cat_mode = df["product_category"].mode(dropna=True)
        fill_cat = str(cat_mode.iloc[0]) if not cat_mode.empty else "Unknown"
        n_fill = int(df["product_category"].isna().sum())
        df["product_category"] = df["product_category"].fillna(fill_cat)
        actions_taken.append(f"Imputed {n_fill} missing 'product_category' value(s) with mode '{fill_cat}'.")

    if "product_id" in df.columns and df["product_id"].isna().any():
        n_fill = int(df["product_id"].isna().sum())
        df = df.dropna(subset=["product_id"]).reset_index(drop=True)
        actions_taken.append(f"Dropped {n_fill} row(s) with missing 'product_id'.")

    # 6. Impute missing numeric feature values using category median (fallback to global median)
    feature_numeric_cols = [c for c in NUMERIC_COLUMNS if c in df.columns and c != "demand_next_6h"]
    for col in feature_numeric_cols:
        missing_n = int(df[col].isna().sum())
        if missing_n > 0:
            global_median = float(df[col].median())
            if "product_category" in df.columns:
                cat_medians = df.groupby("product_category")[col].transform("median")
                df[col] = df[col].fillna(cat_medians).fillna(global_median)
            else:
                df[col] = df[col].fillna(global_median)
            actions_taken.append(
                f"Imputed {missing_n} missing/invalid value(s) in '{col}' using category median."
            )

    # 7. Enforce clean data types and rounding
    for col in INTEGER_COLUMNS:
        if col in df.columns:
            df[col] = df[col].round().astype(int)

    if "selling_price" in df.columns:
        df["selling_price"] = df["selling_price"].round(2).astype(float)
    if "hours_to_expiry" in df.columns:
        df["hours_to_expiry"] = df["hours_to_expiry"].round(2).astype(float)

    df["product_id"] = df["product_id"].astype(str)
    df["product_category"] = df["product_category"].astype(str)

    report = {
        **audit,
        "cleaned_records": int(len(df)),
        "rows_removed": int(audit["original_records"] - len(df)),
        "duplicates_removed": int(dups_removed),
        "target_rows_dropped": int(target_dropped),
        "remaining_missing": int(df.isna().sum().sum()),
        "actions_taken": actions_taken,
    }
    return df, report


def run_preprocessing_pipeline(
    input_path: Path | str = RAW_DATASET_PATH,
    output_path: Path | str = CLEANED_DATASET_PATH,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Load raw CSV, clean it, save cleaned CSV, and return (raw, cleaned, report)."""
    in_path = Path(input_path)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {in_path}. Please complete Dataset Preparation first."
        )

    raw_df = pd.read_csv(in_path)
    cleaned_df, report = clean_dataset(raw_df)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(out_path, index=False)

    return raw_df, cleaned_df, report


def load_cleaned_dataset(path: Path | str = CLEANED_DATASET_PATH) -> pd.DataFrame:
    """Load the cleaned dataset from disk."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {csv_path}. Please complete Data Preprocessing first."
        )
    return pd.read_csv(csv_path)


if __name__ == "__main__":
    _, cleaned, summary = run_preprocessing_pipeline()
    print(f"Cleaned dataset saved: {CLEANED_DATASET_PATH}")
    print(
        f"Original: {summary['original_records']} | Missing: {summary['missing_values_count']} | "
        f"Duplicates: {summary['duplicate_records_count']} | Invalid: {summary['invalid_values_count']} | "
        f"Cleaned: {summary['cleaned_records']}"
    )
