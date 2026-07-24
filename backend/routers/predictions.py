"""Authenticated vendor forecast endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.session import get_db_session
from backend.models.demand_prediction import DemandPrediction
from backend.models.student import Student
from backend.schemas.prediction import DemandForecastRequest, DemandPredictionResponse
from backend.services.prediction_service import PredictionService
from backend.utils.security import get_current_student

router = APIRouter(prefix="/vendors/{vendor_id}/predictions", tags=["demand predictions"])


def _response(prediction: DemandPrediction, item_name: str) -> DemandPredictionResponse:
    return DemandPredictionResponse(
        id=prediction.id,
        menu_item_id=prediction.menu_item_id,
        item_name=item_name,
        predicted_for=prediction.predicted_for,
        predicted_quantity=prediction.predicted_quantity,
        expected_wait_minutes=prediction.expected_wait_minutes,
        model_version=prediction.model_version,
    )


@router.post("", response_model=list[DemandPredictionResponse], status_code=status.HTTP_201_CREATED, summary="Generate a demand forecast")
async def generate_forecast(
    vendor_id: int,
    payload: DemandForecastRequest,
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> list[DemandPredictionResponse]:
    """Persist a moving-average forecast from the stall's completed orders."""
    results = await PredictionService(session).create_forecast(vendor_id, student, payload.predicted_for, payload.lookback_days)
    return [_response(prediction, item_name) for prediction, item_name in results]


@router.get("", response_model=list[DemandPredictionResponse], summary="List stored demand forecasts")
async def list_forecasts(
    vendor_id: int,
    from_time: datetime | None = Query(default=None),
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> list[DemandPredictionResponse]:
    """Return stored forecasts for an owned vendor stall."""
    results = await PredictionService(session).list_forecasts(vendor_id, student, from_time)
    return [_response(prediction, item_name) for prediction, item_name in results]
