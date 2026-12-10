# How the 68 scanned statutes were turned into Markdown

Written 2026-12-10. This file says what was done, what was checked, and what was not, so a reader can decide how far to trust the `chapters/` text for these Acts. Every affected file carries `text_source: "Claude Haiku transcription of page images ... unverified"` in its front matter. Nothing here was checked against a printed or certified copy of any Act.

## Scope

The 68 Acts in the README "Gaps" list are image-only PDFs on laws.moj.gov.jm: no text layer, so text extraction returns nothing. Together they come to **2,598 pages and about 4.1 million characters** of Markdown.

## Pipeline (`scripts/jm_ocr.py`)

1. **fetch**: download each PDF from `https://laws.moj.gov.jm/library/statute/<slug>/download`. TLS is verified against the system roots plus the DigiCert intermediate the repo already uses (`jm_fetch.py`); verification is never disabled. Downloads resume with HTTP Range and are checked for a valid PDF. Five Acts returned HTTP 500 on the first pass and succeeded on retry.
2. **render**: each page is rasterised to a 150 dpi greyscale PNG (`pypdfium2`).
3. **transcribe**: pages are grouped in chunks of at most 12. One Claude Haiku subagent per chunk opens each page image with its image-reading tool and writes the Markdown, following [`haiku_instructions.md`](haiku_instructions.md): transcribe exactly as printed (keep spelling, punctuation and apparent typos); keep section labels; put margin side-notes on their own line before their section; drop running headers, footers, page numbers and the "[The inclusion of this page is authorized by ...]" line; join paragraphs that run across pages; render tables as ` | ` rows; write `[illegible]` rather than guess. Agents were told not to use OCR software or any other text source. 248 chunks were transcribed.
4. **assemble**: chunk outputs are concatenated in order. A paragraph split by a chunk boundary (previous text lacks end punctuation, next starts lowercase) is re-joined. Front matter records title, source URL, PDF URL, page count and retrieval date.

The text is a model's reading of an image. It is **not** verified against the printed law.

## What was checked

- **Method choice.** Apple Vision OCR (with a larger model checking flagged pages) was tried first and abandoned. Vision dropped lines and substituted real words, including a silent numeric error ("132 feet" read as "twenty feet"); dictionary checks caught only about 15% of wrong words. A five-Act trial with Haiku reading the images directly was far better, so it was used for all Acts. Nothing from the earlier attempts is in `chapters/`.
- **Completeness.** All 248 chunk files exist and none is empty. Characters per page are consistent across Acts (about 1,200-1,700; lowest on sparse pages), so no whole chunk looks truncated. Chunk-boundary joins were checked only by the continuation rule above.
- **Page spot-check.** Three random pages (DNA Evidence p.62, General Consumption Tax p.94, Banking Services p.76) were compared with their images: no discrepancies, including a reflowed table row. That is a very small sample; it is evidence, not a measured error rate.
- **Dictionary scan.** About 2.5% of word tokens are absent from a standard English word list. The ones reviewed were Latin species names (Plant Genetic Resources Acts), British spellings, place names and proper names in the UN sanctions lists. This screens for gross garbling only and cannot catch a real-word substitution.
- **Known error.** In the five-Act trial, "Minster" was transcribed for "Minister". Slips of this kind are expected at a low rate and are not otherwise located.

## Known limitations

- **No measured accuracy.** Treat numbers (fees, penalties, dates, section references) as candidates to verify against the PDF before relying on them.
- **Cropped scans.** Where a scan cuts off the page edge the agent wrote `[illegible]` (41 occurrences in 6 Acts: 30 in the Law Reform (Zones of Special Operations ...) Act, 6 in the Nuclear Safety Act, 2 in the Corr. for Customs Act, 1 each in Disaster Risk Management, Security Interests in Personal Property and Wills) and kept the rest of the word.
- **Banking Services Act:** the source PDF lacks printed pages 94 and 95 (the numbering jumps 93 to 96; cause unknown). The missing text (rest of s.95(2)-(3), Part XIX heading, ss.96-97, s.98(1)-(3)) was restored from the Financial Services Commission's copy of the Act as passed in 2014, a different edition from the 2019 revised one in the MoJ file, and is marked `[RESTORED TEXT ...]` in the chapter. Other PDFs were not checked for dropped pages.
- **Tables** (tariff schedules, sanctions lists, heritage schedules) are flattened to ` | ` rows and may have misaligned cells. One agent caught and fixed misaligned rows in the National Heroes Act schedule; others may remain.
- **Printed typos are kept on purpose** (for example "Montepelier", "Willian Gale", "sch" in NCC Act s.23G(1)).
- Italics and side-note placement follow the model's judgement.
- Two README entries (Protection of Plant Generic / Genetic Resources) are separate listings with near-identical text.

## Reproducing and re-checking

```
python3 scripts/jm_ocr.py fetch      # PDFs -> ../_raw/jm_ocr/<slug>/act.pdf
python3 scripts/jm_ocr.py render     # PNGs + chunk manifests in ../_raw/jm_ocr/_haiku/chunks/
# run one Haiku agent per manifest, following ocr/haiku_instructions.md
python3 scripts/jm_ocr.py assemble   # -> chapters/
```

To audit an Act, open its PDF page beside the chapter text and check numbers and defined terms first. `[illegible]` marks the places most in need of a human look.
