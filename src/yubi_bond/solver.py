from datetime import date
from decimal import Decimal

from .calendar import HolidayCalendar
from .daycount import year_fraction
from .models import Bond
from .pricing import PricingError, dirty_price
from .schedule import generate_schedule


def yield_from_dirty_price(bond: Bond, settlement: date, target: Decimal, *, tolerance: Decimal = Decimal("1e-12"),
						   max_iterations: int = 200, calendar: HolidayCalendar | None = None,
						   business_day_convention: str = "Unadjusted") -> Decimal:
	if not target.is_finite() or target <= 0:
		raise PricingError("target dirty price must be finite and positive")
	if not tolerance.is_finite() or tolerance <= 0:
		raise PricingError("solver tolerance must be finite and positive")
	if max_iterations <= 0:
		raise PricingError("max_iterations must be positive")
	frequency = Decimal({"annual": 1, "semiannual": 2, "quarterly": 4, "monthly": 12}[bond.frequency])
	price_kwargs = {"calendar": calendar, "business_day_convention": business_day_convention}
	low = -frequency + Decimal("1e-24")
	high = Decimal(1)
	while dirty_price(bond, settlement, high, **price_kwargs) > target:
		high *= 2
		if high > Decimal("1e12"):
			raise PricingError("could not bracket yield for target price")
	guess = bond.coupon_rate if low < bond.coupon_rate < high else (low + high) / 2
	flows = [flow for flow in generate_schedule(bond, calendar, business_day_convention)
			 if flow.payment_date > settlement]
	for _ in range(max_iterations):
		price = dirty_price(bond, settlement, guess, **price_kwargs)
		if abs(price - target) <= tolerance:
			return guess
		if price > target:
			low = guess
		else:
			high = guess
		base = Decimal(1) + guess / frequency
		derivative = Decimal(0)
		for flow in flows:
			t = year_fraction(settlement, flow.payment_date, bond.day_count,
						  reference_start=flow.reference_start, reference_end=flow.reference_end)
			exponent = frequency * t
			derivative -= t * flow.amount_at(settlement) / (base ** (exponent + 1))
		newton = guess - (price - target) / derivative if derivative != 0 else guess
		guess = newton if low < newton < high else (low + high) / 2
	raise PricingError("yield solver did not converge within iteration limit")
