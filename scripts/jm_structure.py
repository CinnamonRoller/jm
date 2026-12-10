"""Step 4: parse the Markdown statutes into a section index.

Usage:  python3 scripts/jm_structure.py [--out analysis/structure.json] [files...]

For every Act (default: constitution/*.md and chapters/*.md) this finds section starts,
keeps the best candidate for each section number, and records how trustworthy the parse is.

The converted text is publisher OCR, so section markers appear in several shapes:
    **128.** (1) text          bold marker (the converter's own)
    129.-(1) text              plain marker with dash
    **34.** Short title.       table-of-contents entry (same numbers as the body)
Heuristics (all reported, none silent):
  * the schedules are cut off, so schedule paragraph numbers are not read as sections;
  * for a repeated number, the candidate with the longest text wins (body beats contents list);
  * the winners are checked against a longest-increasing-subsequence of section keys, and
    anything outside it is flagged `in_sequence: false`.
"""
import argparse, bisect, glob, json, os, re, sys

SEC_RE = re.compile(r"^\**\s*(\d{1,3})\s*([A-Z]{0,3})\s*\.\s*\**\s*(?:[-–—]\s*)?(.*)$")
# OCR often reads the "(1)" after "N.-" as "41)", "l)" or "I)": "4.41) Subject to ..."
OCR_SUB1 = re.compile(r"^(?:41|4l|4I|\(?[lI1])\)")
# marginal note and section number share a line: "Length of 129.-(1) Any provision ..."
MID_RE = re.compile(r"^(?P<pre>.{0,90}?)\b(\d{1,3})\s*([A-Z]{0,3})\s*[.,]\s*(?:[-\u2013\u2014]\s*)?\(\s*1\s*\)(?P<rest>.*)$")
SUB_RE = re.compile(r"^\(\s*(\d{1,3}[A-Z]{0,2})\s*\)")
SCHED_RE = re.compile(r"^#+\s*(?:THE\s+)?(?:FIRST\s+SCHEDULE|SCHEDULES?)\b", re.I)


def front_matter(lines):
    meta, i = {}, 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                break
            if ":" in lines[i]:
                k, v = lines[i].split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        i += 1
    return meta, i


def key_of(num, suf):
    return (int(num), suf)


def key_str(k):
    return f"{k[0]}{k[1]}"


def lis_indices(keys):
    """Indices of one longest strictly increasing subsequence of `keys`."""
    tails, tail_idx, prev = [], [], [-1] * len(keys)
    for i, k in enumerate(keys):
        j = bisect.bisect_left(tails, k)
        if j == len(tails):
            tails.append(k); tail_idx.append(i)
        else:
            tails[j] = k; tail_idx[j] = i
        prev[i] = tail_idx[j - 1] if j else -1
    out, i = [], tail_idx[-1] if tail_idx else -1
    while i != -1:
        out.append(i); i = prev[i]
    return set(out)


