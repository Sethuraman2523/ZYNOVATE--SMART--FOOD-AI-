"""Shared feature engineering module for FreshPulse AI.

Provides a single source of truth for feature generation used identically during
model training, Streamlit inference, and FastAPI serving to prevent train-serve
skew and data leakage.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CLEANED_DATASET_PATH = BASE_DIR / "cleaned_sales_dataset.csv"
FEATURED_DATASET_PATH = BASE_DIR / "featured_sales_dataset.csv"

DAY_NAME_TO_INDEX: Dict[str, int] = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

DAY_INDEX_TO_NAME: List[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

PEAK_HOURS = {8, 9, 10, 12, 13, 17, 18, 19, 20}

ENGINEERED_COLUMNS: List[str] = [
    "sales_velocity",
    "stock_demand_ratio",
    "peak_hour_indicator",
    "expiry_urgency",
]

BASE_NUMERIC_FEATURE_COLUMNS: List[str] = [
    "stock_quantity",
    "selling_price",
    "hour",
    "day_of_week",
    "sales_last_1h",
    "sales_last_24h",
    "hours_to_expiry",
]

TARGET_COLUMN = "demand_next_6h"


def normalize_day_of_week(value: Union[int, float, str]) -> int:
    """Convert a day-of-week integer (0-6) or name string into standard 0 (Mon) - 6 (Sun)."""
    if isinstance(value, (int, np.integer)):
        idx = int(value)
        if 0 <= idx <= 6:
            return idx
        raise ValueError(f"day_of_week integer must be between 0 and 6, got {value}.")

    if isinstance(value, float) and value.is_integer():
        idx = int(value)
        if 0 <= idx <= 6:
            return idx
        raise ValueError(f"day_of_week must be between 0 and 6, got {value}.")

    text = str(value).strip().lower()
    if text.isdigit():
        idx = int(text)
        if 0 <= idx <= 6:
            return idx
        raise ValueError(f"day_of_week must be between 0 and 6, got {value}.")

    if text in DAY_NAME_TO_INDEX:
        return DAY_NAME_TO_INDEX[text]

    raise ValueError(
        f"Unrecognized day_of_week value '{value}'. Use 0-6 (Monday=0) or full day name."
    )


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Generate the four domain features identically for training and inference.

    Features created (strictly from inputs available at prediction time; zero leakage):
        1. sales_velocity = sales_last_24h / 24
        2. stock_demand_ratio = stock_quantity / (sales_last_24h + 1)
        3. peak_hour_indicator = 1 during peak retail hours, else 0
        4. expiry_urgency = 1 / (1 + max(0, hours_to_expiry) / 12)
    """
    required_inputs = [
        "stock_quantity",
        "sales_last_24h",
        "hour",
        "hours_to_expiry",
    ]
    missing = [col for col in required_inputs if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required column(s) for feature engineering: {missing}")

    out = df.copy()

    sales_24h = pd.to_numeric(out["sales_last_24h"], errors="raise").astype(float)
    stock_qty = pd.to_numeric(out["stock_quantity"], errors="raise").astype(float)
    hours = pd.to_numeric(out["hour"], errors="raise").astype(int)
    expiry_h = pd.to_numeric(out["hours_to_expiry"], errors="raise").astype(float).clip(lower=0.0)

    out["sales_velocity"] = (sales_24h / 24.0).round(4)
    out["stock_demand_ratio"] = (stock_qty / (sales_24h + 1.0)).round(4)
    out["peak_hour_indicator"] = hours.isin(PEAK_HOURS).astype(int)
    out["expiry_urgency"] = (1.0 / (1.0 + expiry_h / 12.0)).round(4)

    return out


def _category_col_name(category: str) -> str:
    clean = (
        str(category)
        .strip()
        .lower()
        .replace("&", "and")
        .replace(" ", "_")
    )
    return f"cat_{clean}"


def build_model_matrix(
    df: pd.DataFrame,
    known_categories: Optional[List[str]] = None,
    feature_columns: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, List[str], List[str]]:
    """Build deterministic numeric feature matrix X for XGBoost training or inference.

    Excludes `product_id` and `demand_next_6h` to prevent ID memorization or target leakage.
    """
    featured = df if all(c in df.columns for c in ENGINEERED_COLUMNS) else engineer_features(df)

    if known_categories is None:
        categories = sorted(featured["product_category"].astype(str).str.strip().unique().tolist())
    else:
        categories = list(known_categories)

    matrix = featured[BASE_NUMERIC_FEATURE_COLUMNS + ENGINEERED_COLUMNS].copy()
    for col in matrix.columns:
        matrix[col] = pd.to_numeric(matrix[col], errors="raise").astype(float)

    cat_series = featured["product_category"].astype(str).str.strip().str.lower()
    for cat in categories:
        matrix[_category_col_name(cat)] = (cat_series == cat.strip().lower()).astype(float)

    if feature_columns is not None:
        ordered = list(feature_columns)
        for col in ordered:
            if col not in matrix.columns:
                matrix[col] = 0.0
        matrix = matrix[ordered]
    else:
        ordered = list(matrix.columns)

    return matrix, ordered, categories


def run_feature_engineering_pipeline(
    input_path: Path | str = CLEANED_DATASET_PATH,
    output_path: Path | str = FEATURED_DATASET_PATH,
) -> Tuple[pd.DataFrame, Dict[str, List[str]]]:
    """Load cleaned CSV, compute engineered features, save featured CSV, and return metadata."""
    in_path = Path(input_path)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {in_path}. Please complete Data Preprocessing first."
        )

    cleaned_df = pd.read_csv(in_path)
    original_columns = list(cleaned_df.columns)
    featured_df = engineer_features(cleaned_df)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    featured_df.to_csv(out_path, index=False)

    metadata = {
        "original_columns": original_columns,
        "engineered_columns": list(ENGINEERED_COLUMNS),
        "all_columns": list(featured_df.columns),
    }
    return featured_df, metadata


def load_featured_dataset(path: Path | str = FEATURED_DATASET_PATH) -> pd.DataFrame:
    """Load the engineered dataset from disk."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Featured dataset not found at {csv_path}. Please complete Feature Engineering first."
        )
    return pd.read_csv(csv_path)


if __name__ == "__main__":
    result_df, meta = run_feature_engineering_pipeline()
    print(f"Featured dataset saved: {FEATURED_DATASET_PATH}")
    print(f"Shape: {result_df.shape[0]} rows x {result_df.shape[1]} columns")
    print(f"Engineered columns: {meta['engineered_columns']}")
