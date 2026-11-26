"""Reading, cleaning and paragraph-aware chunking of source documents.

Kept separate from ingest.py so it can be tested without ChromaDB or the
embedding model.

Every chunk gets a stable id "<filename>#<chunk_no>", which is what the
agents cite and the validator checks.
"""
import re
import statistics
from collections import Counter
from pathlib import Path

from config import CHUNK_OVERLAP, CHUNK_SIZE

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".docx"}

# Lines that are only a page number: "12", "- 12 -", "Page 12", "Page 3 of 40"
PAGE_NUMBER_RE = re.compile(r"^\s*(page\s*)?[-–]?\s*\d{1,4}\s*(of\s*\d{1,4})?\s*[-–]?\s*$", re.I)
BULLET_RE = re.compile(r"^([•\-\*▪●◦»]|\(?[a-z0-9]{1,3}[.)])\s+", re.I)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+")


# --------------------------------------------------------------------- reading
def read_document(path: Path) -> list[tuple[int, str]]:
    """Return a list of (page_number, text). Non-PDF files are a single 'page'."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix == ".docx":
        return _read_docx(path)
    return [(1, path.read_text(encoding="utf-8", errors="ignore"))]


def _read_pdf(path: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # a broken page should not stop the whole document
            text = ""
        pages.append((number, text))
    return pages


def _read_docx(path: Path) -> list[tuple[int, str]]:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return [(1, "\n\n".join(parts))]


# --------------------------------------------------------------------- cleaning
def _line_key(line: str) -> str:
    """Normalise a line so 'Page 3 of 40' and 'Page 4 of 40' look the same."""
    return re.sub(r"\d+", "#", line.strip().lower())


def remove_repeated_lines(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Drop headers and footers: short lines that repeat on at least half the pages."""
    if len(pages) < 4:
        return pages
    counts = Counter()
    for _, text in pages:
        keys = {_line_key(l) for l in text.splitlines() if l.strip() and len(l.strip()) < 100}
        counts.update(keys)
    limit = max(3, len(pages) // 2)
    repeated = {key for key, count in counts.items() if count >= limit}
    return [
        (number, "\n".join(l for l in text.splitlines() if _line_key(l) not in repeated))
        for number, text in pages
    ]


def split_paragraphs(text: str) -> list[str]:
    """Rebuild paragraphs from extracted text.

    PDF extraction gives one line per printed line, so a paragraph ends at a
    blank line, at a bullet, or at a short line that ends a sentence.
    """
    text = text.replace("\r", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # join words hyphenated across lines
    lines = [l.rstrip() for l in text.split("\n")]
    lines = [l for l in lines if not PAGE_NUMBER_RE.match(l)]

    lengths = [len(l.strip()) for l in lines if l.strip()]
    if not lengths:
        return []
    typical = statistics.median(lengths)

    paragraphs, current = [], []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        if current and (BULLET_RE.match(stripped) or stripped.startswith("#")):
            paragraphs.append(" ".join(current))
            current = []
        current.append(stripped)
        if stripped.endswith((".", ":", "?", "!")) and len(stripped) < 0.75 * typical:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return [re.sub(r"\s+", " ", p).strip() for p in paragraphs if p.strip()]


# --------------------------------------------------------------------- packing
def _split_long(text: str, size: int) -> list[str]:
    """Split a paragraph longer than `size` at sentence boundaries (words as a last resort)."""
    if len(text) <= size:
        return [text]
    pieces, current = [], ""
    for sentence in SENTENCE_SPLIT_RE.split(text):
        if len(sentence) > size:
            words, sentence_parts, buf = sentence.split(), [], ""
            for w in words:
                if buf and len(buf) + 1 + len(w) > size:
                    sentence_parts.append(buf)
                    buf = w
                else:
                    buf = f"{buf} {w}".strip()
            if buf:
                sentence_parts.append(buf)
        else:
            sentence_parts = [sentence]
        for part in sentence_parts:
            if current and len(current) + 1 + len(part) > size:
                pieces.append(current)
                current = part
            else:
                current = f"{current} {part}".strip()
    if current:
        pieces.append(current)
    return pieces


def _tail(text: str, overlap: int) -> str:
    """Last ~`overlap` characters of a chunk, starting at a sentence or word boundary."""
    if overlap <= 0 or len(text) <= overlap:
        return ""
    tail = text[-overlap:]
    match = re.search(r"(?<=[.!?])\s+", tail)
    if match and match.end() < len(tail) - 40:
        return tail[match.end():]
    space = tail.find(" ")
    return tail[space + 1:] if space != -1 else tail


def pack(paragraphs: list[tuple[str, int]], size: int = CHUNK_SIZE,
         overlap: int = CHUNK_OVERLAP) -> list[tuple[str, int]]:
    """Group (paragraph, page) pairs into chunks of about `size` characters.

    Paragraphs are kept whole where possible; each new chunk starts with a
    short overlap from the end of the previous one so context isn't lost at
    the boundary. Returns (chunk_text, page_of_first_paragraph).
    """
    pieces = [(piece, page) for text, page in paragraphs for piece in _split_long(text, size)]
    chunks, current, current_page = [], "", None
    for piece, page in pieces:
        if current and len(current) + 1 + len(piece) > size:
            chunks.append((current, current_page))
            tail = _tail(current, overlap)
            current = f"{tail} {piece}".strip() if tail else piece
            current_page = page
        else:
            if not current:
                current_page = page
            current = f"{current}\n{piece}" if current else piece
    if current:
        chunks.append((current, current_page))
    return chunks


# --------------------------------------------------------------------- per file
def _markdown_sections(text: str) -> list[tuple[str, str]]:
    """Split Markdown at '## ' headings into (heading, body) pairs."""
    sections, heading, body = [], "", []
    for line in text.splitlines():
        if line.startswith("## "):
            if body:
                sections.append((heading, "\n".join(body)))
            heading, body = line[3:].strip(), []
        elif line.startswith("# "):
            continue  # document title
        else:
            body.append(line)
    if body:
        sections.append((heading, "\n".join(body)))
    return sections


def build_chunks(path: Path, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """Read one file and return its chunks with ids and metadata."""
    raw_chunks: list[tuple[str, int]] = []
    if path.suffix.lower() == ".md":
        # Markdown (the SDLC guide): chunk each section separately and prefix
        # the heading so a chunk always says which model it is about.
        text = path.read_text(encoding="utf-8", errors="ignore")
        for heading, body in _markdown_sections(text):
            for chunk, page in pack([(p, 1) for p in split_paragraphs(body)], size, overlap):
                prefix = f"[{heading}] " if heading else ""
                raw_chunks.append((prefix + chunk, page))
    else:
        pages = remove_repeated_lines(read_document(path))
        paragraphs = [(p, number) for number, text in pages for p in split_paragraphs(text)]
        raw_chunks = pack(paragraphs, size, overlap)

    chunks = []
    for number, (text, page) in enumerate(raw_chunks):
        if len(text.strip()) < 40:  # skip fragments with no real content
            continue
        chunks.append({
            "id": f"{path.name}#{number}",
            "text": text.strip(),
            "source": path.name,
            "chunk_no": number,
            "page": page or 1,
        })
    return chunks


def list_documents(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES and not p.name.startswith((".", "_"))
    )
