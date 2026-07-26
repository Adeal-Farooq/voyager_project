from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class RoutingRequest:
    source_lat: float
    source_lng: float
    dest_lat: float
    dest_lng: float
    source_name: str = "Source"
    dest_name: str = "Destination"
    departure_time_sec: int = 0
    date_str: str = ""
    max_transfers: int = 4
    max_walk_km: float = 1.0
    max_transfer_walk_km: float = 0.8
    group_size: int = 1
    budget: Optional[float] = None


@dataclass
class RoutingSegment:
    type: str  # walk, bus, metro, transfer
    from_name: str
    to_name: str
    from_lat: float
    from_lng: float
    to_lat: float
    to_lng: float
    distance_km: float = 0.0
    duration_minutes: float = 0.0
    fare: float = 0.0
    departure_time: str = ""
    arrival_time: str = ""
    polyline: List = field(default_factory=list)
    route_number: Optional[str] = None
    trip_id: Optional[str] = None
    boarding_stop_id: Optional[str] = None
    alighting_stop_id: Optional[str] = None
    instructions: str = ""
    intermediate_stops: List = field(default_factory=list)
    waiting_minutes: float = 0.0


@dataclass
class JourneyScores:
    overall: float = 0.0
    time_efficiency: float = 0.0
    cost_efficiency: float = 0.0
    walking_preference: float = 0.0
    transfer_comfort: float = 0.0

    def to_dict(self) -> dict:
        return {
            "overall": round(self.overall, 1),
            "time_efficiency": round(self.time_efficiency, 1),
            "cost_efficiency": round(self.cost_efficiency, 1),
            "walking_preference": round(self.walking_preference, 1),
            "transfer_comfort": round(self.transfer_comfort, 1),
        }


@dataclass
class Journey:
    strategy: str = "Balanced"
    segments: List[RoutingSegment] = field(default_factory=list)
    total_fare: float = 0.0
    total_duration_minutes: float = 0.0
    total_distance_km: float = 0.0
    total_walking_km: float = 0.0
    total_waiting_minutes: float = 0.0
    transfers: int = 0
    scores: Optional[JourneyScores] = None
    confidence: float = 0.0
    validation_message: str = ""

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "segments": [
                {
                    "type": s.type,
                    "from_name": s.from_name,
                    "to_name": s.to_name,
                    "from_lat": s.from_lat,
                    "from_lng": s.from_lng,
                    "to_lat": s.to_lat,
                    "to_lng": s.to_lng,
                    "distance_km": round(s.distance_km, 3),
                    "duration_minutes": round(s.duration_minutes, 1),
                    "fare": round(s.fare, 2),
                    "departure_time": s.departure_time,
                    "arrival_time": s.arrival_time,
                    "polyline": s.polyline,
                    "route_number": s.route_number,
                    "boarding_stop": s.boarding_stop_id,
                    "alighting_stop": s.alighting_stop_id,
                    "instructions": s.instructions,
                    "intermediate_stops": s.intermediate_stops,
                    "waiting_minutes": round(s.waiting_minutes, 1),
                }
                for s in self.segments
            ],
            "summary": {
                "total_fare": round(self.total_fare, 2),
                "total_duration_minutes": round(self.total_duration_minutes, 1),
                "total_distance_km": round(self.total_distance_km, 3),
                "total_walking_km": round(self.total_walking_km, 3),
                "total_waiting_minutes": round(self.total_waiting_minutes, 1),
                "transfers": self.transfers,
            },
            "scores": self.scores.to_dict() if self.scores else {},
            "confidence": round(self.confidence, 1),
            "validation_message": self.validation_message,
        }


@dataclass
class RoutingResult:
    status: str
    journeys: List[Journey] = field(default_factory=list)
    total_alternatives: int = 0
    from_name: str = ""
    from_lat: float = 0.0
    from_lng: float = 0.0
    to_name: str = ""
    to_lat: float = 0.0
    to_lng: float = 0.0
    generated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "routes": [j.to_dict() for j in self.journeys],
            "total_alternatives": self.total_alternatives,
            "from_name": self.from_name,
            "from_lat": self.from_lat,
            "from_lng": self.from_lng,
            "to_name": self.to_name,
            "to_lat": self.to_lat,
            "to_lng": self.to_lng,
        }
