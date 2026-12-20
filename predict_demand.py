"""Independent, reusable demand prediction & surplus calculation module for FreshPulse AI.

Zero Streamlit dependency so backend services (including Member 1's main backend
and the FastAPI microservice) can import `predict_demand()` directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

try:
    from .feature_engineering import (
        ENGINEERED_COLUMNS,
        build_model_matrix,
        engineer_features,
        normalize_day_of_week,
    )
except ImportError:
    from feature_engineering import (
        ENGINEERED_COLUMNS,
        build_model_matrix,
        engineer_features,
        normalize_day_of_week,
    )

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "demand_model.pkl"
CONFIG_PATH = BASE_DIR / "model_config.json"
PREDICTION_HORIZON = "Next 6 hours"

REQUIRED_INPUT_FIELDS: List[str] = [
    "product_id",
    "product_category",
    "stock_quantity",
    "selling_price",
    "hour",
    "day_of_week",
    "sales_last_1h",
    "sales_last_24h",
    "hours_to_expiry",
]


class ModelNotReadyError(FileNotFoundError):
    """Raised when the trained XGBoost model or configuration is missing."""


# Lightweight mtime-aware cache so retraining immediately invalidates stale models
_MODEL_CACHE: Dict[str, Any] = {
    "model": None,
    "config": None,
    "model_mtime": None,
    "config_mtime": None,
    "model_path": None,
    "config_path": None,
}


def is_model_available(
    model_path: Path | str = MODEL_PATH,
    config_path: Path | str = CONFIG_PATH,
) -> bool:
    """Return True only when both model artifact and configuration exist and are non-empty."""
    m_path = Path(model_path)
    c_path = Path(config_path)
    return (
        m_path.exists()
        and m_path.stat().st_size > 0
        and c_path.exists()
        and c_path.stat().st_size > 0
    )


def load_model_artifacts(
    model_path: Path | str = MODEL_PATH,
    config_path: Path | str = CONFIG_PATH,
) -> Tuple[Any, Dict[str, Any]]:
    """Load the saved XGBoost model and its feature configuration from disk."""
    m_path = Path(model_path)
    c_path = Path(config_path)

    if not m_path.exists() or m_path.stat().st_size == 0:
        raise ModelNotReadyError(
            f"Trained model file not found at {m_path}. Complete Model Training before predicting."
        )
    if not c_path.exists() or c_path.stat().st_size == 0:
        raise ModelNotReadyError(
            f"Model configuration file not found at {c_path}. Complete Model Training before predicting."
        )

    m_mtime = m_path.stat().st_mtime
    c_mtime = c_path.stat().st_mtime

    if (
        _MODEL_CACHE["model"] is not None
        and _MODEL_CACHE["model_path"] == str(m_path)
        and _MODEL_CACHE["config_path"] == str(c_path)
        and _MODEL_CACHE["model_mtime"] == m_mtime
        and _MODEL_CACHE["config_mtime"] == c_mtime
    ):
        return _MODEL_CACHE["model"], _MODEL_CACHE["config"]

    model = joblib.load(m_path)
    config = json.loads(c_path.read_text(encoding="utf-8"))

    _MODEL_CACHE.update(
        {
            "model": model,
            "config": config,
            "model_mtime": m_mtime,
            "config_mtime": c_mtime,
            "model_path": str(m_path),
            "config_path": str(c_path),
        }
    )
    return model, config


def validate_product_input(product_data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize a single product prediction payload."""
    if not isinstance(product_data, dict):
        raise ValueError("product_data must be a dictionary.")

    missing = [field for field in REQUIRED_INPUT_FIELDS if field not in product_data or product_data[field] is None]
    if missing:
        raise ValueError(f"Missing required input field(s): {missing}")

    product_id = str(product_data["product_id"]).strip()
    if not product_id:
        raise ValueError("product_id must be a non-empty string.")

    product_category = str(product_data["product_category"]).strip()
    if not product_category:
        raise ValueError("product_category must be a non-empty string.")

    stock_quantity = float(product_data["stock_quantity"])
    if stock_quantity < 0:
        raise ValueError("stock_quantity must be >= 0.")

    selling_price = float(product_data["selling_price"])
    if selling_price <= 0:
        raise ValueError("selling_price must be > 0.")

    hour = int(product_data["hour"])
    if not (0 <= hour <= 23):
        raise ValueError("hour must be between 0 and 23.")

    day_of_week = normalize_day_of_week(product_data["day_of_week"])

    sales_last_1h = float(product_data["sales_last_1h"])
    if sales_last_1h < 0:
        raise ValueError("sales_last_1h must be >= 0.")

    sales_last_24h = float(product_data["sales_last_24h"])
    if sales_last_24h < 0:
        raise ValueError("sales_last_24h must be >= 0.")

    hours_to_expiry = float(product_data["hours_to_expiry"])
    if hours_to_expiry < 0:
        raise ValueError("hours_to_expiry must be >= 0.")

    return {
        "product_id": product_id,
        "product_category": product_category,
        "stock_quantity": int(round(stock_quantity)) if stock_quantity.is_integer() else stock_quantity,
        "selling_price": round(selling_price, 2),
        "hour": hour,
        "day_of_week": day_of_week,
        "sales_last_1h": int(round(sales_last_1h)) if sales_last_1h.is_integer() else sales_last_1h,
        "sales_last_24h": int(round(sales_last_24h)) if sales_last_24h.is_integer() else sales_last_24h,
        "hours_to_expiry": round(hours_to_expiry, 2),
    }


