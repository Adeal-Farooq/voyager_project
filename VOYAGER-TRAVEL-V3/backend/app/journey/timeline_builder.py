from typing import List
from backend.app.journey.models import JourneySegment, JourneyTimelineEvent


class TimelineBuilder:
    """Builds a chronological timeline of events from journey segments."""

    def build(self, segments: List[JourneySegment]) -> List[JourneyTimelineEvent]:
        events = []
        for i, seg in enumerate(segments):
            if seg.segment_type == "walk" and i == 0:
                label = f"Walk to {seg.to_name}"
                events.append(JourneyTimelineEvent(
                    time=seg.start_time or "",
                    label=label,
                    segment_index=i,
                    segment_type="walk",
                ))
                if seg.end_time:
                    events.append(JourneyTimelineEvent(
                        time=seg.end_time,
                        label=f"Reach {seg.to_name}",
                        segment_index=i,
                        segment_type="walk_arrive",
                    ))
            elif seg.segment_type in ("walk", "dest_walk") and i == len(segments) - 1:
                events.append(JourneyTimelineEvent(
                    time=seg.start_time or "",
                    label="Walk to destination",
                    segment_index=i,
                    segment_type="dest_walk",
                ))
                if seg.end_time:
                    events.append(JourneyTimelineEvent(
                        time=seg.end_time,
                        label="Destination",
                        segment_index=i,
                        segment_type="destination",
                    ))
            elif seg.segment_type == "transfer_walk":
                events.append(JourneyTimelineEvent(
                    time=seg.start_time or "",
                    label=f"Walk to {seg.to_name}",
                    segment_index=i,
                    segment_type="transfer_walk",
                ))
                if seg.end_time:
                    events.append(JourneyTimelineEvent(
                        time=seg.end_time,
                        label=f"Reach {seg.to_name}",
                        segment_index=i,
                        segment_type="transfer_arrive",
                    ))
            elif seg.segment_type == "bus":
                route = f" {seg.route_number}" if seg.route_number else ""
                events.append(JourneyTimelineEvent(
                    time=seg.start_time or "",
                    label=f"Board Bus{route}",
                    segment_index=i,
                    segment_type="board_bus",
                ))
                if seg.stop_count > 0:
                    events.append(JourneyTimelineEvent(
                        time=seg.end_time or "",
                        label=f"Get Down at {seg.to_name} ({seg.stop_count} stop{'' if seg.stop_count == 1 else 's'})",
                        segment_index=i,
                        segment_type="alight_bus",
                    ))
                elif seg.end_time:
                    events.append(JourneyTimelineEvent(
                        time=seg.end_time,
                        label=f"Get Down at {seg.to_name}",
                        segment_index=i,
                        segment_type="alight_bus",
                    ))

        return events
