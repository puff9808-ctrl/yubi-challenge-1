import csv
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True)
class MarketQuote:
	bond_id: str
	quote_date: date
	clean_price: Decimal


def load_quotes(path: str | Path, valuation_date: date, *, max_age_days: int = 1) -> tuple[MarketQuote, ...]:
	path = Path(path)
	try:
		if path.suffix.lower() == ".csv":
			with path.open(newline="", encoding="utf-8") as source:
				rows = list(csv.DictReader(source))
		elif path.suffix.lower() == ".json":
			payload = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
			rows = payload["quotes"]
		else:
			raise ValueError("quote file must be CSV or JSON")
		if max_age_days < 0:
			raise ValueError("max_age_days must be non-negative")
		quotes = []
		seen = set()
		for row in rows:
			bond_id = row["bond_id"]
			quote_date = date.fromisoformat(row["quote_date"])
			price = Decimal(row["clean_price"])
			if not isinstance(bond_id, str) or not bond_id.strip():
				raise ValueError("quote bond_id must be non-empty")
			if bond_id in seen:
				raise ValueError(f"duplicate quote for bond {bond_id}")
			seen.add(bond_id)
			if not price.is_finite() or price <= 0:
				raise ValueError(f"quote price for {bond_id} must be finite and positive")
			age = (valuation_date - quote_date).days
			if age < 0:
				raise ValueError(f"quote date for {bond_id} is after valuation date")
			if age > max_age_days:
				raise ValueError(f"quote for {bond_id} is stale by {age} days")
			quotes.append(MarketQuote(bond_id, quote_date, price))
		return tuple(sorted(quotes, key=lambda quote: quote.bond_id))
	except (OSError, json.JSONDecodeError, InvalidOperation, KeyError, TypeError, ValueError) as exc:
		raise ValueError(f"invalid market quotes: {exc}") from exc
