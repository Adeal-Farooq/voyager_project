"""Manages user preference profiles and weight distributions."""
from typing import Dict, Optional

from .models import UserPreference, PreferenceWeights, PREFERENCE_LABELS


class PreferenceManager:
    """Handles user preference profiles for journey ranking.

    Each preference maps to a different weight distribution across
    scoring dimensions (time, cost, walk, transfer, waiting).
    """

    def __init__(self):
        self._custom_weights: Dict[UserPreference, PreferenceWeights] = {}

    def get_weights(self, preference: UserPreference) -> PreferenceWeights:
        """Get the weight distribution for a given preference profile."""
        if preference in self._custom_weights:
            return self._custom_weights[preference]
        return PreferenceWeights.for_preference(preference)

    def get_label(self, preference: UserPreference) -> str:
        """Get a human-readable label for a preference profile."""
        return PREFERENCE_LABELS.get(preference, "Balanced Route")

    def set_custom_weights(self, preference: UserPreference, weights: PreferenceWeights) -> None:
        """Override weights for a preference profile.

        Future AI hook: ML models can learn optimal weights and set them here.
        """
        self._custom_weights[preference] = weights

    def reset_custom_weights(self, preference: Optional[UserPreference] = None) -> None:
        """Reset custom weights to defaults.

        Future AI hook: Used to clear learned weights when retraining.
        """
        if preference:
            self._custom_weights.pop(preference, None)
        else:
            self._custom_weights.clear()

    def get_available_preferences(self) -> list:
        """Get all available preference profiles."""
        return [
            {
                "id": p.value,
                "label": PREFERENCE_LABELS[p],
                "weights": PreferenceWeights.for_preference(p).to_dict(),
            }
            for p in UserPreference
        ]

    def parse_preference(self, preference_str: Optional[str]) -> UserPreference:
        """Parse a preference string from API input."""
        if not preference_str:
            return UserPreference.BALANCED
        try:
            return UserPreference(preference_str.lower())
        except ValueError:
            return UserPreference.BALANCED
