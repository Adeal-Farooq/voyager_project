from typing import Optional
from collections import defaultdict
import bisect


class TripByStopIndex:
    """For every stop_id, stores all trips that serve that stop.

    This is the critical index for RAPTOR: given a stop, find all
    trips that pass through it, at what sequence, and at what time.
    Trips are sorted by departure_sec for fast "next departure" lookup.
    """

    def __init__(self):
        self._by_stop = {}
        self._total_entries = 0

    def build(self, stop_times_data: dict):
        raw = defaultdict(list)
        for trip_id, entries in stop_times_data.items():
            for st in sorted(entries, key=lambda x: x["stop_sequence"]):
                stop_id = st["stop_id"]
                raw[stop_id].append({
                    "trip_id": trip_id,
                    "stop_sequence": st["stop_sequence"],
                    "arrival_sec": st["arrival_sec"],
                    "departure_sec": st["departure_sec"],
                    "pickup_type": st.get("pickup_type", 0),
                    "drop_off_type": st.get("drop_off_type", 0),
                })

        self._by_stop = {}
        total = 0
        for stop_id, entries in raw.items():
            entries.sort(key=lambda x: x["departure_sec"])
            self._by_stop[stop_id] = entries
            total += len(entries)
        self._total_entries = total

    def lookup(self, stop_id: str) -> list[dict]:
        return self._by_stop.get(stop_id, [])

    def get_trips_at_stop(self, stop_id: str) -> list[str]:
        return [e["trip_id"] for e in self._by_stop.get(stop_id, [])]

    def get_next_departures(self, stop_id: str, after_sec: int, max_results: int = 10) -> list[dict]:
        entries = self._by_stop.get(stop_id, [])
        if not entries:
            return []
        deps = [e["departure_sec"] for e in entries]
        idx = bisect.bisect_left(deps, after_sec)
        return entries[idx: idx + max_results]

    def has_stop(self, stop_id: str) -> bool:
        return stop_id in self._by_stop

    def get_all_stop_ids(self) -> list:
        return list(self._by_stop.keys())

    def statistics(self) -> dict:
        stop_counts = [len(v) for v in self._by_stop.values()]
        avg_entries = self._total_entries / len(self._by_stop) if self._by_stop else 0
        return {
            "total_stops_with_trips": len(self._by_stop),
            "total_entries": self._total_entries,
            "avg_entries_per_stop": round(avg_entries, 1),
            "min_entries": min(stop_counts) if stop_counts else 0,
            "max_entries": max(stop_counts) if stop_counts else 0,
        }

    def validation(self) -> list[str]:
        issues = []
        for stop_id, entries in self._by_stop.items():
            for i in range(len(entries) - 1):
                if entries[i]["departure_sec"] > entries[i + 1]["departure_sec"]:
                    issues.append(
                        f"TripByStop[{stop_id}]: entries not sorted at index {i}+{i+1}: "
                        f"{entries[i]['departure_sec']} > {entries[i + 1]['departure_sec']}"
                    )
        return issues
