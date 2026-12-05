from datetime import date
from decimal import Decimal

from .daycount import year_fraction
from .calendar import HolidayCalendar
from .models import Bond
from .pricing import dirty_price
from .schedule import generate_schedule


def risk_measures(bond: Bond, settlement: date, yield_rate: Decimal, *, calendar: HolidayCalendar | None = None,
				  business_day_convention: str = "Unadjusted") -> dict[str, Decimal]:
	price = dirty_price(bond, settlement, yield_rate, calendar=calendar,
						business_day_convention=business_day_convention)
	frequency = Decimal({"annual": 1, "semiannual": 2, "quarterly": 4, "monthly": 12}[bond.frequency])
	base = Decimal(1) + yield_rate / frequency
	flows = [f for f in generate_schedule(bond, calendar, business_day_convention) if f.payment_date > settlement]
	weighted_time = Decimal(0)
	weighted_convexity = Decimal(0)
	for flow in flows:
		t = year_fraction(settlement, flow.payment_date, bond.day_count,
						  reference_start=flow.reference_start, reference_end=flow.reference_end)
		exponent = frequency * t
		pv = flow.amount_at(settlement) / base ** exponent
		weighted_time += pv * t
		weighted_convexity += pv * exponent * (exponent + 1) / (frequency * frequency * base * base)
	macaulay = weighted_time / price
	modified = macaulay / base
	convexity = weighted_convexity / price
	return {"macaulay_duration": macaulay, "modified_duration": modified,
			"convexity": convexity, "dv01": modified * price * Decimal("0.0001")}
