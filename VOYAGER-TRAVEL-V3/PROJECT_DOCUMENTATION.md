# VOYAGER — Complete Project Documentation

> **Bengaluru Multi-Modal Transit App**  
> Covers: Architecture (V1 & V2), Code Structure, Data Flow, WayFinder UI, n8n Workflows, ML, Deployment, Issues & Roadmap  
> Last Updated: July 26, 2026

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [Directory Structure](#3-directory-structure)
4. [Backend Core](#4-backend-core)
5. [Database Layer](#5-database-layer)
6. [V1 Segment Builder System (Legacy)](#6-v1-segment-builder-system-legacy)
7. [V2 Graph-Based Routing Engine (Legacy Fallback)](#7-v2-graph-based-routing-engine-legacy-fallback)
8. [GTFS Data Layer (V3)](#8-gtfs-data-layer-v3)
9. [V3 RAPTOR Routing Engine](#9-v3-raptor-routing-engine)
10. [V3 Journey Builder & Geometry Engine](#10-v3-journey-builder--geometry-engine)
11. [V3 Service Layer](#11-v3-service-layer)
12. [V3 Intelligent Route Ranking & Personalization](#12-v3-intelligent-route-ranking--personalization)
13. [API Layer](#13-api-layer)
14. [Frontend Architecture](#14-frontend-architecture)
15. [WayFinder UI Prototypes](#15-wayfinder-ui-prototypes)
16. [n8n Workflow Automation](#16-n8n-workflow-automation)
17. [ML Components](#17-ml-components)
18. [LLM / AI Agent Integration](#18-llm--ai-agent-integration)
19. [Data Sources & Coverage](#19-data-sources--coverage)
20. [Deployment](#20-deployment)
21. [Performance](#21-performance)
22. [Trip Planner Module](#22-trip-planner-module)
23. [Known Issues & Bugs](#23-known-issues--bugs)
24. [Roadmap](#24-roadmap)
25. [Testing Guide](#25-testing-guide)
26. [Environment Setup](#26-environment-setup)
27. [Production Readiness](#27-production-readiness)
28. [Appendix: API Reference](#28-appendix-api-reference)
29. [Appendix: Data Structures](#29-appendix-data-structures)

---

## 1. Project Overview

### 1.1 What is VOYAGER?

VOYAGER is a **multi-modal transit planning web application** for Bengaluru, India. It helps users find the best route from point A to B by combining:

- **Direct rides**: Cab (Uber/Ola), Auto, Bike (Rapido/Uber Moto), Walking
- **BMTC Buses**: Ordinary & AC Vajra with GTFS departure times
- **Namma Metro**: Purple & Green lines with fare slabs
- **Indian Railways**: Bengaluru↔Mysuru/Hubballi/Mangaluru/Belagavi/Ballari
- **KIA Airport Buses**: Vayu Vajra to/from Kempegowda International Airport
- **Multi-modal chains**: Walk→Bus→Metro→Walk, Walk→Cab→Train→Auto, etc.

### 1.2 Two Engine Versions

| Version | Engine | Status | API Response Time |
|---------|--------|--------|-------------------|
| **V1 (Legacy)** | Segment Builder (`transit_service.py`) | Deprecated, functional | ~10-30s |
| **V2 (Legacy Fallback)** | Graph Routing (`engine/transit_graph.py`) | Fallback engine | ~2-4s |
| **V3 (Current)** | RAPTOR Algorithm (`backend/routing/raptor_router.py`) | **Primary engine** | ~100-500ms |

The frontend uses V3 (RAPTOR) by default (`ROUTING_ENGINE=raptor`). V2 and V1 endpoints remain available for backward compatibility via config `ROUTING_ENGINE=legacy` or `engine=auto`.

### 1.3 Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI, Uvicorn |
| Frontend | React 18, TypeScript, Vite 5 |
| Mapping | Leaflet (react-leaflet) |
| Styling | CSS custom properties, glassmorphism |
| Routing (V3 - Current) | **RAPTOR** round-based algorithm (`backend/routing/raptor_router.py`) |
| Routing (V2 - Fallback) | Dijkstra on weighted directed graph (`backend/engine/transit_graph.py`) |
| Routing (V1 - Legacy) | Segment builder via `backend/services/transit_service.py` |
| Transit Data | BMTC GTFS (ZIP), CSV stop master, JSON fares |
| GTFS Indexing | Custom GTFS indices (Trip, Stop, Route, Shape, Calendar, Transfer, Fare indices) |
| AI/LLM | OpenRouter (GPT-4o-mini / Llama 3.1 8B), LangChain agents |
| Automation | n8n workflows (7 webhooks) |
| Async | Python asyncio, httpx |
| Caching | Pickle (GTFS binary cache), MD5-keyed LRU route cache (600s TTL), in-memory dict |

---

## 2. System Architecture

### 2.1 High-Level Flow (V3 — Current)

```
User Browser (React)                     FastAPI Server (Python)
┌─────────────────────┐                ┌──────────────────────────────────────┐
│  App.tsx            │  HTTP /api/*   │  main.py                             │
│  ├── SearchPanel    │ ◄────────────► │  ├── api/search.py                   │
│  ├── AToBPanel      │                │  ├── api/routes.py                   │
│  ├── RouteTimeline  │                │  │   └── POST /api/routes/plan (V3)  │
│  │   ├── JourneyCard│                │  ├── api/journey.py (V2 legacy)      │
│  │   └── JourneyDetails             │  └── GET /api/routes/all-segments(V1) │
│  ├── MapView        │                │                                      │
│  ├── DiscoveryPanel │                │  routing/ (V3 RAPTOR)                │
│  └── TripPanel      │                │  ├── raptor_router.py                │
└─────────────────────┘                │  ├── journey_generator.py            │
                                        │  ├── walking_connector.py           │
                                        │  └── shape_renderer.py              │
                                        │                                      │
                                        │  app/journey/ (V3 Journey Builder)  │
                                        │  ├── journey_builder.py             │
                                        │  ├── segment_builder.py             │
                                        │  ├── geometry_builder.py            │
                                        │  ├── fare_calculator.py             │
                                        │  ├── instructions_builder.py        │
                                        │  └── timeline_builder.py            │
                                        │                                      │
                                        │  app/services/ (V3 Service Layer)   │
                                        │  ├── routing_service.py             │
                                        │  └── response_converter.py          │
                                        │                                      │
                                        │  app/recommendation/ (V3 Ranking)   │
                                        │  ├── scoring_engine.py              │
                                        │  ├── ranking_engine.py              │
                                        │  ├── preference_manager.py          │
                                        │  └── recommendation_engine.py       │
                                        │                                      │
                                        │  engine/ (V2 Fallback)              │
                                        │  ├── transit_graph.py               │
                                        │  ├── graph_router.py                │
                                        │  ├── gtfs_validator.py              │
                                        │  └── route_integration.py           │
                                        │                                      │
                                        │  gtfs/ (GTFS Data Layer)            │
                                        │  ├── gtfs_engine.py                 │
                                        │  ├── gtfs_loader.py                 │
                                        │  ├── stop_index.py                  │
                                        │  ├── trip_index.py                  │
                                        │  ├── route_index.py                 │
                                        │  ├── shape_index.py                 │
                                        │  ├── calendar_index.py              │
                                        │  ├── transfer_index.py              │
                                        │  ├── fare_index.py                  │
                                        │  └── cache.py (binary pickle cached)│
                                        │                                      │
                                        │  services/ (V1 shared)              │
                                        │  ├── transit_service.py             │
                                        │  ├── gtfs_service.py (legacy GTFS)  │
                                        │  ├── geocoding.py                   │
                                        │  └── images.py                      │
                                        │                                      │
                                        │  agents/                             │
                                        │  ├── llm_agent.py                   │
                                        │  └── langchain/                     │
                                        │                                      │
                                        │  core/                               │
                                        │  ├── database.py                    │
                                        │  ├── config.py                      │
                                        │  ├── spatial_grid.py (grid index)   │
                                        │  ├── spatial_index.py (R-tree)      │
                                        │  └── perf_logger.py                 │
                                        │                                      │
                                        │  n8n Workflows (ext.)               │
                                        │  └── webhook → LLM → response        │
                                        └──────────────────────────────────────┘
```

### 2.2 V3 Route Planning Flow (RAPTOR — Primary)

```
1. Frontend POST /api/routes/plan {source_lat, source_lng, dest_lat, dest_lng}
2. routes.py plan_route():
   a. Find nearest named stops to source/dest via db.find_nearby_bus_stops/metro
   b. Call RoutingService.plan(request) → delegates to engine based on config
      i.   RoutingService._plan_raptor()
           - Converts ATobRequest → RoutingRequest
           - Calls JourneyBuilder.build(routing_req)
             1. RaptorRouter.plan(): Round-based RAPTOR algorithm
                - Round 0: Walk from source to nearby stops
                - Rounds 1..k: Board trips → alight downstream → transfer-walk
                - Backtrack to reconstruct paths
             2. SegmentBuilder: Converts raw RAPTOR results → typed segments
             3. GeometryBuilder: OSRM walking → GraphHopper → interpolation for walk;
                GTFS shape between stops for bus
             4. FareCalculator: Distance-based slab fares
             5. InstructionsBuilder: Natural-language per-segment
             6. TimelineBuilder: Chronological events
           - Returns List[JourneyResult]
      ii.  build_route_plan_response(): Converts JourneyResult → RoutePlanResponse
           - Integrates RecommendationEngine for scoring/ranking
           - 6 preference profiles (Fastest, Cheapest, Least Walking, etc.)
      iii. Caches result (MD5 key, 600s TTL, LRU eviction)
3. Frontend renders RouteTimeline with JourneyCards + JourneyDetails
```

### 2.3 V2 Route Planning Flow (Legacy Fallback)

```
1. Engine: ROUTING_ENGINE=legacy or RAPTOR failure with engine=auto
2. Uses backend/engine/graph_router.py → TransitGraph (Dijkstra on weighted graph)
3. 5 strategy weight profiles (Recommended, Fastest, Cheapest, Least Walking, Least Transfers)
4. Response schema identical to V3 (RoutePlanResponse)
```

### 2.4 V1 Segment Builder Flow (Legacy)

```
1. Frontend GET /api/routes/all-segments?from_lat&from_lng&dest_lat&dest_lng...
2. routes.py get_all_segments():
   a. transit_service.get_all_segments() → builds recursive segment tree
   b. Fire LLM live pricing concurrently
   c. Collect OSRM paths with semaphore (max 15 concurrent, 3s timeout)
   d. Apply live prices to direct/reach options
   e. Interpolated fallback for missing paths
   f. Return segment tree
3. Frontend renders progressive multi-column UI via SegmentPanel
```

### 2.4 Ports

| Service | Port | Notes |
|---------|------|-------|
| Backend (FastAPI) | 8000 | `python -m uvicorn backend.main:app --reload --port 8000` |
| Frontend (Vite) | 3000 | Proxies `/api` → `localhost:8000` |
| N8N (optional) | 5678 | Webhook for external LLM automations |

---

## 3. Directory Structure

```
VOYAGER-TRAVEL-V3/
├── backend/
│   ├── main.py                      # FastAPI app entry, CORS, startup, health, cache warming
│   ├── __init__.py
│   ├── .env                         # API keys, provider selection
│   ├── requirements.txt
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py                # ALL route endpoints (V3 plan, V1 all-segments, traffic, etc.)
│   │   ├── search.py                # Search endpoints (places, nearby, suggestions, verify, enrich)
│   │   └── journey.py               # V2 legacy journey endpoints (nearby-stops, buses-at-stop, etc.)
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── llm_agent.py             # Direct OpenRouter/Gemini LLM calls (pricing, news, chat)
│   │   └── langchain/
│   │       ├── __init__.py
│   │       ├── base.py              # Base LangChain agent setup
│   │       ├── tools.py             # Custom LangChain tools
│   │       ├── orchestrator.py      # Multi-agent orchestrator
│   │       ├── pricing_agent.py     # Ride price estimation agent
│   │       ├── review_agent.py      # Place review analysis agent
│   │       ├── place_verifier.py    # Place verification agent
│   │       └── route_advisor.py     # Route recommendation agent
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                # Pydantic-settings from .env (routing engine, cache, LLM)
│   │   ├── database.py              # TransitData singleton (bus stops, metro, rail, fares)
│   │   ├── spatial_grid.py          # GridSpatialIndex: O(1)* grid-based spatial lookup
│   │   ├── spatial_index.py         # R-tree spatial index for nearest-neighbor queries
│   │   ├── schema.sql               # PostgreSQL/PostGIS schema for VOYAGER
│   │   └── perf_logger.py           # PerfLogger + @timed decorator for performance tracking
│   ├── data/                        # Static data files (roads GeoJSON, etc.)
│   ├── engine/                      # V2 Graph-Based Routing Engine (legacy fallback)
│   │   ├── __init__.py
│   │   ├── transit_graph.py         # TransitGraph: weighted directed graph + Dijkstra
│   │   ├── graph_router.py          # GraphRouter: 5 strategy profiles, scoring
│   │   ├── gtfs_validator.py / _v2.py # GTFS trip validation
│   │   ├── route_integration.py     # plan_route() public API wrapper
│   │   ├── journey_builder.py       # Legacy journey builder (for /api/journey/*)
│   │   └── walking_router.py        # Walking path calculation
│   ├── gtfs/                        # V3 GTFS Data Layer (indexed, cached)
│   │   ├── __init__.py              # Exports all index classes + gtfs_index singleton
│   │   ├── gtfs_engine.py           # GTFSIndex orchestrator: load + build all indices
│   │   ├── gtfs_loader.py           # GTFSLoader: raw GTFS ZIP reader
│   │   ├── cache.py                 # GTFSBinaryCache: pickle-based disk cache
│   │   ├── stop_index.py            # StopIndex: lookup by ID, spatial GridSpatialIndex
│   │   ├── trip_index.py            # TripIndex: ordered stop_times, O(1) pre-indexed lookups
│   │   ├── trip_by_stop_index.py    # TripByStopIndex: stop→trips sorted by departure
│   │   ├── route_index.py           # RouteIndex: route lookup by ID/short name
│   │   ├── shape_index.py           # ShapeIndex: shape geometry, get_shape_between_stops()
│   │   ├── calendar_index.py        # CalendarIndex: service calendar/exception dates
│   │   ├── transfer_index.py        # TransferIndex: min transfer time lookup
│   │   ├── fare_index.py            # FareIndex: fare attribute/rule lookup
│   │   └── validator.py             # GTFSValidator: data integrity validation
│   ├── models/
│   │   ├── __init__.py
│   │   ├── transit.py               # ATobRequest, Waypoint models
│   │   └── route.py                 # RoutePlanResponse, RouteScores, Route models
│   ├── routing/                     # V3 RAPTOR Routing Engine
│   │   ├── __init__.py              # Exports all routing classes
│   │   ├── models.py                # RoutingRequest, Journey, RoutingResult dataclasses
│   │   ├── raptor_router.py         # RaptorRouter: round-based RAPTOR algorithm
│   │   ├── journey_generator.py     # JourneyGenerator: strategy-based alternatives
│   │   ├── journey_validator.py     # JourneyValidator: feasibility checks
│   │   ├── journey_ranker.py        # JourneyRanker: multi-criteria scoring
│   │   ├── shape_renderer.py        # ShapeRenderer: polyline generation
│   │   ├── walking_connector.py     # WalkingConnector: nearby stop + walk computation
│   │   └── utils.py                 # Haversine, time conversion, name normalization
│   ├── app/
│   │   ├── journey/                 # V3 Journey Builder (RAPTOR output → user-ready journeys)
│   │   │   ├── __init__.py
│   │   │   ├── models.py            # JourneySegment, JourneyResult, JourneySummary models
│   │   │   ├── utils.py             # Distance/time formatting utilities
│   │   │   ├── journey_builder.py   # JourneyBuilder: orchestrator (RAPTOR→segments→geometry→fares→instructions)
│   │   │   ├── segment_builder.py   # SegmentBuilder: raw RAPTOR → typed segments
│   │   │   ├── geometry_builder.py  # GeometryBuilder: OSRM/GraphHopper/interpolated + GTFS shape
│   │   │   ├── fare_calculator.py   # FareCalculator: distance-based bus/metro slabs
│   │   │   ├── instructions_builder.py # InstructionsBuilder: natural-language instructions
│   │   │   └── timeline_builder.py  # TimelineBuilder: chronological events
│   │   ├── services/                # V3 Service Layer
│   │   │   ├── __init__.py
│   │   │   ├── routing_service.py   # RoutingService: unified entry, caching, engine selection
│   │   │   └── response_converter.py # JourneyResult → RoutePlanResponse converter
│   │   └── recommendation/          # V3 Intelligent Route Ranking
│   │       ├── __init__.py
│   │       ├── models.py            # UserPreference, PreferenceWeights, DimensionScores
│   │       ├── utils.py             # tanh normalization, confidence/reliability scoring
│   │       ├── preference_manager.py # 6 preference profiles (Fastest, Cheapest, etc.)
│   │       ├── scoring_engine.py     # Multi-criteria scoring with tanh normalization
│   │       ├── ranking_engine.py     # Re-ranking, type assignment, explanations
│   │       └── recommendation_engine.py # Orchestrator with AI extension points
│   └── services/                    # V1 shared services (legacy)
│       ├── __init__.py
│       ├── transit_service.py       # V1 segment builder + shared routing utilities
│       ├── gtfs_service.py          # GTFSLoader: legacy BMTC GTFS data loading
│       ├── geocoding.py             # Place search, nearby, suggestions, geocoding
│       └── images.py                # Place image fetching
│
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts              # Proxy /api → localhost:8000
│   ├── tsconfig.json / tsconfig.node.json
│   └── src/
│       ├── main.tsx                  # Entry point (React strict mode)
│       ├── index.css                 # Global styles + glassmorphism design system
│       ├── App.tsx                   # Root: mode routing, user location, nav tabs
│       ├── types/
│       │   └── index.ts             # TypeScript interfaces (RouteV2, RoutePlanV2Response, etc.)
│       ├── services/
│       │   └── api.ts               # API client (planRoute, search, enrich, etc.)
│       ├── pages/
│       │   └── MainPage.tsx         # Orchestrator: state management, panel toggling
│       ├── components/
│       │   ├── SearchPanel.tsx      # Location search with suggestions + nearby
│       │   ├── AToBPanel.tsx        # A→B input form (source, dest, swap, preferences)
│       │   ├── RouteTimeline.tsx    # V3 route results: JourneyCards + JourneyDetails
│       │   ├── JourneyCard.tsx      # Reusable journey summary card (strategy, stats)
│       │   ├── JourneyDetails.tsx   # Full journey detail: timeline, scores, instructions
│       │   ├── SegmentPanel.tsx     # V1 legacy progressive multi-column UI
│       │   ├── MapView.tsx          # Leaflet map: mode-colored polylines, markers
│       │   ├── ErrorDisplay.tsx     # Reusable error/empty/no-routes states
│       │   ├── DiscoveryPanel.tsx   # AI-powered place discovery panel
│       │   ├── TripPanel.tsx        # Trip planning panel
│       │   └── NewsOverlay.tsx      # Transit news overlay
│       └── utils/
│           └── helpers.ts           # Mode icons/colors/labels, formatting
│
├── stitch_omnipath_ai_navigation/   # WayFinder UI Prototypes (10 components)
│   ├── wayfinder_navigation_system/DESIGN.md
│   ├── wayfinder_search_map/code.html + screen.png
│   ├── wayfinder_dynamic_search_map/code.html + screen.png
│   ├── wayfinder_a_to_b_planner/code.html + screen.png
│   ├── wayfinder_advanced_a_to_b_planner/code.html + screen.png
│   ├── wayfinder_segment_selection/code.html + screen.png
│   ├── wayfinder_discovery_results/code.html + screen.png
│   ├── wayfinder_trip_planner/code.html + screen.png
│   ├── wayfinder_trip_itinerary/code.html + screen.png
│   └── wayfinder_itinerary_navigation_trigger/code.html + screen.png
│
├── workflows/                        # n8n automation workflows (7 JSONs)
│   ├── place_reviews.json
│   ├── ride_price_estimation.json
│   ├── hotel_price_check.json
│   ├── weather_traffic_check.json
│   ├── place_verification.json
│   ├── test_wf.json
│   └── test_format.json
│
├── ml/                               # ML algorithms
│   ├── __init__.py
│   ├── topsis.py                    # TOPSIS multi-criteria decision making
│   ├── data_preprocessor.py         # Data preprocessing utilities
│   └── astar.py                     # A* pathfinding algorithm
│
├── tests/                            # Pytest test suites
│   ├── test_routing.py              # 63 tests (RAPTOR, models, walking, ranking)
│   ├── test_journey_builder.py      # 52 tests (segments, geometry, fares, instructions)
│   ├── test_api_compatibility.py    # 23 tests (response schema, caching, backward compat)
│   ├── test_recommendation.py       # 31 tests (scoring, ranking, preferences)
│   ├── test_performance.py          # 29 tests (spatial grid, pre-indexed lookups, caches)
│   ├── test_gtfs.py                 # Integration tests for GTFS data loading
│   └── __pycache__/                 # Bytecode cache
│
├── scripts/                          # Test & utility scripts
│   ├── test_full_search.py / _2.py
│   ├── test_reviews.py / _2.py
│   ├── test_route_api.py
│   ├── test_enrich.py / test_images.py
│   └── migrate_to_postgres.py
│
├── data_cache/                       # Cached transit data files
│   ├── bmtc_gtfs.zip                 # Raw BMTC GTFS
│   ├── bmtc_all_stops_master.csv     # ~2972 BMTC bus stops
│   ├── bengaluru_metro_network.csv   # ~51 metro stations
│   ├── karnataka_railway_stations.json # ~50 railway stations
│   ├── kia_routes_fare_full.json     # KIA Vayu Vajra routes w/ fares
│   ├── KIA_stops_fare_incomplete.json # Incomplete KIA data
│   ├── transit_fares.json            # Fare slabs (BMTC, Metro)
│   ├── processed/gtfs_cache.pkl      # Pickled GTFS cache (legacy)
│   ├── gtfs_v2_full_index.pkl        # Binary GTFS index cache (V3)
│   ├── bangalore_ride_data.csv       # Historical ride data
│   ├── metro.csv / NammaMetro_Ridership_Dataset.csv
│   ├── metro_per_hour_tickets_purchased.csv
│   ├── bangalore-wards-2018-*.csv    # Ward boundary data (historical)
│   ├── rides_data.csv               # Ride data for LLM pricing
│   └── traffic_logs.csv             # Traffic speed/volume logs
│
├── docs/
│   └── VOYAGER_COMPLETE_DOCUMENTATION.md  # V1-era legacy documentation
│
├── images/                           # Screenshots
│
├── docker-compose.yml               # Docker Compose (backend + frontend)
├── Dockerfile.backend               # Backend Docker image
├── Dockerfile.frontend              # Frontend Docker image (dev server)
├── render.yaml                      # Render.com deployment config
├── start.ps1                        # PowerShell startup script
├── _diag.py / _diag2.py / _diag2_fixed.py / _check_stops.py / _test_api.py / _test_segments.py
├── test_api.ps1                     # API test script
├── AGENTS.md                        # Comprehensive project summary for AI agents
├── ISSUES.md                        # Known issues
├── PROJECT_DOCUMENTATION.md         # THIS FILE (current comprehensive doc)
├── PROJECT_DETAILED_TILL_NOW.md     # V1-era granular documentation (archival)
├── VOYAGER_COMPLETE_DOCUMENTATION.md # V1-era polished documentation (archival)
├── PROMPT.docx                      # Original prompt/requirements
├── requirements.txt                 # Python dependencies
├── New Text Document.txt           # Notes
├── stderr.log / stdout.log         # Server logs
└── .gitignore
```

---

## 4. Backend Core

### 4.1 main.py

**Path**: `backend/main.py` (98 lines)

```python
from fastapi import FastAPI
from backend.core.config import settings
from backend.core.database import db
from backend.api import search, routes, journey

app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=[os.environ.get("ALLOWED_ORIGINS","http://localhost:3000")])
app.include_router(search.router)
app.include_router(routes.router)
app.include_router(journey.router)

@app.on_event("startup")
async def startup():
    db.initialize()                          # ~1s
    gtfs_index.load_and_build()              # ~41s first / ~2s cached
    warm_service_trip_cache(gtfs_index.trip) # Pre-warm O(1) trip lookup
    warm_shape_length_cache(gtfs_index.shape)# Pre-warm shape lengths
    _ensure_gtfs()                           # Legacy GTFS for V1 compat
```

Key responsibilities:
- Create FastAPI app with **configurable CORS** (env `ALLOWED_ORIGINS`, no wildcard)
- Mount search + routes + journey API routers
- Initialize DB, load GTFS index (binary cache support), warm caches on startup
- Optional `VOYAGER_TEST_TIME` env var for time-based testing
- `/health` + `/` root + `/api/routing-stats` + `/api/routing-cache-invalidate` endpoints

### 4.2 config.py

**Path**: `backend/core/config.py`

Pydantic-settings reading `.env` (59 lines):

```python
class Settings(BaseSettings):
    APP_NAME: str = "VOYAGER - Bengaluru Transit Navigator"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False                          # Security: off by default
    DATA_CACHE_DIR: str = "data_cache"
    
    # LLM Provider
    LLM_PROVIDER: str = "openrouter"
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "openai/gpt-4o-mini"
    OPENROUTER_FALLBACK_MODELS: list[str] = [...]  # 6 model fallback chain
    GEMINI_API_KEY: str = ""
    
    # Map defaults
    BANGALORE_CENTER_LAT: float = 12.9716
    BANGALORE_DEFAULT_ZOOM: int = 12
    
    # External routing services
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    GRAPHHOPPER_BASE_URL: str = "https://graphhopper.com/api/1"
    GRAPHHOPPER_API_KEY: str = ""
    
    # Web proxy
    WEB_PROXY_URL: str = ""
    WEB_PROXY_ENABLED: bool = False
    
    # Fuel cost
    FUEL_PRICE_PER_LITER: float = 110.0
    PETROL_AVG_MILEAGE: float = 15.0
    
    # Routing engine selection
    ROUTING_ENGINE: str = "raptor"               # "raptor" | "legacy" | "auto"
    ROUTING_CACHE_TTL_SECONDS: int = 600          # 10 min
    ROUTING_CACHE_MAX_SIZE: int = 500             # LRU cache entries
```

### 4.3 database.py

**Path**: `backend/core/database.py`

Class: `TransitDatabase` (singleton)

| Dataset | File | Records |
|---------|------|---------|
| Bus Stops | `bmtc_all_stops_master.csv` | ~2,972 |
| Metro Stations | `bengaluru_metro_network.csv` | ~51 |
| Railway Stations | `karnataka_railway_stations.json` | ~50 |
| KIA Routes | `kia_routes_fare_full.json` | ~30 |
| Transit Fares | `transit_fares.json` | BMTC + Metro slabs |

Key methods: `find_nearby_bus_stops()`, `find_nearby_metro_stations()`, `find_nearby_railway_stations()`, `find_stop_by_name()`, fare calculation functions.

### 4.4 spatial_index.py

**Path**: `backend/core/spatial_index.py`

Provides spatial indexing for fast nearby-stop lookups using pre-computed distance thresholds.

---

## 5. Database Layer

### 5.1 TransitDatabase (Singleton)

Initialized at server startup. Loads all transit data into memory dicts with spatial lookup capability.

### 5.2 Stop Data Structure (from CSV)

```python
{
    "stop_id": "1234",
    "name": "Yelahanka Old Town",
    "lat": 13.108, "lng": 77.595,
    "routes": ["289-D", "PHS-34", "YHKOT-TMK-KMT", ...]
}
```

**Note**: CSV route IDs are point-to-point identifiers from BMTC's internal system. They differ from GTFS `route_short_name` values.

### 5.3 Fare Structures

**BMTC Ordinary Slabs**: max(6, distance-based from slab table)  
**BMTC AC Vajra**: 2x ordinary (min 12)  
**Namma Metro**: Slab-based (₹10-60)

---

## 6. V1 Segment Builder System (Legacy)

### 6.1 Overview

**Path**: `backend/services/transit_service.py`

The V1 segment builder builds a recursive tree of travel segments. Each segment represents a decision point with direct options, nearby stops, reach options, and transit options.

### 6.2 Entry Point

```python
def get_all_segments(self, from_lat, from_lng, from_name, dest_lat, dest_lng, dest_name,
                     group_size=1, budget=None, max_depth=3) -> dict
```

**Flow**:
1. Gather nearby stops (bus, metro, railway) from source
2. Build first segment with `_build_single_segment()`
3. For transit options that arrive >0.5km from dest, create new segments recursively
4. Limit to `max_depth` levels
5. Return segment tree with `total_segments` count

### 6.3 Key Methods

| Method | Purpose |
|--------|---------|
| `_build_single_segment()` | Build one segment node (direct + stops + transit) |
| `_add_direct_options()` | Cab, auto, bike, walk to dest |
| `_add_reach_options()` | How to reach each nearby stop |
| `_add_transit_options()` | GTFS bus routes, metro, trains from each stop |
| `_get_train_options()` | Hardcoded train routes to 5 cities |
| `_interpolate_path()` | Fallback straight-line path generation |
| `get_osrm_path_between()` | OSRM driving/walking path fetch |

### 6.4 Direct Option Pricing

| Mode | Fare Formula | Status |
|------|-------------|--------|
| `cab`/`cab_xl` | 14 + dist×12 / 20 + dist×18 | V1 only |
| `auto` | 10 + dist×8 | V1 only |
| `bike` | 6 + dist×6 | V1 only |
| `walk` | 0 | Shared |

---

## 7. V2 Graph-Based Routing Engine

### 7.1 transit_graph.py

**Path**: `backend/engine/transit_graph.py`

Class `TransitGraph` builds a weighted directed graph:

**Constants**:
- `MAX_WALK_KM=0.8` (first-mile)
- `LONG_WALK_KM=1.5` (last-mile/transfer)
- `METRO_WALK_KM=1.5`
- `TRANSFER_WALK_KM=0.8`
- `MIN_BUS_PROGRESS_KM=0.5`

**Cost Weights**:
- `COST_TIME=1.0` (travel time α)
- `COST_WALK=2.0` (walking time β)
- `COST_WAIT=3.0` (waiting time γ)
- `COST_FARE=0.01` (fare δ)
- `COST_TRANSFER=5` (transfer penalty ε)

**Edge weight formula**: `α*travel_time + β*walking_time + γ*waiting_time + δ*fare + ε*transfer`

**`build()` method**:
1. Source → walk → nearby bus stops + metro stations (max_walk_km)
2. Dest-side stops → walk → dest (LONG_WALK_KM=1.5km)
3. Walk transfer edges between nearby stops
4. `_add_bus_edges()`: GTFS routes, filtered by ≥0.5km dest progress
5. `_add_metro_edges()`: Metro line paths (fixed: return→continue bug)
6. All nodes → walk → dest if within LONG_WALK_KM

**`dijkstra()`**: Priority-queue implementation → (path, total_weight, edge_used)

**`path_to_route()`**: Converts Dijkstra result → route dict, merges consecutive walks

**`validate_route()`**: Walk≤1.5km, direction toward dest, haversine_ratio≤3x

**`compute_scores()`**:
- `fare_score = max(0, 100 - total_fare/2)`
- `dur_score = max(0, 100 - total_duration*1.5)`
- `walk_score = max(0, 100 - min(walk_ratio*150, 100))`
- `transfer_score = max(0, 100 - transfers*25)`
- `overall = 0.15*fare + 0.35*dur + 0.25*walk + 0.25*transfer`

### 7.2 graph_router.py

**Path**: `backend/engine/graph_router.py`

Class `GraphRouter.plan()` generates **top 5 routes** using 5 strategy weight profiles:

| Strategy | Emphasis |
|----------|----------|
| Recommended | Balanced (default weights) |
| Fastest | Time emphasized, walk/wait penalized |
| Cheapest | Fare emphasized |
| Least Walking | Walking minimized |
| Least Transfers | Transfers minimized |

Deduplication by `(type, from_name, to_name)` signature.

### 7.3 gtfs_validator.py

**Path**: `backend/engine/gtfs_validator.py`

Class `GtfsTripValidator` wraps GTFSLoader:
- `validate_bus_trip()`: Calendar active, correct direction, stop sequence, departure time
- `get_next_departure(rn, stop)`: Next available departure time
- `get_routes_at_stop(stop_name)`, `get_stops_on_route()`, `find_routes_between()`

### 7.4 route_integration.py

**Path**: `backend/engine/route_integration.py`

Clean public API: `plan_route()` wrapping `GraphRouter.plan()`, forwards source_name/dest_name.

**Status**: Legacy fallback. Used only when `ROUTING_ENGINE=legacy` or RAPTOR fails with `engine=auto`.

---

## 8. GTFS Data Layer (V3)

### 8.1 Overview

**Directory**: `backend/gtfs/` (10 files)

A comprehensive GTFS data loading and indexing system that replaces the legacy `gtfs_service.py`. Provides pre-indexed O(1) lookups for all transit operations.

### 8.2 Architecture

```
GTFS ZIP
  → gtfs_loader.py (reads all 12 GTFS tables)
    → gtfs_engine.py (orchestrator)
      → stop_index.py       GridSpatialIndex + name resolution
      → trip_index.py       Pre-indexed O(1) stop_sequence/stop_by_sequence
      → trip_by_stop_index.py  Departure-sorted trips per stop
      → route_index.py      Route lookup by ID / short name
      → shape_index.py      Shape geometry + cached lengths
      → calendar_index.py   Service calendar + exception dates
      → transfer_index.py   Min transfer time lookup
      → fare_index.py       Fare attribute/rule lookup
      → cache.py            Binary pickle cache (ZIP mtime invalidation)
      → validator.py        Data integrity checks
```

### 8.3 Key Modules

| Module | Class | Purpose |
|--------|-------|---------|
| `gtfs_engine.py` | `GTFSIndex` | Orchestrator singleton (`gtfs_index`), load & build all indices |
| `gtfs_loader.py` | `GTFSLoader` | Raw reader: agencies, stops, routes, trips, stop_times, shapes, calendar, transfers, fare_attributes, fare_rules, translations |
| `cache.py` | `GTFSBinaryCache` | Pickle serialization with ZIP mtime invalidation |
| `stop_index.py` | `StopIndex` | Stop lookup by ID, fuzzy name resolution, spatial search via `GridSpatialIndex` |
| `trip_index.py` | `TripIndex` | Ordered stop_times per trip; pre-indexed `_seq_by_stop` and `_stop_by_seq` dicts for O(1) lookup |
| `trip_by_stop_index.py` | `TripByStopIndex` | Per-stop sorted departure times with bisect for "next departure" |
| `route_index.py` | `RouteIndex` | Route lookup by ID, short name search, route type filtering |
| `shape_index.py` | `ShapeIndex` | Shape geometry storage; `get_shape_between_stops()` for trimmed portions; pre-warmed length cache |
| `calendar_index.py` | `CalendarIndex` | Weekly schedules + exception dates; `is_active_on_date()` |
| `transfer_index.py` | `TransferIndex` | Min transfer time between stops; transfer type checking |
| `fare_index.py` | `FareIndex` | Fare by route/origin/destination zone |
| `validator.py` | `GTFSValidator` | Cross-table referential integrity, coordinate bounds, time consistency |

### 8.4 Startup & Cache Warming

```python
# In backend/main.py startup:
gtfs_index.load_and_build()                    # ~41s fresh / ~2s cached
warm_service_trip_cache(gtfs_index.trip)       # Pre-computes {service_id: {trip_ids}}
warm_shape_length_cache(gtfs_index.shape)      # Pre-computes all shape lengths
```

---

## 9. V3 RAPTOR Routing Engine

### 9.1 Overview

**Directory**: `backend/routing/` (8 files)

The V3 primary routing engine implements the **RAPTOR** (Round-bAsed Public Transit Optimized Router) algorithm — a well-known algorithm for multi-modal transit routing that finds optimal journeys through a transit network by processing rounds of trips.

### 9.2 Files & Roles

| File | Class | Purpose |
|------|-------|---------|
| `models.py` | `RoutingRequest`, `RoutingSegment`, `Journey`, `JourneyScores` | Pydantic-free dataclasses with `to_dict()` |
| `raptor_router.py` | `RaptorRouter` | Round-based RAPTOR algorithm |
| `journey_generator.py` | `JourneyGenerator` | Strategy-based alternative generation |
| `journey_validator.py` | `JourneyValidator` | Feasibility checks |
| `journey_ranker.py` | `JourneyRanker` | Multi-criteria scoring (tanh normalization) |
| `shape_renderer.py` | `ShapeRenderer` | Polyline generation for segments |
| `walking_connector.py` | `WalkingConnector` | Nearby stop + walk computation |
| `utils.py` | — | Haversine, time conversion, name normalization |

### 9.3 RAPTOR Algorithm

```
Round 0: Walk from source to nearby stops (within max_walk_km)
Rounds 1..k:
  For each stop marked in previous round:
    Board all trips passing through that stop
    Alight at each downstream stop
    Transfer-walk to adjacent stops (within transfer_walk_km)
    Track best_arrival[k][stop_id], best_trip[k][stop_id], best_board_stop[k][stop_id]
Backtrack from destination-walkable stops to reconstruct full path
```

**Key parameters**:
- `max_walk_km`: 1.0 (source), 0.8 (transfer), 1.0 (destination)
- `max_transfers`: 4 (default)
- Walking speed: 5 km/h
- Fare: Distance-based slabs

### 9.4 Journey Generator Strategies

| Strategy | Description |
|----------|-------------|
| RAPTOR-Balanced | Default RAPTOR with standard parameters |
| RAPTOR-Fastest | Favors shorter travel time |
| RAPTOR-Cheapest | Favors lower fare |
| RAPTOR-LowWalk | Minimizes walking distance |
| Walk-Only | Direct walking (when distance ≤ `max_walk_km`) |

**Optimization**: Journey generator calls `RaptorRouter.plan()` **once** and reuses results for all strategies (Phase 7 fix).

### 9.5 Journey Validator

Checks:
- No empty segments
- Walking distance within limits
- Fare total within budget (if specified)
- No duplicate consecutive transit legs
- Reasonable travel time

### 9.6 Journey Ranker

Multi-criteria scoring formula:
```
Score = time_score × 0.35 + cost_score × 0.20 + walk_score × 0.25 + transfer_score × 0.20
```
Each dimension uses `tanh` normalization: `score = 100 × (1 - tanh(value / max_value × scale))`

---

## 10. V3 Journey Builder & Geometry Engine

### 10.1 Overview

**Directory**: `backend/app/journey/` (8 files)

Converts raw RAPTOR routing results into user-ready journeys with typed segments, map geometry, fare calculation, natural-language instructions, and timeline events.

### 10.2 Pipeline

```
RaptorRouter.plan()
  → SegmentBuilder: Raw RAPTOR → typed, ordered segments (walk, bus, transfer_walk, dest_walk, metro)
  → GeometryBuilder: OSRM walking → GraphHopper → interpolation (fallback); GTFS shape between stops
  → FareCalculator: Distance-based slabs (bus: ₹6-24, metro: ₹10-55)
  → InstructionsBuilder: "Walk 250 m to..." / "Board Bus 401A towards..."
  → TimelineBuilder: Chronological events (Walk to, Board, Get Down, Transfer, Destination)
  └─→ JourneyResult: segments[], timeline[], summary, scores
```

### 10.3 Segment Types

| Type | Description | Geometry Source |
|------|-------------|----------------|
| `walk` | First-mile walking to first stop | OSRM → GraphHopper → interpolated |
| `bus` | GTFS bus transit | `ShapeIndex.get_shape_between_stops()` → interpolated |
| `transfer_walk` | Walking between stops during transfer | OSRM → GraphHopper → interpolated |
| `dest_walk` | Walking from last alight stop to destination | OSRM → GraphHopper → interpolated |
| `metro` | Metro transit (detected via route name) | Interpolated through stations |

### 10.4 Geometry Resolution Order

1. **Walking**: OSRM walking profile → GraphHopper foot → interpolated straight line
2. **Bus**: GTFS shape between board/alight stops → interpolated straight line
3. **Validation**: Point count ≥ 2, first/last point matches (within 0.01°), no duplicate consecutive points, length ≥ 0.01km

### 10.5 Fare Calculation

| Mode | Slabs |
|------|-------|
| Bus Ordinary | 2km→₹6, 3→8, 4→10, 5→12, 6→14, 7→16, 8→18, 9→20, 10→22, 24+→24 |
| Metro | 2→₹10, 5→15, 10→25, 15→35, 20→45, 20+→55 |
| Walking | ₹0 |

---

## 11. V3 Service Layer

### 11.1 Routing Service

**Path**: `backend/app/services/routing_service.py`

Unified entry point for all journey planning requests:

| Method | Description |
|--------|-------------|
| `plan(request)` | Main entry. Checks cache → delegates to engine → caches result |
| `_plan_raptor(request)` | Converts `ATobRequest` → `RoutingRequest` → `JourneyBuilder.build()` → `RoutePlanResponse` |
| `_plan_legacy(request)` | Delegates to `backend.engine.route_integration.plan_route()` (unchanged) |
| `invalidate_cache()` | Clears all caches |
| `get_stats()` | Returns request count, cache hit ratio, avg routing time |

**Engine selection** (`ROUTING_ENGINE` config):
- `"raptor"`: always RAPTOR (default)
- `"legacy"`: always the old graph router (full backward compat)
- `"auto"`: try RAPTOR, fall back to legacy on failure

**Caching**: MD5 hash of (source_lat, source_lng, dest_lat, dest_lng, group_size, budget); 600s TTL; 500 entry LRU.

### 11.2 Response Converter

**Path**: `backend/app/services/response_converter.py`

Maps `JourneyResult` → legacy Pydantic `RoutePlanResponse` preserving schema compatibility:
- Segment type mapping: `walk/bus/metro/transfer_walk/dest_walk` → `walk/bus/metro`
- Polyline format: `List[dict|Coordinate]` → `List[[lat, lng]]`
- Integrates `RecommendationEngine` for confidence/reliability scores

---

## 12. V3 Intelligent Route Ranking & Personalization

### 12.1 Overview

**Directory**: `backend/app/recommendation/` (6 files)

Re-ranks RAPTOR journey results using user preference profiles and generates explanations, confidence scores, and journey type labels.

### 12.2 Preference Profiles (6)

| Preference | Time | Cost | Walk | Transfer | Waiting |
|------------|:----:|:----:|:----:|:--------:|:-------:|
| Fastest | 0.50 | 0.10 | 0.15 | 0.15 | 0.10 |
| Cheapest | 0.10 | 0.50 | 0.15 | 0.15 | 0.10 |
| Least Walking | 0.15 | 0.10 | 0.50 | 0.15 | 0.10 |
| Least Transfers | 0.15 | 0.10 | 0.15 | 0.50 | 0.10 |
| Accessible | 0.10 | 0.15 | 0.25 | 0.40 | 0.10 |
| Balanced | 0.30 | 0.20 | 0.20 | 0.20 | 0.10 |

### 12.3 Scoring Formula

Each dimension uses `tanh` normalization:
```
score = max(0, 100 × (1 - tanh(value / max_value × scale)))
Overall = time×Wt + cost×Wc + walk×Ww + transfer×Wx + waiting×Wwait
```

### 12.4 Confidence Score

```
base = 50
gtfs_validated ? +30 : 0
has_geometry ? +10 : 0
fallback_used ? -20 : 0
- min(transfers × 5, 20)
segment_count >= 6 ? -5 : segment_count <= 1 ? +5 : 0
clamped to [10, 100]
```

### 12.5 API Integration

- `POST /api/routes/plan` accepts optional `preferences.preference` field
- Response includes per-route: `confidence_score`, `reliability_score`, `recommendation_reason`, `journey_type`, `preference_weights`

---

## 13. API Layer

### 13.1 routes.py — Route Endpoints

**Path**: `backend/api/routes.py` (748 lines)

| Endpoint | Method | Engine | Description |
|----------|--------|--------|-------------|
| `/api/routes/plan` | POST | **V3 (RAPTOR)** | Primary route planning (RoutingService → RAPTOR) |
| `/api/routes/plan-v2` | POST | **V3** | Alias for `/plan` |
| `/api/routes/plan-legacy` | POST | V1 | Legacy segment-based route planning |
| `/api/routes/journeys` | POST | V2 | Legacy journey builder (plan_all_journeys) |
| `/api/routes/all-segments` | GET | V1 | Complete recursive segment tree |
| `/api/routes/segment-step` | GET | V1 | Single segment step |
| `/api/routes/mini-path-options` | GET | V1 | Simplified path options |
| `/api/routes/metro-stations` | GET | Shared | Metro station list |
| `/api/routes/bus-stops` | GET | Shared | Bus stop search/lookup |
| `/api/routes/kia-routes` | GET | Shared | KIA bus routes |
| `/api/routes/transit-fares` | GET | Shared | Fare slab data |
| `/api/routes/live-prices` | GET | LLM | LLM-estimated ride prices |
| `/api/routes/news` | GET | LLM | Transit news |
| `/api/routes/traffic-overlay` | GET | Shared | Traffic congestion overlay |
| `/api/routing-stats` | GET | Shared | Engine stats (cache hit ratio, request count) |
| `/api/routing-cache-invalidate` | POST | Shared | Clear all route caches |
| `/health` | GET | — | Health check |
| `/` | GET | — | App info + data counts |

### 13.2 search.py — Search Endpoints

**Path**: `backend/api/search.py` (83 lines)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/search/places` | GET | Search places by query |
| `/api/search/nearby` | GET | Nearby places by type |
| `/api/search/suggestions` | GET | Auto-complete suggestions |
| `/api/search/verify-place` | GET | Place verification (LLM) |
| `/api/search/ai-chat` | GET | AI chat for transit queries |
| `/api/search/enrich-place` | POST | Place data enrichment |
| `/api/search/ride-prices` | GET | Ride price estimation |
| `/api/search/current-events` | GET | Current events in location |

### 13.3 journey.py — Legacy Journey Endpoints

**Path**: `backend/api/journey.py` (204 lines)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/journey/nearby-stops` | POST | Find nearby stops with walking info |
| `/api/journey/buses-at-stop` | POST | Find buses at a specific stop |
| `/api/journey/complete-journey` | POST | Build full journey from bus selection |
| `/api/journey/plan-all` | POST | Plan all journeys (legacy V2) |

### 13.4 V3 POST /api/routes/plan Response

```json
{
  "status": "success",
  "routes": [{
    "strategy": "Recommended",
    "segments": [{
      "type": "walk",
      "from_name": "MG Road", "to_name": "Cubbon Park",
      "from_lat": 12.971, "from_lng": 77.594,
      "to_lat": 12.975, "to_lng": 77.601,
      "distance_km": 1.083, "duration_minutes": 13.0, "fare": 0,
      "departure_time": "02:52", "arrival_time": "03:05",
      "polyline": [[lat,lng], ...],
      "route_number": null,
      "instructions": "Walk 1083m to Cubbon Park"
    }, {
      "type": "bus",
      "from_name": "Cubbon Park", "to_name": "koramangala bus station",
      "distance_km": 5.37, "duration_minutes": 21.5, "fare": 18,
      "route_number": "144 KRMTTMC-KPWD-VNR-VSD-KBS",
      "boarding_stop": "Cubbon Park", "alighting_stop": "koramangala bus station"
    }],
    "summary": {
      "total_fare": 18, "total_duration_minutes": 55,
      "total_distance_km": 8.19, "total_walking_km": 2.82, "transfers": 0
    },
    "scores": {
      "overall": 43.5, "time_efficiency": 17.5,
      "cost_efficiency": 91.0, "walking_preference": 48.4, "transfer_comfort": 100.0
    }
  }]
}
```

---

## 14. Frontend Architecture

### 14.1 Component Tree

```
App.tsx (Root) — mode routing, user location, nav tabs
├── MainPage.tsx (Orchestrator) — state management, panel visibility
│   ├── SearchPanel.tsx         # Location search with suggestions + nearby mode
│   ├── AToBPanel.tsx           # A→B input (source/dest, swap, preferences, current location)
│   ├── RouteTimeline.tsx       # V3 route results: JourneyCards + JourneyDetails
│   │   ├── JourneyCard.tsx     # Reusable summary card (React.memo)
│   │   └── JourneyDetails.tsx  # Full journey detail with timeline + scores (React.memo)
│   ├── MapView.tsx             # Leaflet map (mode-colored polylines, markers, GPS) (React.memo)
│   ├── SegmentPanel.tsx        # V1 legacy multi-column segment UI
│   ├── DiscoveryPanel.tsx      # AI place discovery (images, reviews, hotels)
│   ├── TripPanel.tsx           # Trip planning (placeholder)
│   ├── ErrorDisplay.tsx        # Reusable error/empty states
│   └── NewsOverlay.tsx         # Transit news overlay
```

### 14.2 RouteTimeline.tsx (V3 Primary)

- Fetches routes via `planRoute()` → `POST /api/routes/plan`
- Horizontal scrollable `JourneyCard`s (replacing old strategy tabs)
- Selected `JourneyDetails` panel
- Loading/error/empty states using `ErrorDisplay`
- Card `scrollIntoView` on selection
- `useCallback` for stable `onSelect` (unblocks memoization)

### 14.3 JourneyCard.tsx (New)

- Reusable journey summary card
- Strategy name, total fare, arrival time, mode icons
- Duration, transfers, walking distance badges
- Confidence score with color coding (>80 green, <40 red)
- Selected indicator with checkmark
- `React.memo` — prevents N-1 cards re-rendering on selection change

### 14.4 JourneyDetails.tsx (New)

- Full journey detail view
- Arrival summary bar
- Route stats: fare, time, distance, walk, transfers
- Segment timeline with mode-colored dots
- Board/alight stop info, intermediate stops
- Walk/transfer instructions
- Score badges: time, cost, walk, comfort (color coded)
- Overall score display
- "Start Journey" / "Next Segment" buttons
- `React.memo` + extracted `ScoreBadge` for minimal re-renders

### 14.5 MapView.tsx

- Renders V3 route segments as mode-colored polylines
  - Walk = green dashed, Bus = blue, Metro = purple, Train = orange
- Click-to-center: clicking a segment flies map to its midpoint
- Segment hover effect (thicker on mouseover)
- Interactive stop markers at all segment endpoints (popup with name, type, route, coordinates)
- Backward compatible with V1 routeGeometry
- Traffic overlay, place markers, news markers, live GPS tracking
- `React.memo` — stops Leaflet re-render on every parent state change

### 14.6 MainPage.tsx

- Simplified flow: `AToBPanel` emits `routesFound(response)` → `RouteTimeline` shows results
- `React.memo` + `useMemo` for `renderPanel` — prevents cascading re-renders
- Removed: V1 wizard state, engine toggle, segmentPanelOpen
- Tracking state preserved for "Start Journey" feature

### 14.7 ErrorDisplay.tsx (New)

Reusable error states with retry/close buttons:
- `no_routes`, `no_stops`, `unavailable`, `network`, `expired`, `error`

### 14.8 V1 SegmentPanel.tsx (Legacy)

- Progressive multi-column UI (legacy, kept for backward compat)
- Chain state management (pickedDestination, pickedReach, pickedTransit, builtPath)

### 14.9 Types (types/index.ts)

Key interfaces: `RouteV2`, `RouteV2Segment`, `RouteV2Summary`, `RouteV2Scores`, `RoutePlanV2Response`, `PlaceResult`, `SegmentStepOption`, `TransitOption`, `AllSegmentsResponse`, `MapRouteGeometry`.

### 14.10 API Client (services/api.ts)

Functions: `searchPlaces()`, `planRoute()` (primary), `getSuggestions()`, `getNearbyPlaces()`, `verifyPlace()`, `enrichPlace()`, `getRidePrices()`, `getAllSegments()`, `getTravelNews()`, `getCurrentEvents()`.

---

## 15. WayFinder UI Prototypes

**Directory**: `stitch_omnipath_ai_navigation/`

10 standalone HTML/CSS UI prototypes implementing the "WayFinder" brand — a sophisticated digital concierge for urban transit.

### 15.1 Component Overview

| # | Component | Purpose |
|---|-----------|---------|
| 1 | `wayfinder_navigation_system/DESIGN.md` | Master design spec: colors, typography, spacing, glassmorphism |
| 2 | `wayfinder_search_map/code.html` | Map exploration with AI-verified POI markers |
| 3 | `wayfinder_dynamic_search_map/code.html` | Enhanced map with live transit alerts |
| 4 | `wayfinder_a_to_b_planner/code.html` | Point-to-point routing (single route display) |
| 5 | `wayfinder_advanced_a_to_b_planner/code.html` | Enhanced routing with AI tips, crowding data |
| 6 | `wayfinder_segment_selection/code.html` | Per-segment transit mode selection |
| 7 | `wayfinder_discovery_results/code.html` | AI-curated place recommendations |
| 8 | `wayfinder_trip_planner/code.html` | Multi-day trip dashboard |
| 9 | `wayfinder_trip_itinerary/code.html` | Day-by-day itinerary timeline |
| 10 | `wayfinder_itinerary_navigation_trigger/code.html` | Navigation trigger from itinerary |

### 15.2 Design System

**Brand**: "Authoritative yet helpful" digital concierge  
**Style**: Modern Corporate with Glassmorphism  
**Colors**: Deep Transit Blue (#000666), Map Green, Alert Red, Electric Blue (#0066FF)  
**Typography**: Inter font family  
**Layout**: Fluid 4px grid, Desktop=360px right panel, Mobile=bottom sheet  
**Elevation**: 3 z-index levels with ambient shadows  
**Key component**: Reliability Badges (0-100 score, >80 green, <40 red)

### 15.3 User Flow

1. **Search Map** → Explore, find AI-verified POIs with reliability scores
2. **A-to-B Planner** → Enter origin/dest, view multi-modal route with timeline
3. **Segment Selection** → Choose transit mode per segment
4. **Trip Planner** → Manage multi-day trips
5. **Trip Itinerary** → Day-by-day timeline with stops, transit, budget
6. **Navigation Trigger** → Start turn-by-turn navigation to a stop

---

## 16. n8n Workflow Automation

**Location**: `workflows/` (7 JSON workflow definitions)

All workflows use OpenRouter with model `openai/gpt-4o-mini`.

| Workflow | Webhook | Pipeline | Purpose |
|----------|---------|----------|---------|
| `place_reviews.json` | POST /place-reviews | DDG Search → OpenRouter → Response | Extract 3-5 review snippets with ratings, reliability_score |
| `ride_price_estimation.json` | POST /ride-prices | OpenRouter → Response | Estimate Uber/Ola/Rapido prices in Bengaluru |
| `hotel_price_check.json` | POST /hotel-prices | OpenRouter → Response | Hotel price range & review score |
| `weather_traffic_check.json` | POST /weather-traffic | Open-Meteo API → OpenRouter → Response | Real weather + travel impact analysis |
| `place_verification.json` | POST /verify-place | OpenRouter → Response | Place reliability_score (0-1), rating, review summary |
| `test_wf.json` | POST /test | (empty) | Skeleton/test |
| `test_format.json` | — | — | Format test |

---

## 17. ML Components

**Location**: `ml/` directory

| File | Purpose |
|------|---------|
| `topsis.py` | TOPSIS multi-criteria decision-making (used in V1 route scoring) |
| `data_preprocessor.py` | Data preprocessing utilities for transit data |
| `astar.py` | A* pathfinding algorithm (alternative to Dijkstra in V2) |

---

## 18. LLM / AI Agent Integration

### 18.1 Direct LLM Agent

**File**: `backend/agents/llm_agent.py`

- `get_live_prices(source, dest, mode)`: Ride price estimation
- `get_weather_impact()`: Weather-based travel impact
- `get_travel_recs(source, dest, group, budget)`: Travel recommendations
- `get_travel_news(source, dest)`: Transit news
- `get_current_events(location)`: Current events
- `chat_response(message, context)`: Conversational AI

### 18.2 LangChain Agents

**Directory**: `backend/agents/langchain/`

| Agent | Purpose |
|-------|---------|
| `orchestrator.py` | Multi-agent orchestration |
| `pricing_agent.py` | Ride price estimation |
| `review_agent.py` | Place review analysis |
| `place_verifier.py` | Place reliability verification |
| `route_advisor.py` | Route recommendations |
| `tools.py` | Custom LangChain tools |
| `base.py` | Base agent configuration |

### 18.3 Provider Configuration

```env
LLM_PROVIDER=openrouter  # or "gemini"
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_MODEL=openai/gpt-4o-mini
```

Fallback chain: OpenAI GPT-4o-mini → GPT-3.5-turbo → Claude 3 Haiku → Llama 3 8B → Mistral 7B → Gemini 1.5 Flash

---

## 19. Data Sources & Coverage

| Data Source | Type | Coverage | Update |
|-------------|------|----------|--------|
| BMTC GTFS (stops.txt) | GTFS ZIP | 9,783 stops | Static |
| BMTC GTFS (stop_times.txt) | GTFS ZIP | 1.5M rows (100K loaded) | Static |
| BMTC GTFS (shapes.txt) | GTFS ZIP | 7,915 shapes | Static |
| BMTC GTFS (routes.txt) | GTFS ZIP | 4,359 routes | Static |
| BMTC Stop Master CSV | CSV | ~2,972 stops (name, coords, route list) | Static |
| Namma Metro Network | CSV | ~51 stations (Purple + Green lines) | Static |
| Karnataka Railway Stations | JSON | ~50 stations | Static |
| KIA Vayu Vajra Routes | JSON | ~30 routes with fares | Static |
| Transit Fares | JSON | BMTC Ordinary/AC + Metro slabs | Static |
| Bangalore Ward Data | CSV | 2018 quarterly aggregates | Historical |
| Traffic Logs | CSV | Speed/volume time series | Historical |
| Ride Data | CSV | Historical ride-hailing data | Historical |

---

## 20. Deployment

### 20.1 Docker Compose

**File**: `docker-compose.yml`

```yaml
services:
  backend:
    build: Dockerfile.backend
    ports: ["8000:8000"]
    volumes:
      - ./data_cache:/app/data_cache
      - ./.env:/app/.env
  frontend:
    build: Dockerfile.frontend
    ports: ["3000:3000"]
    depends_on: [backend]
```

### 20.2 Dockerfile.backend

- Base: `python:3.12-slim`
- Installs requirements.txt
- Runs: `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
- ⚠️ No `.dockerignore`, no health check, runs as root

### 20.3 Dockerfile.frontend

- Base: `node:20-alpine`
- Runs: `npx vite --port 3000 --host` (dev server, not production)
- ⚠️ Dev server only — not production-ready

### 20.4 Render.com

**File**: `render.yaml`

Two services:
1. `voyager-backend` — Python 3.12, `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
2. `voyager-frontend` — Static site, builds from `frontend/`, publishes `frontend/dist/`

⚠️ No environment variables configured in YAML (must be set manually in dashboard)

### 20.5 Local Development

```powershell
# PowerShell (start.ps1)
python -m uvicorn backend.main:app --reload --port 8000   # Terminal 1
npx vite --port 3000 --host                                 # Terminal 2
# Frontend: http://localhost:3000
# Backend:  http://localhost:8000
# Docs:     http://localhost:8000/docs
```

---

## 21. Performance

### 21.1 Current Benchmarks

| Metric | V1 (Legacy) | V2 (Fallback) | V3 (Current) |
|--------|-------------|--------------|--------------|
| GTFS Loading | ~41s (sync) | ~41s (sync) | **~41s fresh / ~2s cached** |
| DB Init | ~1s | ~1s | ~1s |
| API Response (typical route) | ~10-30s | ~2-4s | **~100-500ms** |
| Memory after GTFS load | ~200MB | ~200MB | ~200MB |
| Routing per request | ~3-5s | ~200ms | **~100ms** (1× RAPTOR run) |
| OSRM Path (per request) | ~1-3s (15 concurrent) | Not used | **~4s batch** (parallel asyncio.gather) |
| LLM Call | ~3-5s (8s timeout) | ~3-5s (8s timeout) | ~3-5s (8s timeout) |

### 21.2 Phase 7 Optimizations (Applied)

| Optimization | Before | After | Improvement |
|-------------|--------|-------|-------------|
| GTFS loaded twice at startup | 82s | ~41s (single load) | 2× |
| `RaptorRouter.plan()` called twice per request | 2× routing time | Single call, reused | 2× |
| `StopIndex.find_nearby()` O(n) scan | ~5ms (5K stops) | **~0.5ms** (grid cells) | **10×** |
| Walking geometry HTTP calls sequential | ~24s (6×4s) | **~4s** (parallel batch) | **6×** |
| OSRM/GraphHopper client per call | New client per call | **Shared** httpx.AsyncClient | Connection pooling |
| Inner loop board_seq O(S) scan | ~0.5µs avg | **~0.05µs** dict lookup | **10×** |
| Backtrack stop_id→seq scan | ~0.5µs avg | **~0.05µs** dict lookup | **10×** |
| `_get_active_trips()` O(T) scan (23K trips) | ~25ms | **~0.01ms** cached set lookup | **2500×** |
| Shape length recomputation | Haversine per call | **Pre-warmed** length cache | Immediate |

### 17.3 Bottlenecks (Remaining)

1. GTFS loading: ~41s on first startup (mitigated by pickle cache → ~2s)
2. GTFS stop name matching: Fuzzy, misses many stops
3. Route diversity: Graph has limited bus route alternatives
4. Metro coverage: Purple/Green lines don't cover HSR Layout within 1.5km
5. LLM calls: 8s timeout even on failure
6. OSRM: Public server rate-limited, all walk paths are interpolated

---

## 22. Trip Planner Module (Phase 8)

A destination-and-itinerary planning system (third module after Search and A-to-B Route Builder). Answers *where to go, in what order, at what time, and within what budget* — reusing the existing segment engine for all inter-place transport.

### 22.1 Backend (`backend/app/trip/`)

| File | Purpose |
|------|---------|
| `models.py` | `TripPlanRequest`, `TripPlanResponse`, `Place`, `PlaceVisit`, `ItineraryDay`, `TransportSegment`, `BudgetBreakdown`, `TripSummary`, `StayRecommendation`, `EditAction` |
| `places_data.py` | Static dataset of 33 Bengaluru places with tags, ratings, coordinates, visit durations, crowd info |
| `places_discovery.py` | Ranking engine: `interest_match×0.35 + rating_normalized×0.25 + group_type_fit×0.20 + crowd_penalty×0.10 + uniqueness×0.10`. Category diversity cap (40%). Group type filters |
| `itinerary_builder.py` | Greedy k-means clustering for day allocation. Nearest-neighbor within-day ordering. Time-of-day constraints |
| `budget_engine.py` | Category budget allocation, overspend suggestions, surplus upgrades |
| `stay_recommender.py` | 8 candidate areas, picks nearest to place centroids |
| `trip_planner_service.py` | Orchestrator + edit operations (swap/remove/reorder) with downstream recalculation |

### 22.2 API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/trip/plan` | POST | Generate full trip plan |
| `/api/trip/edit` | POST | Edit existing plan (swap/remove/reorder) |
| `/api/trip/destination-suggestions` | GET | Destination ideas by climate/theme |

### 22.3 Frontend (`TripPlanner.tsx`)

7-step guided form: Destination → Duration → Group → Budget → Interests → Pace → Summary. Editable step summary bar. Day-by-day itinerary view with place cards, transport segments, budget breakdown widget, stay recommendation, and trip summary. Replaces the old `TripPanel.tsx` placeholder.

### 22.4 Key Design Decisions

- Reuses A-to-B segment engine for inter-place transport (bus/walk fare estimation)
- No LLM dependency — static place data, algorithmic ranking, no fabricated data
- Group type directly influences filtering (family_with_kids excludes nightlife, seniors down-rank physically demanding)
- Budget overspend produces concrete suggestions (swap free alt, remove lowest)
- All edit operations trigger end-to-end recalculation of affected day + budget

---

## 23. Known Issues & Bugs

### 23.1 Critical / Blocking

| # | Issue | Impact | Status |
|---|-------|--------|--------|
| 1 | OSRM unreachable — all paths are interpolated (straight lines) | No road-following paths | Permanent (no local OSRM) |
| 2 | OpenRouter API key may not work | No LLM features functional | Unresolved |
| 3 | GraphHopper API key empty | Falls back to OSRM→interpolated | Unresolved |
| 4 | GTFS loading ~41s blocks server start on first run | Slow startup | Mitigated (pickle cache → ~2s) |

### 23.2 High Priority

| # | Issue | Impact |
|---|-------|--------|
| 5 | Only 1-3 unique routes for most OD pairs | Graph has limited bus route alternatives |
| 6 | Metro edges near 0 for HSR Layout routes | Purple/Green lines >1.5km away |
| 7 | GTFS stop name matching is fuzzy | Some stops don't resolve |
| 8 | Multi-transfer bus routes limited | RAPTOR supports transfers; limited by data |
| 9 | Bus route numbers show internal codes instead of human-readable names | CSV→GTFS route mapping needed |

### 23.3 Medium Priority

| # | Issue | Impact |
|---|-------|--------|
| 10 | Circular routing edge case in V2 (300m radius) | Can create loops |
| 11 | Empty bus path arrays for some stops | GTFS shape data gaps |
| 12 | Metro direction filter too aggressive | Skips valid metro routes |
| 13 | Historical data only, no real-time | No live bus tracking |
| 14 | Fare calculation is approximate | Not route-specific fares |
| 15 | Three parallel routing engines (V1/V2/V3) | Technical debt, 2× GTFS loaders exist |

### 23.4 Low Priority

| # | Issue |
|---|-------|
| 16 | Haversine duplicated in 6+ files |
| 17 | time_to_seconds duplicated in 8+ files |
| 18 | 30+ bare `except:` clauses across codebase |
| 19 | Over 40 `# type: ignore` in frontend |
| 20 | TypeScript strict mode disabled |
| 21 | No authentication on any API endpoint |
| 22 | API keys in git history |
| 23 | No PWA/offline mode |
| 24 | No multi-language support |
| 25 | Train data hardcoded (5 cities only) |
| 26 | Docker not production-ready (no health checks, no .dockerignore) |

---

## 24. Roadmap

### 24.1 Immediate (Critical)

- [ ] Fix OpenRouter API key / LLM integration
- [ ] Add GraphHopper API key for road-following walking paths
- [ ] Improve GTFS→CSV route name mapping for human-readable bus numbers
- [ ] Consolidate duplicate code (haversine, time_to_seconds, fare slabs)

### 24.2 Short Term (Next Sprint)

- [ ] Frontend integration with V3 recommendation engine (preference selector)
- [ ] Add AC Vajra + KIA buses to RAPTOR engine
- [ ] OSRM/GraphHopper path caching (persistent SQLite/JSON)
- [ ] Replace bare `except:` with specific exception handling
- [ ] GTFS shape-based bus geometry (currently interpolated for missed segments)
- [ ] Live bus tracking integration (if available)

### 24.3 Medium Term

- [ ] Multi-language support (Kannada, Hindi, Tamil)
- [ ] Progressive Web App (PWA) / offline mode
- [ ] User accounts & favorites
- [ ] Route sharing
- [ ] Traffic overlay for V3
- [ ] Voice navigation
- [ ] Accessibility features
- [ ] TypeScript strict mode + eliminate `any` types

### 19.4 Long Term

- [ ] Inter-city travel (Chennai, Hyderabad, Mumbai)
- [ ] Auto-rickshaw real-time tracking
- [ ] Carbon footprint per route
- [ ] Premium features
- [ ] Uber/Ola direct booking API integration
- [ ] ML-based bus arrival predictions
- [ ] Community features (ratings, reviews, safety reports)
- [ ] CI/CD pipeline with automated testing

---

## 25. Testing Guide

### 25.1 Test Suites (pytest)

| Test File | Tests | Coverage |
|-----------|-------|----------|
| `tests/test_routing.py` | 63 | RAPTOR algorithm, models, utils, walking connector, ranking |
| `tests/test_journey_builder.py` | 52 | Segment builder, geometry, fares, instructions, timeline |
| `tests/test_api_compatibility.py` | 23 | Response schema, caching, backward compat, error responses |
| `tests/test_recommendation.py` | 31 | Scoring, ranking, preferences, explanations, integration |
| `tests/test_performance.py` | 29 | Spatial grid, pre-indexed lookups, caches, benchmarks |
| `tests/test_gtfs.py` | — | GTFS data loading integration |
| **Total** | **~246** | All passing |

```bash
# Run all tests
$env:PYTHONPATH="."; python -m pytest tests/ -v

# Run specific test file
$env:PYTHONPATH="."; python -m pytest tests/test_routing.py -v

# Run with coverage
$env:PYTHONPATH="."; python -m pytest tests/ --cov=backend
```

### 25.2 Backend API Testing

```bash
# Start backend
cd VOYAGER-TRAVEL-V3
python -m uvicorn backend.main:app --reload --port 8000

# Test V3 RAPTOR route plan
curl -X POST "http://localhost:8000/api/routes/plan" \
  -H "Content-Type: application/json" \
  -d '{"source_lat":12.971,"source_lng":77.594,"dest_lat":12.934,"dest_lng":77.610}'

# Test V1 all-segments (legacy)
curl "http://localhost:8000/api/routes/all-segments?from_lat=13.101&from_lng=77.596&from_name=Yelahanka+5th+Phase&dest_lat=13.1575&dest_lng=77.5608&dest_name=Sai+Vidya"

# Test search
curl "http://localhost:8000/api/search/places?q=mg+road"

# Test routing stats
curl "http://localhost:8000/api/routing-stats"
```

### 25.3 Frontend Testing

```bash
cd frontend
npx vite --port 3000
# Open http://localhost:3000
# Flow: Search source → Search dest → View route timeline → Explore segments
```

### 25.4 Test Routes

| Route | V3 Status | Notes |
|-------|-----------|-------|
| MG Road → Koramangala | ✅ Works | RAPTOR finds bus routes |
| Yelahanka 5th Phase → Sai Vidya | ✅ Works | Walk → Bus → Walk |
| Yelahanka Old Town → MG Road | ✅ Works | Multiple bus options |
| Puttenahalli → Rajanukunte | 🟡 Partial | Generic fallback |
| Majestic → KR Market | 🟡 Partial | Metro coverage gap |
| Bengaluru → Mysuru | 🟡 Partial | Inter-city not in RAPTOR |

### 25.5 Python Test Script

```bash
python -c "
from backend.gtfs.gtfs_engine import gtfs_index
from backend.routing.raptor_router import RaptorRouter
if gtfs_index.is_loaded():
    router = RaptorRouter(gtfs_index)
    result = router.plan(12.971, 77.594, 12.934, 77.610)
    for j in result.journeys[:3]:
        print(f'{j.strategy}: {j.total_duration_minutes}min, ₹{j.total_fare}')
"
```

---

## 26. Environment Setup

### 26.1 Prerequisites

- Python 3.12+
- Node.js 18+
- npm

### 26.2 Installation

```bash
cd VOYAGER-TRAVEL-V3
python -m venv venv
.\venv\Scripts\Activate  # Windows
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

### 26.3 Configuration

Create `backend/.env`:

```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=openai/gpt-4o-mini
GRAPHHOPPER_API_KEY=your-key-here   # optional, for walking paths
DEBUG=false
ALLOWED_ORIGINS=http://localhost:3000
ROUTING_ENGINE=raptor               # raptor | legacy | auto
```

Key config variables (see `backend/core/config.py`):

| Variable | Default | Description |
|----------|---------|-------------|
| `ROUTING_ENGINE` | `raptor` | Primary routing engine |
| `ROUTING_CACHE_TTL_SECONDS` | `600` | Route result cache TTL (10 min) |
| `ROUTING_CACHE_MAX_SIZE` | `500` | Max cached entries (LRU) |
| `DEBUG` | `false` | Enable debug mode |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | CORS origins (comma-separated) |
| `OSRM_BASE_URL` | `https://router.project-osrm.org` | Walking path API |

### 26.4 Running

```powershell
# Start both services (PowerShell)
.\start.ps1

# Or manually:
python -m uvicorn backend.main:app --reload --port 8000   # Terminal 1
cd frontend && npx vite --port 3000                        # Terminal 2

# Open:
#   Frontend: http://localhost:3000
#   API docs: http://localhost:8000/docs
#   Health:   http://localhost:8000/health
```

---

## 27. Production Readiness (Phase 9)

### 27.1 Cleanup Completed

- Removed dead file: `backend/engine/journey_planner.py` (482 lines, never used)
- Removed unused imports across 7 files
- Removed 4 dead exports from frontend `helpers.ts`
- Moved misplaced `import asyncio` in `perf_logger.py` and `geocoding.py`

### 27.2 Security Fixes

| Fix | Before | After |
|-----|--------|-------|
| **DEBUG** default | `True` | **`False`** |
| **CORS** origins | `["*"]` (wildcard) | **`ALLOWED_ORIGINS`** env var (default `http://localhost:3000`) |
| **Fake review generation** | LLM fallback fabricated fake user reviews with fake names/dates | **Removed** from `geocoding.py` |

### 27.3 Production Readiness Score: 7/10

| Category | Score | Notes |
|----------|-------|-------|
| Testing | 7/10 | Good unit coverage (~246 tests), no E2E, no CI |
| Security | 5/10 | CORS fixed, API keys in git history, no auth, 30+ bare excepts |
| Documentation | 6/10 | AGENTS.md + PROJECT_DOCUMENTATION.md thorough, no API spec doc |
| Deployment | 5/10 | Docker exists, no health checks, no .dockerignore, no CI/CD |
| Code Quality | 6/10 | Clean V3 core, legacy duplication, 30+ bare excepts |
| Performance | 8/10 | Pre-indexed lookups, spatial grid, parallel geometry, cache warming |

### 27.4 Remaining Technical Debt

1. Three parallel routing engines (RAPTOR active, V2 graph fallback, V1 transit_service)
2. Two GTFS loaders (legacy `gtfs_service.py` and new `gtfs/gtfs_loader.py`)
3. Haversine duplicated in 6+ files
4. Fare slab data duplicated in `raptor_router.py` and `fare_calculator.py`
5. `time_to_seconds` duplicated in 8+ files
6. 30+ bare `except:` clauses across the codebase
7. 40+ `# type: ignore` in frontend; TypeScript strict mode disabled
8. Thread-unsafe module-level globals in `transit_graph.py`
9. No authentication on any API endpoint
10. API keys in git history

---

## 28. Appendix: API Reference

(Content organized by section above. See Sections 13 for full API endpoint reference.)

## 29. Appendix: Data Structures

### 29.1 V3 Route Response (current)

```json
{
  "status": "success",
  "routes": [{
    "strategy": "Recommended",
    "segments": [
      {"type": "walk", "from_name": "...", "to_name": "...", "distance_km": 0.25, "duration_minutes": 3, "fare": 0, "polyline": [...], "instructions": "Walk 250 m to..."},
      {"type": "bus", "from_name": "...", "to_name": "...", "route_number": "401A", "fare": 12, "boarding_stop": "...", "alighting_stop": "...", "intermediate_stops": [...]},
      {"type": "walk", "from_name": "...", "to_name": "Destination", ...}
    ],
    "summary": {"total_fare": 12, "total_duration_minutes": 35, "total_distance_km": 6.0, "total_walking_km": 0.5, "transfers": 0},
    "scores": {"overall": 85.5, "time_efficiency": 72.0, "cost_efficiency": 91.0, "walking_preference": 95.0, "transfer_comfort": 100.0, "confidence_score": 85.0, "reliability_score": 80.0},
    "recommendation_reason": "Best all-round option — 35 min, ₹12, 0.5 km walk.",
    "journey_type": "Balanced"
  }],
  "total_alternatives": 3
}
```

### 24.2 GTFS Index Cache Structure (binary pickle)

The `gtfs_v2_full_index.pkl` file contains the fully built `GTFSIndex` with all pre-indexed lookups:
- `StopIndex`: stop_id → name, coords; spatial grid; fuzzy name map
- `TripIndex`: trip_id → ordered stop_times; pre-indexed `_seq_by_stop` + `_stop_by_seq`
- `TripByStopIndex`: stop_id → sorted departures
- `RouteIndex`: route_id → short name, type
- `ShapeIndex`: shape_id → polyline; pre-warmed `_length_cache`
- `CalendarIndex`: service_id → active dates + exceptions
- `TransferIndex`: (from_stop, to_stop) → min_transfer_time
- `FareIndex`: fare_id → price; fare_rule → route/zones

---

## End of Documentation

*This document reflects the current state of the VOYAGER project (V3 RAPTOR primary engine + V2 legacy fallback + V1 segment builder legacy + WayFinder prototypes + n8n workflows). Last updated July 26, 2026. Update as features change.*
