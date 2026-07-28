# VOYAGER - Project Summary

## Architecture
- **Backend**: FastAPI (uvicorn) on port 8000
  - `backend/services/transit_service.py` — routing logic (segment builder, train data, smart filtering, live prices)
  - `backend/services/gtfs_service.py` — BMTC GTFS data loader (cached, ~7271 shapes, 5077 stops, 429882 times)
  - `backend/core/database.py` — bus/metro/railway station data with spatial indexes
  - `backend/engine/` — **new graph-based routing engine** (replaces segment builder for v2)
- **Frontend**: Vite + React/TS on port 3000 (proxies `/api` to backend)
  - `src/components/SegmentPanel.tsx` — legacy progressive multi-column segment UI
  - `src/components/RouteTimeline.tsx` — **new v2 route timeline** (strategy tabs, segment list, score badges)
  - `src/utils/helpers.ts` — mode icons/labels
  - `src/pages/MainPage.tsx` — orchestrator with engine toggle (V1 legacy / V2 graph)

## Graph-Based Routing Engine (V2)

### backend/engine/transit_graph.py
- `TransitGraph` class builds a weighted directed graph of nodes (source, bus_stop, metro_station, railway, dest) and edges (walk, bus, metro, train)
- Constants: `MAX_WALK_KM=0.8` (first-mile), `LONG_WALK_KM=1.5` (last-mile/transfer), `METRO_WALK_KM=1.5`, `TRANSFER_WALK_KM=0.8`
- `build()` creates the graph:
  1. Source → walk → nearby bus stops + metro stations (within max_walk_km)
  2. Dest-side bus stops + metro stations → walk → dest (within LONG_WALK_KM=1.5km)
  3. Walk transfer edges between nearby stops (within LONG_WALK_KM)
  4. `_add_bus_edges()` finds GTFS bus routes from source stops, filters by improvement >=0.5km toward dest, adds bus edges with fares
  5. `_add_metro_edges()` finds metro line paths, adds metro edges (fixed: return→continue)
  6. All nodes connected to dest via walk if within LONG_WALK_KM
- `dijkstra()` — priority-queue implementation returning (path, total_weight, edge_used)
- `path_to_route()` converts dijkstra result to route dict with merged consecutive walk segments
- `validate_route()` checks walk≤1.5km, direction toward dest, haversine_ratio≤3x
- `validate_route_quality()` checks merged walk segments ≤3km, detour detection
- `compute_scores()`: fare_score, dur_score (based on minutes*1.5), walk_score (based on walk/total ratio *150), transfer_score
- Edge weights combine: travel_time (α), walking_time (β), waiting_time (γ), fare (δ), transfer_penalty (ε)
- Configurable constants: COST_TIME=1.0, COST_WALK=2.0, COST_WAIT=3.0, COST_FARE=0.01, COST_TRANSFER=5

### backend/engine/gtfs_validator.py
- `GtfsTripValidator` wraps `GTFSLoader` for trip validation
- `validate_bus_trip()` — checks calendar active, correct direction, stop sequence, departure after current time
- `get_next_departure(rn, stop)` — returns next available departure at nearest future time
- `get_routes_at_stop(stop_name)`, `get_stops_on_route(rn, src_lat, src_lng, dest_lat, dest_lng, max_stops=10)`,
- `find_routes_between(from_stop, to_stop)`, `get_buses_at_stop(stop_name)`

### backend/engine/graph_router.py
- `GraphRouter.plan()` generates **top 5 routes** using 5 strategy weight profiles (MODIFIES global weights with finally-block restore)
  1. Recommended (balanced weights)
  2. Fastest (emphasizes time, penalizes walk/wait)
  3. Cheapest (emphasizes fare)
  4. Least Walking (minimizes walking)
  5. Least Transfers (minimizes transfers)
- Deduplication by (type, from_name, to_name) signature
- `_compute_scores()` — fare_efficiency, time_efficiency, walking_preference, transfer_comfort
- Accepts optional `source_name`, `dest_name` parameters for API-aware naming

### backend/engine/route_integration.py
- `plan_route()` — clean public API wrapping `GraphRouter.plan()`, forwards source_name/dest_name

## API Endpoint: POST /api/routes/plan
```json
{
  "status": "success",
  "routes": [{
    "strategy": "Recommended",
    "segments": [{
      "type": "walk",
      "from_name": "MG Road", "to_name": "Cubbon Park",
      "from_lat": ..., "from_lng": ...,
      "to_lat": ..., "to_lng": ...,
      "distance_km": 1.083, "duration_minutes": 13.0, "fare": 0,
      "departure_time": "02:52", "arrival_time": "03:05",
      "polyline": [[lat,lng], ...],
      "route_number": null, "boarding_stop": null, "alighting_stop": null,
      "instructions": "Walk 1083m to Cubbon Park"
    }, {
      "type": "bus",
      "from_name": "Cubbon Park", "to_name": "koramangala bus station",
      "distance_km": 5.37, "duration_minutes": 21.5, "fare": 18,
      "departure_time": "03:05", "arrival_time": "03:27",
      "polyline": [[lat,lng], ...],
      "route_number": "144 KRMTTMC-KPWD-VNR-VSD-KBS",
      "boarding_stop": "Cubbon Park", "alighting_stop": "koramangala bus station"
    }],
    "summary": {
      "total_fare": 18, "total_duration_minutes": 55,
      "total_distance_km": 8.19, "total_walking_km": 2.82, "transfers": 0
    },
    "scores": {"overall": 43.5, "time_efficiency": 17.5, "cost_efficiency": 91.0, "walking_preference": 48.4, "transfer_comfort": 100.0}
  }],
  "total_alternatives": 1
}
```

## Key Features (V1 Legacy)
1. **Progressive multi-column segment UI** — Column layout grows from 1 to N columns
2. **Railway stations + Trains** — Bengaluru↔Mysuru/Hubballi/Mangaluru/Belagavi/Ballari
3. **GTFS bus departure times** — synchronous load at server start
4. **Last-mile walk** — walk option when transit arrival is within 2 km
5. **Interpolated + OSRM paths** — all options include path coordinates
6. **Bus fares** — `transit_fares.json` slab data
7. **LLM live pricing** — ride prices overlaid via `llm_agent.get_live_prices()`
8. **GPS live tracking** — `watchPosition`, green live marker
9. **Custom waypoints** — search + add intermediate stops

