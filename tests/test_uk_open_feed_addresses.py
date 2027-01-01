import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from collect_uk_validated_open_feeds import plain_addresses


class Addresses(unittest.TestCase):
    def test_an_address_in_named_parts_becomes_the_three_ocpi_texts(self):
        [a, b] = plain_addresses([{"address": {"mainPart": "Car Park", "secondaryPart": "Barnsley, ", "postCode": "S70 2EQ"}}, {"address": {"mainPart": "Oswald Road", "secondaryPart": "Manchester, Greater Manchester", "postCode": None}}])
        self.assertEqual(a, {"address": "Car Park", "city": "Barnsley", "postal_code": "S70 2EQ"})
        self.assertEqual(b, {"address": "Oswald Road", "city": "Manchester, Greater Manchester", "postal_code": ""})

    def test_a_usual_address_is_left_alone(self):
        row = {"address": "1 High Street", "city": "Leeds", "postal_code": "LS1"}
        self.assertEqual(plain_addresses([dict(row), {}]), [row, {}])


if __name__ == "__main__":
    unittest.main()
