from typing import List
from backend.app.journey.models import JourneySegment
from backend.app.journey.utils import format_distance


class InstructionsBuilder:
    """Generates readable, natural-language instructions for each segment."""

    def build(self, segments: List[JourneySegment]) -> List[JourneySegment]:
        for seg in segments:
            seg.instructions = self._build_segment_instruction(seg)
        return segments

    def _build_segment_instruction(self, seg: JourneySegment) -> str:
        meters = seg.distance_km * 1000
        dist_str = format_distance(meters)

        if seg.segment_type == "walk":
            return f"Walk {dist_str} to {seg.to_name}."
        if seg.segment_type == "dest_walk":
            return f"Walk {dist_str} to destination."
        if seg.segment_type == "transfer_walk":
            return f"Walk {dist_str} to transfer to {seg.to_name}."
        if seg.segment_type == "bus":
            route = f" {seg.route_number}" if seg.route_number else ""
            if seg.stop_count > 0:
                return f"Board Bus{route} towards {seg.to_name}. Travel for {seg.stop_count} stop{'' if seg.stop_count == 1 else 's'}."
            return f"Board Bus{route} towards {seg.to_name}."
        if seg.segment_type == "metro":
            route = f" {seg.route_number}" if seg.route_number else ""
            return f"Board Metro{route} towards {seg.to_name}."

        return f"Travel from {seg.from_name} to {seg.to_name}."