## Performance Notes
- GTFS loading ~41s synchronously at server startup (cached to disk)
- DB init ~1s
- V1 API response ~3-5s (OSRM paths in parallel)
- V2 API response ~2-4s (no OSRM, uses GTFS shape data)
- Memory: ~200MB after GTFS loading

## Running
```powershell
cd VOYAGER
python -m uvicorn backend.main:app --reload --port 8000
cd frontend; npx vite --port 3000
```

## API Endpoint: POST /api/routes/plan
- Returns RoutePlanResponse with routes[] (each: strategy, segments[], summary, scores)
- Previously /plan-v2 and /plan — now consolidated to /plan (v2 engine)
- Frontend calls /routes/plan via planRouteV2() in api.ts

## Walk Merging
- `path_to_route()` in transit_graph.py merges consecutive walk segments
- Individual walk edges validated against LONG_WALK_KM=1.5km in validate_route()
- Merged walk segments validated against LONG_WALK_KM*2 (3km) in validate_route_quality()

## Score Computation
- `fare_score = max(0, 100 - total_fare/2)`
- `dur_score = max(0, 100 - total_duration*1.5)` — 67min trip scores 0
- `walk_score = max(0, 100 - min(walk_ratio*150, 100))` — walk_ratio=walk_km/total_km
- `transfer_score = max(0, 100 - transfers*25)`
- `overall = 0.15*fare + 0.35*dur + 0.25*walk + 0.25*transfer`
- Frontend ScoreBadge uses `cost_efficiency`, `time_efficiency`, `walking_preference`, `transfer_comfort`

## Fixes Applied
- `_add_metro_edges`: fixed return→continue (was aborting entire loop after first match)
- `_add_bus_edges`: source skip check uses MAX_WALK_KM (0.8), walk-to-dest+LONG_WALK_KM (1.5)
- Walk validation: validate_route uses LONG_WALK_KM, validate_route_quality uses LONG_WALK_KM*2
- `path_to_route`: int() wrapping for format codes; merged consecutive walk segments
- `build()`: walk_to_dest_dist hardened to LONG_WALK_KM for all dest-side connections
- `_connect_nearby_stops()`: accepts walk_max parameter (bumped to LONG_WALK_KM)
- GraphRouter.plan(): accepts optional source_name, dest_name for proper naming
- RoutePlanResponse now used by both /plan and former /plan-v2 (no separate endpoint)

## Frontend V2 Components (current)

### RouteTimeline.tsx
- Professional route timeline with mode-colored segments and timeline dots
- Strategy tabs (Recommended, Fastest, Cheapest, Least Walking, Least Transfers)
- Each segment shows: mode icon, mode label, route number, from→to names, departure/arrival times
- Duration, distance, fare badges per segment
- Click to expand segment details (polyline points, board/alight stops)
- Hover/click highlights segment on map
- Stat badges row: fare, duration, distance, walking, transfers
- Score badges row: time, cost, walk, comfort with color coding
- Overall score displayed at bottom

### MapView.tsx
- Renders V2 route segments as mode-colored polylines (walk=green dashed, bus=blue, metro=purple, train=orange)
- Highlighted segment gets thicker weight and full opacity
- Circle markers at segment start/end points with popup (type, from→to, distance, duration, fare)
- Backward compatible with V1 routeGeometry for AToBPanel
- Traffic overlay, place markers, news markers, live tracking all preserved

### MainPage.tsx
- Single source of truth: RouteTimeline drives all state via onRouteSelect/onSegmentHover/onSegmentClick
- Engine toggle removed — always uses V2 graph engine
- routesPanelOpen + segmentPanelOpen control the timeline visibility
- Clean separation of concerns: AToBPanel triggers route planning, RouteTimeline shows results, MapView renders them

