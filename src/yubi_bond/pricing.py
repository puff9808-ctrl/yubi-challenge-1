from datetime import date
from decimal import Decimal, localcontext

from .calendar import HolidayCalendar
from .daycount import year_fraction
from .models import Bond
from .schedule import generate_schedule


class PricingError(ValueError):
	pass


def accrued_interest(bond: Bond, settlement: date, *, calendar: HolidayCalendar | None = None,
					  business_day_convention: str = "Unadjusted") -> Decimal:
	if settlement < bond.issue_date:
		raise PricingError("settlement must not precede issue date")
	if settlement >= bond.maturity_date:
		raise PricingError("settlement must be before maturity")
	flows = generate_schedule(bond, calendar, business_day_convention)
	for flow in flows:
		if flow.accrual_start <= settlement < flow.accrual_end:
			if settlement == flow.accrual_start:
				return Decimal(-flow.coupon if flow.ex_coupon_date is not None
								and flow.ex_coupon_date <= settlement < flow.payment_date else 0)
			elapsed = year_fraction(flow.accrual_start, settlement, bond.day_count,
								reference_start=flow.reference_start, reference_end=flow.reference_end)
			full = year_fraction(flow.accrual_start, flow.accrual_end, bond.day_count,
								 reference_start=flow.reference_start, reference_end=flow.reference_end)
			if full <= 0:
				raise PricingError("coupon period must have positive day-count fraction")
			accrued = flow.coupon * elapsed / full
			if flow.ex_coupon_date is not None and flow.ex_coupon_date <= settlement < flow.payment_date:
				accrued -= flow.coupon
			return accrued
	raise PricingError("settlement is outside the bond accrual schedule")


def dirty_price(bond: Bond, settlement: date, yield_rate: Decimal, *, calendar: HolidayCalendar | None = None,
				business_day_convention: str = "Unadjusted") -> Decimal:
	if settlement < bond.issue_date:
		raise PricingError("settlement must not precede issue date")
	if settlement >= bond.maturity_date:
		raise PricingError("settlement must be before maturity")
	if not yield_rate.is_finite():
		raise PricingError("yield must be a finite Decimal")
	frequency = Decimal({"annual": 1, "semiannual": 2, "quarterly": 4, "monthly": 12}[bond.frequency])
	base = Decimal(1) + yield_rate / frequency
	if base <= 0:
		raise PricingError("yield must be greater than negative coupon frequency")
	schedule = generate_schedule(bond, calendar, business_day_convention)
	total = Decimal(0)
	with localcontext() as ctx:
		for flow in schedule:
			if flow.payment_date <= settlement:
				continue
			t = year_fraction(settlement, flow.payment_date, bond.day_count,
							  reference_start=flow.reference_start, reference_end=flow.reference_end)
			exponent = frequency * t
			total += flow.amount_at(settlement) / ctx.power(base, exponent)
	if total <= 0:
		raise PricingError("bond has no positive future cash flows at settlement")
	return total


def clean_price(bond: Bond, settlement: date, yield_rate: Decimal, *, calendar: HolidayCalendar | None = None,
				business_day_convention: str = "Unadjusted") -> Decimal:
	return (dirty_price(bond, settlement, yield_rate, calendar=calendar,
						business_day_convention=business_day_convention)
				- accrued_interest(bond, settlement, calendar=calendar,
								   business_day_convention=business_day_convention))
