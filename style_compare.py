"""Style and profile codes used on more than one Niji version, for the side-by-side page."""
import re
from collections import defaultdict

from partner import off_limits, profiles, subject
from style_collection import stored_thumb

NIJI = re.compile(r"niji (\d+)", re.I)
CARDS = 12


def version(row):
    match = NIJI.fullmatch(row["model"])
    return int(match[1]) if match else 0


class Compare:
    def __init__(self, library):
        self.library = library
        self.profiles = {}
        found = defaultdict(lambda: defaultdict(list))
        for ident, row in library.images.items():
            number = version(row)
            if number:
                self.profiles[ident] = profiles(row)
                for kind, codes in (("sref", row["codes"]), ("profile", self.profiles[ident])):
                    for code in codes:
                        found[kind, code][number].append(ident)
        # Codes that were only ever used together say the same thing, so they share one card.
        groups = {}
        for (kind, code), sides in found.items():
            if len(sides) > 1:
                groups.setdefault((kind, *(tuple(sides[n]) for n in sorted(sides))), []).append(code)
        self.cards = [self.card(key[0], codes, found[key[0], codes[0]]) for key, codes in groups.items()]
        # Codes with a matching prompt compare best, then the ones with most images on their second version.
        self.cards.sort(key=lambda c: (not c["shared"], -sorted(map(len, c["sides"].values()))[-2], c["codes"][0]))
        self.find = {(c["kind"], code): c for c in self.cards for code in c["codes"]}

    def card(self, kind, codes, sides):
        images = self.library.images
        texts = defaultdict(lambda: defaultdict(list))
        for number, ids in sides.items():
            for ident in ids:
                texts[subject(images[ident]["prompt"]).casefold()][number].append(ident)
        shared = [by for text, by in texts.items() if text and len(by) > 1]
        shared.sort(key=lambda by: (-len(by), -sum(map(len, by.values()))))
        used = {i for by in shared for ids in by.values() for i in ids}
        others = {n: self.varied(kind, [i for i in ids if i not in used]) for n, ids in sides.items()}
        return dict(kind=kind, codes=codes, sides=dict(sorted(sides.items())), shared=shared, others=others)

    def varied(self, kind, ids):
        """Images that used fewest codes come first, one from each prompt before any repeats."""
        images = self.library.images
        codes = lambda i: self.profiles[i] if kind == "profile" else images[i]["codes"]
        seen = defaultdict(int)
        order = []
        for ident in sorted(ids, key=lambda i: len(codes(i))):
            text = subject(images[ident]["prompt"]).casefold()
            order.append((seen[text], len(order), ident))
            seen[text] += 1
        return [ident for _, _, ident in sorted(order)]

    def covers(self, card):
        """One image per version, from the same prompt where there is one."""
        images = self.library.images
        out = []
        for number in card["sides"]:
            ids = [i for by in card["shared"][:1] for i in by.get(number, [])] + card["others"][number] + card["sides"][number]
            out.append(next((i for i in ids if not off_limits(images[i]["prompt"])), None))
        return out

    def row(self, ident):
        row = self.library.images[ident]
        return dict(row, similar=bool(self.library.neighbors.get(ident)), profiles=self.profiles[ident],
                    thumb=stored_thumb(row["url"]))

    def page(self, q):
        chosen = self.find.get((q.get("compareType"), q.get("compareCode")))
        if chosen:
            return self.detail(chosen, max(12, min(int(q.get("more", 12)), 1200)))
        kind = q.get("compareType")
        text = str(q.get("text", ""))[:256].casefold().strip()
        cards = [c for c in self.cards if (not kind or c["kind"] == kind)
                 and any(text in code.casefold() for code in c["codes"])]
        offset = max(0, min(int(q.get("offset", 0)), max(0, (len(cards) - 1) // CARDS * CARDS)))
        out = [dict(kind=c["kind"], codes=c["codes"], shared=len(c["shared"]), ids=self.covers(c),
                    versions=[dict(name=f"Niji {n}", count=len(ids)) for n, ids in c["sides"].items()])
               for c in cards[offset:offset + CARDS]]
        rows = dict.fromkeys(i for c in out for i in c["ids"] if i)
        return dict(total=len(cards), offset=offset, rows=[self.row(i) for i in rows], compare=dict(cards=out))

    def detail(self, card, size):
        numbers = list(card["sides"])
        shared = [dict(prompt=subject(self.library.images[next(iter(by.values()))[0]]["prompt"]),
                       ids=[by.get(n, [])[:4] for n in numbers]) for by in card["shared"][:size]]
        others = [card["others"][n][:size] for n in numbers]
        rows = dict.fromkeys([i for s in shared for ids in s["ids"] for i in ids] + [i for ids in others for i in ids])
        more = len(card["shared"]) > size or any(len(card["others"][n]) > size for n in numbers)
        return dict(total=len(rows), offset=0, rows=[self.row(i) for i in rows],
                    compare=dict(kind=card["kind"], codes=card["codes"], shared=shared, others=others, more=more,
                                 versions=[dict(name=f"Niji {n}", count=len(card["sides"][n])) for n in numbers]))
