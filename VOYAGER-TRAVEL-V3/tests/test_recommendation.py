"""Tests for the recommendation engine (Phase 6)."""
import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.app.recommendation.models import (
    UserPreference,
    PreferenceWeights,
    DimensionScores,
    JourneyProfile,
    RecommendationResult,
)
from backend.app.recommendation.preference_manager import PreferenceManager
from backend.app.recommendation.scoring_engine import ScoringEngine
from backend.app.recommendation.ranking_engine import RankingEngine
from backend.app.recommendation.recommendation_engine import RecommendationEngine, AIExtensionPoint
from backend.app.recommendation.utils import (
    tanh_normalize,
    find_extremes,
    compute_confidence_score,
    compute_reliability_score,
    generate_explanation,
)


# ===== Preference Weight Tests =====

class TestPreferenceWeights:
    def test_fastest_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.FASTEST)
        assert w.time == 0.50
        assert w.cost == 0.10
        assert w.walk == 0.15
        assert w.transfer == 0.15
        assert w.waiting == 0.10
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_cheapest_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.CHEAPEST)
        assert w.cost == 0.50
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_least_walking_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.LEAST_WALKING)
        assert w.walk == 0.50
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_least_transfers_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.LEAST_TRANSFERS)
        assert w.transfer == 0.50
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_accessible_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.ACCESSIBLE)
        assert w.walk == 0.25
        assert w.transfer == 0.40
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_balanced_weights(self):
        w = PreferenceWeights.for_preference(UserPreference.BALANCED)
        assert w.time == 0.30
        assert w.cost == 0.20
        assert w.walk == 0.20
        assert w.transfer == 0.20
        assert w.waiting == 0.10
        assert abs(sum(w.to_dict().values()) - 1.0) < 0.01

    def test_preference_labels(self):
        pm = PreferenceManager()
        assert "Fastest" in pm.get_label(UserPreference.FASTEST)
        assert "Cheapest" in pm.get_label(UserPreference.CHEAPEST)
        assert "Walking" in pm.get_label(UserPreference.LEAST_WALKING)
        assert "Transfers" in pm.get_label(UserPreference.LEAST_TRANSFERS)
        assert "Accessible" in pm.get_label(UserPreference.ACCESSIBLE)
        assert "Balanced" in pm.get_label(UserPreference.BALANCED)

    def test_parse_preference(self):
        pm = PreferenceManager()
        assert pm.parse_preference("fastest") == UserPreference.FASTEST
        assert pm.parse_preference("CHEAPEST") == UserPreference.CHEAPEST
        assert pm.parse_preference("invalid") == UserPreference.BALANCED
        assert pm.parse_preference(None) == UserPreference.BALANCED

    def test_available_preferences(self):
        pm = PreferenceManager()
        prefs = pm.get_available_preferences()
        assert len(prefs) == 6
        ids = [p["id"] for p in prefs]
        assert "fastest" in ids
        assert "balanced" in ids

    def test_custom_weights(self):
        pm = PreferenceManager()
        custom = PreferenceWeights(time=0.8, cost=0.1, walk=0.05, transfer=0.03, waiting=0.02)
        pm.set_custom_weights(UserPreference.FASTEST, custom)
        w = pm.get_weights(UserPreference.FASTEST)
        assert w.time == 0.8

        pm.reset_custom_weights(UserPreference.FASTEST)
        w2 = pm.get_weights(UserPreference.FASTEST)
        assert w2.time == 0.50


# ===== Scoring Engine Tests =====

