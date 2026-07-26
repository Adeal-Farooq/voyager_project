# VOYAGER — Complete Project Documentation

> **Bengaluru Multi-Modal Transit App**  
> Covers: Architecture (V1 & V2), Code Structure, Data Flow, WayFinder UI, n8n Workflows, ML, Deployment, Issues & Roadmap  
> Last Updated: July 25, 2026

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [Directory Structure](#3-directory-structure)
4. [Backend Core](#4-backend-core)
5. [Database Layer](#5-database-layer)
6. [V1 Segment Builder System (Legacy)](#6-v1-segment-builder-system-legacy)
7. [V2 Graph-Based Routing Engine](#7-v2-graph-based-routing-engine)
8. [API Layer](#8-api-layer)
9. [Frontend Architecture](#9-frontend-architecture)
10. [WayFinder UI Prototypes](#10-wayfinder-ui-prototypes)
11. [n8n Workflow Automation](#11-n8n-workflow-automation)
12. [ML Components](#12-ml-components)
13. [LLM / AI Agent Integration](#13-llm--ai-agent-integration)
14. [Data Sources & Coverage](#14-data-sources--coverage)
15. [Deployment](#15-deployment)
16. [Performance](#16-performance)
17. [Known Issues & Bugs](#17-known-issues--bugs)
18. [Roadmap](#18-roadmap)
19. [Testing Guide](#19-testing-guide)
20. [Environment Setup](#20-environment-setup)
21. [Appendix: API Reference](#21-appendix-api-reference)
22. [Appendix: Data Structures](#22-appendix-data-structures)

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
| **V1 (Legacy)** | Segment Builder (`transit_service.py`) | Functional, deprecated | ~10-30s |
| **V2 (Current)** | Graph Routing (`engine/transit_graph.py`) | Primary engine | ~2-4s |

The frontend uses V2 by default. V1 endpoints remain available for backward compatibility.

### 1.3 Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI, Uvicorn |
| Frontend | React 18, TypeScript, Vite 5 |
| Mapping | Leaflet (react-leaflet) |
| Styling | CSS (no framework), Tailwind (WayFinder prototypes) |
| Routing (V1) | Segment builder via transit_service.py |
| Routing (V2) | Dijkstra on weighted directed graph (engine/) |
| Transit Data | BMTC GTFS (ZIP), CSV stop master, JSON fares |
| AI/LLM | OpenRouter (GPT-4o-mini / Llama 3.1 8B), LangChain agents |
| Automation | n8n workflows (7 webhooks) |
| Async | Python asyncio, httpx |
| Caching | Pickle (GTFS), in-memory dict (OSRM paths, traffic) |

---

## 2. System Architecture

### 2.1 High-Level Flow (V2 — Current)

```
User Browser (React)                     FastAPI Server (Python)
┌─────────────────────┐                ┌──────────────────────────────┐
│  App.tsx            │  HTTP /api/*   │  main.py                     │
│  ├── SearchPanel    │ ◄────────────► │  ├── api/search.py           │
│  ├── AToBPanel      │                │  ├── api/routes.py           │
│  ├── RouteTimeline  │                │  │   └── POST /api/routes/plan (V2)
│  ├── MapView        │                │  └── GET /api/routes/all-segments (V1)
│  └── TripPanel      │                │                              │
└─────────────────────┘                │  engine/ (V2)                │
                                        │  ├── transit_graph.py       │
                                        │  ├── graph_router.py        │
                                        │  ├── gtfs_validator.py      │
                                        │  └── route_integration.py   │
                                        │                              │
                                        │  services/ (V1 + shared)    │
                                        │  ├── transit_service.py     │
                                        │  ├── gtfs_service.py        │
                                        │  ├── geocoding.py           │
                                        │  └── images.py              │
                                        │                              │
                                        │  agents/                     │
                                        │  ├── llm_agent.py           │
                                        │  └── langchain/             │
                                        │      ├── orchestrator.py    │
                                        │      ├── pricing_agent.py   │
                                        │      ├── review_agent.py    │
                                        │      ├── place_verifier.py  │
                                        │      └── route_advisor.py   │
                                        │                              │
                                        │  core/                       │
                                        │  ├── database.py            │
                                        │  ├── config.py              │
                                        │  └── spatial_index.py       │
                                        │                              │
                                        │  n8n Workflows (ext.)       │
                                        │  └── webhook → LLM → response│
                                        └──────────────────────────────┘
```

### 2.2 V2 Route Planning Flow

```
1. Frontend POST /api/routes/plan {source_lat, source_lng, dest_lat, dest_lng}
2. routes.py plan_route():
   a. Find nearest named stops to source/dest via db.find_nearby_bus_stops/metro
   b. Call graph_router.plan(source, dest, source_name, dest_name)
      i.   Create TransitGraph instance
      ii.  build(): Build weighted directed graph
           - Source→walk→nearby bus stops & metro stations (0.8km)
           - Dest-side stops→walk→dest (1.5km)
           - Walk transfer edges between nearby stops
           - _add_bus_edges(): GTFS routes filtered by dest progress
           - _add_metro_edges(): Metro line paths
      iii. Run Dijkstra 5x with different strategy weights:
           Recommended, Fastest, Cheapest, Least Walking, Least Transfers
      iv.  Deduplicate routes by (type, from_name, to_name)
      v.   Compute scores (cost_efficiency, time_efficiency, etc.)
      vi.  Return RoutePlanResponse with routes[], summaries, scores
3. Frontend renders RouteTimeline with strategy tabs
```

### 2.3 V1 Segment Builder Flow (Legacy)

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
│   ├── main.py                      # FastAPI app entry, CORS, startup, health
│   ├── __init__.py
│   ├── .env                         # API keys, provider selection
│   ├── requirements.txt
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py                # ALL route endpoints (V1 all-segments, V2 plan, traffic overlay, etc.)
│   │   └── search.py                # Search endpoints (places, nearby, suggestions, verify, enrich)
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── llm_agent.py             # Direct OpenRouter/Gemini LLM calls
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
│   │   ├── config.py                # Pydantic-settings from .env
│   │   ├── database.py              # TransitData singleton (bus stops, metro, rail, fares)
│   │   └── spatial_index.py         # Spatial indexing for stop queries
│   ├── data/                        # Static data files (optional, likely unused)
│   ├── engine/                      # V2 Graph-Based Routing Engine
│   │   ├── __init__.py
│   │   ├── transit_graph.py         # TransitGraph: weighted directed graph + Dijkstra
│   │   ├── graph_router.py          # GraphRouter: 5 strategy profiles, scoring
│   │   ├── gtfs_validator.py        # GtfsTripValidator: trip validation, departure lookup
│   │   └── route_integration.py     # plan_route() public API wrapper
│   ├── models/
│   │   ├── __init__.py
│   │   ├── transit.py               # ATobRequest, Waypoint models
│   │   └── route.py                 # RoutePlanResponse, RouteInfo models
│   └── services/
│       ├── __init__.py
│       ├── transit_service.py       # V1 segment builder + shared routing utilities
│       ├── gtfs_service.py          # GTFSLoader: BMTC GTFS data loading & querying
│       ├── geocoding.py             # Place search, nearby, suggestions, geocoding
│       └── images.py                # Place image fetching
│
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts              # Proxy /api → localhost:8000
│   ├── tsconfig.json
│   └── src/
│       ├── main.tsx                  # Entry point
│       ├── index.css                 # Global styles
│       ├── App.tsx                   # Root: mode routing (search|atob|trip), state management
│       ├── types/
│       │   └── index.ts             # TypeScript interfaces (Segment, TransitOption, Route, etc.)
│       ├── services/
│       │   └── api.ts               # API client (planRoute, planRouteV2, search, etc.)
│       ├── pages/
│       │   └── MainPage.tsx         # Orchestrator: map + panels + state
│       ├── components/
│       │   ├── SearchPanel.tsx      # Location search with suggestions
│       │   ├── AToBPanel.tsx        # A→B input form (source, dest, mode filters)
│       │   ├── RouteTimeline.tsx    # V2 route timeline (strategy tabs, segments, scores)
│       │   ├── SegmentPanel.tsx     # V1 legacy progressive multi-column UI
│       │   ├── MapView.tsx          # Leaflet map: routes, markers, traffic, live tracking
│       │   ├── DiscoveryPanel.tsx   # AI-powered place discovery panel
│       │   ├── TripPanel.tsx        # Trip planning panel
│       │   └── NewsOverlay.tsx      # Transit news overlay
│       └── utils/
│           └── helpers.ts           # Mode icons, labels, formatting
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
├── scripts/                          # Test & utility scripts
│   ├── test_full_search.py
│   ├── test_full_search2.py
│   ├── test_reviews.py
│   ├── test_reviews2.py
│   ├── test_route_api.py
│   ├── test_enrich.py
│   ├── test_images.py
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
│   ├── processed/gtfs_cache.pkl      # Pickled GTFS cache
│   ├── bangalore_ride_data.csv       # Historical ride data
│   ├── metro.csv / NammaMetro_Ridership_Dataset.csv / metro_per_hour_tickets_purchased.csv
│   ├── bangalore-wards-2018-*.csv    # Ward boundary data (historical)
│   ├── rides_data.csv               # Ride data for LLM pricing
│   └── traffic_logs.csv             # Traffic speed/volume logs
│
├── docs/
│   └── VOYAGER_COMPLETE_DOCUMENTATION.md  # Full V1-era documentation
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
├── AGENTS.md                        # Project summary for AI agents
├── ISSUES.md                        # Known issues
├── PROJECT_DOCUMENTATION.md         # THIS FILE
├── PROJECT_DETAILED_TILL_NOW.md     # Granular session-level V1 documentation
├── VOYAGER_COMPLETE_DOCUMENTATION.md # Complete V1 documentation
├── PROMPT.docx                      # Original prompt/requirements
├── requirements.txt                 # Python dependencies
├── New Text Document.txt           # Notes
├── stderr.log / stdout.log         # Server logs
└── .gitignore
```

---

## 4. Backend Core

### 4.1 main.py

**Path**: `backend/main.py` (56 lines)

```python
from fastapi import FastAPI
from backend.core.config import settings
from backend.core.database import db
from backend.api import search, routes

app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)
app.include_router(search.router)
app.include_router(routes.router)

@app.on_event("startup")
async def startup():
    db.initialize()
    from backend.services.transit_service import _ensure_gtfs
    _ensure_gtfs()  # Preload GTFS (~40s)
```

Key responsibilities:
- Create FastAPI app with CORS (wildcard for dev)
- Mount search + routes API routers
- Initialize DB and preload GTFS on startup
- Optional `VOYAGER_TEST_TIME` env var for time-based testing
- `/health` + `/` root endpoints

### 4.2 config.py

**Path**: `backend/core/config.py`

Pydantic-settings reading `.env`:

```python
class Settings(BaseSettings):
    APP_NAME: str = "VOYAGER API"
    APP_VERSION: str = "2.0.0"
    LLM_PROVIDER: str = "openrouter"
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "openai/gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    DATA_CACHE_DIR: str = "data_cache"
    N8N_WEBHOOK_URL: str = "http://localhost:5678/webhook"
    DEBUG: bool = False
    PETROL_AVG_MILEAGE: float = 15.0
    FUEL_PRICE_PER_LITER: float = 102.0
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

---

## 8. API Layer

### 8.1 routes.py — Route Endpoints

**Path**: `backend/api/routes.py` (729 lines)

| Endpoint | Method | Engine | Description |
|----------|--------|--------|-------------|
| `/api/routes/plan` | POST | V2 | Graph-based route plan with 5 strategies |
| `/api/routes/plan-v2` | POST | V2 | Alias for /plan |
| `/api/routes/plan-legacy` | POST | V1 | Legacy segment-based route planning |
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

### 8.2 search.py — Search Endpoints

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

### 8.3 V2 POST /api/routes/plan Response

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

## 9. Frontend Architecture

### 9.1 Component Tree

```
App.tsx (Root)
├── MainPage.tsx (Orchestrator)
│   ├── SearchPanel.tsx         # Location search (source/dest input)
│   ├── AToBPanel.tsx           # A→B route input + mode filters
│   ├── RouteTimeline.tsx       # V2 route results (strategy tabs, segments, scores)
│   ├── SegmentPanel.tsx        # V1 legacy multi-column segment UI
│   ├── MapView.tsx             # Leaflet map (routes, markers, traffic, GPS)
│   ├── DiscoveryPanel.tsx      # AI place discovery
│   ├── TripPanel.tsx           # Trip planning
│   └── NewsOverlay.tsx         # Transit news overlay
```

### 9.2 RouteTimeline.tsx (V2 Primary)

- Strategy tabs: Recommended, Fastest, Cheapest, Least Walking, Least Transfers
- Per-segment display: mode icon, route number, from→to, departure/arrival times
- Duration/distance/fare badges per segment
- Expandable segment details (polyline, board/alight stops)
- Hover/click highlights segment on map
- Score badges: time, cost, walk, comfort with color coding
- Overall score display

### 9.3 MapView.tsx

- Renders V2 route segments as mode-colored polylines
  - Walk = green dashed, Bus = blue, Metro = purple, Train = orange
- Highlighted segment: thicker weight, full opacity
- Circle markers at segment endpoints with popup info
- Backward compatible with V1 routeGeometry
- Traffic overlay, place markers, news markers, live GPS tracking

### 9.4 MainPage.tsx

- Single source of truth: RouteTimeline drives all state
- Engine toggle removed — always uses V2 graph engine
- `routesPanelOpen` + `segmentPanelOpen` control timeline visibility
- Clean separation: AToBPanel triggers planning, RouteTimeline shows results, MapView renders

### 9.5 V1 SegmentPanel.tsx (Legacy)

- Progressive multi-column UI
- Columns grow from 1→N as user makes selections
- Each column = 320px, horizontally scrollable
- Chain state management (pickedDestination, pickedReach, pickedTransit, builtPath)

### 9.6 Types (types/index.ts)

Key interfaces: `Segment`, `DirectOption`, `ReachOption`, `TransitOption`, `Destination`, `RoutePlanResponse`, `RouteInfo`, `RouteSegment`, `ScoreSummary`, `PlaceResult`, `AppMode`.

### 9.7 API Client (services/api.ts)

Functions: `searchPlaces()`, `planRouteV2()`, `planRoute()`, `getSuggestions()`, `getNearbyPlaces()`, `verifyPlace()`, `enrichPlace()`, `getMetroStations()`, `getBusStops()`, `getTransitFares()`, `getLivePrices()`, `getRoutePlan()`, `getTrafficOverlay()`, `getTravelNews()`, `getCurrentEvents()`.

---

## 10. WayFinder UI Prototypes

**Directory**: `stitch_omnipath_ai_navigation/`

10 standalone HTML/CSS UI prototypes implementing the "WayFinder" brand — a sophisticated digital concierge for urban transit.

### 10.1 Component Overview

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

### 10.2 Design System

**Brand**: "Authoritative yet helpful" digital concierge  
**Style**: Modern Corporate with Glassmorphism  
**Colors**: Deep Transit Blue (#000666), Map Green, Alert Red, Electric Blue (#0066FF)  
**Typography**: Inter font family  
**Layout**: Fluid 4px grid, Desktop=360px right panel, Mobile=bottom sheet  
**Elevation**: 3 z-index levels with ambient shadows  
**Key component**: Reliability Badges (0-100 score, >80 green, <40 red)

### 10.3 User Flow

1. **Search Map** → Explore, find AI-verified POIs with reliability scores
2. **A-to-B Planner** → Enter origin/dest, view multi-modal route with timeline
3. **Segment Selection** → Choose transit mode per segment
4. **Trip Planner** → Manage multi-day trips
5. **Trip Itinerary** → Day-by-day timeline with stops, transit, budget
6. **Navigation Trigger** → Start turn-by-turn navigation to a stop

---

## 11. n8n Workflow Automation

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

## 12. ML Components

**Location**: `ml/` directory

| File | Purpose |
|------|---------|
| `topsis.py` | TOPSIS multi-criteria decision-making (used in V1 route scoring) |
| `data_preprocessor.py` | Data preprocessing utilities for transit data |
| `astar.py` | A* pathfinding algorithm (alternative to Dijkstra in V2) |

---

## 13. LLM / AI Agent Integration

### 13.1 Direct LLM Agent

**File**: `backend/agents/llm_agent.py`

- `get_live_prices(source, dest, mode)`: Ride price estimation
- `get_weather_impact()`: Weather-based travel impact
- `get_travel_recs(source, dest, group, budget)`: Travel recommendations
- `get_travel_news(source, dest)`: Transit news
- `get_current_events(location)`: Current events
- `chat_response(message, context)`: Conversational AI

### 13.2 LangChain Agents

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

### 13.3 Provider Configuration

```env
LLM_PROVIDER=openrouter  # or "gemini"
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_MODEL=openai/gpt-4o-mini
```

Fallback chain: OpenAI GPT-4o-mini → Llama 3.1 8B → Mistral 7B → Gemini

---

## 14. Data Sources & Coverage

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

## 15. Deployment

### 15.1 Docker Compose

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

### 15.2 Dockerfile.backend

- Base: `python:3.12-slim`
- Installs requirements.txt
- Runs: `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
- ⚠️ No `.dockerignore`, no health check, runs as root

### 15.3 Dockerfile.frontend

- Base: `node:20-alpine`
- Runs: `npx vite --port 3000 --host` (dev server, not production)
- ⚠️ Dev server only — not production-ready

### 15.4 Render.com

**File**: `render.yaml`

Two services:
1. `voyager-backend` — Python 3.12, `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
2. `voyager-frontend` — Static site, builds from `frontend/`, publishes `frontend/dist/`

⚠️ No environment variables configured in YAML (must be set manually in dashboard)

### 15.5 Local Development

```powershell
# PowerShell (start.ps1)
python -m uvicorn backend.main:app --reload --port 8000   # Terminal 1
npx vite --port 3000 --host                                 # Terminal 2
# Frontend: http://localhost:3000
# Backend:  http://localhost:8000
# Docs:     http://localhost:8000/docs
```

---

## 16. Performance

### 16.1 Current Benchmarks

| Metric | V1 (Legacy) | V2 (Current) |
|--------|-------------|--------------|
| GTFS Loading | ~41s (sync at startup) | ~41s (sync at startup) |
| DB Init | ~1s | ~1s |
| API Response (typical route) | ~10-30s | ~2-4s |
| Memory after GTFS load | ~200MB | ~200MB |
| OSRM Path (per request) | ~1-3s (15 concurrent) | Not used (GTFS shapes only) |
| LLM Call | ~3-5s (8s timeout) | ~3-5s (8s timeout) |

### 16.2 V2 Improvements Over V1

- Graph-based routing replaces recursive segment tree
- Dijkstra with 5 strategy profiles replaces manual segment building
- GTFS shape data replaces OSRM for bus paths
- Response time: 10-30s → 2-4s
- Cleaner API: single POST endpoint vs complex GET chain

### 16.3 Bottlenecks

1. GTFS loading: ~41s synchronous at server start
2. GTFS stop name matching: Fuzzy, misses many stops
3. Route diversity: Only 1 unique route for most OD pairs
4. Metro coverage: Purple/Green lines don't cover HSR Layout within 1.5km
5. LLM calls: 8s timeout even on failure
6. OSRM: Public server rate-limited, all paths are interpolated

---

## 17. Known Issues & Bugs

### 17.1 Critical / Blocking

| # | Issue | Impact | Status |
|---|-------|--------|--------|
| 1 | OSRM unreachable — all paths are interpolated (straight lines) | No road-following paths | Permanent (no local OSRM) |
| 2 | OpenRouter API key may not work | No LLM features functional | Unresolved |
| 3 | GraphHopper API key empty | Falls back to OSRM→interpolated | Unresolved |
| 4 | GTFS loading ~41s blocks server start | Slow startup | Mitigated (pickle cache) |

### 17.2 High Priority

| # | Issue | Impact |
|---|-------|--------|
| 5 | Only 1 unique route for most OD pairs | Graph has limited bus route alternatives |
| 6 | Metro edges near 0 for HSR Layout routes | Purple/Green lines >1.5km away |
| 7 | GTFS stop name matching is fuzzy | Some stops don't resolve |
| 8 | Multi-transfer bus routes limited | Single-bus-leg + walk only currently |
| 9 | Bus route numbers show internal codes instead of human-readable names | CSV→GTFS route mapping needed |

### 17.3 Medium Priority

| # | Issue | Impact |
|---|-------|--------|
| 10 | Circular routing still possible (300m radius too loose) | Can create loops |
| 11 | Empty bus path arrays for some stops | GTFS shape data gaps |
| 12 | Metro direction filter too aggressive | Skips valid metro routes |
| 13 | Final-mile options show for distant stops (>2km) | Unrealistic walk options |
| 14 | Historical data only, no real-time | No live bus tracking |
| 15 | Fare calculation is approximate | Not route-specific fares |

### 17.4 Low Priority

| # | Issue |
|---|-------|
| 16 | No AC bus option in segment UI |
| 17 | KIA buses not in segment UI |
| 18 | No KIA bus tracking / departure timings |
| 19 | No traffic overlay in V2 |
| 20 | No multi-language support |
| 21 | No PWA/offline mode |
| 22 | Map re-centers on every selection |
| 23 | CSS not fully responsive for mobile |
| 24 | No loading states per column |
| 25 | Train data hardcoded (5 cities only) |
| 26 | Metro interchange stations limited (Majestic, Yeshwanthpur, Baiyappanahalli only) |

---

## 18. Roadmap

### 18.1 Immediate (Critical)

- [ ] Fix OpenRouter API key / LLM integration
- [ ] Add GraphHopper API key for road-following paths
- [ ] Improve GTFS→CSV route name mapping for human-readable bus numbers
- [ ] Expand graph to support multi-transfer bus routes

### 18.2 Short Term (Next Sprint)

- [ ] Add AC Vajra buses to segment UI
- [ ] Add KIA buses to segment builder
- [ ] OSRM/GraphHopper path caching (persistent SQLite/JSON)
- [ ] Fix circular routing with tighter visited-check radius
- [ ] Ride-hailing filter for short distances (<2km)
- [ ] Better segment chaining UI (breadcrumbs, fix handleGoBack)

### 18.3 Medium Term

- [ ] Real-time bus tracking integration
- [ ] Multi-language support (Kannada, Hindi, Tamil)
- [ ] Progressive Web App (PWA)
- [ ] User accounts & favorites
- [ ] Route sharing
- [ ] Traffic overlay for V2
- [ ] Voice navigation
- [ ] Alternative routes (show 3-4 options)
- [ ] Accessibility features

### 18.4 Long Term

- [ ] Inter-city travel (Chennai, Hyderabad, Mumbai)
- [ ] Auto-rickshaw real-time tracking
- [ ] Carbon footprint per route
- [ ] Premium features
- [ ] Uber/Ola direct booking API
- [ ] ML-based bus arrival predictions
- [ ] Community features (ratings, reviews, safety reports)

---

## 19. Testing Guide

### 19.1 Backend Testing

```bash
# Start backend
cd VOYAGER-TRAVEL-V3
python -m uvicorn backend.main:app --reload --port 8000

# Test V2 route plan
curl -X POST "http://localhost:8000/api/routes/plan" \
  -H "Content-Type: application/json" \
  -d '{"source_lat":12.971,"source_lng":77.594,"dest_lat":12.934,"dest_lng":77.610}'

# Test V1 all-segments
curl "http://localhost:8000/api/routes/all-segments?from_lat=13.101&from_lng=77.596&from_name=Yelahanka+5th+Phase&dest_lat=13.1575&dest_lng=77.5608&dest_name=Sai+Vidya"

# Test search
curl "http://localhost:8000/api/search/places?q=mg+road"
```

### 19.2 Frontend Testing

```bash
cd frontend
npx vite --port 3000
# Open http://localhost:3000
# Flow: Search source → Search dest → View route timeline → Explore segments
```

### 19.3 Test Routes (Known Working)

| Route | V2 Status | Notes |
|-------|-----------|-------|
| MG Road → Koramangala | ✅ Works | Walk → Bus 144 → Walk |
| Yelahanka 5th Phase → Sai Vidya | ✅ Works | Walk → Bus 407-E → Walk |
| Yelahanka Old Town → MG Road | ✅ Works | 290-EB, 298 buses |
| Puttenahalli → Rajanukunte | 🟡 Partial | Generic bus fallback |
| Majestic → KR Market | 🟡 Partial | Metro too far from source |
| Bengaluru → Mysuru | 🟡 Partial | Train not in V2 graph |

### 19.4 Test Scripts

```bash
python -c "
from backend.engine.graph_router import graph_router
result = graph_router.plan(source_lat=12.971, source_lng=77.594,
                            dest_lat=12.934, dest_lng=77.610,
                            source_name='MG Road', dest_name='Koramangala')
for r in result.get('routes', []):
    print(f\"{r['strategy']}: {r['summary']['total_duration_minutes']}min, ₹{r['summary']['total_fare']}\")
"
```

---

## 20. Environment Setup

### 20.1 Prerequisites

- Python 3.12+
- Node.js 18+
- npm

### 20.2 Installation

```bash
cd VOYAGER-TRAVEL-V3
python -m venv venv
.\venv\Scripts\Activate  # Windows
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

### 20.3 Configuration

Create `.env` in `backend/`:

```env
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=openai/gpt-4o-mini
N8N_WEBHOOK_URL=http://localhost:5678/webhook
DEBUG=true
```

### 20.4 Running

```powershell
# Start both services
.\start.ps1

# Or manually:
python -m uvicorn backend.main:app --reload --port 8000   # Terminal 1
cd frontend && npx vite --port 3000                        # Terminal 2
```

---

## 21. Appendix: API Reference

### 21.1 POST /api/routes/plan (V2)

**Request**:
```json
{
  "source_lat": 12.971, "source_lng": 77.594,
  "dest_lat": 12.934, "dest_lng": 77.610,
  "budget": 500, "group_size": 1,
  "preferences": { "avoid_traffic": true }
}
```

**Response**: See [Section 8.3](#83-v2-post-apiroutesplan-response)

### 21.2 GET /api/routes/all-segments (V1)

**Parameters**: `from_lat`, `from_lng`, `from_name`, `dest_lat`, `dest_lng`, `dest_name`, `group_size`, `budget`, `max_depth`

### 21.3 GET /api/search/places

**Parameters**: `q` (required), `lat`, `lng` (optional)

### 21.4 GET /api/search/nearby

**Parameters**: `lat`, `lng`, `radius_km`, `place_type`

### 21.5 GET /api/routes/traffic-overlay

**Parameters**: `north`, `south`, `east`, `west`

**Response**: GeoJSON FeatureCollection with congestion-colored road segments + congestion level (peak/off)

---

## 22. Appendix: Data Structures

### 22.1 V2 Route Response

```json
{
  "status": "success",
  "routes": [{
    "strategy": "Recommended",
    "segments": [
      {"type": "walk", "from_name": "...", "to_name": "...", "distance_km": 1.08, "duration_minutes": 13, "fare": 0, "polyline": [[...]]},
      {"type": "bus", "from_name": "...", "to_name": "...", "route_number": "144...", "fare": 18, ...}
    ],
    "summary": {"total_fare": 18, "total_duration_minutes": 55, "total_distance_km": 8.19, "total_walking_km": 2.82, "transfers": 0},
    "scores": {"overall": 43.5, "time_efficiency": 17.5, "cost_efficiency": 91.0, "walking_preference": 48.4, "transfer_comfort": 100.0}
  }]
}
```

### 22.2 V1 Segment Structure

```json
{
  "segment_index": 0,
  "type": "source",
  "from": {"name": "Yelahanka 5th Phase", "lat": 13.101, "lng": 77.596},
  "direct_options": [{"mode": "cab", "label": "Uber Go / Ola Mini", "fare": 150, ...}],
  "destinations": [{
    "stop": {"name": "Yelahanka Old Town", "lat": 13.108, "lng": 77.595, "type": "bus"},
    "reach_options": [{"mode": "walk", "fare": 0, "duration_minutes": 8, "distance_km": 0.6, ...}],
    "transit_options": [{"mode": "bus_ordinary", "route_number": "407-E", "bus_times": [...], "next_segment_index": 1, "final_options": [...]}]
  }]
}
```

### 22.3 GTFS Cache Structure (pickle)

```python
{
    "_shapes": {"shape_1": [[12.97, 77.59], ...], ...},
    "_route_shapes": {"407-E": ["shape_1", "shape_3"], ...},
    "_stop_to_shapes": {"yelahanka old town": [("shape_1", 5), ...], ...},
    "_stops_by_name": {"yelahanka old town": (13.108, 77.595, "22640"), ...},
    "_stop_times": {"yelahanka old town": [("14:30:00", "407-E"), ...], ...},
    "_stops_by_name_inv": {"22640": "yelahanka old town", ...},
}
```

---

## End of Documentation

*This document reflects the current state of the VOYAGER project (V1 legacy + V2 graph engine + WayFinder prototypes + n8n workflows). Update as features change.*
