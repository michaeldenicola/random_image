"""Offline checks for the public catalog and its visual lookup."""
import base64
import hashlib
import io
import struct
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import style_collection
from style_collection import Collection, HOST, public_image, references, merge_recovered, stored_thumb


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

    def test_search_words(self):
        prompts=["A girl holding a red sword","Sword girl, inspired by a dragon","Red dragon --sref 42","\u8d64\u3044\u7adc"]
        lib=Collection([dict(image(n),prompt=p) for n,p in enumerate(prompts)])
        def found(text):
            return {r["id"][-1] for r in lib.page({"text":text})["rows"]}
        self.assertEqual(found("girl sword"),{"0","1"})
        self.assertEqual(found("Dragon, RED"),{"2"})
        self.assertEqual(found("drag"),{"1","2"})
        self.assertEqual(found('"sword girl"'),{"1"})
        self.assertEqual(found("\u201csword girl\u201d"),{"1"})
        self.assertEqual(found("red dragon --sref 42"),{"2"})
        self.assertEqual(found("\u7adc"),{"3"})
        self.assertEqual(found("girl unicorn"),set())
        self.assertEqual(found('"'),{"0","1","2","3"})

    def test_on_this_day(self):
        def made(n,date,**more):
            return dict(image(n),created_at=date,**more)
        lib=Collection([made(0,"2025-12-31 23:10:00"),made(1,"2023-12-31"),made(2,"2026-12-31 08:00:00"),
                        made(3,"2025-12-30"),made(4,""),made(5,"2024-02-29"),made(6,"2025-08-16 00:43:32"),
                        made(7,"2025-08-16T01:20:00"),*(made(n,"2024-12-31") for n in range(8,25))])
        day=lib.page(dict(mode="Today",today="2026-12-31",day="12-31"))
        self.assertEqual([(y["date"],y["count"],y["start"]) for y in day["years"]],
                         [("2025-12-31",1,0),("2024-12-31",17,1),("2023-12-31",1,13)])
        self.assertEqual((day["total"],len(day["rows"]),day["rows"][13]["id"]),(19,14,"job_1"))
        # Earlier this year counts once the day has passed, and leap days can be reached.
        self.assertEqual(lib.page(dict(mode="Today",today="2027-01-01",day="12-31"))["years"][0]["date"],"2026-12-31")
        self.assertEqual(lib.page(dict(mode="Today",today="2026-12-31",day="02-29"))["total"],1)
        self.assertEqual(lib.page(dict(mode="Today",today="2026-12-31",day="12-31",source="likes"))["years"],[])
        # Bulk import times say nothing about when an image was made.
        august=lib.page(dict(mode="Today",today="2026-12-31",day="08-16"))
        self.assertEqual((august["total"],august["unsure"]),(1,1))
        self.assertIn("years",lib.page(dict(mode="Today",today="bad",day=None)))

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

    def test_recovery(self):
        source=image(1)
        common=dict(job_id="restored-job",prompt="Alternate --sref 501",kind="Single",
                    created_at="2024-02-01",dimensions=[768,1536],omitted=True)
        alias=dict(common,existing="job_1")
        new=dict(common,image_id="fresh",source="recovered",
                 url="https://"+HOST+"/recovered/v1/"+"a"*64+".png")
        library=Collection(merge_recovered([source],[alias,new]))
        self.assertEqual(library.stats["total"],2)
        self.assertEqual(library.page({"source":"recovered","kind":"Single"})["total"],2)
        self.assertEqual(library.page({"source":"created","text":"restored-job"})["total"],1)
        self.assertEqual(library.images["job_1"]["catalog_prompt"],source["prompt"])
        self.assertEqual(library.images["job_1"]["url"],source["url"])
        self.assertEqual(library.page({"code":"501"})["total"],2)
        with self.assertRaises(ValueError):
            merge_recovered([source],[new,new])
        self.assertFalse(public_image("https://"+HOST+"/recovered/v1/private.png"))

    def test_missing_neighbors(self):
        raw=b"".join(hashlib.sha256(f"job_{i}".encode()).digest()[:12] for i in range(17))
        raw+=b"".join(struct.pack("<16H",*(j for j in range(17) if j!=i)) for i in range(17))
        data=Collection([image(0),image(3),image(18)],raw)
        self.assertEqual(data.neighbors["job_0"],["job_3"])
        self.assertNotIn("job_18",data.neighbors)

class StyleCardsTest(unittest.TestCase):
    def test_settings_and_job(self):
        job="ff348104-defc-4959-b307-87106b00ea9b"
        x=dict(image(1),job_id=job,image_index=2,model_version="Niji 7")
        ref="https://s.mj.run/demo"
        flags=dict(niji=["6"],sref=[ref+"::5","1858162139"],chaos=["50"])
        lib=Collection([x],settings={"job_1":flags})
        self.assertEqual(lib.images["job_1"]["jobUrl"],f"https://nijijourney.com/jobs/{job}?index=2")
        self.assertEqual(lib.images["job_1"]["model"],"Niji 6")
        self.assertEqual(lib.page(dict(mode="Styles",styleType="url"))["cards"][0]["code"],ref)
        self.assertEqual(lib.page(dict(code=ref))["rows"][0]["flags"]["sref"][0],ref+"::5")
        self.assertEqual(lib.page(dict(mode="Styles",styleSource="likes"))["total"],0)

    def test_preview_page_and_recovered_job(self):
        rows=[dict(image(n),prompt="--sref "+str(n)) for n in range(15)]
        lib=Collection(rows)
        page=lib.page(dict(mode="Styles",offset=12))
        self.assertEqual(len(page["cards"]),3)
        self.assertEqual(len(page["rows"]),3)
        self.assertEqual(page["rows"][0]["id"],page["cards"][0]["ids"][0])
        self.assertFalse(lib.images["job_0"]["jobUrl"])
        job="ff348104-defc-4959-b307-87106b00ea9b"
        row=dict(rows[0],output=job,recovered=True,kind="Single")
        self.assertTrue(Collection([row]).images["job_0"]["jobUrl"].endswith(job+"?index=0"))


class PreviewTest(unittest.TestCase):
    def test_address(self):
        url=f"https://{HOST}/created/2026-01/2026-01-13 (1).png"
        self.assertEqual(stored_thumb(url),f"https://{HOST}/thumbs/v1/created/2026-01/2026-01-13 (1).png.webp")
        lib=Collection([image(1)])
        self.assertEqual(lib.page({})["rows"][0]["thumb"],stored_thumb(image(1)["url"]))
        self.assertEqual(lib.page({"mode":"Styles"})["rows"][0]["thumb"],stored_thumb(image(1)["url"]))

    def test_stored_first(self):
        def picture(fmt,size):
            out=io.BytesIO();Image.new("RGB",size,"red").save(out,fmt);return out
        def fetch(files):
            asked=[]
            def get(url):
                asked.append(url)
                if url not in files:
                    raise ValueError("Image unavailable")
                return io.BytesIO(files[url].getvalue())
            style_collection.thumbnail.cache_clear()
            with patch.object(style_collection,"download",get):
                data=style_collection.thumbnail(url)
            return base64.b64decode(data.split(",")[1]),asked
        url=image(1)["url"]
        small=picture("WEBP",(20,30))
        self.assertEqual(fetch({url:picture("PNG",(900,900)),stored_thumb(url):small}),(small.getvalue(),[stored_thumb(url)]))
        data,asked=fetch({url:picture("PNG",(900,900))})
        self.assertEqual(asked,[stored_thumb(url),url])
        self.assertEqual(Image.open(io.BytesIO(data)).size,(400,400))
