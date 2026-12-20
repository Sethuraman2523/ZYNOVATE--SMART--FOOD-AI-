from fastapi import HTTPException
from pydantic import BaseModel, Field

from predict_demand import ModelNotReadyError
from backend.services.ml_integration import predict_surplus_for_planning
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.services.surplus_engine import calculate_surplus
from backend.services.donation_eligibility import check_donation_eligibility
from backend.services.notification_service import generate_ngo_alert


router = APIRouter(
    prefix="/donations",
    tags=["Donations"]
)


class SurplusInput(BaseModel):

    product_name: str
    current_stock: int = Field(ge=0)
    predicted_demand: float = Field(ge=0, allow_inf_nan=False)
    minutes_left: int = Field(ge=0)
    is_safe: bool
    is_verified: bool
    minutes_required: int = Field(gt=0)


@router.post("/preview")
def preview_donation(data: SurplusInput):

    surplus = calculate_surplus(
        data.current_stock,
        data.predicted_demand
    )

    eligibility = check_donation_eligibility(
        surplus,
        data.minutes_left,
        data.is_safe,
        data.is_verified,
        data.minutes_required
    )

    alert = generate_ngo_alert(
        data.product_name,
        surplus,
        data.minutes_left,
        eligibility
    )

    return {
        "product_name": data.product_name,
        "current_stock": data.current_stock,
        "predicted_demand": data.predicted_demand,
        "expected_surplus": surplus,
        "eligibility": eligibility,
        "ngo_alert": alert,
        "preview_only": True
    }
class MLDonationInput(BaseModel):

    product_id: str = Field(min_length=1)
    product_category: str = Field(min_length=1)
    stock_quantity: int = Field(ge=0)
    selling_price: float = Field(gt=0)
    hour: int = Field(ge=0, le=23)
    day_of_week: str | int
    sales_last_1h: float = Field(ge=0)
    sales_last_24h: float = Field(ge=0)
    hours_to_expiry: float = Field(ge=0)


@router.post("/ml-preview")
def ml_donation_preview(data: MLDonationInput):

    try:
        result = predict_surplus_for_planning(
            data.model_dump()
        )

        result["preview_only"] = True

        result["message"] = (
            "ML surplus estimate generated. "
            "Verify current inventory and food safety "
            "before creating a donation request."
        )

        return result

    except ModelNotReadyError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )