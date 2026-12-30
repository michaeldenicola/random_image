"""Prompt partner: ideas drawn from the published prompts, style codes and settings."""
import json
import math
import random
import re
from array import array
from collections import Counter, defaultdict
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("prompt_rules.json").read_text(encoding="utf8"))
# Short links whose style image is gone. Written by hand after a check, so it can go out of date.
DEAD = json.loads(Path(__file__).with_name("dead_links.json").read_text(encoding="utf8"))
RULES["dead"] = DEAD["links"]
LINK = "https://s.mj.run/"
STOP = set("a an and are as at by for from her his in into is it its of on or she that the their to very was with".split())
FLAG = re.compile(r"(?:^|\s)--[a-z]", re.I)
PROFILE = re.compile(r"(?:^|\s)--(?:profile|personalize|p)[ \t]+([^\n]+)", re.I)
SETTINGS = ("ar", "stylize", "chaos", "weird", "raw")


def subject(prompt):
    """The description without its settings, including the labels old page scrapes repeat."""
    return " ".join(FLAG.split(prompt, maxsplit=1)[0].split())


def one_of(terms):
    plain = [t for t in terms if t.isascii()]
    other = [t for t in terms if not t.isascii()]
    return re.compile("|".join([r"\b(?:" + "|".join(map(re.escape, plain)) + r")\b"] + [re.escape(t) for t in other]))


MINOR = one_of(RULES["minors"]["characters"] + RULES["minors"]["young"])
AGE = re.compile(r"\b(?:[1-9]|1[0-7])[ -]?(?:years?[ -]old|y/?o)\b")
SUGGESTIVE = one_of(RULES["minors"]["suggestive"])


def off_limits(text):
    """A minor, or a character who is one, described in sexual terms. Never suggest these."""
    text = text.casefold()
    return bool((MINOR.search(text) or AGE.search(text)) and SUGGESTIVE.search(text))


def words(text):
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z0-9]+|[^\W\d_a-z]+", text.casefold()) if w not in STOP and len(w) > 1}


def profiles(row):
    """Profile codes from the published settings, or else from the prompt text."""
    found = row["flags"].get("profile")
    if not found:
        match = PROFILE.search(row["prompt"])
        found = match[1].split(" --")[0].split() if match else []
    return list(dict.fromkeys(c.split("::")[0] for c in found if re.fullmatch(r"(?!profile\b)(?:[a-z0-9]{7}|[mp]\d{4,24})(?:::-?[\d.]+)?", c)))


def tidy(model):
    """The catalog holds both "v9" and "v9.0" for one model."""
    return re.sub(r"\.0$", "", re.sub(r"^V(?=\d)", "v", model))


def family(model):
    return tidy(model).casefold()


