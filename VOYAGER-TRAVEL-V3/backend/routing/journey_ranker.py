import math
from typing import List
from backend.routing.models import Journey, JourneyScores


class JourneyRanker:
    """Scores and ranks journey alternatives using multi-criteria scoring.

    Score components (0–100 each):
      - Time efficiency: shorter = better
      - Cost efficiency: cheaper = better
      - Walking preference: less walking = better
      - Transfer comfort: fewer transfers + even spacing = better

    Overall = weighted combination of all four.
    """

    TIME_WEIGHT = 0.35
    COST_WEIGHT = 0.20
    WALK_WEIGHT = 0.25
    TRANSFER_WEIGHT = 0.20

    def __init__(self, max_duration_min: float = 120.0, max_fare: float = 30.0):
        self.max_duration = max_duration_min
        self.max_fare = max_fare

    def rank(self, journeys: List[Journey]) -> List[Journey]:
        if not journeys:
            return journeys

        max_dur = max(j.total_duration_minutes for j in journeys) or 1
        max_fare_val = max(j.total_fare for j in journeys) or 1
        max_walk = max(j.total_walking_km for j in journeys) or 0.1
        max_trans = max(j.transfers for j in journeys) or 1

        durations = [j.total_duration_minutes for j in journeys]

        for j in journeys:
            scores = JourneyScores()

            dur = j.total_duration_minutes
            scores.time_efficiency = self._score_time(dur, max_dur)

            fare = j.total_fare
            scores.cost_efficiency = self._score_cost(fare, max_fare_val)

            walk = j.total_walking_km
            scores.walking_preference = self._score_walk(walk, max_walk)

            transfer_score = self._score_transfers(j.transfers, max_trans)
            scores.transfer_comfort = transfer_score

            scores.overall = (
                scores.time_efficiency * self.TIME_WEIGHT
                + scores.cost_efficiency * self.COST_WEIGHT
                + scores.walking_preference * self.WALK_WEIGHT
                + scores.transfer_comfort * self.TRANSFER_WEIGHT
            )

            j.scores = scores

        journeys.sort(key=lambda j: j.scores.overall, reverse=True)
        return journeys

    def _score_time(self, duration: float, max_dur: float) -> float:
        if duration <= 0:
            return 0
        ratio = duration / max_dur
        return max(0, 100 * (1 - math.tanh(ratio * 0.5)))

    def _score_cost(self, fare: float, max_fare: float) -> float:
        if fare <= 0:
            return 100
        ratio = fare / max_fare
        return max(0, 100 * (1 - math.tanh(ratio * 0.5)))

    def _score_walk(self, walk_km: float, max_walk: float) -> float:
        if walk_km <= 0:
            return 100
        ratio = walk_km / max_walk
        return max(0, 100 * (1 - math.tanh(ratio * 0.7)))

    def _score_transfers(self, transfers: int, max_trans: int) -> float:
        if transfers <= 0:
            return 100
        ratio = transfers / max_trans
        return max(0, 100 * (1 - math.tanh(ratio * 0.6)))

    def get_best(self, journeys: List[Journey]) -> Journey:
        if not journeys:
            raise ValueError("No journeys to rank")
        return self.rank(journeys)[0]