class TestScoringEngine:
    def make_profile(self, **kwargs) -> JourneyProfile:
        params = {
            "journey_index": 0,
            "raw_duration_minutes": 60,
            "raw_fare": 50,
            "raw_walking_km": 1.0,
            "raw_transfers": 2,
            "raw_waiting_minutes": 10,
            "raw_distance_km": 15.0,
            "raw_segment_count": 3,
            "raw_gtfs_validated": True,
        }
        params.update(kwargs)
        return JourneyProfile(**params)

    def test_scores_are_normalized(self):
        engine = ScoringEngine()
        profiles = [
            self.make_profile(journey_index=0, raw_duration_minutes=30, raw_fare=20, raw_walking_km=0.5, raw_transfers=0, raw_waiting_minutes=2),
            self.make_profile(journey_index=1, raw_duration_minutes=60, raw_fare=50, raw_walking_km=1.5, raw_transfers=2, raw_waiting_minutes=10),
            self.make_profile(journey_index=2, raw_duration_minutes=120, raw_fare=100, raw_walking_km=3.0, raw_transfers=4, raw_waiting_minutes=20),
        ]
        result = engine.score_all(profiles, UserPreference.BALANCED)

        assert len(result) == 3
        for p in result:
            assert 0 <= p.scores.time_efficiency <= 100
            assert 0 <= p.scores.cost_efficiency <= 100
            assert 0 <= p.scores.walking_preference <= 100
            assert 0 <= p.scores.transfer_comfort <= 100
            assert 0 <= p.scores.waiting_score <= 100
            assert 0 <= p.scores.reliability_score <= 100
            assert 0 <= p.scores.overall <= 100

    def test_best_journey_gets_higher_scores(self):
        engine = ScoringEngine()
        profiles = [
            self.make_profile(journey_index=0, raw_duration_minutes=30, raw_fare=20, raw_walking_km=0.3, raw_transfers=0, raw_waiting_minutes=2),
            self.make_profile(journey_index=1, raw_duration_minutes=120, raw_fare=100, raw_walking_km=2.5, raw_transfers=4, raw_waiting_minutes=20),
        ]
        result = engine.score_all(profiles, UserPreference.BALANCED)

        assert result[0].scores.time_efficiency >= result[1].scores.time_efficiency
        assert result[0].scores.cost_efficiency >= result[1].scores.cost_efficiency
        assert result[0].scores.walking_preference >= result[1].scores.walking_preference
        assert result[0].scores.transfer_comfort >= result[1].scores.transfer_comfort
        assert result[0].scores.waiting_score >= result[1].scores.waiting_score

    def test_confidence_score(self):
        assert compute_confidence_score(segment_count=2, gtfs_validated=True, has_geometry=True, transfer_count=0) >= 80
        assert compute_confidence_score(segment_count=6, gtfs_validated=False, has_geometry=False, transfer_count=4, fallback_used=True) <= 60

    def test_reliability_score(self):
        assert compute_reliability_score(gtfs_validated=True, segment_count=2, has_geometry=True, total_duration_minutes=30) >= 80
        assert compute_reliability_score(gtfs_validated=False, segment_count=8, has_geometry=False, total_duration_minutes=200) <= 80

    def test_preference_affects_overall(self):
        engine = ScoringEngine()
        profiles = [
            self.make_profile(journey_index=0, raw_duration_minutes=30, raw_fare=100, raw_walking_km=0.5, raw_transfers=0, raw_waiting_minutes=5),
            self.make_profile(journey_index=1, raw_duration_minutes=90, raw_fare=20, raw_walking_km=2.0, raw_transfers=2, raw_waiting_minutes=10),
        ]

        fastest = engine.score_all([JourneyProfile(**p.__dict__) for p in profiles], UserPreference.FASTEST)
        cheapest = engine.score_all([JourneyProfile(**p.__dict__) for p in profiles], UserPreference.CHEAPEST)

        # With FASTEST preference, the faster journey (idx 0) should have higher overall
        # With CHEAPEST preference, the cheaper journey (idx 1) should have higher overall
        f0, f1 = fastest[0].scores.overall, fastest[1].scores.overall
        c0, c1 = cheapest[0].scores.overall, cheapest[1].scores.overall

        # Fastest preference: journey 0 (fast) should score higher
        # Cheapest preference: journey 1 (cheap) should score higher relative to fast preference
        time_advantage = f0 - f1
        cost_advantage = c0 - c1
        assert time_advantage > cost_advantage, (
            f"Fastest pref should favor time more than cheapest pref. "
            f"Time adv: {time_advantage:.1f}, Cost adv: {cost_advantage:.1f}"
        )

    def test_tanh_normalize(self):
        assert tanh_normalize(0, 100) == 100.0
        assert tanh_normalize(100, 100) < 100.0
        assert tanh_normalize(50, 100) > tanh_normalize(80, 100)
        assert tanh_normalize(100, 0) == 100.0


# ===== Ranking Engine Tests =====

