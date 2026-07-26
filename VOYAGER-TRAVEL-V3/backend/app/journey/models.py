from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class JourneyCoordinate:
    lat: float
    lng: float

    def to_dict(self) -> dict:
        return {"lat": round(self.lat, 6), "lng": round(self.lng, 6)}


@dataclass
class JourneySegment:
    segment_id: str
    segment_type: str
    from_name: str
    to_name: str
    from_lat: float
    from_lng: float
    to_lat: float
    to_lng: float
    start_time: str = ""
    end_time: str = ""
    duration_minutes: float = 0.0
    distance_km: float = 0.0
    fare: float = 0.0
    route_number: Optional[str] = None
    trip_id: Optional[str] = None
    shape_id: Optional[str] = None
    instructions: str = ""
    polyline: List[dict] = field(default_factory=list)
    fallback: bool = False
    intermediate_stops: List[dict] = field(default_factory=list)
    waiting_minutes: float = 0.0
    stop_count: int = 0

    def to_dict(self) -> dict:
        return {
            "segment_id": self.segment_id,
            "segment_type": self.segment_type,
            "from_stop": self.from_name,
            "to_stop": self.to_name,
            "from_coordinates": {"lat": self.from_lat, "lng": self.from_lng},
            "to_coordinates": {"lat": self.to_lat, "lng": self.to_lng},
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": round(self.duration_minutes, 1),
            "distance": round(self.distance_km, 3),
            "fare": round(self.fare, 2),
            "route_number": self.route_number,
            "trip_id": self.trip_id,
            "shape_id": self.shape_id,
            "instructions": self.instructions,
            "polyline": [p.to_dict() if hasattr(p, "to_dict") else p for p in self.polyline],
            "fallback": self.fallback,
            "intermediate_stops": self.intermediate_stops,
            "waiting_minutes": round(self.waiting_minutes, 1),
            "stop_count": self.stop_count,
        }


@dataclass
class JourneyTimelineEvent:
    time: str
    label: str
    segment_index: int = -1
    segment_type: str = ""

    def to_dict(self) -> dict:
        return {
            "time": self.time,
            "label": self.label,
            "segment_index": self.segment_index,
            "segment_type": self.segment_type,
        }


@dataclass
class JourneySummary:
    journey_id: str
    total_duration_minutes: float = 0.0
    walking_time_minutes: float = 0.0
    waiting_time_minutes: float = 0.0
    travel_time_minutes: float = 0.0
    total_fare: float = 0.0
    total_distance_km: float = 0.0
    transfers: int = 0
    confidence: float = 0.0
    strategy: str = "Balanced"

    def to_dict(self) -> dict:
        return {
            "journey_id": self.journey_id,
            "total_duration": round(self.total_duration_minutes, 1),
            "walking_time": round(self.walking_time_minutes, 1),
            "waiting_time": round(self.waiting_time_minutes, 1),
            "travel_time": round(self.travel_time_minutes, 1),
            "total_fare": round(self.total_fare, 2),
            "total_distance": round(self.total_distance_km, 3),
            "transfers": self.transfers,
            "confidence": round(self.confidence, 1),
            "strategy": self.strategy,
        }


@dataclass
class JourneyResult:
    segments: List[JourneySegment] = field(default_factory=list)
    timeline: List[JourneyTimelineEvent] = field(default_factory=list)
    summary: Optional[JourneySummary] = None
    raw_scores: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "segments": [s.to_dict() for s in self.segments],
            "timeline": [t.to_dict() for t in self.timeline],
            "summary": self.summary.to_dict() if self.summary else {},
            "scores": self.raw_scores or {},
        }


@dataclass
class GeometryValidationReport:
    segment_id: str
    segment_type: str
    has_geometry: bool
    point_count: int
    is_fallback: bool
    geometry_valid: bool
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "segment_id": self.segment_id,
            "segment_type": self.segment_type,
            "has_geometry": self.has_geometry,
            "point_count": self.point_count,
            "is_fallback": self.is_fallback,
            "geometry_valid": self.geometry_valid,
            "errors": self.errors,
        }
