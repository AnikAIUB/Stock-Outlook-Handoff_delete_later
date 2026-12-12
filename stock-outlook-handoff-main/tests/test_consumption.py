"""Run from the repository root: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "App"))
from consumption import consumption

FACTORY, PREP, USED, VENDOR, CUSTOMER, ADJUST, PRODUCTION, SHELF = 1, 2, 3, 4, 5, 6, 7, 8
LOCATIONS = {
    FACTORY: {"usage": "internal", "complete_name": "Demo/Factory"},
    SHELF: {"usage": "internal", "complete_name": "Demo/Factory/Shelf"},
    PREP: {"usage": "internal", "complete_name": "Demo/Preparation"},
    USED: {"usage": "inventory", "complete_name": "Virtual/Consumption"},
    VENDOR: {"usage": "supplier", "complete_name": "Partners/Vendors"},
    CUSTOMER: {"usage": "customer", "complete_name": "Partners/Customers"},
    ADJUST: {"usage": "inventory", "complete_name": "Virtual/Inventory adjustment"},
    PRODUCTION: {"usage": "production", "complete_name": "Virtual/Production"},
}


def run(*rows):
    moves = [{"id": n, "product_id": [1, ""], "product_uom": [1, ""], "quantity": qty,
              "date": f"2030-01-{d:02} 05:00:00", "location_id": [a, ""], "location_dest_id": [b, ""],
              "is_inventory": False, "origin_returned_move_id": [origin, ""] if origin else False}
             for n, (a, b, qty, d, origin) in enumerate(rows, 1)]
    out = consumption(moves, {1: {}}, LOCATIONS, lambda x: x in (FACTORY, SHELF), lambda p, u, q: q)
    return dict(out.get(1, {}))


class ConsumptionTest(unittest.TestCase):
    def test_every_outward_destination_counts(self):
        self.assertEqual(run((FACTORY, USED, 1, 1, None), (SHELF, PREP, 2, 1, None), (FACTORY, CUSTOMER, 4, 2, None)),
                         {"2030-01-01": 3, "2030-01-02": 4})

    def test_not_consumption(self):
        self.assertEqual(run((FACTORY, SHELF, 5, 1, None), (FACTORY, ADJUST, 5, 1, None), (ADJUST, FACTORY, 5, 1, None),
                             (VENDOR, FACTORY, 5, 1, None), (FACTORY, VENDOR, 5, 1, 4), (PREP, PRODUCTION, 5, 1, None)), {})

    def test_linked_return_reduces_original_day(self):
        self.assertEqual(run((FACTORY, CUSTOMER, 4, 1, None), (FACTORY, CUSTOMER, 4, 2, None), (CUSTOMER, FACTORY, 3, 9, 1)),
                         {"2030-01-01": 1, "2030-01-02": 4})

    def test_unlinked_return_reduces_latest_earlier_issue_to_same_place(self):
        self.assertEqual(run((FACTORY, PREP, 10, 1, None), (FACTORY, PREP, 5, 2, None), (FACTORY, USED, 6, 2, None),
                             (PREP, FACTORY, 7, 3, None), (FACTORY, PREP, 2, 4, None)),
                         {"2030-01-01": 8, "2030-01-02": 6, "2030-01-04": 2})

    def test_return_of_issue_before_window_is_ignored(self):
        self.assertEqual(run((FACTORY, CUSTOMER, 4, 2, None), (CUSTOMER, FACTORY, 3, 3, 99)), {"2030-01-02": 4})


if __name__ == "__main__":
    unittest.main()
