import os
import random
import re
from copy import deepcopy
from typing import List

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from .config import (
    ALTERNATIVE_TEXT,
    ALTERNATIVE_PATTERNS,
    END_ALTERNATIVES,
    END_ALTERNATIVE_PATTERNS,
)
from .token_hash import to_hash, from_hash


def _matches_marker(text: str, literal_marker: str, regex_markers: List[str]) -> bool:
    normalized_text = text.casefold()
    if literal_marker.casefold() in normalized_text:
        return True
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in regex_markers)


def is_alternative_header(text: str) -> bool:
    return _matches_marker(text, ALTERNATIVE_TEXT, ALTERNATIVE_PATTERNS)


def is_end_alternatives(text: str) -> bool:
    return _matches_marker(text, END_ALTERNATIVES, END_ALTERNATIVE_PATTERNS)


def _marker_breaks(paragraph):
    """Keep real page breaks on a marker without printing the marker itself."""
    breaks = paragraph.xpath('.//w:br[@w:type="page"]')
    if breaks:
        p = OxmlElement("w:p")
        run = p.add_r()
        for br in breaks:
            run.append(deepcopy(br))
        return [p]
    return []


def load_in_template(filename) -> dict:
    """Group whole body elements so tables and paragraphs keep their order."""
    document = Document(filename)
    common = []
    choices = []
    alternatives = None

    for block in document.element.body:
        if block.tag == qn("w:sectPr"):
            continue  # the document retains its own final section properties

        # Only top-level paragraphs delimit groups, never text inside a table.
        text = Paragraph(block, document).text if block.tag == qn("w:p") else ""
        if is_alternative_header(text):
            if alternatives is None:
                alternatives = []
            alternatives.append(_marker_breaks(block))
        elif alternatives is not None and is_end_alternatives(text):
            choices.append({
                "after_paragraph": len(common),
                "alternatives": alternatives,
            })
            alternatives = None
            common.extend(_marker_breaks(block))
        elif alternatives is not None:
            alternatives[-1].append(block)
        else:
            common.append(block)

    if alternatives is not None:
        raise ValueError("Missing end marker for the last group of alternatives")
    return {"common": common, "choices": choices}


def make_choices(content)->List[int]:
    """ takes the loaded content dict and randomly assigns choices for each section"""
    choices = []
    for choice in content['choices']:
        random_index = random.randint(0, len(choice['alternatives']) - 1)
        choices.append(random_index)
    return choices


def _selected_blocks(content, choices):
    """Yield all selected blocks, including adjacent groups and groups at EOF."""
    if len(choices) != len(content["choices"]):
        raise ValueError("Expected one selection per group of alternatives")

    common = content["common"]
    start = 0
    for group, index in zip(content["choices"], choices):
        stop = group["after_paragraph"]
        yield from common[start:stop]
        if not 0 <= index < len(group["alternatives"]):
            raise ValueError(f"Invalid alternative index: {index}")
        yield from group["alternatives"][index]
        start = stop
    yield from common[start:]


def _remove_unpaired_bookmarks(body):
    # In the sample templates, some bookmarks start on a removed marker.
    starts = {e.get(qn("w:id")): e for e in body.iter(qn("w:bookmarkStart"))}
    ends = {e.get(qn("w:id")): e for e in body.iter(qn("w:bookmarkEnd"))}
    for key in starts.keys() ^ ends.keys():
        element = starts[key] if key in starts else ends[key]
        element.getparent().remove(element)


def create_new_document(content: dict, choices: List[int], filename: str, original: str):
    """Use the template's styles, numbering and relationships for each exam."""
    document = Document(original)
    body = document.element.body
    original_refs = set(body.xpath(".//@r:*"))
    body.clear_content()
    for block in _selected_blocks(content, choices):
        # Never move nodes out of the template shared by successive exams.
        body.insert_element_before(deepcopy(block), "w:sectPr")
    _remove_unpaired_bookmarks(body)

    # Do not package images or links used only by discarded alternatives.
    for rel_id in original_refs - set(body.xpath(".//@r:*")):
        if rel_id in document.part.rels:
            document.part.drop_rel(rel_id)

    # A preview of the original template can show unselected questions.
    package_rels = document.part.package.rels
    for rel_id, rel in list(package_rels.items()):
        if rel.reltype == RT.THUMBNAIL:
            del package_rels[rel_id]

    os.makedirs(os.path.dirname(filename) or ".", exist_ok=True)
    document.save(filename)


if __name__ == '__main__':
    # new_exams = int(input("How many new exams do you want to generate? "))
    new_exams = 3
    print(os.getcwd())
    if "unique_exams" in os.getcwd():
        INPUT_FOLDER = os.path.join(os.getcwd(), "input")
        OUTPUT_FOLDER = os.path.join(os.getcwd(), "output")
    else:
        INPUT_FOLDER = os.path.join(os.getcwd(), "unique_exams", "input")
        OUTPUT_FOLDER = os.path.join(os.getcwd(), "unique_exams", "output")
    
    exam_names = [f for f in os.listdir(INPUT_FOLDER) if f.endswith(".docx")]    
    exam_paths = [os.path.join(INPUT_FOLDER, f) for f in exam_names]
    # remove file endings
    exam_names = [os.path.splitext(f)[0] for f in exam_names]
    loaded_contents = [load_in_template(os.path.join(INPUT_FOLDER, f)) for f in exam_paths]
    exam_structures = []
    for loaded_content in loaded_contents:
        exam_structures.append([len(choice['alternatives']) for choice in loaded_content['choices']])
    for i in range(len(exam_structures)):
        if exam_structures[i] != exam_structures[0]:
            raise Exception("The structure of the exam versions are not the same. Please check the files")
    for i in range(new_exams):
        choices = make_choices(loaded_contents[0])
        hash = to_hash(choices)
        reversed_from_hash = from_hash(hash)
        print (f"Choices: {choices} -> {hash} -> {reversed_from_hash}")
        for j, loaded_content in enumerate(loaded_contents):
            exam_name = exam_names[j]
            output_path = os.path.join(OUTPUT_FOLDER, f"{exam_name} - version {hash}.docx")
            create_new_document(loaded_content, choices, output_path, original=exam_paths[j])
