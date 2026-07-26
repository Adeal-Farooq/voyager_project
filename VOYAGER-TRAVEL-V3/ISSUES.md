# VOYAGER - Known Issues & Problems

*Last Updated: July 25, 2026*

---

## Critical / Blocking

1. **OSRM unreachable** — `router.project-osrm.org` returns connection errors. All driving/walking paths are interpolated straight-line-with-bulge, not actual road-following paths. No fix possible without a local OSRM instance or alternative routing service (e.g., GraphHopper, Valhalla).

2. **OpenRouter API key may not work** — The key `sk-or-v1-f6b1a42a...` is present in the codebase but may be expired or rate-limited. No LLM features (live pricing, place verification, weather impact) are functional until this is resolved.

3. **GraphHopper API key empty** — Falls back to OSRM then interpolated. All transit path coordinates use GTFS shapes (when available) or interpolated straight lines.

4. **GTFS loading ~41s at startup** — synchronous, blocks server start. Pickle cache helps on subsequent restarts but first load is slow.

## High Priority (V2 Engine)

5. **Only 1 unique route for most OD pairs** — The V2 graph router's 5 strategy profiles often produce identical routes due to limited bus route alternatives in the graph. Dijkstra finds the same optimal path regardless of weight adjustments.

6. **Metro edges near 0 for HSR Layout area routes** — The Purple Line (Baiyappanahalli↔Kengeri) and Green Line (Nagasandra↔Yelachenahalli) don't approach the HSR Layout area within the 1.5km walk radius, so metro is rarely included as an option.

7. **Multi-transfer bus routes limited** — The graph currently supports single-bus-leg + walk only. Multi-bus journeys (transfer between bus routes) need graph expansion with intermediate transfer nodes.

8. **GTFS stop name matching is fuzzy** — The case-insensitive substring match misses many stops due to spelling variations, abbreviations ("STN" vs "Station"), and inconsistent naming between CSV and GTFS data.

9. **Bus route numbers show internal codes** — Instead of human-readable names like "500A" or "KBS-1", some routes display internal BMTC point-to-point identifiers (e.g., "MF-28 JKLO-ISROQ-LGRNB"). Need CSV→GTFS route mapping.

## High Priority (V1 Legacy)

10. **Response time ~10-30s for medium routes** (Yelahanka → MG Road) — Even with caching, the recursive segment tree with OSRM + LLM calls makes it slow. Mitigated by V2 engine (2-4s).

11. **Circular routing still possible** — `_is_visited()` uses 300m haversine radius, but two stops ~300m apart on different routes can still create loops.

12. **Some bus paths show empty arrays** — when GTFS shape data doesn't cover the specific stop-to-stop segment.

## Medium Priority

13. **Final-mile walk/cab options show for distant stops** — a bus arrival 5km from destination still shows "walk" as an option (should only show when <2km).

14. **Historical data only, no real-time** — bus times are based on static GTFS schedules, not live GPS tracking of buses.

15. **Fare calculation is approximate** — bus fares use slab-based distance formula, not actual route-specific fares.

16. **No battery/context awareness** — doesn't consider whether the user is low on battery or has specific time constraints.

17. **No AC Vajra bus option** — V1 segment UI only shows `bus_ordinary` mode, not `bus_ac_vajra`.

18. **KIA buses not in segment UI** — KIA routes are only in route_plan legacy endpoint, not in segment builder.

19. **Multi-stop waypoint routes limited** — waypoint stops don't auto-refresh downstream segments.

## Low Priority / Polishing

20. **UI: Column layout breaks for >5 columns** on smaller screens (V1 SegmentPanel).

21. **No loading spinner per column** — the entire panel shows one loading state even though columns load progressively.

22. **Train data is hardcoded** (only 5 destination cities: Mysuru, Hubballi, Mangaluru, Belagavi, Ballari). No live train queries.

23. **Metro interchange stations limited** — only Majestic/Sampige Road, Yeshwanthpur, Baiyappanahalli hardcoded as interchange hubs.

24. **Map re-centers on every selection** — disorienting for users exploring options.

25. **CSS not fully responsive for mobile** — fixed-width columns overflow on small screens.

26. **No traffic overlay in V2** — traffic data exists but only rendered in V1 via legacy endpoint.

27. **No multi-language support** — Kannada/Hindi interface not available.

28. **No PWA/offline mode** — requires internet connection.

29. **No KIA bus tracking or departure timings** — static data only.

30. **Docker deployment not production-ready** — frontend uses Vite dev server, no .dockerignore, no health checks.
