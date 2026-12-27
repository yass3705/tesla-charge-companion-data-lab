import datetime as dt
import unittest

import reve_inventory as r


class Inventory(unittest.TestCase):
    def setUp(self):
        self.time = dt.datetime(2026, 12, 27, 19, 50, tzinfo=dt.timezone.utc)
        self.now = lambda: self.time
        self.asked = []

    def fetch(self, pages):
        def one(party, page):
            self.asked.append((party, page))
            return 200, pages[party], [{"id": f"{party}-{page}"}]
        return one

    def test_five_requests_an_hour_then_resumes(self):
        state, places = r.start(self.now()), {}
        fetch = self.fetch({"EDP": 2, None: 6})
        r.advance(state, places, fetch, self.now)
        self.assertEqual(self.asked, [("EDP", 1), ("EDP", 2), (None, 1), (None, 2), (None, 3)])
        r.advance(state, places, fetch, self.now)
        self.assertEqual(len(self.asked), 5)
        self.time += dt.timedelta(minutes=15)
        r.advance(state, places, fetch, self.now)
        self.assertEqual(self.asked[5:], [(None, 4), (None, 5), (None, 6)])
        self.assertTrue(state["finishedAt"])
        self.assertEqual(len(places), 8)

    def test_a_refusal_ends_the_run_and_keeps_the_page(self):
        state, places = r.start(self.now()), {}
        r.advance(state, places, lambda *_: (429, None, None), self.now)
        self.assertEqual((state["stop"], state["page"], len(state["requests"]), places), ("HTTP 429", 1, 1, {}))


if __name__ == "__main__":
    unittest.main()
