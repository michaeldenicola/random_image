"""Offline checks for the side-by-side version page."""
import unittest

from style_collection import Collection, HOST
from style_compare import Compare


def image(n, model, prompt):
    return dict(image_id=f"i{n}", job_id="job", url=f"https://{HOST}/created/{n}.png", source="created",
                created_at="2025-01-01", model_version=model, prompt=prompt)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.page = Compare(Collection([
            image(0, "Niji 6", "A red fox --sref 42 43"),
            image(1, "niji 7", "a red  fox --sref 42 43"),
            image(2, "Niji 7", "A lake --sref 42 43 --p abc1234"),
            image(3, "Niji 6", "Alone --sref 7"),
            image(4, "v7", "Alone --sref 7"),
            image(5, "Niji 8", "A hill --p abc1234"),
            image(6, "Niji 6", "--sref 9"),
            image(7, "Niji 7", "--sref 9"),
        ])).page

    def test_list(self):
        page = self.page({})
        self.assertEqual([(c["kind"], c["codes"], c["shared"]) for c in page["compare"]["cards"]],
                         [("sref", ["42", "43"], 1), ("sref", ["9"], 0), ("profile", ["abc1234"], 0)])
        self.assertEqual(page["compare"]["cards"][0]["ids"], ["i0", "i1"])
        self.assertEqual(page["compare"]["cards"][0]["versions"], [dict(name="Niji 6", count=1), dict(name="Niji 7", count=2)])
        self.assertEqual(self.page({"compareType": "profile"})["total"], 1)
        self.assertEqual(self.page({"text": "43"})["total"], 1)
        self.assertEqual(self.page({"text": "7"})["total"], 0)

    def test_one_code(self):
        page = self.page({"compareType": "sref", "compareCode": "43"})
        self.assertEqual(page["compare"]["shared"], [dict(prompt="A red fox", ids=[["i0"], ["i1"]])])
        self.assertEqual(page["compare"]["others"], [[], ["i2"]])
        self.assertEqual([r["id"] for r in page["rows"]], ["i0", "i1", "i2"])
        self.assertFalse(page["compare"]["more"])
        # Two images without a description don't count as the same prompt.
        self.assertEqual(self.page({"compareType": "sref", "compareCode": "9"})["compare"]["shared"], [])


if __name__ == "__main__":
    unittest.main()
