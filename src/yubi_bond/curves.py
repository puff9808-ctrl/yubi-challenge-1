import csv
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

from .calendar import HolidayCalendar
from .models import Bond
from .pricing import accrued_interest
from .schedule import generate_schedule


@dataclass(frozen=True)
class CurvePoint:
	maturity: date
	zero_rate: Decimal


@dataclass(frozen=True)
class ZeroCurve:
	as_of: date
	points: tuple[CurvePoint, ...]

	def __post_init__(self) -> None:
		if not self.points:
			raise ValueError("yield curve must contain at least one point")
		previous = self.as_of
		for point in self.points:
			if point.maturity <= self.as_of:
				raise ValueError("curve maturities must be after the curve as-of date")
			if point.maturity <= previous:
				raise ValueError("curve maturities must be strictly increasing")
			if not point.zero_rate.is_finite():
				raise ValueError("curve zero rates must be finite")
			previous = point.maturity

	def validate_freshness(self, valuation_date: date, max_age_days: int = 7) -> None:
		if max_age_days < 0:
			raise ValueError("max_age_days must be non-negative")
		age = (valuation_date - self.as_of).days
		if age < 0:
			raise ValueError("curve as-of date must not be after valuation date")
		if age > max_age_days:
			raise ValueError(f"curve is stale by {age} days (maximum {max_age_days})")

	def discount_factor(self, target: date, method: str = "linear_zero") -> Decimal:
		if method not in {"linear_zero", "log_linear_df"}:
			raise ValueError(f"unsupported curve interpolation: {method}")
		if target == self.as_of:
			return Decimal(1)
		if target < self.as_of:
			raise ValueError("discount date precedes curve as-of date")
		if target < self.points[0].maturity or target > self.points[-1].maturity:
			raise ValueError("discount date is outside curve node range; extrapolation is disabled")
		for point in self.points:
			if target == point.maturity:
				return _node_discount(self.as_of, point)
		for left, right in zip(self.points, self.points[1:]):
			if left.maturity < target < right.maturity:
				t_left = Decimal((left.maturity - self.as_of).days) / Decimal(365)
				t_right = Decimal((right.maturity - self.as_of).days) / Decimal(365)
				t = Decimal((target - self.as_of).days) / Decimal(365)
				weight = (t - t_left) / (t_right - t_left)
				with localcontext() as context:
					if method == "linear_zero":
						rate = left.zero_rate + weight * (right.zero_rate - left.zero_rate)
						return context.exp(-rate * t)
					left_log_df = -left.zero_rate * t_left
					right_log_df = -right.zero_rate * t_right
					return context.exp(left_log_df + weight * (right_log_df - left_log_df))
		raise ValueError("curve interpolation failed to locate bracketing nodes")


def _node_discount(as_of: date, point: CurvePoint) -> Decimal:
	t = Decimal((point.maturity - as_of).days) / Decimal(365)
	with localcontext() as context:
		return context.exp(-point.zero_rate * t)


def curve_from_data(data: dict, valuation_date: date, *, max_age_days: int = 7) -> ZeroCurve:
	try:
		as_of = date.fromisoformat(data["as_of"])
		points = tuple(CurvePoint(date.fromisoformat(item["maturity"]), _decimal_rate(item["zero_rate"]))
					   for item in data["points"])
	except (InvalidOperation, KeyError, TypeError, ValueError) as exc:
		raise ValueError(f"invalid curve input: {exc}") from exc
	curve = ZeroCurve(as_of, points)
	curve.validate_freshness(valuation_date, max_age_days)
	return curve


def _decimal_rate(value: str | Decimal | int) -> Decimal:
	if isinstance(value, bool) or not isinstance(value, (str, Decimal, int)):
		raise ValueError("curve zero rates must be decimal strings or exact integers")
	return Decimal(value)


def load_curve_json(path: str | Path, valuation_date: date, *, max_age_days: int = 7) -> ZeroCurve:
	try:
		data = json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)
	except (OSError, json.JSONDecodeError) as exc:
		raise ValueError(f"could not load curve JSON: {exc}") from exc
	return curve_from_data(data, valuation_date, max_age_days=max_age_days)


def load_curve_csv(path: str | Path, as_of: date, valuation_date: date, *, max_age_days: int = 7) -> ZeroCurve:
	try:
		with Path(path).open(newline="", encoding="utf-8") as source:
			rows = csv.DictReader(source)
			if rows.fieldnames is None or not {"maturity", "zero_rate"}.issubset(rows.fieldnames):
				raise ValueError("curve CSV requires maturity and zero_rate columns")
			points = tuple(CurvePoint(date.fromisoformat(row["maturity"]), _decimal_rate(row["zero_rate"]))
						   for row in rows)
	except (OSError, InvalidOperation, KeyError, TypeError, ValueError) as exc:
		raise ValueError(f"could not load curve CSV: {exc}") from exc
	curve = ZeroCurve(as_of, points)
	curve.validate_freshness(valuation_date, max_age_days)
	return curve


def dirty_price_from_curve(bond: Bond, settlement: date, curve: ZeroCurve, *,
						   interpolation: str = "linear_zero", calendar: HolidayCalendar | None = None,
						   business_day_convention: str = "Unadjusted") -> Decimal:
	if settlement < bond.issue_date:
		raise ValueError("settlement must not precede bond issue date")
	if settlement < curve.as_of:
		raise ValueError("settlement must not precede curve as-of date")
	if settlement >= bond.maturity_date:
		raise ValueError("settlement must be before bond maturity")
	settlement_df = curve.discount_factor(settlement, interpolation)
	value = Decimal(0)
	for flow in generate_schedule(bond, calendar, business_day_convention):
		if flow.payment_date > settlement:
			value += flow.amount_at(settlement) * curve.discount_factor(flow.payment_date, interpolation) / settlement_df
	if value <= 0:
		raise ValueError("bond has no positive future cash flows at settlement")
	return value


def clean_price_from_curve(bond: Bond, settlement: date, curve: ZeroCurve, *,
						   interpolation: str = "linear_zero", calendar: HolidayCalendar | None = None,
						   business_day_convention: str = "Unadjusted") -> Decimal:
	return dirty_price_from_curve(bond, settlement, curve, interpolation=interpolation, calendar=calendar,
								  business_day_convention=business_day_convention) - accrued_interest(
		bond, settlement, calendar=calendar, business_day_convention=business_day_convention)
