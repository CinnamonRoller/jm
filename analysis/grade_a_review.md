# Manual review of grade A findings

Grade A = a reference to a section that was not found in an Act whose sections were otherwise well recovered (60 after the parser changes below).
**Result: none of the 60 is a confirmed drafting error.**

I searched each target Act's text for any marker of the missing section number (`N.-`, `N.(`, `**N.**` near a line start). Only 5 of the 63 grade A rows (before the last parser fix) had any such marker, and three of those were parser misses that are now fixed or noted:

| Case | Cause | Status |
|---|---|---|
| drug-offences-forfeiture-of-proceeds-act s44 | marker OCR'd as `44,(1)` (comma) | fixed in parser |
| spirit-licence-act s35 | text is a marginal citation `*23/1993 s. 35.*`, not a section | false hit of my search; the reference itself is unresolved |
| public-defender-interim-act s1 / s21 | digits split by OCR: `2 1 .--( 1)` and `1 8` | not fixed (limitation: digits separated by spaces) |

For the remaining ~55 there is no marker text at all in the converted file: the section heading line was lost or garbled by OCR. Examples: Constitution Order in Council s90 and s98-99 (cited 6+ times, the Constitution clearly contains them), Parish Councils Act s24/28/31, Larceny Act s28/37, Shipping Act s89/261.
Treat these as **OCR losses in the corpus**, not errors in the law. Confirming any of them needs the official PDF page, so the OCR project should re-run those pages first (list: `analysis/dangling_internal.csv`, grade A).

## Changes to the parser made during this review
- `4.41) text`: OCR reads "(1)" after the section number as "41)" / "l)" / "I)".
- A stray high number (`236.-(1)` for `6.-(1)`) no longer sets an Act's last section.
- Sections placed after a mid-file schedule heading are searched for missing numbers (strict markers only).
- `N,(1)` with a comma is accepted when it follows marginal text.
- References such as `271` for `27(1)` are graded D and not counted as findings.

Effect on all 601 Acts: Acts with >= 90% of section numbers recovered rose from 458 to 481; section numbers recovered rose from 14578 to 14750.
