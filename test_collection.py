"""Offline checks for the public catalog and its visual lookup."""
import hashlib
import struct
import unittest
from pathlib import Path
from collection_data import Collection, HOST, public_image, references


def image(n):
    return dict(image_id=f"job_{n}",job_id="job",url=f"https://{HOST}/created/{n}.png",
                source="created",created_at=f"2025-01-{n+1:02d}",prompt=f"Study {n} --sref 42 72::2")


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.data=Collection([image(n) for n in range(26)])

    def test_pages(self):
        first=self.data.page({"mode":"Gallery"})
        last=self.data.page({"mode":"Gallery","offset":24})
        self.assertEqual(first["rows"][0]["id"],"job_25")
        self.assertEqual(len(last["rows"]),2)
        self.assertEqual(self.data.page({"text":"job_23"})["total"],1)
        self.assertEqual(self.data.page({"code":"72","end":"2025-01-12"})["total"],12)
        self.assertEqual(self.data.page({"mode":"Saved","ids":["job_5","job_5","job_3","unknown"]})["total"],2)

    def test_shuffle(self):
        pages=[self.data.page(dict(shuffle="same",offset=i))["rows"] for i in (0,24)]
        self.assertEqual(len({r["id"] for p in pages for r in p}),26)

    def test_style_prompt(self):
        self.assertEqual(references("A --sref 42 123::2 --s 250 --sref 42 5"),["42","123","5"])

    def test_url_scope(self):
        for url in ["https://example.org/likes/file","http://localhost/",
                    f"https://{HOST}/manifest/manifest.json",f"https://{HOST}/likes/../private",
                    f"https://{HOST}/created/key?secret=test"]:
            self.assertFalse(public_image(url))

    def test_public_ranks(self):
        raw=Path(__file__).with_name("neighbors.bin").read_bytes()
        count,remainder=divmod(len(raw),44)
        self.assertEqual(remainder,0)
        self.assertGreater(count,16)
        for i,ids in enumerate(struct.iter_unpack("<16H",raw[count*12:])):
            self.assertNotIn(i,ids)
            self.assertEqual(len(set(ids)),16)
            self.assertLess(max(ids),count)

    def test_missing_neighbors(self):
        raw=b"".join(hashlib.sha256(f"job_{i}".encode()).digest()[:12] for i in range(17))
        raw+=b"".join(struct.pack("<16H",*(j for j in range(17) if j!=i)) for i in range(17))
        data=Collection([image(0),image(3),image(18)],raw)
        self.assertEqual(data.neighbors["job_0"],["job_3"])
        self.assertNotIn("job_18",data.neighbors)
