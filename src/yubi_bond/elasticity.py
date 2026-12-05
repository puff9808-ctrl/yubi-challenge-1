import csv
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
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


def fit_log_log_elasticity(observations: tuple[DemandObservation, ...]) -> dict[str, object]:
	"""Fit log(quantity)=intercept+elasticity*log(price); CI uses a 1.96 normal critical value."""
	if len(observations) < 3:
		raise ValueError("log-log elasticity fit requires at least three observations")
	if len({observation.price for observation in observations}) < 2:
		raise ValueError("log-log elasticity fit requires distinct prices")
	with localcontext() as context:
		context.prec = 40
		x_values = tuple(observation.price.ln() for observation in observations)
		y_values = tuple(observation.quantity.ln() for observation in observations)
		x_mean = sum(x_values, Decimal(0)) / len(x_values)
		y_mean = sum(y_values, Decimal(0)) / len(y_values)
		sxx = sum(((x - x_mean) ** 2 for x in x_values), Decimal(0))
		if sxx == 0:
			raise ValueError("log-log elasticity fit requires distinct prices")
		sxy = sum(((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)), Decimal(0))
		elasticity = sxy / sxx
		residual_sum = sum(((y - y_mean - elasticity * (x - x_mean)) ** 2
						   for x, y in zip(x_values, y_values)), Decimal(0))
		standard_error = (residual_sum / (len(observations) - 2) / sxx).sqrt()
		margin = Decimal("1.96") * standard_error
		return {
			"elasticity": elasticity,
			"confidence_interval_95_normal_approx": (elasticity - margin, elasticity + margin),
			"observations": len(observations),
		}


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
