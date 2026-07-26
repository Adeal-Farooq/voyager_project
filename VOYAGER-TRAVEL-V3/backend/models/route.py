from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime


class RouteSegment(BaseModel):
    type: str
    from_name: str
    to_name: str
    from_lat: float
    from_lng: float
    to_lat: float
    to_lng: float
    distance_km: float
    duration_minutes: float
    fare: float
    departure_time: str
    arrival_time: str
    polyline: List[List[float]]
    route_number: Optional[str] = None
    boarding_stop: Optional[str] = None
    alighting_stop: Optional[str] = None
    instructions: str
    intermediate_stops: List[str] = []


class RouteSummary(BaseModel):
    total_fare: float
    total_duration_minutes: float
    total_distance_km: float
    total_walking_km: float
    total_waiting_minutes: float
    transfers: int
    gtfs_validated: bool = False


class RouteScores(BaseModel):
    overall: float
    time_efficiency: float
    cost_efficiency: float
    walking_preference: float
    transfer_comfort: float
    confidence_score: float = 0.0
    reliability_score: float = 0.0


class Route(BaseModel):
    strategy: str
    segments: List[RouteSegment]
    summary: RouteSummary
    scores: RouteScores
    validation_message: str = ""
    recommendation_reason: str = ""
    journey_type: str = ""
    preference_weights: dict = {}


class RoutePlanResponse(BaseModel):
    status: str
    routes: List[Route]
    total_alternatives: int
    from_name: str
    from_lat: float
    from_lng: float
    to_name: str
    to_lat: float
    to_lng: float
    generated_at: str
