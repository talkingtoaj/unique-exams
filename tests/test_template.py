"""Round-trip real DOCX files through the same functions as the CLI and web UI."""

import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from unique_exams.main import create_new_document, load_in_template


class TemplateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "template.docx"
        self.output = Path(tmp.name) / "exam.docx"

    def generate(self, content, choices):
        create_new_document(content, choices, str(self.output), str(self.source))
        return Document(self.output)

    def test_block_order_and_formatting_for_each_selection(self):
        doc = Document()
        doc.add_paragraph("Instructions", "List Bullet")
        table = doc.add_table(rows=2, cols=2, style="Table Grid")
        table.cell(0, 0).merge(table.cell(0, 1)).text = "Data"
        table.cell(1, 0).text = "12"
        table.cell(1, 1).paragraphs[0].add_run("34").bold = True
        for label in ("A", "B"):
            doc.add_paragraph("Question Alternate " + label)
            doc.add_paragraph(label, "List Number")
            doc.add_table(rows=1, cols=1).cell(0, 0).text = "Only " + label
        doc.add_paragraph("END ALTERNATES").add_run().add_break(WD_BREAK.PAGE)
        doc.add_paragraph("Show your work.").add_run().add_break(WD_BREAK.LINE)
        doc.save(self.source)

        content = load_in_template(self.source)
        for index in (0, 1, 0):
            label = "AB"[index]
            with self.subTest(label=label):
                result = self.generate(content, [index])
                self.assertEqual(
                    [e.tag for e in result.element.body],
                    [qn("w:" + tag) for tag in ("p", "tbl", "p", "tbl", "p", "p", "sectPr")],
                )
                self.assertEqual([p.text.strip() for p in result.paragraphs],
                                 ["Instructions", label, "", "Show your work."])
                self.assertEqual(result.paragraphs[0].style.name, "List Bullet")
                self.assertEqual(result.paragraphs[1].style.name, "List Number")
                common, selected = result.tables
                self.assertEqual(common.style.name, "Table Grid")
                self.assertEqual(common.cell(0, 1).text, "Data")
                self.assertTrue(common.cell(1, 1).paragraphs[0].runs[0].bold)
                self.assertEqual(selected.cell(0, 0).text, "Only " + label)
                self.assertEqual(len(result.element.body.xpath('.//w:br[@w:type="page"]')), 1)
                self.assertTrue(result.paragraphs[-1].text.endswith("\n"))

    def test_adjacent_groups_at_end_keep_explicit_numbering_and_breaks(self):
        doc = Document()
        doc.add_paragraph("Question Alternate 1")
        first = doc.add_paragraph("First")
        numbering = first._p.get_or_add_pPr().get_or_add_numPr()
        numbering.get_or_add_numId().val = 5
        first.add_run().add_break(WD_BREAK.PAGE)
        doc.add_paragraph("END ALTERNATES")
        doc.add_paragraph("Alternatif Soru 1")
        doc.add_paragraph("Omit")
        doc.add_paragraph("Alternatif Soru 2")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Second"
        doc.add_paragraph("Alternatif Sonu")
        doc.save(self.source)
        result = self.generate(load_in_template(self.source), [0, 1])
        self.assertEqual([p.text.strip() for p in result.paragraphs], ["First"])
        self.assertEqual(result.paragraphs[0]._p.pPr.numPr.numId.val, 5)
        self.assertTrue(result.element.body.xpath('.//w:br[@w:type="page"]'))
        self.assertEqual([t.cell(0, 0).text for t in result.tables], ["Second"])

    def test_discarded_links_and_marker_bookmarks_do_not_leak(self):
        doc = Document()
        marker = doc.add_paragraph("Question Alternate 1")
        start = OxmlElement("w:bookmarkStart")
        start.set(qn("w:id"), "1")
        start.set(qn("w:name"), "Marker")
        marker._p.append(start)
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), doc.part.relate_to("https://example.org/only-a",
                                               RT.HYPERLINK, is_external=True))
        doc.add_paragraph("Only A")._p.append(link)
        doc.add_paragraph("Question Alternate 2")
        doc.add_paragraph("Only B")
        doc.add_paragraph("END ALTERNATES")
        end = OxmlElement("w:bookmarkEnd")
        end.set(qn("w:id"), "1")
        doc.add_paragraph("Done")._p.append(end)
        doc.save(self.source)

        content = load_in_template(self.source)
        for index in (1, 0):
            result = self.generate(content, [index])
            links = [r.target_ref for r in result.part.rels.values() if r.reltype == RT.HYPERLINK]
            self.assertEqual(links, ["https://example.org/only-a"] if index == 0 else [])
            self.assertFalse(result.element.body.xpath(".//w:bookmarkEnd"))
            self.assertNotIn(RT.THUMBNAIL, [r.reltype for r in result.part.package.rels.values()])

    def test_invalid_selections_and_unfinished_groups_fail_before_writing(self):
        doc = Document()
        doc.add_paragraph("Question Alternate 1")
        doc.add_paragraph("Unfinished")
        doc.save(self.source)
        with self.assertRaises(ValueError):
            load_in_template(self.source)
        doc.add_paragraph("END ALTERNATES")
        doc.save(self.source)
        content = load_in_template(self.source)
        for invalid in ([], [-1], [1], [0, 0]):
            with self.assertRaises(ValueError):
                self.generate(content, invalid)
        self.assertFalse(self.output.exists())
