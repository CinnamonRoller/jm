"""Step 5: extract cross-references and resolve them against the parsed corpus.

Usage:  python3 scripts/jm_refs.py [--structure analysis/structure.json] [--out analysis/refs.json]

Reference kinds
  internal   "section 12", "sections 4 and 9(2)", "section 7 of this Act"   -> checked against the same Act
  external   "section 5 of the Companies Act"                              -> checked against that Act, if in corpus
  act        "the Companies Act" with no section                            -> checked only that the Act is known
Only text inside parsed sections is scanned, so contents lists and schedules are not read.
Every reference keeps its source section and line so a human can look it up.
"""
import argparse, json, os, re, sys

LIST = r"\d{1,3}[A-Z]{0,3}(?:\s*\(\s*[0-9a-zA-Z]{1,4}\s*\))*(?:\s*(?:,|and|or|to|–|-)\s*\d{1,3}[A-Z]{0,3}(?:\s*\(\s*[0-9a-zA-Z]{1,4}\s*\))*)*"
W = r"(?:[A-Z][\w'\u2019.-]*|of|the|and|for|in|to|on|by|against|with|from|relating|respecting)"
NAME = r"(?:[A-Z][\w'\u2019.-]*(?:\s+" + W + r"){0,11}?\s+(?:Act|Law|Order|Ordinance)|Act)"
SEC_REF = re.compile(
    r"\bsections?\s+(?P<list>" + LIST + r")"
    r"(?P<of>\s+of\s+(?:this\s+Act|the\s+(?P<act>" + NAME + r")(?:\s*,?\s*(?:19|20)\d\d)?))?")
ACT_REF = re.compile(r"\bthe\s+(?P<act>[A-Z][\w'\u2019.-]*(?:\s+" + W + r"){0,11}?\s+Act)\b(?:\s*,?\s*(?:19|20)\d\d)?")
ITEM = re.compile(r"(\d{1,3})([A-Z]{0,3})((?:\s*\(\s*[0-9a-zA-Z]{1,4}\s*\))*)")


def norm(t):
    t = t.lower().replace("’", "'")
    t = re.sub(r"\b(19|20)\d\d\b", " ", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    t = re.sub(r"^(the )+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def gap_titles(readme):
    out = []
    if os.path.exists(readme):
        txt = open(readme, encoding="utf-8").read()
        sect = txt.split("## Gaps", 1)[-1].split("## Not covered", 1)[0]
        out = [m.group(1) for m in re.finditer(r"^- (.+?) — <https", sect, re.M)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--structure", default="analysis/structure.json")
    ap.add_argument("--out", default="analysis/refs.json")
    ap.add_argument("--readme", default="README.md")
    a = ap.parse_args()
    acts = json.load(open(a.structure, encoding="utf-8"))["acts"]
    by_title = {}
    for x in acts:
        n = norm(x["title"])
        # some titles omit the word "Act" ("The Sale of Goods"), citations include it
        for variant in {n, n + " act", re.sub(r" act$", "", n)}:
            by_title.setdefault(variant, x["slug"])
    by_slug = {x["slug"]: x for x in acts}
    gaps = {}
    for t in gap_titles(a.readme):
        n = norm(t)
        for variant in {n, n + " act", re.sub(r" act$", "", n)}:
            gaps[variant] = t
    refs, act_mentions = [], []
    for act in acts:
        lines = open(act["path"], encoding="utf-8").read().split("\n")
        known = set(act["contents_keys"]) | {s["key"] for s in act["sections"]}
        subs = {s["key"]: set(s["subsections"]) for s in act["sections"]}
        self_title = norm(act["title"])
        for s in act["sections"]:
            text = " ".join(lines[s["line"] - 1:s["end_line"]])
            text = re.sub(r"\s+", " ", text)
            for m in SEC_REF.finditer(text):
                act_name = m.group("act")
                kind = "internal"
                target_slug = act["slug"]
                target_status = "same_act"
                if act_name:
                    n = norm(act_name)
                    if n == self_title or n == "act":
                        pass
                    elif n in by_title:
                        kind, target_slug, target_status = "external", by_title[n], "in_corpus"
                    elif n in gaps:
                        kind, target_slug, target_status = "external", None, "act_in_gap_list"
                    else:
                        kind, target_slug, target_status = "external", None, "act_unknown"
                for it in ITEM.finditer(m.group("list")):
                    key = it.group(1) + it.group(2)
                    sub = re.findall(r"\(\s*([0-9a-zA-Z]{1,4})\s*\)", it.group(3))
                    r = {"source": act["slug"], "source_section": s["key"], "line": s["line"], "kind": kind,
                         "target_act": target_slug, "target_status": target_status, "target_section": key,
                         "target_sub": sub[0] if sub else None, "text": text[max(0, m.start() - 30):m.end() + 10][:140]}
                    if target_slug and target_slug in by_slug:
                        t = by_slug[target_slug]
                        tk = set(t["contents_keys"]) | {z["key"] for z in t["sections"]}
                        r["target_exists"] = key in tk
                        # OCR often reads "(1)" / "(l)" as part of the number: "27 (1)" -> "271"
                        r["ocr_variant"] = bool(key not in tk and (key == "0" or (len(key) > 1 and key[-1] in "1lI" and key[:-1] in tk)))
                        r["target_max"] = t["max_section"]
                        r["target_coverage"] = t["coverage"]
                        if key in tk and r["target_sub"] and key in {z["key"] for z in t["sections"]}:
                            ts = {z["key"]: set(z["subsections"]) for z in t["sections"]}[key]
                            r["sub_exists"] = (r["target_sub"] in ts) if ts else None
                    refs.append(r)
            for m in ACT_REF.finditer(text):
                n = norm(m.group("act"))
                if n == self_title:
                    continue
                st = "in_corpus" if n in by_title else ("act_in_gap_list" if n in gaps else "act_unknown")
                act_mentions.append({"source": act["slug"], "source_section": s["key"], "name": m.group("act"),
                                     "norm": n, "status": st})
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump({"refs": refs, "act_mentions": act_mentions, "gap_titles": sorted(gaps.values())},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{len(refs)} section references, {len(act_mentions)} Act-name mentions -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
