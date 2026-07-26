from typing import Optional
from collections import defaultdict


class TripIndex:
    """Index of all GTFS trips, keyed by trip_id.

    Stores trip metadata (route_id, service_id, shape_id, direction_id)
    and the ordered list of stop_times along the trip.

    Provides O(1) pre-indexed lookups:
      - stop_id -> stop_sequence per trip
      - stop_sequence -> stop_info per trip
    """

    def __init__(self):
        self._trips = {}
        self._by_route = defaultdict(list)
        self._by_service = defaultdict(list)
        self._service_to_trips = defaultdict(set)

    def build(self, trips_data: dict, stop_times_data: dict):
        self._trips = {}
        self._by_route = defaultdict(list)
        self._by_service = defaultdict(list)
        self._service_to_trips = defaultdict(set)

        for trip_id, trip in trips_data.items():
            entry = {
                "trip_id": trip_id,
                "route_id": trip["route_id"],
                "service_id": trip["service_id"],
                "shape_id": trip["shape_id"],
                "trip_headsign": trip["trip_headsign"],
                "direction_id": trip["direction_id"],
                "block_id": trip.get("block_id", ""),
                "wheelchair_accessible": trip.get("wheelchair_accessible", 0),
                "stop_times": [],
                "_seq_by_stop": {},
                "_stop_by_seq": {},
            }
            if trip_id in stop_times_data:
                sorted_stops = sorted(stop_times_data[trip_id], key=lambda x: x["stop_sequence"])
                times_list = []
                for st in sorted_stops:
                    seq = st["stop_sequence"]
                    stop_info = {
                        "stop_sequence": seq,
                        "stop_id": st["stop_id"],
                        "arrival_time": st["arrival_time"],
                        "departure_time": st["departure_time"],
                        "arrival_sec": st["arrival_sec"],
                        "departure_sec": st["departure_sec"],
                        "pickup_type": st.get("pickup_type", 0),
                        "drop_off_type": st.get("drop_off_type", 0),
                        "stop_headsign": st.get("stop_headsign", ""),
                    }
                    times_list.append(stop_info)
                    entry["_seq_by_stop"][st["stop_id"]] = seq
                    entry["_stop_by_seq"][seq] = stop_info
                entry["stop_times"] = times_list

            self._trips[trip_id] = entry
            self._by_route[trip["route_id"]].append(entry)
            self._by_service[trip["service_id"]].append(entry)
            self._service_to_trips[trip["service_id"]].add(trip_id)

    def get_stop_sequence(self, trip_id: str, stop_id: str) -> Optional[int]:
        trip = self._trips.get(trip_id)
        if not trip:
            return None
        return trip["_seq_by_stop"].get(stop_id)

    def get_stop_by_sequence(self, trip_id: str, seq: int) -> Optional[dict]:
        trip = self._trips.get(trip_id)
        if not trip:
            return None
        return trip["_stop_by_seq"].get(seq)

    def get_trip_ids_by_service(self, service_id: str) -> set:
        return self._service_to_trips.get(service_id, set())

    def lookup(self, trip_id: str) -> Optional[dict]:
        return self._trips.get(trip_id)

    def get_stops(self, trip_id: str) -> list:
        trip = self._trips.get(trip_id)
        if not trip:
            return []
        return trip["stop_times"]

    def get_stops_between(self, trip_id: str, from_seq: int, to_seq: int) -> list:
        trip = self._trips.get(trip_id)
        if not trip:
            return []
        return [st for st in trip["stop_times"] if from_seq < st["stop_sequence"] <= to_seq]

    def get_trips_by_route(self, route_id: str) -> list:
        return self._by_route.get(route_id, [])

    def get_trips_by_service(self, service_id: str) -> list:
        return self._by_service.get(service_id, [])

    def get_route_id(self, trip_id: str) -> Optional[str]:
        trip = self._trips.get(trip_id)
        return trip["route_id"] if trip else None

    def get_shape_id(self, trip_id: str) -> Optional[str]:
        trip = self._trips.get(trip_id)
        return trip["shape_id"] if trip else None

    def get_all_trip_ids(self) -> list:
        return list(self._trips.keys())

    def statistics(self) -> dict:
        total_stop_times = sum(len(t["stop_times"]) for t in self._trips.values())
        avg_stops_per_trip = total_stop_times / len(self._trips) if self._trips else 0
        direction_counts = {0: 0, 1: 0}
        for t in self._trips.values():
            d = t["direction_id"]
            if d in direction_counts:
                direction_counts[d] += 1

        return {
            "total_trips": len(self._trips),
            "total_stop_times": total_stop_times,
            "avg_stops_per_trip": round(avg_stops_per_trip, 1),
            "unique_routes": len(self._by_route),
            "unique_services": len(self._by_service),
            "direction_0_count": direction_counts[0],
            "direction_1_count": direction_counts[1],
        }

    def validation(self) -> list[str]:
        issues = []
        for trip_id, trip in self._trips.items():
            sts = trip["stop_times"]
            if not sts:
                issues.append(f"Trip {trip_id} has no stop_times")
            else:
                seqs = [st["stop_sequence"] for st in sts]
                if seqs != sorted(seqs):
                    issues.append(f"Trip {trip_id} stop_sequences not monotonically increasing")
                for i in range(len(sts) - 1):
                    if sts[i]["arrival_sec"] > sts[i + 1]["departure_sec"]:
                        issues.append(
                            f"Trip {trip_id} stop {sts[i]['stop_id']} arrival "
                            f"({sts[i]['arrival_sec']}) > next departure "
                            f"({sts[i + 1]['departure_sec']})"
                        )
        return issues


_service_trip_cache = {}


def warm_service_trip_cache(trip_index: TripIndex):
    global _service_trip_cache
    _service_trip_cache = dict(trip_index._service_to_trips)


def get_trip_ids_by_service_cached(service_id: str) -> set:
    return _service_trip_cache.get(service_id, set())
