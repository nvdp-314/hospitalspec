"""Tests for cleaning and chunking (no ChromaDB or embedding model needed). Run: pytest"""
from pathlib import Path

from config import SDLC_DOCS_DIR
from vectorstore.chunking import (build_chunks, pack, remove_repeated_lines,
                                  split_paragraphs)


def test_headers_footers_and_page_numbers_removed():
    topics = ["registration", "billing", "pharmacy", "laboratory", "radiology", "discharge"]
    pages = [(i, f"District Hospital HMIS Spec\nThe {t} module shall keep records.\nPage {i} of 6")
             for i, t in enumerate(topics, 1)]
    cleaned = remove_repeated_lines(pages)
    joined = " ".join(text for _, text in cleaned)
    assert "District Hospital HMIS Spec" not in joined
    assert "Page 3 of 6" not in joined
    assert "The pharmacy module shall keep records." in joined


def test_paragraphs_and_hyphenation():
    text = ("The system shall record every access to a patient record in an audit log that can-\n"
            "not be edited by any user.\n\n"
            "• Bullet one about consent.\n"
            "• Bullet two about retention.\n")
    paragraphs = split_paragraphs(text)
    assert paragraphs[0].endswith("cannot be edited by any user.")
    assert any(p.startswith("• Bullet one") for p in paragraphs)


def test_pack_respects_size_and_overlap():
    paragraphs = [(f"Sentence number {i} about hospital appointment booking rules.", 1) for i in range(60)]
    chunks = pack(paragraphs, size=400, overlap=80)
    assert len(chunks) > 3
    assert all(len(text) <= 480 for text, _ in chunks)
    # consecutive chunks share some text (overlap)
    first_end = chunks[0][0][-40:].split()[-1]
    assert first_end in chunks[1][0]


def test_chunk_ids_are_stable_and_unique(tmp_path: Path):
    doc = tmp_path / "spec.txt"
    doc.write_text("\n\n".join(f"Paragraph {i}. " + "The system shall do things. " * 12 for i in range(20)))
    a = build_chunks(doc)
    b = build_chunks(doc)
    assert [c["id"] for c in a] == [c["id"] for c in b]
    assert len({c["id"] for c in a}) == len(a)
    assert a[0]["id"].startswith("spec.txt#")


def test_sdlc_guide_chunks_carry_model_heading():
    chunks = build_chunks(SDLC_DOCS_DIR / "sdlc_models_guide.md")
    headed = [c for c in chunks if c["text"].startswith("[V-Model]")]
    assert headed, "each section's chunks should be prefixed with its model name"
