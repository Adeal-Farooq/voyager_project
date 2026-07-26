"""Main recommendation engine orchestrator.

Provides intelligent journey ranking and personalization based on
user preferences. Operates on already-generated JourneyResults from
the RAPTOR pipeline, adding recommendation metadata.

Future AI hooks are provided as extension points for:
  - Real-time traffic integration
  - Crowd prediction
  - Weather impact
  - Historical delay prediction
  - ML-based ranking
"""
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field

from backend.app.journey.models import JourneyResult
from .models import (
    UserPreference,
    PreferenceWeights,
    JourneyProfile,
    DimensionScores,
    RecommendationResult,
    Recommendation,
)
from .preference_manager import PreferenceManager
from .scoring_engine import ScoringEngine
from .ranking_engine import RankingEngine


@dataclass
class AIExtensionPoint:
    """Future AI integration hook.

    Each field is an interface for a future ML module to implement.
    None of these are active yet — they serve as contracts.
    """

    traffic_adjustment: Optional[callable] = None
    crowd_prediction: Optional[callable] = None
    weather_impact: Optional[callable] = None
    delay_prediction: Optional[callable] = None
    ml_ranker: Optional[callable] = None

    def is_any_active(self) -> bool:
        return any(
            hook is not None
            for hook in [
                self.traffic_adjustment,
                self.crowd_prediction,
                self.weather_impact,
                self.delay_prediction,
                self.ml_ranker,
            ]
        )


class RecommendationEngine:
    """Orchestrates intelligent journey recommendation.

    Input: List[JourneyResult] from the RAPTOR pipeline
    Output: RecommendationResult with enriched profiles

    Flow:
      1. Extract raw metrics from each JourneyResult
      2. Compute multi-criteria scores (ScoringEngine)
      3. Re-rank by preference (RankingEngine)
      4. Assign journey types (RankingEngine)
      5. Generate explanations (RankingEngine)
      6. Apply AI hooks if active (future)
    """

    def __init__(self):
        self.preference_manager = PreferenceManager()
        self.scoring_engine = ScoringEngine()
        self.ranking_engine = RankingEngine()
        self.ai_hooks: AIExtensionPoint = AIExtensionPoint()

    def analyze(
        self,
        journeys: List[JourneyResult],
        preference: UserPreference = UserPreference.BALANCED,
    ) -> RecommendationResult:
        """Analyze journeys and produce recommendation.

        Args:
            journeys: List of JourneyResult from JourneyBuilder
            preference: User preference profile

        Returns:
            RecommendationResult with ranked profiles and metadata
        """
        if not journeys:
            return RecommendationResult(
                preference=preference,
                preference_label=self.preference_manager.get_label(preference),
                preference_weights=PreferenceWeights.for_preference(preference).to_dict(),
            )

        # Step 1: Extract profiles from journey results
        profiles = self._extract_profiles(journeys)

        # Step 2: Compute dimension scores
        profiles = self.scoring_engine.score_all(profiles, preference)

        # Step 3: Re-rank by preference
        profiles = self.ranking_engine.rank(profiles, preference)

        # Step 4: Assign journey type labels
        profiles = self.ranking_engine.assign_journey_types(profiles)

        # Step 5: Generate explanations
        profiles = self.ranking_engine.generate_explanations(profiles, preference)

        # Step 6: Apply AI hooks if active (future)
        if self.ai_hooks.is_any_active():
            profiles = self._apply_ai_hooks(profiles)

        return RecommendationResult(
            profiles=profiles,
            preference=preference,
            preference_label=self.preference_manager.get_label(preference),
            preference_weights=PreferenceWeights.for_preference(preference).to_dict(),
        )

    def _extract_profiles(self, journeys: List[JourneyResult]) -> List[JourneyProfile]:
        """Extract JourneyProfile from JourneyResult objects."""
        profiles = []
        for i, j in enumerate(journeys):
            summary = j.summary
            segments = j.segments
            profile = JourneyProfile(
                journey_index=i,
                strategy=summary.strategy if summary else "Balanced",
                raw_duration_minutes=summary.total_duration_minutes if summary else 0.0,
                raw_fare=summary.total_fare if summary else 0.0,
                raw_walking_km=summary.walking_time_minutes * 5.0 / 60.0 if summary else 0.0,
                raw_transfers=summary.transfers if summary else 0,
                raw_waiting_minutes=summary.waiting_time_minutes if summary else 0.0,
                raw_distance_km=summary.total_distance_km if summary else 0.0,
                raw_segment_count=len(segments),
                raw_gtfs_validated=summary.gtfs_validated if hasattr(summary, 'gtfs_validated') else False,
            )
            profiles.append(profile)
        return profiles

    def _apply_ai_hooks(self, profiles: List[JourneyProfile]) -> List[JourneyProfile]:
        """Apply future AI hooks to adjust scores.

        Future implementation: Each hook adjusts the dimension scores
        based on external data (traffic, crowd, weather, etc.).
        """
        if self.ai_hooks.traffic_adjustment:
            for p in profiles:
                adj = self.ai_hooks.traffic_adjustment(p)
                if adj and p.scores:
                    p.scores.time_efficiency = max(0.0, p.scores.time_efficiency * adj)

        if self.ai_hooks.crowd_prediction:
            for p in profiles:
                adj = self.ai_hooks.crowd_prediction(p)
                if adj and p.scores:
                    p.scores.transfer_comfort = max(0.0, p.scores.transfer_comfort * adj)

        if self.ai_hooks.weather_impact:
            for p in profiles:
                adj = self.ai_hooks.weather_impact(p)
                if adj and p.scores:
                    p.scores.walking_preference = max(0.0, p.scores.walking_preference * adj)

        if self.ai_hooks.delay_prediction:
            for p in profiles:
                adj = self.ai_hooks.delay_prediction(p)
                if adj and p.scores:
                    p.scores.time_efficiency = max(0.0, p.scores.time_efficiency * adj)

        if self.ai_hooks.ml_ranker:
            profiles = self.ai_hooks.ml_ranker(profiles)

        return profiles

    def register_ai_hook(self, hook_name: str, hook_fn: callable) -> None:
        """Register a future AI hook function.

        Args:
            hook_name: One of 'traffic', 'crowd', 'weather', 'delay', 'ml_ranker'
            hook_fn: Callable that takes and returns profiles
        """
        HOOK_MAP = {
            "traffic": "traffic_adjustment",
            "crowd": "crowd_prediction",
            "weather": "weather_impact",
            "delay": "delay_prediction",
            "ml_ranker": "ml_ranker",
        }
        attr = HOOK_MAP.get(hook_name)
        if attr and hasattr(self.ai_hooks, attr):
            setattr(self.ai_hooks, attr, hook_fn)

    def get_recommendation_for_journey(
        self, result: RecommendationResult, journey_index: int
    ) -> Optional[Recommendation]:
        """Get the recommendation metadata for a specific journey."""
        return result.to_recommendation(journey_index)
