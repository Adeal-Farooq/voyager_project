from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.core.config import settings
from backend.core.database import db
from backend.api import search, routes, journey, trip_planner
 
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc"
)

import os
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search.router)
app.include_router(routes.router)
app.include_router(journey.router)
app.include_router(trip_planner.router)

@app.on_event("startup")
async def startup():
    import os
    test_time = os.environ.get("VOYAGER_TEST_TIME")
    if test_time:
        from backend.services.gtfs_service import set_test_time
        set_test_time(test_time)
        print(f"[MAIN] Test time override: {test_time}")

    db.initialize()

    from backend.gtfs.gtfs_engine import gtfs_index
    from backend.core.perf_logger import perf_logger as _perf
    _perf.start("gtfs_startup")
    if not gtfs_index.is_loaded():
        gtfs_index.load_and_build()
    elapsed = _perf.end("gtfs_startup")
    print(f"[MAIN] GTFS index loaded in {elapsed*1000:.0f}ms: {gtfs_index.is_loaded()}")
    print(f"[MAIN] Routing engine: {settings.ROUTING_ENGINE}")

    from backend.gtfs.trip_index import warm_service_trip_cache
    warm_service_trip_cache(gtfs_index.trip)
    from backend.gtfs.shape_index import warm_shape_length_cache
    warm_shape_length_cache(gtfs_index.shape)

    from backend.services.transit_service import _ensure_gtfs as warm_legacy_gtfs
    warm_legacy_gtfs()
    print("[MAIN] Legacy GTFS loaded")

    print("[MAIN] Cache warming complete")

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "data": {
            "metro_stations": len(db.metro_stations),
            "bus_stops": len(db.bus_stops),
            "kia_routes": len(db.kia_routes),
        }
    }

@app.get("/health")
async def health():
    return {"status": "healthy", "database_initialized": db._initialized}


@app.get("/api/routing-stats")
async def routing_stats():
    try:
        from backend.api.routes import get_routing_service
        svc = get_routing_service()
        return {"status": "ok", "stats": svc.get_stats(), "engine": settings.ROUTING_ENGINE}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/routing-cache-invalidate")
async def routing_cache_invalidate():
    try:
        from backend.api.routes import get_routing_service
        svc = get_routing_service()
        svc.invalidate_cache()
        return {"status": "ok", "message": "Cache invalidated"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


    #push check