class TestRankingEngine:
    def make_profile(self, **kwargs) -> JourneyProfile:
        params = {
            "journey_index": 0, "strategy": "Balanced",
            "raw_duration_minutes": 60, "raw_fare": 50,
            "raw_walking_km": 1.0, "raw_transfers": 2,
            "raw_waiting_minutes": 10, "raw_distance_km": 15.0,
            "raw_segment_count": 3, "raw_gtfs_validated": True,
            "scores": DimensionScores(
                time_efficiency=80, cost_efficiency=80, walking_preference=80,
                transfer_comfort=80, waiting_score=80, reliability_score=80, overall=80,
            ),
        }
        params.update(kwargs)
        return JourneyProfile(**params)

    def test_rank_sorts_by_overall(self):
        engine = RankingEngine()
        profiles = [
            self.make_profile(journey_index=0, scores=DimensionScores(overall=70)),
            self.make_profile(journey_index=1, scores=DimensionScores(overall=90)),
            self.make_profile(journey_index=2, scores=DimensionScores(overall=80)),
        ]
        result = engine.rank(profiles)
        assert result[0].scores.overall == 90
        assert result[1].scores.overall == 80
        assert result[2].scores.overall == 70

    def test_assign_journey_types(self):
        engine = RankingEngine()
        profiles = [
            self.make_profile(journey_index=0, raw_duration_minutes=30, raw_fare=100, raw_walking_km=2.0, raw_transfers=3),
            self.make_profile(journey_index=1, raw_duration_minutes=60, raw_fare=20, raw_walking_km=1.5, raw_transfers=2),
            self.make_profile(journey_index=2, raw_duration_minutes=90, raw_fare=50, raw_walking_km=0.3, raw_transfers=1),
            self.make_profile(journey_index=3, raw_duration_minutes=120, raw_fare=80, raw_walking_km=1.0, raw_transfers=0),
        ]
        result = engine.assign_journey_types(profiles)

        types = [p.journey_type for p in result]
        assert "Fastest" in types  # index 0: 30 min
        assert "Cheapest" in types  # index 1: ₹20
        assert "Least Walking" in types  # index 2: 0.3 km
        assert "Fewest Transfers" in types  # index 3: 0 transfers
        assert len(set(types)) == 4  # all different

    def test_generate_explanations(self):
        engine = RankingEngine()
        profiles = [
            self.make_profile(journey_index=0, raw_duration_minutes=30, raw_fare=20, raw_walking_km=0.5, raw_transfers=0, journey_type="Fastest"),
            self.make_profile(journey_index=1, raw_duration_minutes=60, raw_fare=50, raw_walking_km=1.0, raw_transfers=2, journey_type="Cheapest"),
        ]
        result = engine.generate_explanations(profiles)
        assert len(result[0].recommendation_reason) > 0
        assert len(result[1].recommendation_reason) > 0

    def test_get_best(self):
        engine = RankingEngine()
        profiles = [
            self.make_profile(journey_index=0, scores=DimensionScores(overall=70)),
            self.make_profile(journey_index=1, scores=DimensionScores(overall=90)),
        ]
        result = engine.rank(profiles)
        best = engine.get_best(result)
        assert best is not None
        assert best.scores.overall == 90

    def test_empty_rank(self):
        engine = RankingEngine()
        assert engine.rank([]) == []
        assert engine.get_best([]) is None


# ===== Recommendation Engine Integration Tests =====

