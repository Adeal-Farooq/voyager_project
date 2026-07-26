from typing import Optional
from collections import defaultdict


class TransferIndex:
    """Index of transfers between stops from transfers.txt.

    If transfers.txt is missing from the GTFS feed, this index
    remains empty — routing code should fall back to distance-based
    transfer feasibility with a default minimum transfer time.
    """

    def __init__(self):
        self._transfers = {}
        self._by_from_stop = defaultdict(list)
        self._total = 0

    def build(self, transfers_data: dict):
        self._transfers = {}
        self._by_from_stop = defaultdict(list)
        for key, t in transfers_data.items():
            entry = {
                "from_stop_id": t["from_stop_id"],
                "to_stop_id": t["to_stop_id"],
                "transfer_type": t["transfer_type"],
                "min_transfer_time": t["min_transfer_time"],
            }
            self._transfers[key] = entry
            self._by_from_stop[t["from_stop_id"]].append(entry)
        self._total = len(self._transfers)

    def lookup(self, from_stop: str, to_stop: str) -> Optional[dict]:
        return self._transfers.get((from_stop, to_stop))

    def get_transfers_from(self, stop_id: str) -> list[dict]:
        return self._by_from_stop.get(stop_id, [])

    def has_transfer(self, from_stop: str, to_stop: str) -> bool:
        return (from_stop, to_stop) in self._transfers

    def get_min_transfer_time(self, from_stop: str, to_stop: str, default_sec: int = 120) -> int:
        t = self._transfers.get((from_stop, to_stop))
        if t:
            return t["min_transfer_time"]
        return default_sec

    def is_transfer_allowed(self, from_stop: str, to_stop: str) -> bool:
        t = self._transfers.get((from_stop, to_stop))
        if t is None:
            return True
        return t["transfer_type"] != 3

    def get_all_transfers(self) -> list[dict]:
        return list(self._transfers.values())

    def statistics(self) -> dict:
        type_counts = defaultdict(int)
        for t in self._transfers.values():
            type_counts[t["transfer_type"]] += 1
        return {
            "total_transfers": self._total,
            "transfer_type_breakdown": dict(type_counts),
            "unique_from_stops": len(self._by_from_stop),
        }

    def validation(self) -> list[str]:
        issues = []
        for key, t in self._transfers.items():
            if t["transfer_type"] not in (0, 1, 2, 3):
                issues.append(f"Transfer {key} has invalid transfer_type: {t['transfer_type']}")
        return issues
