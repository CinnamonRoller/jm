#!/usr/bin/env python3
"""Transcribe the scanned statutes (the README "Gaps" list) with Claude Haiku reading page images.

Pipeline (each step resumable; work dir defaults to ../_raw/jm_ocr, override with JM_OCR):
  list                  print the slugs parsed from the README gap list
  fetch  [slug ...]     download PDFs (TLS verified with the repo's DigiCert intermediate)
  render [slug ...]     PDF -> 150 dpi greyscale page PNGs, plus one manifest per <=12-page chunk
                        (<work>/_haiku/chunks/<slug>__NN.txt: output path + page image paths)
  (transcribe)          one Haiku subagent per manifest follows ocr/haiku_instructions.md and writes
                        <work>/_haiku/out/<slug>__NN.md  (done by the agent harness, not by this script)
  assemble [slug ...]   join chunk outputs -> chapters/<slug-without-the->.md with front matter
See ocr/METHOD.md for what was done and how reliable it is.
Needs: requests, certifi, bs4, lxml, pypdfium2, pillow.
"""
import json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
WORK = os.environ.get("JM_OCR", os.path.join(REPO, "..", "_raw", "jm_ocr"))
BASE = "https://laws.moj.gov.jm"
UA = "LawCodex/1.0 (+https://github.com/LawCodex)"
RETRIEVED = time.strftime("%Y-%m-%d")
CHUNK = 12


def gap_list():
    out = []
    txt = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
    gaps = txt.split("## Gaps", 1)[1].split("\n## ", 1)[0]
    for m in re.finditer(r"^- (.+?) — <(https://laws\.moj\.gov\.jm/library/statute/([^>]+))>", gaps, re.M):
        out.append({"title": m.group(1).strip(), "url": m.group(2), "slug": m.group(3)})
    return out


def pick(args):
    items = gap_list()
    return [i for i in items if i["slug"] in args] if args else items


def sdir(slug, *p):
    d = os.path.join(WORK, slug, *p)
    os.makedirs(d, exist_ok=True)
    return d


def session():
    import requests, certifi
    bundle = os.path.join(WORK, "cabundle.pem")
    os.makedirs(WORK, exist_ok=True)
    if not os.path.exists(bundle):
        der = requests.get("http://cacerts.digicert.com/DigiCertGlobalG2TLSRSASHA2562020CA1-1.crt",
                           headers={"User-Agent": UA}, timeout=60).content
        pem = subprocess.run(["openssl", "x509", "-inform", "der"], input=der, capture_output=True, check=True).stdout
        open(bundle, "wb").write(open(certifi.where(), "rb").read() + b"\n" + pem)
    s = requests.Session()
    s.headers["User-Agent"] = UA
    s.verify = bundle
    return s


def pdf_valid(path):
    try:
        import pypdfium2 as pdfium
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 2048))
            if b"%%EOF" not in f.read():
                return False
        return len(pdfium.PdfDocument(path)) > 0
    except Exception:
        return False


def cmd_fetch(items):
    s = session()
    for it in items:
        path = os.path.join(sdir(it["slug"]), "act.pdf")
        if os.path.exists(path) and pdf_valid(path):
            print(it["slug"], "have", flush=True)
            continue
        ok = False
        for attempt in range(6):
            try:
                url = f"{BASE}/library/statute/{it['slug']}/download"
                part = path + ".part"
                have = os.path.getsize(part) if os.path.exists(part) else 0
                hdr = {"Range": f"bytes={have}-"} if have else {}
                with s.get(url, headers=hdr, stream=True, timeout=120) as r:
                    if r.status_code == 200:
                        have, mode = 0, "wb"
                    elif r.status_code == 206:
                        mode = "ab"
                    elif r.status_code == 416:
                        os.replace(part, path); ok = pdf_valid(path); break
                    else:
                        print(it["slug"], "HTTP", r.status_code, flush=True); time.sleep(5 * (attempt + 1)); continue
                    with open(part, mode) as f:
                        for chunk in r.iter_content(65536):
                            f.write(chunk)
                os.replace(part, path)
                ok = pdf_valid(path)
                if ok:
                    break
                os.remove(path)
            except Exception as e:
                print(it["slug"], "err", e, flush=True)
                time.sleep(5 * (attempt + 1))
        print(it["slug"], "ok" if ok else "FAILED", os.path.getsize(path) if os.path.exists(path) else 0, flush=True)
        time.sleep(1.0)



