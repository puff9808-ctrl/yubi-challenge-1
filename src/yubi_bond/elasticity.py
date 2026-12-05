import csv
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True)
class DemandObservation:
	price: Decimal
	quantity: Decimal

	def __post_init__(self) -> None:
		if any(not isinstance(value, Decimal) or not value.is_finite() or value <= 0
			   for value in (self.price, self.quantity)):
			raise ValueError("demand prices and quantities must be finite positive Decimals")


def arc_price_elasticity(first: DemandObservation, second: DemandObservation) -> Decimal:
	"""Return signed midpoint-arc elasticity between two price/quantity observations."""
	if first.price == second.price:
		raise ValueError("arc elasticity requires two distinct prices")
	price_change = (second.price - first.price) / ((first.price + second.price) / 2)
	quantity_change = (second.quantity - first.quantity) / ((first.quantity + second.quantity) / 2)
	return quantity_change / price_change


def load_demand_observations(path: str | Path) -> tuple[DemandObservation, ...]:
	path = Path(path)
	try:
		if path.suffix.lower() == ".csv":
			with path.open(newline="", encoding="utf-8") as source:
				rows = list(csv.DictReader(source))
		elif path.suffix.lower() == ".json":
			rows = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)["observations"]
		else:
			raise ValueError("demand data file must be CSV or JSON")
		observations = tuple(DemandObservation(Decimal(row["price"]), Decimal(row["quantity"]))
							 for row in rows)
		if len(observations) < 2:
			raise ValueError("demand data must contain at least two observations")
		return observations
	except (OSError, json.JSONDecodeError, InvalidOperation, KeyError, TypeError, ValueError) as exc:
		raise ValueError(f"invalid demand observations: {exc}") from exc
