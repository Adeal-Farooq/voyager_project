"""Utility functions for the recommendation engine."""
import math
from typing import List


def tanh_normalize(value: float, max_value: float, scale: float = 0.5) -> float:
    """Normalize a value to 0-100 using tanh saturation.

    Higher raw values produce lower scores (penalizing worse outcomes).
    scale controls how quickly the score drops.
    """
    if max_value <= 0:
        return 100.0
    return max(0.0, 100.0 * (1.0 - math.tanh(value / max_value * scale)))


def linear_normalize(value: float, min_val: float, max_val: float) -> float:
    """Normalize a value to 0-100 using linear interpolation.

    Higher raw values = higher scores.
    """
    if max_val <= min_val:
        return 100.0
    return max(0.0, min(100.0, (value - min_val) / (max_val - min_val) * 100.0))


def inverse_linear_normalize(value: float, min_val: float, max_val: float) -> float:
    """Normalize where smaller raw values get higher scores.

    Higher raw values = lower scores (penalizes worse outcomes).
    """
    if max_val <= min_val:
        return 100.0
    return max(0.0, min(100.0, 100.0 - (value - min_val) / (max_val - min_val) * 100.0))


def find_extremes(values: List[float]) -> tuple:
    """Find min and max of a list, avoiding division by zero."""
    if not values:
        return 0.0, 1.0
    min_v = min(values)
    max_v = max(values)
    if max_v <= min_v:
        max_v = min_v + 1.0
    return min_v, max_v


def compute_confidence_score(
    segment_count: int,
    gtfs_validated: bool,
    has_geometry: bool,
    transfer_count: int,
    fallback_used: bool = False,
) -> float:
    """Compute a confidence score for a journey based on data quality.

    Factors:
      - GTFS validation (base confidence)
      - Segment count (more segments = slightly less confidence)
      - Geometry availability
      - Transfer count (more transfers = less confidence)
      - Fallback usage (no real geometry = much less confidence)
    """
    score = 50.0

    if gtfs_validated:
        score += 30.0

    if has_geometry:
        score += 10.0

    if fallback_used:
        score -= 20.0

    score -= min(transfer_count * 5.0, 20.0)

    if segment_count >= 6:
        score -= 5.0
    elif segment_count <= 1:
        score += 5.0

    return max(10.0, min(100.0, score))


def compute_reliability_score(
    gtfs_validated: bool,
    segment_count: int,
    has_geometry: bool,
    total_duration_minutes: float,
) -> float:
    """Compute a reliability score.

    Factors:
      - GTFS validation (+40)
      - All segments have real geometry (+20)
      - Journey length (moderate journeys more reliable than very long ones)
      - Segment count penalty for complex journeys
    """
    score = 40.0

    if gtfs_validated:
        score += 30.0

    if has_geometry:
        score += 15.0

    if segment_count <= 4:
        score += 10.0
    else:
        score -= min((segment_count - 4) * 5.0, 15.0)

    if total_duration_minutes > 180:
        score -= 10.0
    elif total_duration_minutes < 10:
        score += 5.0

    return max(10.0, min(100.0, score))


def generate_explanation(
    journey_type: str,
    duration_minutes: float,
    fare: float,
    walking_km: float,
    transfers: int,
    preference_label: str,
) -> str:
    """Generate a human-readable explanation for why this journey was chosen."""
    if journey_type == "Fastest":
        return f"Recommended as the fastest option, saving time compared to alternatives."
    elif journey_type == "Cheapest":
        return f"Recommended as the most affordable journey at ₹{round(fare)}."
    elif journey_type == "Least Walking":
        return f"Recommended for minimal walking — only {walking_km:.1f} km on foot."
    elif journey_type == "Fewest Transfers":
        t = "transfer" if transfers == 1 else "transfers"
        return f"Recommended with the fewest transfers ({transfers} {t}), making it most convenient."
    elif journey_type == "Accessible":
        return f"Recommended as an accessible route with {transfers} transfer{'s' if transfers != 1 else ''} and {walking_km:.1f} km walking."
    elif journey_type == "Balanced":
        return f"Best all-round option — {round(duration_minutes)} min, ₹{round(fare)}, {walking_km:.1f} km walk."
    else:
        return f"Recommended based on your preference for {preference_label}."