def hdir(*p):
    d = os.path.join(WORK, "_haiku", *p)
    os.makedirs(d, exist_ok=True)
    return d


def cmd_render(items):
    import pypdfium2 as pdfium
    for it in items:
        pdf = os.path.join(WORK, it["slug"], "act.pdf")
        if not os.path.exists(pdf):
            continue
        doc = pdfium.PdfDocument(pdf)
        n = len(doc)
        pd = sdir(it["slug"], "pages")
        for i in range(n):
            f = os.path.join(pd, f"p{i+1:03d}.png")
            if not os.path.exists(f):
                doc[i].render(scale=150 / 72).to_pil().convert("L").save(f)
        for k, a in enumerate(range(0, n, CHUNK)):
            cid = f"{it['slug']}__{k+1:02d}"
            imgs = [os.path.join(pd, f"p{i+1:03d}.png") for i in range(a, min(n, a + CHUNK))]
            out = os.path.join(hdir("out"), cid + ".md")
            open(os.path.join(hdir("chunks"), cid + ".txt"), "w").write(
                "OUTPUT: " + out + "\nPAGE IMAGES (in order):\n" + "\n".join(imgs) + "\n")
        print(it["slug"], n, "pages", flush=True)


def chunks_of(slug):
    return sorted(f[:-4] for f in os.listdir(hdir("chunks")) if f.startswith(slug + "__"))


def join(parts):
    """Join chunk texts; a paragraph split by a chunk boundary (no end punctuation, next starts lowercase) is re-joined."""
    body = parts[0]
    for p in parts[1:]:
        if p and not re.search(r"[.:;)\]_]\s*$", body) and re.match(r"[a-z]", p):
            body += " " + p
        else:
            body += "\n\n" + p
    return body


def cmd_assemble(items):
    for it in items:
        ids = chunks_of(it["slug"])
        outs = [os.path.join(hdir("out"), c + ".md") for c in ids]
        if not ids or not all(os.path.exists(o) for o in outs):
            print(it["slug"], "incomplete, skipped", flush=True)
            continue
        parts = []
        for o in outs:
            t = open(o, encoding="utf-8").read().strip()
            t = re.sub(r"^```\w*\n|\n```$", "", t)
            parts.append(re.sub(r"^# .*\n+", "", t, count=1))
        npages = sum(1 for c in ids for l in open(os.path.join(hdir("chunks"), c + ".txt")) if l.strip().endswith(".png"))
        name = re.sub(r"^the-", "", it["slug"])
        title = it["title"].replace('"', "'")
        fm = ("---\n" f'title: "{title}"\n' "type: act\njurisdiction: jm\nlanguage: en\n"
              f'source: "{it["url"]}"\n' f'source_pdf: "{it["url"]}/download"\n'
              'text_source: "Claude Haiku transcription of page images of the scanned official PDF (no text layer existed); unverified, may contain transcription errors"\n'
              f"pages: {npages}\n" f"retrieved: {RETRIEVED}\n---\n\n")
        open(os.path.join(REPO, "chapters", name + ".md"), "w", encoding="utf-8").write(fm + f"# {title}\n\n" + join(parts) + "\n")
        print(name, npages, "pages", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    items = pick(sys.argv[2:])
    if cmd == "list":
        for i in items:
            print(i["slug"])
        print(len(items), "Acts")
    else:
        globals()["cmd_" + cmd](items)