def parse_act(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    meta, start = front_matter(lines)
    n = len(lines)
    end = n
    for i in range(max(start, int(n * 0.4)), n):
        if SCHED_RE.match(lines[i]):
            end = i
            break
    cands = []
    for i in range(start, end):
        t = lines[i].strip()
        m = SEC_RE.match(t)
        if m and (m.group(3) or lines[i].lstrip().startswith("**")):
            rest_ = m.group(3)
            if OCR_SUB1.match(rest_):
                rest_ = "(1)" + OCR_SUB1.sub("", rest_, count=1)
            cands.append((i, key_of(m.group(1), m.group(2)), rest_))
            continue
        m = MID_RE.match(t)
        if m:
            cands.append((i, key_of(m.group(2), m.group(3)), "(1)" + m.group("rest")))
    spans = []
    for c, (i, k, rest) in enumerate(cands):
        j = cands[c + 1][0] if c + 1 < len(cands) else end
        spans.append(sum(len(x) for x in lines[i:j]))
    # Contents lists: runs of >= 8 short, closely spaced candidates whose numbers recur later in the body.
    toc = set()
    c = 0
    while c < len(cands):
        d = c
        while (d + 1 < len(cands) and spans[d] < 250 and spans[d + 1] < 250
               and cands[d + 1][0] - cands[d][0] <= 12):
            d += 1
        if d - c + 1 >= 8:
            run_keys = {cands[x][1] for x in range(c, d + 1)}
            later = {cands[x][1] for x in range(d + 1, len(cands))}
            if len(run_keys & later) >= 0.5 * len(run_keys):
                toc.update(range(c, d + 1))
        c = d + 1
    best = {}
    for c, (i, k, rest) in enumerate(cands):
        if c in toc:
            continue
        if k not in best or spans[c] > best[k][1]:
            best[k] = (c, spans[c])
    chosen = sorted((cands[c][0], cands[c][1], cands[c][2], span) for c, span in best.values())
    # Recovery pass: a number missing between two found neighbours is looked for in the lines between
    # them, as "N.-" / "N. (" / "**N.**" anywhere near the start of a line (OCR often mangles the "(1)").
    recovered = set()
    kept = [c for c in chosen]
    kept.sort()
    have = {k for _, k, _, _ in kept}
    for pos in range(len(kept) - 1):
        lo_i, lo_k = kept[pos][0], kept[pos][1]
        hi_i, hi_k = kept[pos + 1][0], kept[pos + 1][1]
        if lo_k[1] or hi_k[1] or not (lo_k[0] + 1 < hi_k[0] <= lo_k[0] + 40):
            continue
        for n_ in range(lo_k[0] + 1, hi_k[0]):
            if (n_, "") in have:
                continue
            pat = re.compile(r"(?<![\d(\-])\b" + str(n_) + r"\s*\.\s*(?:[-\u2013\u2014]|\(|\*\*)")
            for li in range(lo_i + 1, hi_i):
                t = lines[li].strip()
                m = pat.search(t[:100])
                if m and not t.startswith("#"):
                    chosen.append((li, (n_, ""), t[m.end():m.end() + 80], 0))
                    recovered.add((n_, ""))
                    have.add((n_, ""))
                    break
    # Some converted files put a schedule heading mid-document and the remaining sections after it.
    # Look past the cut only for numbers still missing below the last section found, and only for
    # strict markers at the start of a line.
    if end < n and chosen:
        top_found = max(k[0] for _, k, _, _ in chosen)
        for n_ in range(1, top_found):
            if (n_, "") in have:
                continue
            pat = re.compile(r"^\**\s*" + str(n_) + r"\s*\.\s*(?:\*\*\s*)?(?:[-\u2013\u2014]\s*)?\(\s*1\s*\)")
            pat2 = re.compile(r"^\*\*" + str(n_) + r"\.\*\*\s+\S")
            for li in range(end, n):
                t = lines[li].strip()
                if pat.match(t) or pat2.match(t):
                    chosen.append((li, (n_, ""), re.sub(r"^\**\s*\d+\s*\.\s*\**\s*[-\u2013\u2014]?\s*", "", t)[:80], 0))
                    recovered.add((n_, ""))
                    have.add((n_, ""))
                    break
    chosen.sort()
    keep = lis_indices([k for _, k, _, _ in chosen])
    sections = []
    for idx, (i, k, rest, span) in enumerate(chosen):
        # text runs to the next *candidate* line of any kind, so contents-list lines do not swallow it
        nxt = [ci for ci, _, _ in cands if ci > i]
        nxt += [ci for ci, _, _, _ in chosen if ci > i]
        j = min(nxt) if nxt else (end if i < end else n)
        if i < end:
            j = min(j, end)
        body = "\n".join(lines[i:j])
        subs = sorted({m.group(1) for ln in lines[i:j] for m in [SUB_RE.match(ln.strip())] if m})
        if not subs:
            subs = sorted({m.group(1) for m in re.finditer(r"\((\d{1,3}[A-Z]{0,2})\)", body[:400])})[:1]
        sections.append({"key": key_str(k), "line": i + 1, "end_line": j, "chars": len(body),
                         "heading": rest[:120], "in_sequence": idx in keep, "recovered": k in recovered, "subsections": subs})
    keys = [key_of(re.match(r"(\d+)(.*)", s["key"]).group(1), re.match(r"(\d+)(.*)", s["key"]).group(2)) for s in sections]
    contents_keys = sorted({key_str(cands[x][1]) for x in toc}, key=lambda t: (int(re.match(r"\d+", t).group()), t))
    body_keys = {s["key"] for s in sections}
    known = body_keys | set(contents_keys)
    nums = sorted({int(re.match(r"\d+", t).group()) for t in known})
    # A stray high number (OCR read "6.-(1)" as "236.-(1)") must not set the Act's last section:
    # drop top values that sit far above the next one down.
    sane = list(nums)
    while len(sane) >= 3 and sane[-1] - sane[-2] > max(20, 0.25 * sane[-2]):
        sane.pop()
    top = sane[-1] if sane else 0
    present = {x for x in nums if x <= top}
    missing = [x for x in range(1, top + 1) if x not in present]
    cand_counts = {}
    for _, k, _ in cands:
        cand_counts[k] = cand_counts.get(k, 0) + 1
    repeated = sorted(key_str(k) for k, v in cand_counts.items() if v > 1)
    return {
        "slug": os.path.splitext(os.path.basename(path))[0],
        "path": path.replace(os.sep, "/"),
        "title": meta.get("title", ""),
        "pages": meta.get("pages", ""),
        "body_end_line": end + 1,
        "n_sections": len(sections),
        "max_section": top,
        "missing_numbers": missing,
        "n_out_of_sequence": sum(1 for s in sections if not s["in_sequence"]),
        "repeated_markers": repeated,
        "n_contents_entries": len(toc),
        "n_recovered": len(recovered),
        "contents_keys": contents_keys,
        "n_known_keys": len(known),
        "body_only_coverage": round(len({int(re.match(r"\d+", t).group()) for t in body_keys}) / top, 3) if top else 0.0,
        "coverage": round(len(present) / top, 3) if top else 0.0,
        "sections": sections,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--out", default="analysis/structure.json")
    a = ap.parse_args()
    files = a.files or sorted(glob.glob("constitution/*.md") + glob.glob("chapters/*.md"))
    acts = [parse_act(p) for p in files]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"acts": acts}, f, ensure_ascii=False, indent=1)
    ok = sum(1 for x in acts if x["n_sections"])
    print(f"{len(acts)} Acts, {ok} with sections, {sum(x['n_sections'] for x in acts)} sections -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