class Partner:
    def __init__(self, library):
        self.library = library
        groups = {}
        self.hidden = set()
        for ident, row in library.images.items():
            text = subject(row["prompt"])
            if off_limits(text):
                self.hidden.add(ident)
            elif text:
                groups.setdefault(text.casefold(), []).append(ident)
        self.groups = list(groups.values())
        self.index = defaultdict(lambda: array("I"))
        self.phrases = Counter()
        sizes = []
        for n, ids in enumerate(self.groups):
            text = subject(library.images[ids[0]]["prompt"])
            found = words(text)
            sizes.append(len(found))
            for word in found:
                self.index[word].append(n)
            self.phrases.update(self.split(text))
        # Long prompts mention everything, so each word in them says less.
        middle = sum(sizes) / max(1, len(sizes))
        self.scale = [1 / (.4 + .6 * size / middle) if size > middle else 1 for size in sizes]
        self.profiles = defaultdict(list)
        self.codes = {}
        for ident, row in library.images.items():
            self.codes[ident] = profiles(row)
            for code in self.codes[ident]:
                self.profiles[code].append(ident)
        self.recipes = [dict(r, ids=self.recipe_images(r)) for r in RULES["recipes"]]

    @staticmethod
    def split(text):
        parts = (re.sub(r"\s+", " ", p).strip(" .:;\"'()").casefold() for p in re.split(r"[,.;\n]", text))
        return {p for p in parts if 3 < len(p) <= 42 and len(p.split()) <= 5 and "http" not in p and "::" not in p}

    def score(self, text):
        """Groups of matching prompts. Rare words count for more than common ones."""
        total = Counter()
        asked = words(text)
        matched = Counter()
        for word in asked:
            hits = self.index.get(word)
            if hits:
                weight = math.log(1 + len(self.groups) / len(hits))
                for n in hits:
                    total[n] += weight * self.scale[n]
                    matched[n] += 1
        for n in total:
            total[n] *= matched[n] / len(asked)
        return total

    def recipe_images(self, recipe):
        chosen = [i for i in recipe.get("ids", []) if i in self.library.images]
        if chosen:
            return chosen[:3]
        ids = self.library.styles.get((recipe.get("sref") or [""])[0], [])
        if recipe.get("find"):
            best = self.score(recipe["find"]).most_common(3)
            ids = [self.groups[n][0] for n, _ in best] or ids
        return [i for i in ids if i not in self.hidden][:3]

    def rank(self, scores, codes_of, everywhere, target, limit):
        """Codes used on the closest prompts first, then the most used ones on this model."""
        images = self.library.images
        by_code = defaultdict(list)
        for n, value in scores.items():
            for code in {c for i in self.groups[n] for c in codes_of(i)}:
                by_code[code].append((value, n))
        ranked = []
        for code, hits in by_code.items():
            hits.sort(reverse=True)
            ids = everywhere[code]
            value = sum(v for v, _ in hits[:3])
            value *= 1.5 if any(family(images[i]["model"]) == target for i in ids) else 1
            value *= 1.3 if any(images[i]["source"] != "likes" for i in ids) else 1
            ranked.append((value, code, [n for _, n in hits]))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        popular = Counter({code: sum(family(images[i]["model"]) == target for i in ids)
                           for code, ids in everywhere.items() if code not in by_code})
        ranked += [(0, code, []) for code, count in popular.most_common(limit * 40) if count]
        # Codes that were only ever used together make one card, because they made that look together.
        out = {}
        for _, code, near in ranked:
            together = tuple(everywhere[code])
            if together in out:
                out[together]["codes"].append(code)
            else:
                out[together] = self.card(code, everywhere[code], codes_of, near, target)
        # Nobody wants dozens of codes pasted into one prompt.
        cards, shown = [], set()
        for card in out.values():
            if card["ids"] and len(card["codes"]) <= 8 and tuple(card["ids"]) not in shown:
                shown.add(tuple(card["ids"]))
                cards.append(card)
        # Lead with codes already used on this model, and keep a third for close matches from others.
        here = [c for c in cards if c["here"]]
        others = [c for c in cards if not c["here"]]
        lead = here[:max(limit - limit // 3, limit - len(others))]
        return lead + others[:limit - len(lead)]

    def card(self, code, ids, codes_of, near, target):
        images = self.library.images
        # One image from each prompt first, so the three previews differ.
        closest = [[i for i in self.groups[n] if code in codes_of(i)] for n in near]
        return dict(codes=[code], count=len(ids),
                    here=sum(family(images[i]["model"]) == target for i in ids),
                    mine=sum(images[i]["source"] != "likes" for i in ids),
                    models=[m for m, _ in Counter(tidy(images[i]["model"]) for i in ids if images[i]["model"]).most_common(2)],
                    ids=list(dict.fromkeys([g[0] for g in closest] + [i for g in closest for i in g] +
                                           [i for i in ids if i not in self.hidden]))[:3])

    def usual(self, target, near):
        """Most common settings on this model, preferring the closest prompts and then your own work."""
        images = self.library.images
        pool = [i for i in near if family(images[i]["model"]) == target]
        basis = "close matches"
        if len(pool) < 12:
            pool = [i for i, r in images.items() if r["source"] == "created" and family(r["model"]) == target]
            basis = "your own images"
        found = {}
        for key in SETTINGS:
            values = Counter(images[i]["flags"][key][-1] for i in pool if images[i]["flags"].get(key))
            if values and sum(values.values()) * 2 >= len(pool):
                found[key] = values.most_common(1)[0][0]
        return dict(values=found, basis=basis, count=len(pool)) if found else None

    def suggest(self, q):
        images = self.library.images
        target = family(str(q.get("target", ""))[:20])
        text = str(q.get("text", ""))[:4096]
        idea = None
        if q.get("surprise"):
            pick = random.Random(str(q["surprise"])[:48])
            for _ in range(200):
                ids = pick.choice(self.groups)
                text = subject(images[ids[0]]["prompt"])
                if images[ids[0]]["source"] == "created" and 20 <= len(text) <= 300 and "http" not in text:
                    break
            idea = text
        scores = self.score(text)
        best = scores.most_common(400)
        close = [n for n, v in best if v >= best[0][1] * .45]
        near = [i for n in close for i in self.groups[n]]
        matches = [next((i for i in self.groups[n] if images[i]["source"] == "created"), self.groups[n][0])
                   for n in close[:12]]
        dead = {LINK + code for code in DEAD["links"]}
        styles = self.rank(scores, lambda i: [c for c in images[i]["codes"] if c not in dead],
                           {c: ids for c, ids in self.library.styles.items() if c not in dead}, target, 8)
        personal = self.rank(scores, lambda i: self.codes[i], self.profiles, target, 6)
        # The catalog may not record profile codes for newer models. Don't read that as "never used".
        known = any(c["here"] for c in personal) or any(
            family(images[i]["model"]) == target for ids in self.profiles.values() for i in ids)
        return dict(matches=matches, profilesKnown=known, styles=styles, profiles=personal, phrases=self.related(text, close),
                    usual=self.usual(target, near), recipes=self.recipes, idea=idea)

    def related(self, text, close):
        """Details that appear with these prompts more often than in the library overall."""
        if not close:
            return []
        images = self.library.images
        where = defaultdict(set)
        for n in close:
            for phrase in self.split(subject(images[self.groups[n][0]]["prompt"])):
                where[phrase].add(n)
        have = words(text)
        ranked = []
        for phrase, found in where.items():
            lift = len(found) * len(self.groups) / (len(close) * self.phrases[phrase])
            if len(found) > 1 and lift > 1.3 and words(phrase) - have:
                ranked.append((len(found) * math.log(lift), phrase))
        out = []
        for _, phrase in sorted(ranked, reverse=True):
            # Variations of one long prompt repeat the same details, so take one from each.
            if all(len(where[phrase] & where[p]) < .7 * len(where[phrase] | where[p]) for p in out):
                out.append(phrase)
        return out[:16]
