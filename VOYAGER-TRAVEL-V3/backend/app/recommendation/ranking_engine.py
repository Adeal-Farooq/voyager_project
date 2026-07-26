"""Ranks journeys based on user preferences and generates explanations."""
from typing import List, Optional, Tuple
from dataclasses import dataclass, field

from .models import (
    UserPreference,
    PreferenceWeights,
    DimensionScores,
    JourneyProfile,
    PREFERENCE_LABELS,
)
from .utils import generate_explanation


@dataclass
class RankedJourney:
    """A journey with ranking metadata."""

    profile: JourneyProfile
    rank: int = 0
    recommendation_type: str = "alternative"  # "recommended", "alternative_1", etc.


class RankingEngine:
    """Ranks journeys according to user preferences and generates metadata.

    Responsibilities:
      - Re-rank journeys by preference-weighted overall score
      - Assign journey types (Fastest, Cheapest, etc.)
      - Generate human-readable explanations
      - Assign recommendation labels (Recommended, Alternative 1, etc.)
    """

    def rank(
        self,
        profiles: List[JourneyProfile],
        preference: UserPreference = UserPreference.BALANCED,
    ) -> List[JourneyProfile]:
        """Re-rank journeys by preference-weighted overall score descending."""
        if not profiles:
            return profiles

        # Sort by overall score descending
        profiles.sort(key=lambda p: p.scores.overall if p.scores else 0.0, reverse=True)

        # Update indices after sort
        for i, p in enumerate(profiles):
            p.journey_index = i

        return profiles

    def assign_journey_types(self, profiles: List[JourneyProfile]) -> List[JourneyProfile]:
        """Assign journey type labels based on what each excels at.

        Labels: Fastest, Cheapest, Least Walking, Fewest Transfers, Balanced
        """
        if not profiles:
            return profiles

        assigned = set()

        # Find fastest (shortest duration)
        fastest_idx = min(range(len(profiles)), key=lambda i: profiles[i].raw_duration_minutes)
        profiles[fastest_idx].journey_type = "Fastest"
        assigned.add(fastest_idx)

        # Find cheapest (lowest fare)
        cheapest_idx = min(range(len(profiles)), key=lambda i: profiles[i].raw_fare)
        if cheapest_idx not in assigned:
            profiles[cheapest_idx].journey_type = "Cheapest"
            assigned.add(cheapest_idx)

        # Find least walking
        walk_idx = min(range(len(profiles)), key=lambda i: profiles[i].raw_walking_km)
        if walk_idx not in assigned:
            profiles[walk_idx].journey_type = "Least Walking"
            assigned.add(walk_idx)

        # Find fewest transfers
        xfer_idx = min(range(len(profiles)), key=lambda i: profiles[i].raw_transfers)
        if xfer_idx not in assigned:
            profiles[xfer_idx].journey_type = "Fewest Transfers"
            assigned.add(xfer_idx)

        # Remaining unassigned get "Balanced"
        for i, p in enumerate(profiles):
            if i not in assigned:
                p.journey_type = "Balanced"
                assigned.add(i)

        return profiles

    def generate_explanations(
        self,
        profiles: List[JourneyProfile],
        preference: UserPreference = UserPreference.BALANCED,
    ) -> List[JourneyProfile]:
        """Generate human-readable explanations for each journey."""
        pref_label = PREFERENCE_LABELS.get(preference, "Balanced Route")
        for p in profiles:
            p.recommendation_reason = generate_explanation(
                journey_type=p.journey_type or "Balanced",
                duration_minutes=p.raw_duration_minutes,
                fare=p.raw_fare,
                walking_km=p.raw_walking_km,
                transfers=p.raw_transfers,
                preference_label=pref_label,
            )
        return profiles

    def get_recommendation_types(
        self, profiles: List[JourneyProfile]
    ) -> List[Tuple[int, str, str]]:
        """Assign recommendation types and return list of (index, type, reason)."""
        result = []
        for i, p in enumerate(profiles):
            if i == 0:
                rtype = "recommended"
            elif i == 1:
                rtype = "alternative_1"
            elif i == 2:
                rtype = "alternative_2"
            elif i == 3:
                rtype = "alternative_3"
            else:
                rtype = f"alternative_{i + 1}"
            result.append((p.journey_index, rtype, p.recommendation_reason))
        return result

    def get_best(self, profiles: List[JourneyProfile]) -> Optional[JourneyProfile]:
        """Get the highest ranked journey."""
        if not profiles:
            return None
        return profiles[0]
