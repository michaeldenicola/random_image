"""Offline checks for the prompt partner's suggestions and published rules."""
import shutil
import subprocess
import unittest
from pathlib import Path
from partner import Partner, RULES, off_limits, profiles, subject
from style_collection import Collection, HOST


def image(n,prompt,model="Niji 6",source="created"):
    return dict(image_id=f"job_{n}",job_id="job",url=f"https://{HOST}/{source}/{n}.png",source=source,
                created_at="2026-01-01",prompt=prompt,model_version=model)


class PartnerTest(unittest.TestCase):
    def setUp(self):
        rows=[image(0,"red dragon over a castle, soft light --sref 11 --niji 6"),
              image(1,"red dragon in a cave, soft light, gold coins --sref 22 --p abc1234","Niji 8"),
              image(2,"green dragon, soft light --sref 33 44","Niji 8","likes")]
        rows+=[image(n,f"portrait number{n}, plain wall --sref 55","Niji 8") for n in range(3,20)]
        self.partner=Partner(Collection(rows))

    def ask(self,**q):
        return self.partner.suggest(dict(dict(target="Niji 8",text=""),**q))

    def test_closest_first(self):
        found=self.ask(text="Red dragons")
        self.assertEqual(set(found["matches"][:2]),{"job_0","job_1"})
        self.assertEqual([c["codes"] for c in found["styles"]],[["22"],["33","44"],["55"],["11"]])
        self.assertEqual((found["styles"][0]["here"],found["styles"][-1]["here"]),(1,0))
        self.assertEqual(found["profiles"][0]["codes"],["abc1234"])
        self.assertIn("soft light",found["phrases"])

    def test_nothing_typed_or_known(self):
        for text in ("","zzz"):
            found=self.ask(text=text)
            self.assertEqual((found["matches"],found["phrases"]),([],[]))
            self.assertEqual(found["styles"][0]["codes"],["55"])

    def test_old_scrape(self):
        text="a cat\n--ar 2:3\n ar 2:3\n--profile bows3wl\n profile bows3wl"
        self.assertEqual(subject(text),"a cat")
        self.assertEqual(profiles(dict(flags={},prompt=text)),["bows3wl"])
        self.assertEqual(profiles(dict(flags={},prompt="x --profile bows3wl profile bows3wl")),["bows3wl"])
        self.assertEqual(profiles(dict(flags={},prompt="x --p riqodos m7123456")),["riqodos","m7123456"])
        self.assertEqual(profiles(dict(flags={"profile":["ab12cd3::2"]},prompt="x")),["ab12cd3"])

    def test_unrecorded_profiles(self):
        self.assertTrue(self.ask()["profilesKnown"])
        self.assertFalse(self.ask(target="v9")["profilesKnown"])

    def test_two_names_for_one_model(self):
        rows=[image(n,f"owl {n} --sref 7 --p abc1234",m) for n,m in enumerate(["v9","v9.0","V9"])]
        found=Partner(Collection(rows)).suggest(dict(text="owl",target="v9"))
        for card in (found["styles"][0],found["profiles"][0]):
            self.assertEqual((card["here"],card["models"]),(3,["v9"]))

    def test_left_out(self):
        self.assertTrue(off_limits("Teenage girl, provocative"))
        self.assertFalse(off_limits("Seductive woman, 35 years old"))
        rows=[image(0,"schoolgirl, provocative, owl --sref 9"),image(1,"owl on a branch --sref 7")]
        found=Partner(Collection(rows)).suggest(dict(text="owl",target="Niji 6"))
        self.assertEqual(found["matches"],["job_1"])
        self.assertEqual([c["codes"] for c in found["styles"]],[["7"]])

    def test_rules(self):
        for model in RULES["models"]:
            self.assertTrue(model["flag"].startswith("--"))
            self.assertIn("sref",model["allow"])

    @unittest.skipUnless(shutil.which("node"),"Node is not installed")
    def test_prompt_writer(self):
        subprocess.run(["node",str(Path(__file__).with_name("test_partner.js"))],check=True)


if __name__=="__main__":
    unittest.main()
