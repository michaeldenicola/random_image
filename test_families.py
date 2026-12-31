"""Offline checks for the design families page and its data file."""
import json
import re
import unittest

from style_collection import Collection, HOST
from style_families import FILE, Families, described


def image(n, prompt, date="2025-01-01"):
    return dict(image_id=f"i{n}", job_id="job", url=f"https://{HOST}/created/{n}.png", source="created",
                created_at=date, model_version="Niji 6", prompt=prompt)


class FamiliesTest(unittest.TestCase):
    def setUp(self):
        self.page = Families(Collection([
            image(0, "https://s.mj.run/abc A red fox --ar 2:3"), image(1, "A red fox --ar 2:3"),
            image(2, "A red fox running", "2025-02-01"), image(3, "A lake", "2025-03-01"), image(4, "A lake"),
            image(5, "schoolgirl, lingerie"), image(6, "schoolgirl, lingerie"),
        ]), [[[-1, "gone"], [0, "i0", "i1"], [1, "i2"]], [[-1, "i3", "i4"]], [[-1, "i5", "i6"]], [[-1, "gone", "i0"]]]).page

    def test_list(self):
        page = self.page({})
        cards = page["families"]["cards"]
        self.assertEqual([(c["title"], c["count"], c["grids"]) for c in cards], [("A red fox", 3, 2), ("A lake", 2, 1)])
        self.assertEqual((cards[0]["first"], cards[0]["last"]), ("2025-01-01", "2025-02-01"))
        self.assertEqual({r["id"] for r in page["rows"]}, {"i0", "i1", "i2", "i3", "i4"})
        self.assertEqual(self.page({"text": "fox running"})["total"], 1)
        self.assertEqual(self.page({"text": "lingerie"})["total"], 0)
        self.assertEqual(self.page({"sort": "new"})["families"]["cards"][0]["title"], "A lake")
        self.assertEqual(self.page({"offset": 999})["offset"], 0)

    def test_one_family(self):
        page = self.page({"familyOf": "i2"})["families"]
        # The first grid is no longer public, so the next one has no recorded source. The later link still holds.
        self.assertEqual([(g["source"], g["ids"]) for g in page["grids"]], [(-1, ["i0", "i1"]), (0, ["i2"])])
        self.assertEqual([g["same"] for g in page["grids"]], [False, False])
        self.assertIn("cards", self.page({"familyOf": "i5"})["families"])
        self.assertIn("cards", self.page({"familyOf": "nope"})["families"])

    def test_described(self):
        self.assertEqual(described("https://s.mj.run/abc <https://s.mj.run/x> , a cat, --niji 6"), "a cat")

    def test_file(self):
        seen = set()
        for grids in json.loads(FILE.read_text(encoding="utf8"))["families"]:
            for n, (source, *ids) in enumerate(grids):
                self.assertTrue(-1 <= source < n and ids)
                self.assertFalse(seen.intersection(ids))
                self.assertTrue(all(re.fullmatch(r"[\w-]+( \(\d+\))?(_\d+)?|.{3,80}", i) for i in ids))
                seen.update(ids)


if __name__ == "__main__":
    unittest.main()
