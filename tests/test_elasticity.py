import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.elasticity import (DemandObservation, arc_price_elasticity,
								  load_demand_observations)


class PriceElasticityTests(unittest.TestCase):
	def test_midpoint_arc_elasticity(self):
		first = DemandObservation(Decimal("100"), Decimal("1000"))
		second = DemandObservation(Decimal("110"), Decimal("900"))
		self.assertEqual(arc_price_elasticity(first, second), -Decimal(21) / Decimal(19))

	def test_demand_observation_loader(self):
		path = Path(__file__).parents[1] / "data" / "sample_demand.csv"
		observations = load_demand_observations(path)
		self.assertEqual(len(observations), 3)
		self.assertEqual(arc_price_elasticity(observations[0], observations[1]),
					 Decimal("-1.105263157894736842105263158"))
		with tempfile.TemporaryDirectory() as directory:
			json_path = Path(directory) / "demand.json"
			json_path.write_text(json.dumps({"observations": [
				{"price": "100", "quantity": "1000"},
				{"price": "110", "quantity": "900"},
			]}), encoding="utf-8")
			self.assertEqual(len(load_demand_observations(json_path)), 2)

	def test_invalid_or_unidentifiable_observations_fail(self):
		with self.assertRaisesRegex(ValueError, "finite positive"):
			DemandObservation(Decimal("0"), Decimal("10"))
		first = DemandObservation(Decimal("100"), Decimal("1000"))
		second = DemandObservation(Decimal("100"), Decimal("900"))
		with self.assertRaisesRegex(ValueError, "distinct prices"):
			arc_price_elasticity(first, second)
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "one-observation.json"
			path.write_text(json.dumps({"observations": [{"price": "100", "quantity": "1000"}]}),
							encoding="utf-8")
			with self.assertRaisesRegex(ValueError, "at least two"):
				load_demand_observations(path)


if __name__ == "__main__":
	unittest.main()
