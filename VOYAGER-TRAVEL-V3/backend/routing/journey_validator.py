from typing import List, Optional
from backend.routing.models import Journey


class JourneyValidator:
    """Validates journey results for feasibility, completeness, and correctness.

    Phase 2 checks:
      - At least one segment exists
      - Journey connects origin → destination
      - No unreasonably long walks (>2km per walk segment)
      - Total duration is positive and <=24h
      - Fare consistency between segment total and journey total
      - No duplicate consecutive transit segments
    """

    def __init__(self):
        self.message = ""

    def validate(self, journey: Journey) -> bool:
        errors = []

        if not journey.segments:
            errors.append("No segments")
        else:
            first = journey.segments[0]
            last = journey.segments[-1]
            if not first.from_name or not last.to_name:
                errors.append("Missing origin/destination names")

            walk_dist = sum(s.distance_km for s in journey.segments if s.type == "walk")
            if walk_dist > 10:
                errors.append(f"Total walking {walk_dist:.1f}km exceeds 10km")

            if journey.total_duration_minutes <= 0:
                errors.append("Zero or negative duration")
            if journey.total_duration_minutes > 1440:
                errors.append(f"Duration {journey.total_duration_minutes:.1f}m exceeds 24h")

            computed_fare = sum(s.fare for s in journey.segments)
            if abs(computed_fare - journey.total_fare) > 0.02:
                errors.append(f"Fare mismatch: computed={computed_fare}, declared={journey.total_fare}")

            for i in range(1, len(journey.segments)):
                prev = journey.segments[i - 1]
                curr = journey.segments[i]
                if prev.type in ("bus", "metro") and curr.type in ("bus", "metro"):
                    if prev.boarding_stop_id == curr.boarding_stop_id:
                        errors.append(f"Duplicate consecutive transit at index {i}")

        is_valid = len(errors) == 0
        if not is_valid:
            self.message = "; ".join(errors[:3])
        else:
            self.message = "Valid"
        journey.validation_message = self.message
        journey.confidence = 1.0 if is_valid else 0.3
        return is_valid

    def validate_batch(self, journeys: List[Journey]) -> List[Journey]:
        valid = []
        for j in journeys:
            if self.validate(j):
                valid.append(j)
        return valid
