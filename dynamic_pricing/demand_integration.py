"""
ML demand integration module.

This module provides a clean boundary between the Dynamic Pricing Engine and
the ML team's external XGBoost demand forecasting model/API.

IMPORTANT:
- This module NEVER generates random demand predictions.
- Initial testing uses explicit sample values passed by the caller.
- Production integration connects to the XGBoost HTTP API (or a loaded model object).
"""

import json
import math
import os
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

from .config import ML_API_TIMEOUT_SECONDS, ML_API_URL_ENV_VAR


class DemandIntegrationError(Exception):
    """Raised when predicted demand cannot be retrieved or is invalid."""


def validate_predicted_demand(predicted_demand: Any) -> float:
    """
    Validate that predicted demand is a finite, non-negative number.
    """
    if isinstance(predicted_demand, bool) or not isinstance(predicted_demand, (int, float)):
        raise ValueError("predicted_demand must be a non-negative number.")

    value = float(predicted_demand)
    if not math.isfinite(value):
        raise ValueError("predicted_demand must be a finite number.")
    if value < 0:
        raise ValueError("predicted_demand cannot be negative.")

    return value


def get_demand_from_sample(sample_demand: float) -> Dict[str, Any]:
    """
    Accept an explicit sample demand value for initial development and testing.
    No random numbers are generated.
    """
    validated = validate_predicted_demand(sample_demand)
    return {
        "predicted_demand": validated,
        "source": "sample_input",
        "model_version": "sample-manual-v1",
    }


def _default_http_post(url: str, payload: Dict[str, Any], timeout: int) -> Dict[str, Any]:
    """
    Perform a JSON HTTP POST using Python's standard library so the core
    engine does not require third-party HTTP dependencies.
    """
    encoded_body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url=url,
        data=encoded_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_text = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise DemandIntegrationError(
            "XGBoost demand API returned HTTP {}: {}".format(exc.code, exc.reason)
        ) from exc
    except urllib.error.URLError as exc:
        raise DemandIntegrationError(
            "Failed to reach XGBoost demand API at '{}': {}".format(url, exc.reason)
        ) from exc
    except OSError as exc:
        raise DemandIntegrationError(
            "Network/timeout error while calling XGBoost demand API at '{}': {}".format(url, exc)
        ) from exc

    try:
        return json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise DemandIntegrationError(
            "XGBoost demand API returned invalid JSON."
        ) from exc


def get_demand_from_xgboost_api(
    product_id: str,
    api_url: Optional[str] = None,
    features: Optional[Dict[str, Any]] = None,
    timeout: int = ML_API_TIMEOUT_SECONDS,
    http_post: Optional[Callable[[str, Dict[str, Any], int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Request predicted demand from the ML team's external XGBoost prediction API.

    Expected request JSON:
        {
            "product_id": "MILK-001",
            "features": { ... optional feature dict ... }
        }

    Expected response JSON:
        {
            "predicted_demand": 42.0,
            "model_version": "xgboost-v1.0"  # optional
        }

    The `http_post` parameter allows injecting a mock function during unit tests.
    """
    if not isinstance(product_id, str) or not product_id.strip():
        raise DemandIntegrationError("product_id must be a non-empty string for XGBoost API calls.")

    resolved_url = api_url or os.getenv(ML_API_URL_ENV_VAR)
    if not resolved_url:
        raise DemandIntegrationError(
            "No XGBoost API URL configured. Pass api_url or set the {} environment variable.".format(
                ML_API_URL_ENV_VAR
            )
        )

    payload = {
        "product_id": product_id.strip(),
        "features": features or {},
    }

    sender = http_post if http_post is not None else _default_http_post
    response_data = sender(resolved_url, payload, timeout)

    if not isinstance(response_data, dict) or "predicted_demand" not in response_data:
        raise DemandIntegrationError(
            "XGBoost API response must be a JSON object containing 'predicted_demand'."
        )

    try:
        validated_demand = validate_predicted_demand(response_data["predicted_demand"])
    except ValueError as exc:
        raise DemandIntegrationError(
            "Invalid 'predicted_demand' received from XGBoost API: {}".format(exc)
        ) from exc

    return {
        "predicted_demand": validated_demand,
        "source": "xgboost_api",
        "model_version": response_data.get("model_version", "unknown"),
    }


def predict_demand_with_xgboost_model(model: Any, features: Any) -> Dict[str, Any]:
    """
    Optional direct Python adapter if the ML team supplies an already-loaded
    XGBoost model object exposing a `.predict(features)` method.
    """
    if model is None or not hasattr(model, "predict"):
        raise DemandIntegrationError("Provided model object must implement a .predict() method.")

    predictions = model.predict(features)
    try:
        if len(predictions) == 0:
            raise DemandIntegrationError("XGBoost model returned an empty prediction array.")
        raw_value = float(predictions[0])
        validated_demand = validate_predicted_demand(raw_value)
    except DemandIntegrationError:
        raise
    except (TypeError, ValueError, IndexError) as exc:
        raise DemandIntegrationError(
            "XGBoost model returned an invalid prediction: {}".format(exc)
        ) from exc
    return {
        "predicted_demand": validated_demand,
        "source": "xgboost_model_object",
        "model_version": getattr(model, "version", "xgboost-local"),
    }


def get_predicted_demand(
    predicted_demand: Optional[float] = None,
    product_id: Optional[str] = None,
    api_url: Optional[str] = None,
    features: Optional[Dict[str, Any]] = None,
    timeout: int = ML_API_TIMEOUT_SECONDS,
    http_post: Optional[Callable[[str, Dict[str, Any], int], Dict[str, Any]]] = None,
    demand_source: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Unified helper to resolve predicted demand from either:
    1. An explicit demand value (sample test input or pre-fetched XGBoost output), OR
    2. The external XGBoost HTTP API.

    Raises DemandIntegrationError if neither input source is provided.
    Never invents or randomizes demand values.
    """
    if predicted_demand is not None:
        validated = validate_predicted_demand(predicted_demand)
        return {
            "predicted_demand": validated,
            "source": demand_source or "direct_input",
            "model_version": "provided-externally",
        }

    if product_id and (api_url or os.getenv(ML_API_URL_ENV_VAR)):
        return get_demand_from_xgboost_api(
            product_id=product_id,
            api_url=api_url,
            features=features,
            timeout=timeout,
            http_post=http_post,
        )

    raise DemandIntegrationError(
        "Missing predicted demand. Provide predicted_demand directly or configure "
        "product_id with an XGBoost API URL ({}).".format(ML_API_URL_ENV_VAR)
    )