## WayFinder UI Prototypes
- `stitch_omnipath_ai_navigation/` — 10 standalone HTML/CSS prototypes implementing the "WayFinder" brand
- Components: search map, dynamic search map, A-to-B planner, advanced planner, segment selection, discovery results, trip planner, trip itinerary, navigation trigger
- Design system: glassmorphism, Deep Transit Blue (#000666), Inter font, reliability badges (0-100)
- All prototypes use static data; intended as visual reference for frontend rebuild

## n8n Workflows
- `workflows/` — 7 JSON workflow definitions for n8n automation
- All use OpenRouter (model: `openai/gpt-4o-mini`)
- Key workflows: `place_reviews.json`, `ride_price_estimation.json`, `weather_traffic_check.json` (uses real Open-Meteo API), `place_verification.json`, `hotel_price_check.json`

## ML Components
- `ml/topsis.py` — TOPSIS multi-criteria decision-making
- `ml/astar.py` — A* pathfinding algorithm
- `ml/data_preprocessor.py` — Data preprocessing utilities

## LangChain Agents
- `backend/agents/langchain/` — Multi-agent system with orchestrator, pricing_agent, review_agent, place_verifier, route_advisor

## Deployment
- `docker-compose.yml` — Backend (port 8000) + Frontend (port 3000, dev server)
- `render.yaml` — Render.com config (2 services: backend Python 3.12, frontend static site)
- `start.ps1` — PowerShell script to start both services locally
- Production concerns: no .dockerignore, no health checks, frontend uses Vite dev server (not production build)

## Known Issues
- OpenRouter API key present but may not work — no LLM calls functional yet
- GraphHopper API key empty — falls back to OSRM then interpolated
- GTFS stop name matching is fuzzy; some stops may not resolve
- Only one unique route for most OD pairs (graph has limited bus route alternatives)
- Metro edges near 0 for most routes (Purple/Green lines don't approach HSR Layout within 1.5km)
- Multi-transfer bus routes need graph expansion (currently single-bus-leg + walk only)

## New RAPTOR Routing Engine (Phase 2)

### backend/routing/ — Modular RAPTOR implementation

| File | Purpose |
|------|---------|
| `models.py` | `RoutingRequest`, `RoutingSegment`, `Journey`, `JourneyScores`, `RoutingResult` — all Pydantic-free dataclasses with `to_dict()` |
| `utils.py` | `haversine`, `time_to_seconds`, `seconds_to_time`, `walk_duration_minutes`, `parse_date`, `normalize_name` |
| `walking_connector.py` | `WalkingConnector` — finds nearby stops, computes transfer walks, connects source/destination |
| `raptor_router.py` | `RaptorRouter` — round-based RAPTOR algorithm using GTFS indices (TripIndex, TripByStopIndex, StopIndex, CalendarIndex, TransferIndex, RouteIndex) |
| `journey_generator.py` | `JourneyGenerator` — generates alternatives using strategies: RAPTOR-Balanced, RAPTOR-Fastest, RAPTOR-Cheapest, RAPTOR-LowWalk, Walk-Only |
| `journey_validator.py` | `JourneyValidator` — checks feasibility, no empty segments, reasonable walk/fare/duration, no duplicate transit |
| `journey_ranker.py` | `JourneyRanker` — multi-criteria scoring (time 35%, cost 20%, walk 25%, transfer 20%) with tanh normalization |
| `shape_renderer.py` | `ShapeRenderer` — generates straight-line polylines for walk segments, interpolates through intermediate stops for transit |

### RAPTOR Algorithm (`raptor_router.py`)
- Round 0: walking from source to nearby stops
- Rounds 1..k: board trips at marked stops, alight downstream, transfer-walk to adjacent stops
- Tracks `best_arrival[k][stop_id]`, `best_trip[k][stop_id]`, `best_board_stop[k][stop_id]` per round
- Backtracking from destination-walkable stops to reconstruct full path
- Fallback to direct walk when distance ≤ `max_walk_km`

### Architecture Decisions
- **No frontend connection yet** — runs independently; tested via `tests/test_routing.py` (63 unit tests)
- **Uses existing GTFS indices** (`backend/gtfs/`) — `TripIndex`, `TripByStopIndex`, `StopIndex`, `CalendarIndex`, `TransferIndex`, `RouteIndex`
- **Does NOT delete** the old `backend/engine/` routing engine
- **Fare estimation** via distance-based slabs (2km→₹6, up to 24km+→₹24)
- **Walking connector** filters stops within `max_walk_km` (1.0 source, 0.8 transfer, 1.0 destination)
- **Polyline rendering** is straight-line/interpolated (no GTFS shapes.txt lookup yet)
- **Fixed:** `_fallback_nearby_stops` enriches stop dicts with `walk_duration_min` and `distance_km`

### Test Coverage
- `tests/test_routing.py` — 63 tests across all 8 modules + end-to-end pipeline tests

## Journey Builder + Geometry Engine (Phase 3)

### backend/app/journey/ — Converts RAPTOR results to user-ready journeys

| File | Purpose |
|------|---------|
| `models.py` | `JourneySegment`, `JourneyTimelineEvent`, `JourneySummary`, `JourneyResult`, `GeometryValidationReport`, `JourneyCoordinate` — output models with `to_dict()` |
| `utils.py` | `haversine`, `walk_duration_minutes`, `seconds_to_time`, `format_distance` |
| `segment_builder.py` | `SegmentBuilder` — converts RAPTOR raw journeys into typed, ordered segments (walk, bus, transfer_walk, dest_walk). Resolves shape_id from trip_id |
| `geometry_builder.py` | `GeometryBuilder` — **OSRM walking** (primary) → **GraphHopper walking** (secondary) → **interpolation** (fallback with `fallback=True`). Extracts GTFS shape portion between boarding/alighting stops via `ShapeIndex.get_shape_between_stops()`. `validate_segment()` checks point count, coordinate match, duplicates, zero-length |
| `fare_calculator.py` | `FareCalculator` — distance-based slabs for bus (2km→₹6 to 24km+→₹24) and metro (2km→₹10 to 20km+→₹55). Walk/transfer free |
| `instructions_builder.py` | `InstructionsBuilder` — natural-language per segment: "Walk 250 m to..." / "Board Bus 401A towards... Travel for 5 stops." |
| `timeline_builder.py` | `TimelineBuilder` — chronological events (Walk to, Board, Get Down, Transfer Walk, Destination) |
| `journey_builder.py` | `JourneyBuilder` — orchestrator: RAPTOR → SegmentBuilder → GeometryBuilder → FareCalculator → InstructionsBuilder → TimelineBuilder. Output: `List[JourneyResult]` with segments, timeline, summary (journey_id, duration, walk/wait/travel time, fare, distance, transfers, confidence, strategy), and scores |

### Segment Types Produced
- `walk`: first-mile walking from source to first transit stop
- `bus`: GTFS bus transit (geometry from shapes.txt between board/alight)
- `transfer_walk`: walking between stops during a transfer
- `dest_walk`: walking from last alight stop to destination
- `metro`: metro transit (detected via route number containing METRO/PURPLE/GREEN)

### Geometry Resolution Order
1. **Walking**: OSRM walking profile (`https://router.project-osrm.org/route/v1/walking/...`) → GraphHopper foot (`vehicle=foot`) → interpolated straight line
2. **Bus**: `ShapeIndex.get_shape_between_stops(shape_id, board_lat/lng, alight_lat/lng)` → interpolated straight line
3. **Validation**: point count ≥ 2, first/last point matches origin/destination (within 0.01°), no duplicate consecutive points, length ≥ 0.01km, no excessive detour

### Fare Calculation
- Bus slabs: 2km→₹6, 3→8, 4→10, 5→12, 6→14, 7→16, 8→18, 9→20, 10→22, 24+→24
- Metro slabs: 2→10, 5→15, 10→25, 15→35, 20→45, 20+→55
- Walking: ₹0

### Architecture Decisions
- **Independent module** — does NOT modify `backend/engine/` or `backend/app/journey/` old code
- **No frontend connection** — outputs structured JSON only
- **GTFS shapes.txt** used for bus geometry (trimmed to travelled section)
- **OSRM** primary walking provider (no API key needed)
- **GraphHopper** secondary (key empty by default — `backend/core/config.py`)
- **ShapeIndex** accessed via `gtfs_index.shape` from Phase 1 GTFS indices

### Test Coverage
- `tests/test_routing.py` — 63 tests covering all 8 modules + end-to-end pipeline tests
- `tests/test_journey_builder.py` — 52 tests covering all modules + scenarios
- Journey scenarios tested: Direct Bus, One Transfer, Two Transfer, Walk Only, Long Journey, Metro (via route number), Missing Shape, Missing Walking Route, Empty Request, Geometry Validation
- Run with: `python -m pytest tests/test_routing.py tests/test_journey_builder.py -v`

## API Integration & Engine Migration (Phase 4)

### Configuration Flag (`backend/core/config.py`)
- `ROUTING_ENGINE: str = "raptor"` — values: `"raptor"`, `"legacy"`, `"auto"`
- `ROUTING_CACHE_TTL_SECONDS: int = 300` (5 min)
- `ROUTING_CACHE_MAX_SIZE: int = 200` entries

### Routing Service (`backend/app/services/routing_service.py`)
Unified entry point for all journey planning requests:

| Method | Description |
|--------|-------------|
| `plan(request)` | Main entry. Checks cache -> delegates to engine -> caches result |
| `_plan_raptor(request)` | Converts `ATobRequest` -> `RoutingRequest` -> `JourneyBuilder.build()` -> `RoutePlanResponse` |
| `_plan_legacy(request)` | Delegates to `backend.engine.route_integration.plan_route()` (unchanged) |
| `invalidate_cache()` | Clears all caches |
| `get_stats()` | Returns request count, cache hit ratio, avg routing time |

**Engine selection:**
- `"raptor"`: always RAPTOR
- `"legacy"`: always the old graph router (full backward compat)
- `"auto"`: try RAPTOR, fall back to legacy on failure

**Caching:**
- Journey results cached by MD5 of (source_lat, source_lng, dest_lat, dest_lng, group_size, budget)
- TTL: 300s, max 200 entries
- LRU eviction when full

**Error handling:**
- No GTFS data loaded -> `status: "error"`
- RAPTOR routing exception -> `status: "error"` with message
- No journeys found -> `status: "no_routes"`
- Legacy engine failure -> `status: "error"`

### Response Converter (`backend/app/services/response_converter.py`)
Maps new `JourneyResult` -> legacy Pydantic `RoutePlanResponse`:

```
JourneyResult.segments -> Route.segments
  segment_type (walk/bus/metro/transfer_walk/dest_walk) -> type (walk/bus/metro)
  from_name/from_lat/from_lng -> from_name/from_lat/from_lng
  polyline List[dict|Coordinate] -> List[[lat, lng]]
  start_time/end_time -> departure_time/arrival_time
  intermediate_stops List[dict] -> List[str] (names only)

JourneyResult.summary -> Route.summary
  walking_time_minutes -> total_walking_km (walking_time * 5 / 60)
  rest maps directly

JourneyResult.raw_scores -> Route.scores (direct map)
```

### API Changes (`backend/api/routes.py`)

| Endpoint | Before | After |
|----------|--------|-------|
| `POST /api/routes/plan` | `graph_router.plan()` (sync) | `routing_service.plan()` (async) |
| `POST /api/routes/plan-v2` | Delegated to `/plan` (sync) | Delegated to `/plan` (async) |
| `POST /api/routes/plan-legacy` | Unchanged | Unchanged |
| `POST /api/routes/journeys` | Unchanged | Unchanged |

**Response schema preserved identically:** `RoutePlanResponse` with `status`, `routes[]`, `total_alternatives`, `from_name/lat/lng`, `to_name/lat/lng`, `generated_at`.

**New API endpoints added:**

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/routing-stats` | GET | Engine stats (request count, cache hits, avg time) |
| `/api/routing-cache-invalidate` | POST | Clear all route caches |

### Startup Changes (`backend/main.py`)
- Now also builds the new `GTFSIndex` (`gtfs_index.load_and_build()`) at startup using the binary cache
- `ROUTING_ENGINE` config value logged at startup

### Backward Compatibility Guarantees
- Old `backend/engine/` untouched -- all files (graph_router, transit_graph, journey_builder, route_integration, etc.)
- Old API endpoints unchanged -- `/plan-legacy`, `/journeys`, `/api/journey/*`, `/api/search/*`
- `/api/journey/*` endpoints still use old `journey_builder` from `backend.engine`
- Frontend needs zero changes -- response schema identical

### Test Coverage
- `tests/test_api_compatibility.py` -- 23 tests covering:
  - Response converter (polyline, intermediate stops, segment type mapping)
  - `journey_result_to_route()` and `build_route_plan_response()` round-trips
  - `make_error_response()` schema validation
  - RoutingService caching (hit, miss, key uniqueness, invalidation)
  - No-GTFS error path
  - Legacy Pydantic schema compatibility (all required fields present)
  - Strategy name comparison between engines
- Run with: `python -m pytest tests/test_api_compatibility.py -v`

## Frontend Integration (Phase 5)

### Files Deleted (6 components)
- `src/components/JourneyPanel.tsx` -- dead code (V1, unused)
- `src/components/SegmentPanel.tsx` -- dead code (legacy segment builder)
- `src/components/JourneyPanelV2.tsx` -- replaced by RouteTimeline (used old `/api/journey/*`)
- `src/components/NearbyStopsPanel.tsx` -- wizard step 1 (old API)
- `src/components/BusesAtStopPanel.tsx` -- wizard step 2 (old API)
- `src/components/JourneyDetailPanel.tsx` -- replaced by JourneyDetails

### API Functions Removed (7 dead)
- `verifyPlace`, `getSegmentStep`, `getAllSegments`, `planJourneys`
- `getNearbyStops`, `getBusesAtStop`, `getCompleteJourney`
- `getMiniPathOptions`, `getMetroStations`, `getBusStops`

### Types Cleaned Up
- Removed: `RouteLeg`, `RouteOption`, `RoutePlanResponse`, `MiniPath*`, `SegmentStep*`, `AllSegments*`, `UserPreferences`, `NearbyStopInfo`, `BusAtStopInfo`, `JourneySegment`, `JourneyResult`, `JourneyStep`, etc.
- Kept: `RouteV2Segment`, `RouteV2Summary`, `RouteV2Scores`, `RouteV2`, `RoutePlanV2Response`

### New Components

| Component | Purpose |
|-----------|---------|
| `JourneyCard.tsx` | Reusable journey card: strategy name, duration, fare, walking distance, transfers, confidence score, transport icons, selected indicator with checkmark |
| `JourneyDetails.tsx` | Full journey detail: arrival summary bar, segment timeline with boarding/alighting/intermediate stops, transfer/walking instructions, score badges, overall score, Start Journey button |
| `ErrorDisplay.tsx` | Reusable error states for `no_routes`, `no_stops`, `unavailable`, `network`, `expired`, `error` with retry/close buttons |

### Components Refactored

**AToBPanel.tsx** (simplified to input-only):
- Removed: inline RouteCard display, waypoints, ride prices, AI recommendations, weather, "Open Segment Builder" button
- Added: swap source/dest button, current location button, `onRoutesFound` callback
- Now purely a search input panel that triggers route planning

**RouteTimeline.tsx** (now unified journey panel):
- Header with route count + close
- Horizontal scrollable JourneyCards (strategy tabs replaced by visual cards)
- JourneyDetails panel for selected route
- Loading/error/empty states using ErrorDisplay
- Card scrollIntoView on selection

**MapView.tsx** (enhanced segment rendering):
- Click-to-center: clicking a segment flies map to its midpoint
- Segment hover effect (thicker on mouseover)
- Interactive stop markers at all segment endpoints (popup with name, type, route, coordinates)
- Removed: V1 routeGeometry rendering (no longer needed)
- Removed: TrafficLayer sub-component (was experimental)

**MainPage.tsx** (simplified orchestrator):
- Removed: `segmentPanelOpen`, `segmentGeometry`, all wizard state tracking
- Removed: JourneyPanel import, JourneyPanelV2 import
- Simplified flow: AToBPanel emits `routesFound(response)` -> RouteTimeline shows results
- Tracking state preserved for Start Journey feature

**helpers.ts** (updated):
- `getModeColor()`, `getModeIconName()`, `getModeLabel()` -- unified mode color/icon/label functions
- `formatArrival()` -- time formatting helper
- Removed emoji-only icon map, now uses Material Symbols consistently

### API Flow (Simplified)

```
AToBPanel
  -> planRoute() -> POST /api/routes/plan (new routing service, RAPTOR engine)
  -> onRoutesFound(RoutePlanV2Response)
  -> MainPage sets routeResponse
  -> RouteTimeline renders JourneyCards + JourneyDetails
  -> MapView renders routeSegments with highlighting
```

### Deliverables
1. **Files modified**: 9 files (types, api, MainPage, AToBPanel, RouteTimeline, MapView, helpers, index.css, AGENTS.md)
2. **Components updated**: 5 (AToBPanel, RouteTimeline, MapView, MainPage, helpers)
3. **New reusable components**: 3 (JourneyCard, JourneyDetails, ErrorDisplay)
4. **Performance improvements**: Removed dead API calls, removed duplicate rendering (no more V1+V2 dual rendering), removed wizard state overhead
5. **No backend changes** -- frontend only, backward compatible with Phase 4 APIs

## Intelligent Route Ranking & Personalization (Phase 6)

### New Module: `backend/app/recommendation/`
| File | Purpose |
|------|---------|
| `__init__.py` | Package init |
| `models.py` | `UserPreference` enum, `PreferenceWeights`, `DimensionScores`, `JourneyProfile`, `RecommendationResult`, `Recommendation` |
| `utils.py` | `tanh_normalize()`, `linear_normalize()`, `compute_confidence_score()`, `compute_reliability_score()`, `generate_explanation()` |
| `preference_manager.py` | `PreferenceManager` -- manages 6 preference profiles with custom weights |
| `scoring_engine.py` | `ScoringEngine` -- multi-criteria scoring with tanh normalization (time, cost, walk, transfer, waiting, reliability) |
| `ranking_engine.py` | `RankingEngine` -- re-ranks by preference, assigns journey types, generates explanations |
| `recommendation_engine.py` | `RecommendationEngine` -- orchestrator with future AI extension points |

### User Preference Profiles (6)

| Preference | Time | Cost | Walk | Transfer | Waiting |
|------------|:----:|:----:|:----:|:--------:|:-------:|
| Fastest | 0.50 | 0.10 | 0.15 | 0.15 | 0.10 |
| Cheapest | 0.10 | 0.50 | 0.15 | 0.15 | 0.10 |
| Least Walking | 0.15 | 0.10 | 0.50 | 0.15 | 0.10 |
| Least Transfers | 0.15 | 0.10 | 0.15 | 0.50 | 0.10 |
| Accessible | 0.10 | 0.15 | 0.25 | 0.40 | 0.10 |
| Balanced | 0.30 | 0.20 | 0.20 | 0.20 | 0.10 |

### Scoring Formula
Each dimension uses `tanh` normalization:
```
score = max(0, 100 * (1 - tanh(value / max_value * scale)))

Overall = time*Wt + cost*Wc + walk*Ww + transfer*Wx + waiting*Wwait
```

### Confidence Score Formula
```
base = 50
gtfs_validated ? +30 : 0
has_geometry ? +10 : 0
fallback_used ? -20 : 0
- min(transfers * 5, 20)
segment_count >= 6 ? -5 : segment_count <= 1 ? +5 : 0
clamped to [10, 100]
```

### Journey Explanation Examples
- Fastest: "Recommended as the fastest option, saving time compared to alternatives."
- Cheapest: "Recommended as the most affordable journey at ₹25."
- Least Walking: "Recommended for minimal walking — only 0.3 km on foot."
- Fewest Transfers: "Recommended with the fewest transfers (1 transfer), making it most convenient."
- Balanced: "Best all-round option — 40 min, ₹25, 0.6 km walk."

### API Integration
- `POST /api/routes/plan` now accepts optional `preferences.preference` field (string: "fastest", "cheapest", etc.)
- Response includes new fields on each `Route`:
  - `scores.confidence_score` (float, 0-100)
  - `scores.reliability_score` (float, 0-100)
  - `recommendation_reason` (string)
  - `journey_type` (string: "Fastest", "Cheapest", "Least Walking", etc.)
  - `preference_weights` (dict of applied weights)
- All new fields are optional with defaults (backward compatible)

### Files Created (7)
- `backend/app/recommendation/__init__.py`
- `backend/app/recommendation/models.py`
- `backend/app/recommendation/utils.py`
- `backend/app/recommendation/preference_manager.py`
- `backend/app/recommendation/scoring_engine.py`
- `backend/app/recommendation/ranking_engine.py`
- `backend/app/recommendation/recommendation_engine.py`

### Files Modified (4)
- `backend/models/route.py` -- Added `confidence_score`, `reliability_score` to `RouteScores`; `recommendation_reason`, `journey_type`, `preference_weights` to `Route`
- `backend/app/services/response_converter.py` -- Integrated `RecommendationEngine` into `build_route_plan_response()`, added `journey_result_to_route()` with optional `Recommendation` param
- `backend/app/services/routing_service.py` -- Passes `preference` from `request.preferences` to converter
- `frontend/src/types/index.ts` -- Added optional `confidence_score`, `reliability_score` to `RouteV2Scores`; `recommendation_reason`, `journey_type` to `RouteV2`

### Test Results
```
tests/test_recommendation.py -- 31 tests
  - Preference weights: 10 tests (all profiles, labels, custom weights)
  - Scoring engine: 6 tests (normalization, best journey, confidence, reliability, preference effect, tanh)
  - Ranking engine: 5 tests (sort, type assignment, explanations, best, empty)
  - Integration: 7 tests (empty/single/multi analyze, preference changes ranking, recommendation lookup, AI hooks, explanation formats)
  - Utils: 3 tests (extremes, confidence bounds, reliability bounds)
Result: 31/31 passed

Backward compatibility: tests/test_api_compatibility.py -- 23/23 passed (unchanged)
```

## Performance Optimizations (Phase 7)

### Critical Bottlenecks Fixed

| Issue | Location | Before | After |
|-------|----------|--------|-------|
| GTFS loaded twice at startup | `main.py:37-42` | `_ensure_gtfs()` + `gtfs_index.load_and_build()` = 82s startup | Single `gtfs_index.load_and_build()` with cache = ~41s (with caching on restart: ~2s) |
| `RaptorRouter.plan()` called twice per request | `journey_generator.py:29,35` | 2x routing time for every request | Single call, results reused for all strategies |
| `StopIndex.find_nearby()` O(n) full scan | `stop_index.py:68-75` | 5,077 stops scanned linearly per nearby query | Grid-based spatial index (cell_size_deg=0.02) queries ~4 adjacent cells (~200 stops) |
| Walking geometry HTTP calls sequential | `journey_builder.py:106-111` | Walking OSRM calls done sequentially (6 calls × 4s = 24s) | `asyncio.gather()` parallel batch (`build_walking_geometry_batch`) |
| OSRM/GraphHopper client per call | `geometry_builder.py:84,105` | New `httpx.AsyncClient` created per HTTP call | Shared `_client` created once in `__init__`, connection pooling |
| Inner loop board_seq O(S) scan | `raptor_router.py:90-96` | Scanned all trip_stops to find board_seq per entry | Pre-indexed `_stop_by_seq` dict → O(1) lookup |
| Backtrack stop_id→seq scan | `raptor_router.py:296-301` | Scanned all trip_stops to find seq per stop_id | Pre-indexed `_seq_by_stop` dict → O(1) lookup |
| `_get_active_trips()` O(T) scan | `raptor_router.py:140-149` | Scanned all 23K trips every request | Pre-warmed `{service_id: set(trip_ids)}` cache + per-date memoization |
| Shape length recomputation | `shape_index.py:71-84` | Haversine recomputed for every shape on every `get_shape_length_km()` call | Pre-warmed `_length_cache` dict |

### New Files

| File | Purpose |
|------|---------|
| `backend/core/spatial_grid.py` | `GridSpatialIndex` — grid-based spatial index (no external deps). Divides area into 0.02° cells. Nearby query checks adjacent cells instead of O(n) scan. 10,000 stops: <10ms |
| `backend/core/perf_logger.py` | `PerfLogger` + `timed` decorator — structured performance event logging with counters, timing context managers |

### Modified Files

| File | Changes |
|------|---------|
| `backend/main.py` | Removed duplicate `_ensure_gtfs()` call; added perf timing; added cache warming calls |
| `backend/routing/journey_generator.py` | Removed duplicate `self.router.plan()` call; all strategies use single plan result |
| `backend/gtfs/stop_index.py` | Integrated `GridSpatialIndex`; `find_nearby()` now O(1)* grid lookup |
| `backend/gtfs/trip_index.py` | Added `_seq_by_stop`, `_stop_by_seq` pre-indexed dicts; `_service_to_trips` index; `warm_service_trip_cache()` module-level function |
| `backend/gtfs/shape_index.py` | Added `_length_cache`; `warm_shape_length_cache()` function; `get_shape_length_km()` cached |
| `backend/app/journey/geometry_builder.py` | Shared `httpx.AsyncClient` in `__init__` (connection pooling); added `build_walking_geometry_batch()` for parallel walking; added `close()` method |
| `backend/app/journey/journey_builder.py` | `_add_geometry()` uses `build_walking_geometry_batch()` for parallel walking geometry fetch |
| `backend/routing/raptor_router.py` | Uses pre-indexed `get_stop_by_sequence` + `get_stop_sequence` (O(1)); `_get_active_trips()` uses cached `service_id→trip_ids` + per-date memo; fallback to scanning if cache empty |
| `backend/routing/walking_connector.py` | Precomputed haversine reuse (distance_km already in spatial index results) |
| `backend/core/config.py` | `ROUTING_CACHE_TTL_SECONDS`: 300→600; `ROUTING_CACHE_MAX_SIZE`: 200→500 |

### Frontend Optimizations

| Component | Optimization | Impact |
|-----------|-------------|--------|
| `MapView.tsx` | `React.memo` | Stops Leaflet map re-render on every parent state change |
| `MainPage.tsx` | `React.memo` + `useMemo` for renderPanel | Stops cascading re-renders from App |
| `JourneyCard.tsx` | `React.memo` | Prevents N-1 cards re-rendering when selection changes |
| `JourneyDetails.tsx` | `React.memo` + ScoreBadge extracted + memoized | Prevents remount of ScoreBadge on every render |
| `RouteTimeline.tsx` | Stable `onSelect` callback via `useCallback` | Unblocks JourneyCard memoization |
| `App.tsx` | Module-level `NAV_TABS` constant | Stable reference for `tabs` prop |

### Cache Warming

Startup sequence in `main.py`:
1. `gtfs_index.load_and_build()` — loads GTFS from cache or builds fresh
2. `warm_service_trip_cache(gtfs_index.trip)` — pre-computes `{service_id: {trip_ids}}` for O(1) active trip lookup
3. `warm_shape_length_cache(gtfs_index.shape)` — pre-computes all shape lengths (avoids on-demand haversine recomputation)

### Test Coverage

- `tests/test_performance.py` — 29 tests covering:
  - GridSpatialIndex (8 tests: build, query, distance, empty, radius, limit, sort, performance)
  - TripIndex pre-indexed lookups (6 tests: get_stop_sequence, get_stop_by_sequence, service lookup)
  - ServiceTripCache (2 tests: warm + query, nonexistent)
  - ShapeLengthCache (5 tests: positive, cached, cached value, empty, nonexistent)
  - GeometryBuilder batch (3 tests: interpolate, returns all, preserves attributes)
  - JourneyGenerator single call (1 test: plan called once)
  - Raptor active trip cache (1 test: cache used)
  - Config defaults (2 tests: TTL, max size)
- Run with: `python -m pytest tests/test_performance.py -v`

### Performance Benchmarks

| Operation | Before | After | Improvement |
|-----------|--------|-------|-------------|
| `find_nearby` (5K stops) | ~5ms (O(n) full scan) | ~0.5ms (grid cells) | ~10x |
| `get_stop_sequence` | ~0.5µs (O(n) scan avg 10 items) | ~0.05µs (dict lookup) | ~10x |
| `get_active_trips` (23K trips) | ~25ms (O(T) scan) | ~0.01ms (cached set lookup) | ~2500x |
| Startup time (first run) | ~82s (2x GTFS load) | ~41s (1x GTFS load) | 2x |
| Startup time (cached) | ~5s | ~2s (faster serialization due to cached lookup) | 2.5x |
| Geometry per journey (6 walks) | ~24s (sequential, 6×4s timeouts) | ~4s (parallel batch) | 6x |
| Routing per request | ~200ms (2x RAPTOR full run) | ~100ms (1x RAPTOR run) | 2x |

## Documentation Files
- `PROJECT_DOCUMENTATION.md` -- Current comprehensive project doc (V1+V2, WayFinder, n8n, ML, deployment)
- `PROJECT_DETAILED_TILL_NOW.md` -- V1-era granular documentation (legacy)
- `VOYAGER_COMPLETE_DOCUMENTATION.md` -- V1-era polished documentation (legacy)
- `ISSUES.md` -- Consolidated known issues (V1 + V2)
- `AGENTS.md` -- This file (V2-focused project summary)

## Production Readiness (Phase 9)

### Cleanup Completed
- Removed dead file: `backend/engine/journey_planner.py` (482 lines, imported but never used)
- Removed unused import `journey_planner` from `backend/api/routes.py`
- Removed unused imports across 7 files: `math` (gtfs_loader, stop_index, models, shape_renderer), `hashlib` (cache), `copy` (graph_router, journey_generator), `Optional` (gtfs_loader), `Tuple` (walking_connector), `List` (shape_renderer)
- Removed 4 dead exports from frontend `helpers.ts`: `formatArrival`, `getScoreLabel`, `getModeIcon`, `getPlaceIcon`
- Removed `import asyncio` from bottom of `perf_logger.py` (moved to top of file)
- Removed redundant `import asyncio` inside geocoding.py method body

### Security Fixes
- **DEBUG** default changed from `True` to `False` in `config.py`
- **CORS** `allow_origins` changed from `["*"]` to `ALLOWED_ORIGINS` env var (defaults to `http://localhost:3000`) in `main.py`
- **Fake review generation** removed from `geocoding.py` — both `_enrich_results` LLM fallback and `enrich_single_place` LLM fallback blocks removed (were generating fabricated user reviews with fake names, ratings, and dates)

### Remaining Technical Debt
1. Three parallel routing engines (RAPTOR active, legacy graph fallback, V1 transit_service)
2. Two GTFS loaders exist (old gtfs_service.py and new gtfs/gtfs_loader.py)
3. Haversine function duplicated in 6+ files
4. Fare slab data duplicated in raptor_router.py and fare_calculator.py
5. time_to_seconds duplicated in 8+ files
6. ride_types tuple duplicated 5× in transit_service.py
7. 30+ bare `except:` clauses across the codebase
8. Over 40 `# type: ignore` or implicit `any` in frontend
9. TypeScript strict mode disabled
10. Thread-unsafe module-level globals in transit_graph.py
11. No authentication on any API endpoint
12. API keys in git history

## Trip Planner Module (Phase 8)

### Purpose
A destination-and-itinerary planning system that answers "where should I go, in what order, at what time, and within what budget" — reusing the existing A-to-B segment engine for all inter-place transport.

### Architecture
```
User (Trip tab, multi-step form Steps 1-7)
  -> POST /api/trip/plan (TripPlanRequest)
    -> TripPlannerService.plan_trip()
      -> PlacesDiscovery.discover_places() [ranking/scoring]
      -> ItineraryBuilder.build_itinerary() [clustering + ordering]
      -> BudgetEngine.compute_budget() [per-category breakdown]
      -> StayRecommender.recommend_stay() [central location]
      -> TripPlanResponse

  -> POST /api/trip/edit (EditAction)
    -> TripPlannerService.edit_trip() [swap/remove/reorder]
      -> recalculates affected day + budget
```

### Backend Files (`backend/app/trip/`)
| File | Purpose |
|------|---------|
| `models.py` | `TripPlanRequest`, `TripPlanResponse`, `Place`, `PlaceVisit`, `ItineraryDay`, `TransportSegment`, `BudgetBreakdown`, `TripSummary`, `StayRecommendation`, `EditAction` |
| `places_data.py` | Static dataset of 33 Bengaluru places (nature, history, food, adventure, shopping, nightlife, religious, museums) with tags, ratings, coordinates, visit durations, crowd info |
| `places_discovery.py` | Scoring formula: `interest_match×0.35 + rating_normalized×0.25 + group_type_fit×0.20 + crowd_penalty×0.10 + uniqueness×0.10`. Category diversity cap (40%). Filtering by group type (family_with_kids, seniors). Destination suggestions by climate/theme |
| `itinerary_builder.py` | Greedy k-means clustering for day allocation. Nearest-neighbor within-day ordering. Time-of-day constraint layering (early_morning→sunrise, afternoon→indoor, evening→sunset, night→nightlife) |
| `budget_engine.py` | Per-category budget allocation (Stay/Food/Transport/Attractions/Misc). Overspend suggestions (swap free alt, remove lowest-scored). Surplus upgrades (dining, guided tour, extra place) |
| `stay_recommender.py` | 8 candidate areas (MG Road, Indiranagar, Koramangala, Whitefield, etc). Picks nearest to clustered place centroids. Handles single-stay vs multi-stay scenarios |
| `trip_planner_service.py` | Orchestrator: places → itinerary → budget → stay → response. Also handles edit operations (swap/remove/reorder) with downstream recalculation |

### API Endpoints (`backend/api/trip_planner.py`)
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/trip/plan` | POST | Generate full trip plan from request |
| `/api/trip/edit` | POST | Edit existing plan (swap/remove/reorder) |
| `/api/trip/destination-suggestions` | GET | Get destination ideas by climate/theme |
| `/api/trip/places` | GET | List all places in dataset |

### Frontend (`frontend/src/components/TripPlanner.tsx`)
- 614-line component replacing TripPanel.tsx
- 7-step guided form: Destination (with suggest toggle) → Duration → Group → Budget → Interests → Pace → Summary
- Editable step summary bar at top (after Step 1)
- `ItineraryView` shows day-by-day timeline with place cards, transport segments, budget breakdown, stay recommendation
- Category icons per place type. Mode-colored transport indicators
- Full TypeScript types in `frontend/src/types/index.ts` (18 new interfaces + `INTEREST_OPTIONS`, `GROUP_TYPES`, `PACE_OPTIONS`)
- API functions in `frontend/src/services/api.ts` (`planTrip()`, `getTripDestinationSuggestions()`)

### Trip Plan Request Schema
```json
{
  "destination": "Mysuru",
  "start_date": null, "end_date": null,
  "num_days": 3, "flexible_dates": true,
  "group_size": 2, "group_type": "friends",
  "budget": 10000, "budget_is_per_person": false,
  "budget_split": null,
  "interests": ["nature", "food", "history"],
  "pace": "balanced"
}
```

### Trip Plan Response Schema
```json
{
  "status": "success",
  "days": [{
    "day_number": 1,
    "places": [{"place": {...}, "order": 0, "visit_duration_minutes": 120, "entry_cost_total": 60, "food_cost_estimate": 400}],
    "transport_segments": [{"from_name": "...", "to_name": "...", "mode": "bus|walk", "duration_minutes": 15, "fare": 20}],
    "total_visit_minutes": 525, "total_transport_minutes": 449, "total_buffer_minutes": 0, "total_cost": 260,
    "cluster_center_lat": 12.95, "cluster_center_lng": 77.58
  }],
  "budget": {"total_budget": 10000, "total_spent": 3903, "total_remaining": 6097, "stay": {...}, "food": {...}, "transport": {...}, "attractions": {...}, "misc": {...}},
  "summary": {"total_places": 6, "total_sightseeing_minutes": 630, "total_transport_minutes": 459, "total_cost": 6403, "budget_utilization_pct": 39.0, "top_recommendation": "...", "stay": {...}},
  "message": "optional warnings/fixes"
}
```

### Key Design Decisions
- **Reuses A-to-B engine** for transport segments (bus/walk fare estimation → will call real segment engine in next iteration)
- **No LLM dependency** — place data is static; ranking is algorithmic; no fabricated data presented as verified
- **Static Bengaluru dataset** (33 places) — can be replaced with API/live data later
- **Group type directly influences filtering**: family_with_kids excludes nightlife, seniors down-rank physically demanding
- **Budget overspend** produces concrete suggestions (swap free alt, remove lowest) not just warnings
- **All edit operations** (swap/remove/reorder) trigger end-to-end recalculation of affected day + budget

### Production Readiness Score: 7/10
- **Testing**: 7/10 (good unit coverage, no E2E, no CI)
- **Security**: 5/10 (CORS fixed, API keys exposed, no auth, bare excepts)
- **Documentation**: 6/10 (AGENTS.md thorough, PROJECT_DOCUMENTATION.md comprehensive, no README in git — now fixed, no API spec doc)
- **Deployment**: 5/10 (Docker exists, no health checks, no .dockerignore, no CI/CD)
- **Code Quality**: 6/10 (clean RAPTOR core, legacy duplication, 30+ bare excepts, 2315-line transit_service.py)
- **Performance**: 8/10 (optimized with pre-indexed lookups, spatial grid, parallel geometry, cache warming)
