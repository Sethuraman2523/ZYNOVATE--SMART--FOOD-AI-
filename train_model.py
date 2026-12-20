"""XGBoost Regressor training, evaluation, and artifact persistence for FreshPulse AI.

Loads `featured_sales_dataset.csv`, builds the deterministic feature matrix using
the shared `feature_engineering` module, splits into train/test sets, fits an
XGBoost Regressor, evaluates real MAE, RMSE, and R² metrics, and persists both
`demand_model.pkl` and `model_config.json`.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

try:
    from .feature_engineering import (
        ENGINEERED_COLUMNS,
        FEATURED_DATASET_PATH,
        TARGET_COLUMN,
        build_model_matrix,
    )
except ImportError:
    from feature_engineering import (
        ENGINEERED_COLUMNS,
        FEATURED_DATASET_PATH,
        TARGET_COLUMN,
        build_model_matrix,
    )

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "demand_model.pkl"
CONFIG_PATH = BASE_DIR / "model_config.json"
PREDICTION_HORIZON = "Next 6 hours"


def train_demand_model(
    featured_path: Path | str = FEATURED_DATASET_PATH,
    model_path: Path | str = MODEL_PATH,
    config_path: Path | str = CONFIG_PATH,
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train, evaluate, and save the XGBoost Regressor demand forecasting model."""
    data_path = Path(featured_path)
    if not data_path.exists():
        raise FileNotFoundError(
            f"Featured dataset not found at {data_path}. Please complete Feature Engineering first."
        )

    df = pd.read_csv(data_path)
    if TARGET_COLUMN not in df.columns:
        raise ValueError(f"Target column '{TARGET_COLUMN}' not found in {data_path}.")
    if len(df) < 50:
        raise ValueError("Dataset is too small to train a reliable XGBoost model.")

    # Build deterministic numeric feature matrix (shared with inference)
    X, feature_columns, known_categories = build_model_matrix(df)
    y = pd.to_numeric(df[TARGET_COLUMN], errors="raise").astype(float)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state
    )

    hyperparameters = {
        "n_estimators": 250,
        "max_depth": 5,
        "learning_rate": 0.06,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
        "random_state": random_state,
        "objective": "reg:squarederror",
    }

    model = xgb.XGBRegressor(**hyperparameters, n_jobs=-1)
    model.fit(X_train, y_train)

    y_pred = np.clip(model.predict(X_test), 0.0, None)

    mae = float(mean_absolute_error(y_test, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
    r2 = float(r2_score(y_test, y_pred))

    raw_importances = model.feature_importances_
    feature_importances: List[Dict[str, Any]] = sorted(
        [
            {"feature": col, "importance": round(float(imp), 6)}
            for col, imp in zip(feature_columns, raw_importances)
        ],
        key=lambda item: item["importance"],
        reverse=True,
    )

    # Save trained XGBoost model artifact
    out_model = Path(model_path)
    out_model.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out_model)

    if not out_model.exists() or out_model.stat().st_size == 0:
        raise IOError(f"Model artifact failed to save cleanly at {out_model}.")

    # Persist real evaluation sample (up to 300 test points) for reproducible UI charts
    sample_n = min(300, len(y_test))
    actual_vs_pred = [
        {
            "actual": round(float(a), 2),
            "predicted": round(float(p), 2),
        }
        for a, p in zip(y_test.iloc[:sample_n].tolist(), y_pred[:sample_n].tolist())
    ]

    config: Dict[str, Any] = {
        "algorithm": "XGBoost Regressor",
        "xgboost_version": xgb.__version__,
        "model_file": out_model.name,
        "model_size_bytes": int(out_model.stat().st_size),
        "prediction_horizon": PREDICTION_HORIZON,
        "target_column": TARGET_COLUMN,
        "feature_columns": feature_columns,
        "known_categories": known_categories,
        "engineered_features": list(ENGINEERED_COLUMNS),
        "dataset_size": int(len(df)),
        "train_records": int(len(X_train)),
        "test_records": int(len(X_test)),
        "test_size": float(test_size),
        "random_state": int(random_state),
        "hyperparameters": hyperparameters,
        "metrics": {
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "r2": round(r2, 4),
        },
        "feature_importances": feature_importances,
        "actual_vs_predicted_sample": actual_vs_pred,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "saved_successfully": True,
    }

    out_config = Path(config_path)
    out_config.parent.mkdir(parents=True, exist_ok=True)
    out_config.write_text(json.dumps(config, indent=2), encoding="utf-8")

    if not out_config.exists() or out_config.stat().st_size == 0:
        raise IOError(f"Model configuration failed to save cleanly at {out_config}.")

    return config


def load_model_config(config_path: Path | str = CONFIG_PATH) -> Dict[str, Any]:
    """Load persisted model configuration and real evaluation metadata."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Model configuration not found at {path}. Please train the XGBoost model first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    result = train_demand_model()
    print(f"Model saved: {MODEL_PATH} ({result['model_size_bytes']} bytes)")
    print(f"Config saved: {CONFIG_PATH}")
    print(
        f"Dataset: {result['dataset_size']} | Train: {result['train_records']} | "
        f"Test: {result['test_records']}"
    )
    print(f"Real Evaluation Metrics: {result['metrics']}")
