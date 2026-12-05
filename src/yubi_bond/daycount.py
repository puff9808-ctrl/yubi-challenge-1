from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal


def year_fraction(start: date, end: date, convention: str, *, reference_start: date | None = None,
				  reference_end: date | None = None) -> Decimal:
	if end < start:
		return -year_fraction(end, start, convention, reference_start=reference_start, reference_end=reference_end)
	days = (end - start).days
	if convention == "ACT/360":
		return Decimal(days) / Decimal(360)
	if convention == "ACT/365F":
		return Decimal(days) / Decimal(365)
	if convention == "ACT/ACT ISDA":
		total = Decimal(0)
		cursor = start
		while cursor < end:
			next_year = date(cursor.year + 1, 1, 1)
			boundary = min(end, next_year)
			denominator = 366 if _leap(cursor.year) else 365
			total += Decimal((boundary - cursor).days) / Decimal(denominator)
			cursor = boundary
		return total
	if convention == "ACT/ACT ICMA":
		if reference_start is None or reference_end is None or reference_end <= reference_start:
			raise ValueError("ACT/ACT ICMA requires a valid reference period")
		months = (reference_end.year - reference_start.year) * 12 + reference_end.month - reference_start.month
		frequency = _frequency_from_months(reference_start, reference_end)
		if _add_months(reference_start, months) != reference_end:
			raise ValueError("ACT/ACT ICMA reference dates must define a regular coupon period")
		period_start = reference_start
		while period_start > start:
			period_start = _add_months(period_start, -months)
		total = Decimal(0)
		while period_start < end:
			period_end = _add_months(period_start, months)
			overlap_start = max(start, period_start)
			overlap_end = min(end, period_end)
			if overlap_end > overlap_start:
				total += (Decimal((overlap_end - overlap_start).days)
						  / Decimal((period_end - period_start).days) / Decimal(frequency))
			period_start = period_end
		return total
	if convention in ("30/360 US", "30E/360"):
		d1, d2 = start.day, end.day
		if convention == "30E/360":
			d1, d2 = min(d1, 30), min(d2, 30)
		else:
			start_feb_end = _is_feb_end(start)
			end_feb_end = _is_feb_end(end)
			if start_feb_end:
				d1 = 30
			if end_feb_end and start_feb_end:
				d2 = 30
			if d1 == 31:
				d1 = 30
			if d2 == 31 and d1 == 30:
				d2 = 30
		numerator = 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)
		return Decimal(numerator) / Decimal(360)
	raise ValueError(f"unsupported day-count convention: {convention}")


def _leap(year: int) -> bool:
	return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _is_feb_end(value: date) -> bool:
	return value.month == 2 and (value + timedelta(days=1)).month != 2


def _frequency_from_months(start: date, end: date) -> int:
	months = (end.year - start.year) * 12 + end.month - start.month
	if months <= 0 or 12 % months != 0:
		raise ValueError("ACT/ACT ICMA reference period must span an integral coupon interval")
	return 12 // months


def _add_months(value: date, months: int) -> date:
	month_index = value.year * 12 + value.month - 1 + months
	year, month0 = divmod(month_index, 12)
	month = month0 + 1
	last_day = monthrange(value.year, value.month)[1]
	day = monthrange(year, month)[1] if value.day == last_day else min(value.day, monthrange(year, month)[1])
	return date(year, month, day)
