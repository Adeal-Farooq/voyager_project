from pydantic import BaseModel
from typing import Optional


class TripPlanRequest(BaseModel):
    destination: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    num_days: int = 3
    flexible_dates: bool = False
    group_size: int = 1
    group_type: str = "solo"
    budget: float = 5000
    budget_is_per_person: bool = False
    budget_split: Optional[dict] = None
    interests: list[str] = []
    pace: str = "balanced"


class Place(BaseModel):
    id: str
    name: str
    category: str
    description: str
    lat: float
    lng: float
    visit_duration_minutes: int = 60
    entry_fee_per_person: float = 0
    rating: float = 0
    review_count: int = 0
    best_times: list[str] = []
    crowd_info: dict = {}
    opening_hours: Optional[dict] = None
    tags: list[str] = []
    family_friendly: bool = True
    physically_demanding: bool = False
    accessibility_notes: Optional[str] = None
    address: Optional[str] = None
    image_url: Optional[str] = None
    avg_food_cost_nearby: float = 0
    price_tier: str = "budget"
    why_recommended: str = ""


class PlaceVisit(BaseModel):
    place: Place
    order: int = 0
    start_time: str = ""
    end_time: str = ""
    visit_duration_minutes: int = 60
    entry_cost_total: float = 0
    food_cost_estimate: float = 0


class TransportSegment(BaseModel):
    from_name: str = ""
    to_name: str = ""
    mode: str = ""
    duration_minutes: float = 0
    fare: float = 0
    route_details: Optional[str] = None
    polyline: list = []
    distance_km: float = 0


class ItineraryDay(BaseModel):
    day_number: int = 1
    date: Optional[str] = None
    places: list[PlaceVisit] = []
    transport_segments: list[TransportSegment] = []
    total_visit_minutes: int = 0
    total_transport_minutes: int = 0
    total_buffer_minutes: int = 0
    total_cost: float = 0
    cluster_center_lat: float = 0
    cluster_center_lng: float = 0


class BudgetCategory(BaseModel):
    allocated: float = 0
    spent: float = 0
    remaining: float = 0


class BudgetBreakdown(BaseModel):
    total_budget: float = 0
    total_spent: float = 0
    total_remaining: float = 0
    stay: BudgetCategory = BudgetCategory()
    food: BudgetCategory = BudgetCategory()
    transport: BudgetCategory = BudgetCategory()
    attractions: BudgetCategory = BudgetCategory()
    misc: BudgetCategory = BudgetCategory()


class StayRecommendation(BaseModel):
    name: str = ""
    lat: float = 0
    lng: float = 0
    cost_per_night: float = 0
    total_cost: float = 0
    avg_daily_travel_distance_km: float = 0
    nights: int = 0
    notes: str = ""


class TripSummary(BaseModel):
    total_places: int = 0
    total_sightseeing_minutes: int = 0
    total_transport_minutes: int = 0
    total_cost: float = 0
    budget_utilization_pct: float = 0
    top_recommendation: str = ""
    stay: Optional[StayRecommendation] = None


class TripPlanResponse(BaseModel):
    status: str = "success"
    days: list[ItineraryDay] = []
    budget: BudgetBreakdown = BudgetBreakdown()
    summary: TripSummary = TripSummary()
    message: str = ""


class PlaceSuggestion(BaseModel):
    name: str
    lat: float = 0
    lng: float = 0
    reason: str = ""


class DestinationSuggestions(BaseModel):
    suggestions: list[PlaceSuggestion] = []


class EditAction(BaseModel):
    action: str
    day_number: int = 1
    place_index: Optional[int] = None
    place_name: Optional[str] = None
    new_place_name: Optional[str] = None
    new_order: Optional[list[int]] = None
