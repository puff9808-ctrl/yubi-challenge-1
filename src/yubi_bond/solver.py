from datetime import date
from decimal import Decimal, localcontext

from .calendar import HolidayCalendar
from .daycount import year_fraction
from .models import Bond, FREQUENCIES
from .pricing import PricingError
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
	if settlement < bond.issue_date:
		raise PricingError("settlement must not precede bond issue date")
	if settlement >= bond.maturity_date:
		raise PricingError("settlement must be before bond maturity")
	frequency = Decimal(FREQUENCIES[bond.frequency])
	flows = [flow for flow in generate_schedule(bond, calendar, business_day_convention)
			 if flow.payment_date > settlement]
	prepared_flows = []
	for flow in flows:
		amount = flow.amount_at(settlement)
		if amount == 0:
			continue
		time = year_fraction(settlement, flow.payment_date, bond.day_count,
						 reference_start=flow.reference_start, reference_end=flow.reference_end)
		prepared_flows.append((amount, time, frequency * time))
	if not prepared_flows:
		raise PricingError("bond has no positive future cash flows at settlement")

	def price_and_derivative(yield_rate: Decimal) -> tuple[Decimal, Decimal]:
		base = Decimal(1) + yield_rate / frequency
		if base <= 0:
			raise PricingError("yield must be greater than negative coupon frequency")
		price = Decimal(0)
		derivative = Decimal(0)
		for amount, time, exponent in prepared_flows:
			discounted = amount / ctx.power(base, exponent)
			price += discounted
			derivative -= time * discounted / base
		return price, derivative

	low = -frequency + Decimal("1e-24")
	high = Decimal(1)
	with localcontext() as ctx:
		while price_and_derivative(high)[0] > target:
			high *= 2
			if high > Decimal("1e12"):
				raise PricingError("could not bracket yield for target price")
		guess = bond.coupon_rate if low < bond.coupon_rate < high else (low + high) / 2
		for _ in range(max_iterations):
			price, derivative = price_and_derivative(guess)
			if abs(price - target) <= tolerance:
				return guess
			if price > target:
				low = guess
			else:
				high = guess
			newton = guess - (price - target) / derivative if derivative != 0 else guess
			guess = newton if low < newton < high else (low + high) / 2
	raise PricingError("yield solver did not converge within iteration limit")