def calculate_surplus(stock_quantity: float, predicted_demand: float) -> Dict[str, float]:
    """Calculate expected surplus using: surplus_quantity = max(0, stock_quantity - predicted_demand)."""
    stock = max(0.0, float(stock_quantity))
    demand = max(0.0, float(predicted_demand))
    surplus_qty = round(max(0.0, stock - demand), 2)
    surplus_pct = round((surplus_qty / stock) * 100.0, 2) if stock > 0 else 0.0
    return {
        "surplus_quantity": surplus_qty,
        "surplus_percentage": surplus_pct,
    }


def predict_demand(
    product_data: Dict[str, Any],
    model_path: Optional[Path | str] = None,
    config_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Predict 6-hour product demand and expected surplus using the saved XGBoost model.

    This is the primary integration function for Member 1's backend and FastAPI.
    """
    clean_input = validate_product_input(product_data)

    m_path = MODEL_PATH if model_path is None else Path(model_path)
    c_path = CONFIG_PATH if config_path is None else Path(config_path)
    model, config = load_model_artifacts(model_path=m_path, config_path=c_path)

    raw_row = pd.DataFrame([clean_input])
    featured_row = engineer_features(raw_row)
    X, _, _ = build_model_matrix(
        featured_row,
        known_categories=config["known_categories"],
        feature_columns=config["feature_columns"],
    )

    prediction_raw = float(model.predict(X)[0])
    predicted_demand = round(float(np.clip(prediction_raw, 0.0, None)), 2)

    surplus = calculate_surplus(clean_input["stock_quantity"], predicted_demand)
    engineered_values = {col: float(featured_row.iloc[0][col]) for col in ENGINEERED_COLUMNS}

    return {
        "product_id": clean_input["product_id"],
        "product_category": clean_input["product_category"],
        "stock_quantity": clean_input["stock_quantity"],
        "predicted_demand": predicted_demand,
        "surplus_quantity": surplus["surplus_quantity"],
        "surplus_percentage": surplus["surplus_percentage"],
        "prediction_horizon": config.get("prediction_horizon", PREDICTION_HORIZON),
        "engineered_features": engineered_values,
        "status": "success",
        "model_trained_at": config.get("trained_at"),
    }


def predict_batch(
    products: List[Dict[str, Any]],
    model_path: Optional[Path | str] = None,
    config_path: Optional[Path | str] = None,
) -> List[Dict[str, Any]]:
    """Run demand predictions and surplus calculations across multiple product records."""
    return [predict_demand(item, model_path=model_path, config_path=config_path) for item in products]


if __name__ == "__main__":
    sample_product = {
        "product_id": "PROD-101",
        "product_category": "Bakery",
        "stock_quantity": 45,
        "selling_price": 4.20,
        "hour": 18,
        "day_of_week": "Friday",
        "sales_last_1h": 5,
        "sales_last_24h": 72,
        "hours_to_expiry": 10,
    }
    print(json.dumps(predict_demand(sample_product), indent=2))