class TestRecommendationEngine:
    def make_journey_result(self, **kwargs):
        """Create a mock JourneyResult-like object."""
        from backend.app.journey.models import JourneySummary

        params = {
            "duration": 60.0, "fare": 50.0, "walking": 1.0,
            "transfers": 2, "waiting": 10.0, "distance": 15.0,
            "strategy": "Balanced", "segments_count": 3,
            "gtfs_validated": True,
        }
        params.update(kwargs)

        class MockJourneyResult:
            def __init__(self):
                self.segments = [object()] * params["segments_count"]
                self.summary = JourneySummary(
                    journey_id=f"j_{params.get('idx', 0)}",
                    total_duration_minutes=params["duration"],
                    total_fare=params["fare"],
                    total_distance_km=params["distance"],
                    walking_time_minutes=params["walking"] * 60.0 / 5.0,
                    waiting_time_minutes=params["waiting"],
                    transfers=params["transfers"],
                    travel_time_minutes=params["duration"] - params["waiting"],
                    confidence=0.8,
                    strategy=params["strategy"],
                )
                self.summary.gtfs_validated = params["gtfs_validated"]
                self.raw_scores = {
                    "overall": 80.0, "time_efficiency": 80.0,
                    "cost_efficiency": 80.0, "walking_preference": 80.0,
                    "transfer_comfort": 80.0,
                }

        return MockJourneyResult()

    def test_analyze_empty(self):
        engine = RecommendationEngine()
        result = engine.analyze([])
        assert len(result.profiles) == 0
        assert result.preference == UserPreference.BALANCED

    def test_analyze_single_journey(self):
        engine = RecommendationEngine()
        journey = self.make_journey_result(duration=45, fare=30, walking=0.5, transfers=1, waiting=5)
        result = engine.analyze([journey])
        assert len(result.profiles) == 1
        p = result.profiles[0]
        assert 0 <= p.scores.overall <= 100
        assert p.confidence_score > 0
        assert len(p.recommendation_reason) > 0

    def test_analyze_multiple_journeys(self):
        engine = RecommendationEngine()
        journeys = [
            self.make_journey_result(idx=0, duration=30, fare=80, walking=0.3, transfers=0, waiting=2, strategy="RAPTOR-Fastest"),
            self.make_journey_result(idx=1, duration=60, fare=20, walking=1.5, transfers=2, waiting=10, strategy="RAPTOR-Cheapest"),
            self.make_journey_result(idx=2, duration=90, fare=50, walking=0.2, transfers=1, waiting=5, strategy="RAPTOR-Balanced"),
        ]
        result = engine.analyze(journeys, UserPreference.BALANCED)

        assert len(result.profiles) == 3
        for p in result.profiles:
            assert 0 <= p.scores.overall <= 100
            assert p.confidence_score > 0
            assert len(p.recommendation_reason) > 0
            assert p.journey_type in ("Fastest", "Cheapest", "Least Walking", "Fewest Transfers", "Balanced")

    def test_preference_changes_ranking(self):
        engine = RecommendationEngine()
        journeys = [
            self.make_journey_result(idx=0, duration=25, fare=100, walking=0.5, transfers=1, waiting=3),
            self.make_journey_result(idx=1, duration=90, fare=15, walking=2.0, transfers=3, waiting=15),
        ]

        fast_result = engine.analyze(journeys, UserPreference.FASTEST)
        cheap_result = engine.analyze(journeys, UserPreference.CHEAPEST)

        fast_first = fast_result.profiles[0]
        cheap_first = cheap_result.profiles[0]

        # With FASTEST preference, the fast journey (idx 0) should be #1
        assert fast_first.raw_duration_minutes <= cheap_first.raw_duration_minutes

        # With CHEAPEST preference, the cheap journey (idx 1) should be #1
        assert cheap_first.raw_fare <= fast_first.raw_fare

    def test_recommendation_for_journey(self):
        engine = RecommendationEngine()
        journey = self.make_journey_result(duration=45, fare=30, walking=0.5, transfers=1, waiting=5)
        result = engine.analyze([journey])

        rec = result.to_recommendation(0)
        assert rec is not None
        assert rec.confidence_score > 0
        assert len(rec.journey_type) > 0
        assert len(rec.recommendation_reason) > 0
        assert "overall" in rec.scores
        assert "time_efficiency" in rec.scores
        assert "cost_efficiency" in rec.scores
        assert "walking_preference" in rec.scores
        assert "transfer_comfort" in rec.scores

    def test_ai_hooks_interface(self):
        engine = RecommendationEngine()

        assert engine.ai_hooks.traffic_adjustment is None
        assert engine.ai_hooks.is_any_active() is False

        def mock_traffic(profile):
            return 0.8

        engine.register_ai_hook("traffic", mock_traffic)
        assert engine.ai_hooks.traffic_adjustment is not None
        assert engine.ai_hooks.is_any_active() is True

        engine.register_ai_hook("crowd", lambda p: 0.9)
        assert engine.ai_hooks.crowd_prediction is not None

        engine.register_ai_hook("weather", lambda p: 0.7)
        assert engine.ai_hooks.weather_impact is not None

        engine.register_ai_hook("delay", lambda p: 0.85)
        assert engine.ai_hooks.delay_prediction is not None

        engine.register_ai_hook("ml_ranker", lambda profiles: profiles)
        assert engine.ai_hooks.ml_ranker is not None

    def test_generate_explanation_formats(self):
        explanations = [
            generate_explanation("Fastest", 30, 50, 0.5, 0, "Balanced Route"),
            generate_explanation("Cheapest", 60, 20, 1.0, 2, "Cheapest Route"),
            generate_explanation("Least Walking", 90, 30, 0.3, 1, "Least Walking"),
            generate_explanation("Fewest Transfers", 45, 40, 1.5, 0, "Fewest Transfers"),
            generate_explanation("Accessible", 50, 35, 0.8, 1, "Accessible Route"),
            generate_explanation("Balanced", 40, 25, 0.6, 1, "Balanced Route"),
            generate_explanation("Unknown", 30, 20, 0.5, 0, "Custom"),
        ]
        for exp in explanations:
            assert len(exp) > 10
        assert "40 min" in explanations[5]


# ===== Find Extremes Test =====

class TestUtils:
    def test_find_extremes(self):
        assert find_extremes([1, 2, 3]) == (1.0, 3.0)
        assert find_extremes([]) == (0.0, 1.0)
        assert find_extremes([5]) == (5.0, 6.0)

    def test_confidence_score_boundaries(self):
        assert compute_confidence_score(1, True, True, 0) >= 90
        assert compute_confidence_score(10, False, False, 5, True) <= 50

    def test_reliability_score_boundaries(self):
        assert compute_reliability_score(True, 2, True, 30) >= 85
        assert compute_reliability_score(False, 8, False, 200) <= 70


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
