from typing import Optional
from datetime import datetime, date


class CalendarIndex:
    """Index of service calendars from calendar.txt and calendar_dates.txt.

    Determines whether a service (and hence its trips) is active on a
    given date, based on:
      - Regular weekly schedule (calendar.txt)
      - Exception dates (calendar_dates.txt) — adds or removes service

    If calendar_dates.txt is missing from the feed, only the regular
    calendar is used.
    """

    def __init__(self):
        self._services = {}
        self._date_exceptions = {}

    def build(self, calendar_data: dict, calendar_dates_data: list[dict]):
        self._services = {}
        self._date_exceptions = {}

        for sid, cal in calendar_data.items():
            self._services[sid] = {
                "service_id": sid,
                "start_date": self._parse_date(cal["start_date"]),
                "end_date": self._parse_date(cal["end_date"]),
                "days": [
                    bool(cal["monday"]),
                    bool(cal["tuesday"]),
                    bool(cal["wednesday"]),
                    bool(cal["thursday"]),
                    bool(cal["friday"]),
                    bool(cal["saturday"]),
                    bool(cal["sunday"]),
                ],
            }

        for entry in calendar_dates_data:
            sid = entry.get("service_id", "").strip()
            dt_str = entry.get("date", "").strip()
            exc_type = 0
            try:
                exc_type = int(entry.get("exception_type", "1"))
            except ValueError:
                pass
            if sid and dt_str:
                parsed = self._parse_date(dt_str)
                if sid not in self._date_exceptions:
                    self._date_exceptions[sid] = {}
                self._date_exceptions[sid][parsed] = exc_type

    def is_active(self, service_id: str, check_date: date) -> bool:
        svc = self._services.get(service_id)
        if not svc:
            return True

        exceptions = self._date_exceptions.get(service_id, {})
        exc_type = exceptions.get(check_date, 0)

        if exc_type == 1:
            return True
        if exc_type == 2:
            return False

        if check_date < svc["start_date"] or check_date > svc["end_date"]:
            return False

        day_idx = check_date.weekday()
        day_of_week = (day_idx + 1) % 7

        if not svc["days"][day_of_week]:
            return False

        return True

    def get_active_service_ids(self, check_date: date) -> set:
        active = set()
        for sid in self._services:
            if self.is_active(sid, check_date):
                active.add(sid)
        return active

    def get_service_ids_on_date(self, check_date: date) -> set:
        return self.get_active_service_ids(check_date)

    def statistics(self) -> dict:
        return {
            "total_services": len(self._services),
            "total_exception_entries": sum(len(v) for v in self._date_exceptions.values()),
            "services_with_exceptions": len(self._date_exceptions),
        }

    def validation(self) -> list[str]:
        issues = []
        for sid, svc in self._services.items():
            if svc["start_date"] > svc["end_date"]:
                issues.append(f"Calendar {sid}: start_date > end_date ({svc['start_date']} > {svc['end_date']})")
            if not any(svc["days"]):
                issues.append(f"Calendar {sid}: no active days of week")
        return issues

    def _parse_date(self, dt_str: str) -> date:
        if not dt_str:
            return date.min
        try:
            return datetime.strptime(dt_str, "%Y%m%d").date()
        except ValueError:
            pass
        try:
            return datetime.strptime(dt_str, "%Y-%m-%d").date()
        except ValueError:
            pass
        return date.min
