import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


@dataclass(frozen=True)
class HolidayCalendar:
	holidays: frozenset[date] = frozenset()

	def is_business_day(self, value: date) -> bool:
		return value.weekday() < 5 and value not in self.holidays

	def add_business_days(self, value: date, lag: int) -> date:
		if isinstance(lag, bool) or not isinstance(lag, int) or lag < 0:
			raise ValueError("settlement lag must be a non-negative integer")
		current = value
		added = 0
		while added < lag:
			current += timedelta(days=1)
			if self.is_business_day(current):
				added += 1
		return current

	def adjust(self, value: date, convention: str) -> date:
		if convention not in {"Following", "Modified Following", "Preceding", "Unadjusted"}:
			raise ValueError(f"unsupported business-day convention: {convention}")
		if convention == "Unadjusted" or self.is_business_day(value):
			return value
		direction = -1 if convention == "Preceding" else 1
		adjusted = value
		while not self.is_business_day(adjusted):
			adjusted += timedelta(days=direction)
		if convention == "Modified Following" and adjusted.month != value.month:
			return self.adjust(value, "Preceding")
		return adjusted


def load_calendar_json(path: str | Path) -> HolidayCalendar:
	try:
		data = json.loads(Path(path).read_text(encoding="utf-8"))
		dates = data["holidays"]
		if not isinstance(dates, list) or any(not isinstance(item, str) for item in dates):
			raise ValueError("holidays must be a list of ISO date strings")
		if not isinstance(data.get("calendar_id"), str) or not data["calendar_id"]:
			raise ValueError("calendar_id must be a non-empty string")
		parsed = tuple(date.fromisoformat(item) for item in dates)
		if len(set(parsed)) != len(parsed):
			raise ValueError("calendar contains duplicate holiday dates")
		return HolidayCalendar(frozenset(parsed))
	except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
		raise ValueError(f"could not load holiday calendar: {exc}") from exc
