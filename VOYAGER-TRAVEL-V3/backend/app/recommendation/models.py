"""Data models for the recommendation engine."""
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class UserPreference(str, Enum):
    FASTEST = "fastest"
    CHEAPEST = "cheapest"
    LEAST_WALKING = "least_walking"
    LEAST_TRANSFERS = "least_transfers"
    ACCESSIBLE = "accessible"
    BALANCED = "balanced"


PREFERENCE_LABELS: Dict[UserPreference, str] = {
    UserPreference.FASTEST: "Fastest Route",
    UserPreference.CHEAPEST: "Cheapest Route",
    UserPreference.LEAST_WALKING: "Least Walking",
    UserPreference.LEAST_TRANSFERS: "Fewest Transfers",
    UserPreference.ACCESSIBLE: "Accessible Route",
    UserPreference.BALANCED: "Balanced Route",
}


@dataclass
class PreferenceWeights:
    """Weight distribution for each scoring dimension per preference."""

    time: float = 0.30
    cost: float = 0.20
    walk: float = 0.20
    transfer: float = 0.20
    waiting: float = 0.10

    def to_dict(self) -> Dict[str, float]:
        return {
            "time": round(self.time, 2),
            "cost": round(self.cost, 2),
            "walk": round(self.walk, 2),
            "transfer": round(self.transfer, 2),
            "waiting": round(self.waiting, 2),
        }

    @classmethod
    def for_preference(cls, preference: UserPreference) -> "PreferenceWeights":
        profiles = {
            UserPreference.FASTEST: cls(time=0.50, cost=0.10, walk=0.15, transfer=0.15, waiting=0.10),
            UserPreference.CHEAPEST: cls(time=0.10, cost=0.50, walk=0.15, transfer=0.15, waiting=0.10),
            UserPreference.LEAST_WALKING: cls(time=0.15, cost=0.10, walk=0.50, transfer=0.15, waiting=0.10),
            UserPreference.LEAST_TRANSFERS: cls(time=0.15, cost=0.10, walk=0.15, transfer=0.50, waiting=0.10),
            UserPreference.ACCESSIBLE: cls(time=0.10, cost=0.15, walk=0.25, transfer=0.40, waiting=0.10),
            UserPreference.BALANCED: cls(time=0.30, cost=0.20, walk=0.20, transfer=0.20, waiting=0.10),
        }
        return profiles.get(preference, cls())


@dataclass
class DimensionScores:
    """Normalized scores for a single journey across all dimensions."""

    time_efficiency: float = 0.0
    cost_efficiency: float = 0.0
    walking_preference: float = 0.0
    transfer_comfort: float = 0.0
    waiting_score: float = 0.0
    reliability_score: float = 0.0
    overall: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "overall": round(self.overall, 1),
            "time_efficiency": round(self.time_efficiency, 1),
            "cost_efficiency": round(self.cost_efficiency, 1),
            "walking_preference": round(self.walking_preference, 1),
            "transfer_comfort": round(self.transfer_comfort, 1),
            "reliability_score": round(self.reliability_score, 1),
        }


@dataclass
class JourneyProfile:
    """Full profile of a journey including raw metrics and computed scores."""

    journey_index: int = 0
    strategy: str = "Balanced"

    raw_duration_minutes: float = 0.0
    raw_fare: float = 0.0
    raw_walking_km: float = 0.0
    raw_transfers: int = 0
    raw_waiting_minutes: float = 0.0
    raw_distance_km: float = 0.0
    raw_segment_count: int = 0
    raw_gtfs_validated: bool = False

    scores: DimensionScores = field(default_factory=DimensionScores)
    confidence_score: float = 0.0
    journey_type: str = ""
    recommendation_reason: str = ""


@dataclass
class RecommendationResult:
    """Output of the recommendation engine for a set of journeys."""

    profiles: List[JourneyProfile] = field(default_factory=list)
    preference: UserPreference = UserPreference.BALANCED
    preference_label: str = "Balanced Route"
    preference_weights: Dict[str, float] = field(default_factory=dict)

    def to_recommendation(self, journey_index: int) -> Optional["Recommendation"]:
        for p in self.profiles:
            if p.journey_index == journey_index:
                return Recommendation(
                    journey_index=p.journey_index,
                    confidence_score=p.confidence_score,
                    journey_type=p.journey_type,
                    recommendation_reason=p.recommendation_reason,
                    scores=p.scores.to_dict(),
                    preference_weights=self.preference_weights,
                )
        return None


@dataclass
class Recommendation:
    """Recommendation metadata for a single journey."""

    journey_index: int
    confidence_score: float
    journey_type: str
    recommendation_reason: str
    scores: Dict[str, float]
    preference_weights: Dict[str, float]
