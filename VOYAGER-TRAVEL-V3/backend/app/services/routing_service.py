"""Central routing service for the VOYAGER backend.

Acts as the single entry point for all journey planning requests.
Internally uses the new RAPTOR engine (or legacy engine based on config).
Provides caching, error handling, and performance measurement.
"""
import time
import hashlib
import json
from datetime import datetime
from typing import List, Optional, Dict, Any, Callable

from backend.core.config import settings
from backend.models.transit import ATobRequest
from backend.models.route import RoutePlanResponse

from backend.routing.models import RoutingRequest
from backend.app.journey.journey_builder import JourneyBuilder as NewJourneyBuilder
from backend.app.journey.models import JourneyResult
from backend.app.services.response_converter import (
    build_route_plan_response,
    make_error_response,
)


class RoutingService:
    """Unified routing engine with caching, error handling, and engine switching.

    Engine selection (via config ROUTING_ENGINE):
      - "raptor":  always use the new RAPTOR-based engine
      - "legacy":  always use the old graph-based engine
      - "auto":    try RAPTOR first, fall back to legacy on failure
    """

    def __init__(self, gtfs_index=None):
        self.gtfs_index = gtfs_index
        self._raptor_builder: Optional[NewJourneyBuilder] = None
        self._legacy_router = None

        self._nearby_cache: Dict[str, List[dict]] = {}
        self._walking_cache: Dict[str, List[dict]] = {}
        self._journey_cache: Dict[str, dict] = {}
        self._stats = {
            "total_requests": 0,
            "raptor_requests": 0,
            "legacy_requests": 0,
            "auto_fallbacks": 0,
            "cache_hits": 0,
            "total_routing_time_ms": 0.0,
            "avg_routing_time_ms": 0.0,
        }

    @property
    def engine(self) -> str:
        return settings.ROUTING_ENGINE

    async def plan(self, request: ATobRequest) -> RoutePlanResponse:
        self._stats["total_requests"] += 1
        start = time.time()

        cache_key = self._make_cache_key(request)
        cached = self._get_cached(cache_key)
        if cached:
            self._stats["cache_hits"] += 1
            self._update_stats(start)
            return cached

        response = await self._route_with_engine(request)

        self._set_cached(cache_key, response)
        self._update_stats(start)
        return response

    async def _route_with_engine(self, request: ATobRequest) -> RoutePlanResponse:
        engine = self.engine

        if engine == "legacy":
            self._stats["legacy_requests"] += 1
            return await self._plan_legacy(request)

        if engine == "raptor":
            self._stats["raptor_requests"] += 1
            return await self._plan_raptor(request)

        if engine == "auto":
            try:
                self._stats["raptor_requests"] += 1
                return await self._plan_raptor(request)
            except Exception as e:
                self._stats["auto_fallbacks"] += 1
                return await self._plan_legacy(request)

        return make_error_response(f"Unknown engine: {engine}", status="error")

    async def _plan_raptor(self, request: ATobRequest) -> RoutePlanResponse:
        if not self.gtfs_index:
            return make_error_response("GTFS data not loaded", status="error")

        if not self._raptor_builder:
            self._raptor_builder = NewJourneyBuilder(
                self.gtfs_index,
                graphhopper_key=settings.GRAPHHOPPER_API_KEY,
            )

        routing_req = self._to_routing_request(request)

        try:
            results: List[JourneyResult] = await self._raptor_builder.build(routing_req)
        except Exception as e:
            return make_error_response(
                f"RAPTOR routing failed: {str(e)}",
                status="error",
                from_name=request.source_name or "",
                from_lat=request.source_lat,
                from_lng=request.source_lng,
                to_name=request.dest_name or "",
                to_lat=request.dest_lat,
                to_lng=request.dest_lng,
            )

        if not results:
            return make_error_response(
                "No journeys found. Try a different time or location.",
                status="no_routes",
                from_name=request.source_name or "",
                from_lat=request.source_lat,
                from_lng=request.source_lng,
                to_name=request.dest_name or "",
                to_lat=request.dest_lat,
                to_lng=request.dest_lng,
            )

        preference = request.preferences.get("preference") if request.preferences else None

        return build_route_plan_response(
            journeys=results,
            from_name=routing_req.source_name,
            from_lat=routing_req.source_lat,
            from_lng=routing_req.source_lng,
            to_name=routing_req.dest_name,
            to_lat=routing_req.dest_lat,
            to_lng=routing_req.dest_lng,
            status="success",
            preference=preference,
        )

    async def _plan_legacy(self, request: ATobRequest) -> RoutePlanResponse:
        try:
            from backend.engine.route_integration import plan_route
            return plan_route(
                source_lat=request.source_lat,
                source_lng=request.source_lng,
                dest_lat=request.dest_lat,
                dest_lng=request.dest_lng,
                group_size=request.group_size,
                budget=request.budget,
                source_name=request.source_name,
                dest_name=request.dest_name,
            )
        except Exception as e:
            return make_error_response(
                f"Legacy routing failed: {str(e)}",
                status="error",
                from_name=request.source_name or "",
                from_lat=request.source_lat,
                from_lng=request.source_lng,
                to_name=request.dest_name or "",
                to_lat=request.dest_lat,
                to_lng=request.dest_lng,
            )

    def _to_routing_request(self, request: ATobRequest) -> RoutingRequest:
        return RoutingRequest(
            source_lat=request.source_lat,
            source_lng=request.source_lng,
            dest_lat=request.dest_lat,
            dest_lng=request.dest_lng,
            source_name=request.source_name or "Source",
            dest_name=request.dest_name or "Destination",
            departure_time_sec=0,
            group_size=request.group_size or 1,
            budget=request.budget,
        )

    def _make_cache_key(self, request: ATobRequest) -> str:
        raw = f"{request.source_lat:.4f}|{request.source_lng:.4f}|{request.dest_lat:.4f}|{request.dest_lng:.4f}|{request.group_size}|{request.budget}"
        return hashlib.md5(raw.encode()).hexdigest()

    def _get_cached(self, key: str):
        entry = self._journey_cache.get(key)
        if entry:
            age = time.time() - entry["ts"]
            if age < settings.ROUTING_CACHE_TTL_SECONDS:
                return entry["response"]
            del self._journey_cache[key]
        return None

    def _set_cached(self, key: str, response):
        if len(self._journey_cache) >= settings.ROUTING_CACHE_MAX_SIZE:
            oldest = min(self._journey_cache.keys(), key=lambda k: self._journey_cache[k]["ts"])
            del self._journey_cache[oldest]
        self._journey_cache[key] = {"ts": time.time(), "response": response}

    def _update_stats(self, start: float):
        elapsed_ms = (time.time() - start) * 1000
        self._stats["total_routing_time_ms"] += elapsed_ms
        n = self._stats["total_requests"]
        self._stats["avg_routing_time_ms"] = self._stats["total_routing_time_ms"] / n if n else 0

    def get_stats(self) -> dict:
        return {**self._stats, "cache_size": len(self._journey_cache)}

    def invalidate_cache(self):
        self._journey_cache.clear()
        self._nearby_cache.clear()
        self._walking_cache.clear()
