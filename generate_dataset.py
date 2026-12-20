"""Simulated sales dataset generator for FreshPulse AI.

Generates realistic perishable food retail sales records and saves them to
`sales_dataset.csv`. Clearly marked as simulated training data for development
and hackathon demonstration when historical POS data is unavailable.

A small, controlled fraction of realistic data quality anomalies (missing values,
duplicate rows, and invalid numeric entries) is intentionally injected into the
raw dataset so the Pandas preprocessing pipeline performs genuine cleaning.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET_PATH = BASE_DIR / "sales_dataset.csv"

DAY_NAMES: List[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

# Realistic perishable food catalog: (product_id, category, base_price, base_6h_demand, avg_shelf_life_h)
PRODUCT_CATALOG: List[Tuple[str, str, float, float, float]] = [
    ("PROD-101", "Bakery", 4.50, 18.0, 24.0),
    ("PROD-102", "Bakery", 6.20, 14.0, 30.0),
    ("PROD-103", "Bakery", 3.80, 22.0, 20.0),
    ("PROD-104", "Bakery", 5.40, 15.0, 28.0),
    ("PROD-105", "Dairy", 3.90, 24.0, 72.0),
    ("PROD-106", "Dairy", 5.20, 16.0, 96.0),
    ("PROD-107", "Dairy", 4.80, 15.0, 64.0),
    ("PROD-108", "Dairy", 6.50, 11.0, 120.0),
    ("PROD-109", "Produce", 3.50, 19.0, 48.0),
    ("PROD-110", "Produce", 4.20, 17.0, 54.0),
    ("PROD-111", "Produce", 5.90, 13.0, 42.0),
    ("PROD-112", "Produce", 6.80, 12.0, 36.0),
    ("PROD-113", "Prepared Meals", 7.50, 20.0, 18.0),
    ("PROD-114", "Prepared Meals", 8.90, 16.0, 20.0),
    ("PROD-115", "Prepared Meals", 6.90, 18.0, 16.0),
    ("PROD-116", "Prepared Meals", 9.40, 13.0, 22.0),
    ("PROD-117", "Beverages", 4.60, 21.0, 84.0),
    ("PROD-118", "Beverages", 3.90, 23.0, 96.0),
    ("PROD-119", "Beverages", 5.50, 14.0, 60.0),
    ("PROD-120", "Beverages", 3.40, 19.0, 108.0),
    ("PROD-121", "Meat & Seafood", 10.50, 11.0, 36.0),
    ("PROD-122", "Meat & Seafood", 13.80, 8.5, 28.0),
    ("PROD-123", "Meat & Seafood", 8.20, 13.0, 42.0),
    ("PROD-124", "Meat & Seafood", 12.40, 9.5, 32.0),
]

CATEGORY_PEAK_SENSITIVITY: Dict[str, float] = {
    "Bakery": 1.35,
    "Dairy": 1.12,
    "Produce": 1.18,
    "Prepared Meals": 1.42,
    "Beverages": 1.25,
    "Meat & Seafood": 1.22,
}

REQUIRED_COLUMNS: List[str] = [
    "product_id",
    "product_category",
    "stock_quantity",
    "selling_price",
    "hour",
    "day_of_week",
    "sales_last_1h",
    "sales_last_24h",
    "hours_to_expiry",
    "demand_next_6h",
]


def _hourly_demand_multiplier(hour: int, category: str) -> float:
    """Return a realistic retail foot-traffic multiplier for the given hour."""
    if 7 <= hour <= 10:
        base = 1.28 if category in {"Bakery", "Beverages", "Dairy"} else 0.95
    elif 11 <= hour <= 14:
        base = 1.38 if category in {"Prepared Meals", "Beverages"} else 1.16
    elif 17 <= hour <= 20:
        base = 1.42
    elif 15 <= hour <= 16:
        base = 1.02
    elif 21 <= hour <= 22:
        base = 0.72
    else:
        base = 0.36
    return base * (0.85 + 0.15 * CATEGORY_PEAK_SENSITIVITY.get(category, 1.15))


def generate_sales_dataset(
    n_records: int = 3000,
    seed: int = 42,
    output_path: Path | str = DEFAULT_DATASET_PATH,
    inject_quality_issues: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Generate a reproducible simulated sales dataset and save it as CSV.

    Args:
        n_records: Number of base records before minor duplicate injection (>= 2500).
        seed: Random seed for full reproducibility.
        output_path: Destination CSV path.
        inject_quality_issues: Inject a small realistic share of NaNs, duplicates,
            and invalid numeric values so preprocessing demonstrates real cleaning.

    Returns:
        Tuple of (generated DataFrame, summary dictionary).
    """
    if n_records < 2500:
        raise ValueError("Dataset must contain at least 2,500 simulated records.")

    rng = np.random.default_rng(seed)
    records = []

    for _ in range(n_records):
        product_id, category, base_price, base_6h_demand, avg_shelf_life = PRODUCT_CATALOG[
            int(rng.integers(0, len(PRODUCT_CATALOG)))
        ]

        # Focus traffic during typical operating hours with occasional overnight records
        if rng.random() < 0.88:
            hour = int(rng.integers(7, 23))
        else:
            hour = int(rng.integers(0, 7))

        day_of_week = int(rng.integers(0, 7))
        is_weekend = day_of_week >= 5

        # Slight dynamic pricing variation around the base price
        price_factor = float(np.clip(rng.normal(1.0, 0.12), 0.70, 1.30))
        selling_price = round(base_price * price_factor, 2)

        # Remaining shelf life distributed across urgent to fresh stock
        expiry_scale = float(rng.uniform(0.06, 1.35))
        hours_to_expiry = round(max(1.0, avg_shelf_life * expiry_scale), 1)

        # Core demand drivers (independent of stock_quantity to avoid leakage)
        hour_mult = _hourly_demand_multiplier(hour, category)
        weekend_mult = 1.18 if is_weekend else 1.0
        # Price elasticity: lower prices stimulate demand
        price_mult = float(np.clip(1.0 + (1.0 - price_factor) * 1.15, 0.72, 1.42))
        # Freshness effect: very short shelf-life slightly lowers full-price demand
        # unless discounted, which price_mult already captures
        freshness_mult = 0.86 if hours_to_expiry < 6 else (0.94 if hours_to_expiry < 12 else 1.02)

        # Latent store demand regime for this observation
        regime_factor = float(np.clip(rng.normal(1.0, 0.14), 0.65, 1.45))

        # Historical rolling 24h and 1h sales consistent with the product's velocity
        daily_base = base_6h_demand * 4.0 * weekend_mult * price_mult * regime_factor
        sales_last_24h = int(max(0, round(daily_base + rng.normal(0, max(2.0, daily_base * 0.12)))))

        expected_1h = (sales_last_24h / 24.0) * hour_mult * 1.08
        sales_last_1h = int(max(0, round(expected_1h + rng.normal(0, max(0.8, expected_1h * 0.25)))))

        # Target: next 6-hour customer demand driven by temporal, price, and recent sales signals
        baseline_next_6h = (
            0.52 * (base_6h_demand * hour_mult * weekend_mult * price_mult * freshness_mult * regime_factor)
            + 0.34 * ((sales_last_24h / 4.0) * (0.70 + 0.30 * hour_mult))
            + 0.14 * (sales_last_1h * 4.8)
        )
        noise = rng.normal(0, max(1.0, baseline_next_6h * 0.08))
        demand_next_6h = int(max(0, round(baseline_next_6h + noise)))

        # Available stock varies realistically from lean to overstocked so surplus cases emerge naturally
        stock_multiplier = float(rng.uniform(0.65, 2.35))
        stock_quantity = int(max(5, round(max(8.0, baseline_next_6h) * stock_multiplier)))

        records.append(
            {
                "product_id": product_id,
                "product_category": category,
                "stock_quantity": stock_quantity,
                "selling_price": selling_price,
                "hour": hour,
                "day_of_week": day_of_week,
                "sales_last_1h": sales_last_1h,
                "sales_last_24h": sales_last_24h,
                "hours_to_expiry": hours_to_expiry,
                "demand_next_6h": demand_next_6h,
            }
        )

    df = pd.DataFrame(records, columns=REQUIRED_COLUMNS)

    injected_missing = 0
    injected_invalid = 0
    injected_duplicates = 0

    if inject_quality_issues:
        # Inject realistic missing values (~1.8% across selected feature columns)
        missing_cols = ["selling_price", "sales_last_1h", "sales_last_24h", "hours_to_expiry", "stock_quantity"]
        n_missing = max(12, int(n_records * 0.018))
        missing_rows = rng.choice(df.index, size=n_missing, replace=False)
        for idx in missing_rows:
            col = str(rng.choice(missing_cols))
            df.at[idx, col] = np.nan
            injected_missing += 1

        # Inject a small number of invalid numeric entries (~1.0%)
        remaining_indices = df.index.difference(missing_rows)
        n_invalid = max(8, int(n_records * 0.01))
        invalid_rows = rng.choice(remaining_indices, size=n_invalid, replace=False)
        invalid_types = ["neg_stock", "neg_price", "neg_sales_1h", "neg_expiry", "bad_hour", "neg_sales_24h"]
        for i, idx in enumerate(invalid_rows):
            kind = invalid_types[i % len(invalid_types)]
            if kind == "neg_stock":
                df.at[idx, "stock_quantity"] = -int(rng.integers(1, 15))
            elif kind == "neg_price":
                df.at[idx, "selling_price"] = -round(float(rng.uniform(1.0, 6.0)), 2)
            elif kind == "neg_sales_1h":
                df.at[idx, "sales_last_1h"] = -int(rng.integers(1, 6))
            elif kind == "neg_expiry":
                df.at[idx, "hours_to_expiry"] = -round(float(rng.uniform(1.0, 12.0)), 1)
            elif kind == "bad_hour":
                df.at[idx, "hour"] = int(rng.integers(24, 30))
            elif kind == "neg_sales_24h":
                df.at[idx, "sales_last_24h"] = -int(rng.integers(1, 20))
            injected_invalid += 1

        # Inject exact duplicate rows (~1.2%)
        n_duplicates = max(10, int(n_records * 0.012))
        dup_indices = rng.choice(df.index, size=n_duplicates, replace=False)
        df = pd.concat([df, df.loc[dup_indices]], ignore_index=True)
        injected_duplicates = int(n_duplicates)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)

    summary = {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "base_records": int(n_records),
        "injected_missing": injected_missing,
        "injected_invalid": injected_invalid,
        "injected_duplicates": injected_duplicates,
        "is_simulated": True,
    }
    return df, summary


def load_raw_dataset(path: Path | str = DEFAULT_DATASET_PATH) -> pd.DataFrame:
    """Load the generated raw sales dataset from disk."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {csv_path}. Please run Dataset Preparation first."
        )
    return pd.read_csv(csv_path)


if __name__ == "__main__":
    generated_df, info = generate_sales_dataset()
    print(f"Generated simulated dataset: {DEFAULT_DATASET_PATH}")
    print(f"Shape: {generated_df.shape[0]} rows x {generated_df.shape[1]} columns")
    print(f"Injected anomalies for cleaning verification: {info}")
