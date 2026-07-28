# VOYAGER — Known Issues & Problems

*Last Updated: July 26, 2026*

---

## Critical / Blocking

1. **OSRM unreachable** — `router.project-osrm.org` returns connection errors. All walking paths fall back to straight-line interpolation. No fix without a local OSRM instance or GraphHopper API key (`backend/core/config.py`).

2. **OpenRouter API key may not work** — No LLM features (live pricing, place verification, weather impact) are functional.

3. **GraphHopper API key empty** — Falls back to OSRM → interpolated. Walking geometry quality is poor.

4. **GTFS loading ~41s at startup** — Synchronous, blocks server start. Pickle cache mitigates on restarts (~2s), but first load is slow.

5. **Only 1-3 unique routes for most OD pairs** — RAPTOR finds limited bus route alternatives from BMTC GTFS data. The graph has limited route connectivity.

## High Priority

6. **No real-time data** — Bus times are static GTFS schedules, not live GPS tracking.

7. **Fare calculation is approximate** — Bus fares use slab-based distance formula (`backend/routing/raptor_router.py` and `backend/app/journey/fare_calculator.py`), not actual route-specific fares. Slab data duplicated across both files.

8. **GTFS stop name matching is fuzzy** — Case-insensitive substring match misses stops due to spelling variations, abbreviations ("STN" vs "Station"), inconsistent naming between CSV and GTFS data.

9. **Bus route numbers show internal codes** — Some routes display internal BMTC point-to-point identifiers instead of human-readable names like "500A". CSV→GTFS route mapping needed.

10. **Metro edges rarely included** — Purple/Green lines don't approach HSR Layout area within walk radius (~1km). Metro service gap for large parts of the city.

11. **Multi-transfer bus routes limited** — RAPTOR supports transfers, but BMTC data has limited useful transfer connections.

## Medium Priority

12. **Three parallel routing engines** (RAPTOR active, V2 graph fallback, V1 transit_service) — 2× GTFS loaders exist (legacy `gtfs_service.py` and new `gtfs/gtfs_loader.py`). Technical debt.

13. **V2 engine lacks V3 features** — No RAPTOR, no spatial grid, no parallel geometry, no recommendation system. Fallback is noticeably slower.

14. **V1 engine (transit_service.py) is 2315 lines** — Bare excepts, duplicated logic, dead code. Deprecated but not deleted.

15. **OpenRouter API key exposed in git history** — Sensitive key committed. Needs rotation and `.gitignore` enforcement.

16. **No authentication on any API endpoint** — All `/api/*` endpoints are publicly accessible.

17. **Walking geometry quality is poor** — Without OSRM/GraphHopper, walking paths are interpolated straight lines from source to bus stop.

18. **Docker not production-ready** — Frontend uses Vite dev server, no `.dockerignore`, no health checks, no CI/CD.

## Low Priority / Technical Debt

19. **Haversine duplicated in 6+ files** — `backend/routing/utils.py`, `backend/gtfs/stop_index.py`, `backend/gtfs/shape_index.py`, `backend/core/spatial_grid.py`, `backend/engine/transit_graph.py`, `backend/app/journey/utils.py`.

20. **`time_to_seconds` duplicated in 8+ files** — Same logic implemented independently across modules.

21. **30+ bare `except:` clauses** across the codebase — Masks real errors.

22. **40+ `# type: ignore` or implicit `any` in frontend** — TypeScript strict mode disabled.

23. **Thread-unsafe module-level globals** in `backend/engine/transit_graph.py`.

24. **No E2E tests** — 246 unit tests exist but no integration/E2E coverage.

25. **No PWA/offline mode** — Requires internet connection.

26. **No multi-language support** — Kannada/Hindi interface not available.

27. **Train data hardcoded** (5 cities only: Mysuru, Hubballi, Mangaluru, Belagavi, Ballari).

28. **CSS not fully responsive for mobile** — Some pages overflow on small screens.

29. **No KIA/AC Vajra bus option in RAPTOR** — V3 only includes ordinary BMTC buses. AC Vajra and KIA routes not indexed.

30. **Map re-centers on every selection** — Disorienting for users exploring multiple route options.

31. **Startup logs show `httpx` connection errors for OSRM** — Non-blocking but noisy.

32. **Cache warming (service_trip + shape_length) adds ~0.5s to startup** — Visible in logs.
