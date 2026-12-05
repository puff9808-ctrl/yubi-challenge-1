from dataclasses import dataclass
from datetime import date
from decimal import Decimal


FREQUENCIES = {"annual": 1, "semiannual": 2, "quarterly": 4, "monthly": 12}


@dataclass(frozen=True)
class Bond:
	bond_id: str
	face: Decimal
	coupon_rate: Decimal
	frequency: str
	issue_date: date
	first_coupon_date: date
	maturity_date: date
	day_count: str = "ACT/ACT ISDA"
	redemption: Decimal = Decimal("100")
	principal_repayments: tuple[Decimal, ...] = ()
	instrument_type: str = "fixed"
	reference_rates: tuple[Decimal, ...] = ()
	first_stub: str = "short"
	last_stub: str = "short"
	ex_coupon_dates: tuple[date | None, ...] = ()

	def __post_init__(self) -> None:
		if not self.bond_id:
			raise ValueError("bond_id must not be empty")
		financial_values = (self.face, self.coupon_rate, self.redemption,
							*self.principal_repayments, *self.reference_rates)
		if any(not isinstance(value, Decimal) or not value.is_finite() for value in financial_values):
			raise ValueError("bond monetary values and rates must be finite Decimals")
		if self.face <= 0 or self.redemption <= 0:
			raise ValueError("face and redemption must be positive")
		if self.instrument_type not in {"fixed", "floating"}:
			raise ValueError("instrument_type must be fixed or floating")
		if self.instrument_type == "fixed" and self.coupon_rate < 0:
			raise ValueError("fixed coupon_rate must be non-negative")
		if self.instrument_type == "fixed" and self.reference_rates:
			raise ValueError("reference rates are only valid for floating instruments")
		if self.instrument_type == "floating" and not self.reference_rates:
			raise ValueError("floating instruments require supplied reference rates")
		if self.first_stub not in {"short", "long"} or self.last_stub not in {"short", "long"}:
			raise ValueError("first_stub and last_stub must be short or long")
		if self.principal_repayments:
			if any(amount < 0 for amount in self.principal_repayments):
				raise ValueError("principal repayments must be non-negative")
			if sum(self.principal_repayments, Decimal(0)) != self.face:
				raise ValueError("scheduled principal repayments must sum to face value")
			if self.redemption != Decimal("100"):
				raise ValueError("redemption must be 100 when explicit principal repayments are supplied")
		if self.frequency not in FREQUENCIES:
			raise ValueError(f"unsupported frequency: {self.frequency}")
		if not self.issue_date < self.first_coupon_date <= self.maturity_date:
			raise ValueError("dates must satisfy issue < first coupon <= maturity")
		if self.day_count not in {
			"30/360 US", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT ISDA", "ACT/ACT ICMA"
		}:
			raise ValueError(f"unsupported day-count convention: {self.day_count}")


@dataclass(frozen=True)
class CashFlow:
	accrual_start: date
	accrual_end: date
	reference_start: date
	reference_end: date
	payment_date: date
	coupon: Decimal
	principal: Decimal
	ex_coupon_date: date | None = None

	@property
	def amount(self) -> Decimal:
		return self.coupon + self.principal

	def amount_at(self, settlement: date) -> Decimal:
		if self.ex_coupon_date is not None and self.ex_coupon_date <= settlement < self.payment_date:
			return self.principal
		return self.amount
