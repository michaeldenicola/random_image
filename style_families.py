"""Design families: pictures of yours that grew from one idea, grid by grid.

families.json lists them as {"families": [[[from, image_id, ...], ...], ...]}: one family is a list of grids in
order, and "from" is the position of the grid it was recorded as made from, or -1. A grid holds the pictures
Midjourney made together. Families only cover what was checked before publishing, so anything not listed is
simply not shown here.
"""
import json
import re
from pathlib import Path

from partner import off_limits, profiles, subject
from style_collection import stored_thumb, text_filter

CARDS = 12
FILE = Path(__file__).parent / "families.json"


def described(prompt):
    """The words of a prompt, without the image links in front of them."""
    return " ".join(re.sub(r"<?https?://\S+", "", subject(prompt)).split()).strip(" ,")


class Families:
    def __init__(self, library, families=None):
        self.library = library
        self.families = []
        self.member = {}
        if families is None:
            families = json.loads(FILE.read_text(encoding="utf8"))["families"]
        for grids in families:
            kept, place = [], {}
            for n, (source, *ids) in enumerate(grids):
                ids = [i for i in ids if i in library.images and not off_limits(library.images[i]["prompt"])]
                if ids:
                    place[n] = len(kept)
                    kept.append(dict(source=place.get(source, -1), ids=ids))
            ids = [i for grid in kept for i in grid["ids"]]
            if len(ids) < 2:
                continue
            words = [described(library.images[i]["prompt"]) for i in ids]
            dates = sorted(d for i in ids if (d := library.images[i]["date"]))
            for i in ids:
                self.member[i] = len(self.families)
            self.families.append(dict(grids=kept, ids=ids, title=max(words, key=words.count) or "Untitled",
                                      text=" ".join([*dict.fromkeys(words), *ids]).casefold(),
                                      first=dates[0] if dates else "", last=dates[-1] if dates else ""))

    def row(self, ident):
        row = self.library.images[ident]
        return dict(row, similar=ident in self.library.vectors, profiles=profiles(row), thumb=stored_thumb(row["url"]))

    def covers(self, family):
        """Up to three pictures, from different grids where there are several."""
        grids = [grid["ids"] for grid in family["grids"]]
        if len(grids) > 2:
            grids = [grids[0], grids[len(grids) // 2], grids[-1]]
        picked = [ids[n] for n in range(3) for ids in grids if n < len(ids)]
        return picked[:3]

    def page(self, q):
        number = self.member.get(q.get("familyOf"))
        if number is not None:
            return self.detail(self.families[number])
        matches = text_filter(str(q.get("text", ""))[:256].casefold().strip())
        found = [f for f in self.families if matches(f["text"])]
        if q.get("sort") == "new":
            found.sort(key=lambda f: f["last"], reverse=True)
        else:
            found.sort(key=lambda f: (len(f["grids"]), len(f["ids"])), reverse=True)
        offset = max(0, min(int(q.get("offset", 0)), max(0, (len(found) - 1) // CARDS * CARDS)))
        cards = [dict(id=f["ids"][0], title=f["title"][:160], ids=self.covers(f), grids=len(f["grids"]),
                      count=len(f["ids"]), first=f["first"], last=f["last"]) for f in found[offset:offset + CARDS]]
        rows = dict.fromkeys(i for card in cards for i in card["ids"])
        return dict(total=len(found), offset=offset, rows=[self.row(i) for i in rows], families=dict(cards=cards))

    def detail(self, family):
        images = self.library.images
        grids, seen = [], set()
        for grid in family["grids"]:
            first = images[grid["ids"][0]]
            words = " ".join(re.findall(r"\w+", described(first["prompt"]).casefold()))
            grids.append(dict(same=words in seen, source=grid["source"], ids=grid["ids"], date=first["date"], model=first["model"],
                              prompt=described(first["prompt"])))
            seen.add(words)
        return dict(total=len(family["ids"]), offset=0, rows=[self.row(i) for i in family["ids"]],
                    families=dict(title=family["title"], grids=grids, first=family["first"], last=family["last"]))
