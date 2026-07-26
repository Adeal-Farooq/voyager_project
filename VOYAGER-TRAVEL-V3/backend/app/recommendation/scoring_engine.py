"""Computes multi-criteria scores for individual journeys."""
import math
from typing import List, Optional

from .models import UserPreference, PreferenceWeights, DimensionScores, JourneyProfile
from .utils import (
    tanh_normalize,
    find_extremes,
    compute_confidence_score,
    compute_reliability_score,
)


class ScoringEngine:
    """Computes normalized dimension scores for a set of journeys.

    Each journey receives scores for:
      - Time efficiency
      - Cost efficiency
      - Walking preference
      - Transfer comfort
      - Waiting score
      - Reliability
      - Overall (weighted combination)
    """

    def score_all(
        self, profiles: List[JourneyProfile], preference: UserPreference = UserPreference.BALANCED
    ) -> List[JourneyProfile]:
        """Score all journeys and compute overall scores."""
        if not profiles:
            return profiles

        max_dur = max(p.raw_duration_minutes for p in profiles) or 1.0
        max_fare = max(p.raw_fare for p in profiles) or 1.0
        max_walk = max(p.raw_walking_km for p in profiles) or 0.1
        max_trans = max(p.raw_transfers for p in profiles) or 1
        max_wait = max(p.raw_waiting_minutes for p in profiles) or 1.0

        for p in profiles:
            dim = DimensionScores()
            dim.time_efficiency = self._score_time(p.raw_duration_minutes, max_dur)
            dim.cost_efficiency = self._score_cost(p.raw_fare, max_fare)
            dim.walking_preference = self._score_walk(p.raw_walking_km, max_walk)
            dim.transfer_comfort = self._score_transfers(p.raw_transfers, max_trans)
            dim.waiting_score = self._score_waiting(p.raw_waiting_minutes, max_wait)
            dim.reliability_score = self._score_reliability(p)
            dim.overall = self._compute_overall(dim, preference)
            p.scores = dim

            p.confidence_score = compute_confidence_score(
                segment_count=p.raw_segment_count,
                gtfs_validated=p.raw_gtfs_validated,
                has_geometry=True,
                transfer_count=p.raw_transfers,
                fallback_used=False,
            )

        return profiles

    def _score_time(self, duration: float, max_dur: float) -> float:
        """Time efficiency score: shorter is better."""
        return tanh_normalize(duration, max_dur, scale=0.5)

    def _score_cost(self, fare: float, max_fare: float) -> float:
        """Cost efficiency score: cheaper is better."""
        return tanh_normalize(fare, max_fare, scale=0.5)

    def _score_walk(self, walk_km: float, max_walk: float) -> float:
        """Walking preference score: less walking is better."""
        return tanh_normalize(walk_km, max_walk, scale=0.7)

    def _score_transfers(self, transfers: int, max_trans: int) -> float:
        """Transfer comfort score: fewer transfers is better."""
        return tanh_normalize(float(transfers), float(max_trans), scale=0.6)

    def _score_waiting(self, waiting_min: float, max_wait: float) -> float:
        """Waiting time score: less waiting is better."""
        return tanh_normalize(waiting_min, max_wait, scale=0.5)

    def _score_reliability(self, profile: JourneyProfile) -> float:
        """Reliability score based on journey characteristics."""
        return compute_reliability_score(
            gtfs_validated=profile.raw_gtfs_validated,
            segment_count=profile.raw_segment_count,
            has_geometry=True,
            total_duration_minutes=profile.raw_duration_minutes,
        )

    def _compute_overall(
        self, dim: DimensionScores, preference: UserPreference
    ) -> float:
        """Compute weighted overall score based on preference."""
        weights = PreferenceWeights.for_preference(preference)
        overall = (
            weights.time * dim.time_efficiency
            + weights.cost * dim.cost_efficiency
            + weights.walk * dim.walking_preference
            + weights.transfer * dim.transfer_comfort
            + weights.waiting * dim.waiting_score
        )
        return max(0.0, min(100.0, overall))
