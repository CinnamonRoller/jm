"""Run: python3 -I -m unittest discover -s tests   (from the repo root)"""
import importlib.util, os, re, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S, R = load("jm_structure"), load("jm_refs")

SAMPLE = """---
title: "The Test Act"
pages: 3
---

# The Test Act

**1.** Short title.

**2.** Interpretation.

**3.** Powers.

**1.** This Act may be cited as the Test Act.

**2.** (1) In this Act, a person is liable under section 3(2) and section 9.
(2) See sections 1 and 2 of this Act, and section 4 of the Companies Act.

Marginal note 3.-(1) The Minister may act under the Wills Act.
(2) Second subsection.

**4.** Repeal of the Old Act.
"""


class T(unittest.TestCase):
    def parse(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write(text)
        try:
            return S.parse_act(f.name)
        finally:
            os.unlink(f.name)

    def test_sections_found_and_contents_separated(self):
        a = self.parse(SAMPLE.replace("**3.** Powers.\n\n", "**3.** Powers.\n\n" * 1))
        keys = {s["key"] for s in a["sections"]}
        self.assertTrue({"1", "2", "3", "4"} <= keys | set(a["contents_keys"]))

    def test_mid_line_marker(self):
        self.assertTrue(S.MID_RE.match("Length of 129.-(1) Any provision of a company's articles"))

    def test_lis_flags_out_of_order(self):
        keep = S.lis_indices([(1, ""), (2, ""), (50, ""), (3, ""), (4, "")])
        self.assertEqual(sorted(keep), [0, 1, 3, 4])

    def test_section_reference_forms(self):
        m = R.SEC_REF.search("under sections 4 and 9(2) of the Offences against the Person Act, 1864")
        self.assertIsNotNone(m)
        self.assertEqual(R.norm(m.group("act")), "offences against the person act")
        self.assertEqual([i.group(1) + i.group(2) for i in R.ITEM.finditer(m.group("list"))], ["4", "9"])
        self.assertIsNone(R.SEC_REF.search("section 12 of this Act").group("act"))

    def test_norm(self):
        self.assertEqual(R.norm("The Companies Act, 2004"), "companies act")


class OcrMarkers(unittest.TestCase):
    def parse(self, body):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write("---\ntitle: \"T\"\n---\n" + body)
        try:
            return S.parse_act(f.name)
        finally:
            os.unlink(f.name)

    def test_ocr_subsection_one_and_comma_marker(self):
        a = self.parse("**1.** One.\n\n4.41) Subject to this Act the Board may act.\n\nMonitoring Orders 5,(1) The DPP may apply.\n\n**6.** Six.\n")
        keys = {s["key"] for s in a["sections"]}
        self.assertTrue({"1", "4", "5", "6"} <= keys, keys)

    def test_stray_high_number_does_not_set_last_section(self):
        body = "".join(f"**{n}.** Text {n}.\n\n" for n in range(1, 11)) + "236.-(1) Misread six.\n"
        a = self.parse(body)
        self.assertEqual(a["max_section"], 10)


if __name__ == "__main__":
    unittest.main()
