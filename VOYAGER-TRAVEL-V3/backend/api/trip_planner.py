from fastapi import APIRouter
from backend.app.trip.models import TripPlanRequest, EditAction
from backend.app.trip.trip_planner_service import trip_planner_service

router = APIRouter(prefix="/api/trip", tags=["Trip Planner"])


@router.post("/plan")
async def plan_trip(request: TripPlanRequest):
    result = trip_planner_service.plan_trip(request)
    return result


@router.get("/destination-suggestions")
async def get_destination_suggestions(
    climate: str = "",
    max_distance: int = 200,
    theme: str = "",
):
    return trip_planner_service.get_destination_suggestions(climate, max_distance, theme)


@router.post("/edit")
async def edit_trip(original: dict, action: EditAction, request: TripPlanRequest):
    from backend.app.trip.models import TripPlanResponse
    orig_obj = TripPlanResponse(**original)
    result = trip_planner_service.edit_trip(orig_obj, action, request)
    return result


@router.get("/places")
async def get_all_places():
    return trip_planner_service._place_cache
