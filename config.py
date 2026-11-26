"""Central settings for HospitalSpec.

Most values can be overridden with environment variables in a .env file
(see .env.example). Everything else in the project imports from here, so
this is the one place to tune thresholds and paths.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Windows consoles may not use UTF-8; print "?" for an unsupported character instead of crashing.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


# ---------------------------------------------------------------- LLM
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
LLM_TEMPERATURE = _float("LLM_TEMPERATURE", 0.2)
LLM_MAX_RETRIES = _int("LLM_MAX_RETRIES", 5)

# ---------------------------------------------------------------- paths
DATA_DIR = BASE_DIR / "data"
HOSPITAL_DOCS_DIR = DATA_DIR / "hospital_docs"
SDLC_DOCS_DIR = DATA_DIR / "sdlc_criteria"
CHROMA_DIR = BASE_DIR / "chroma_db"
OUTPUTS_DIR = BASE_DIR / "outputs"
PROMPTS_DIR = BASE_DIR / "prompts"

HOSPITAL_COLLECTION = "hospital_docs"
SDLC_COLLECTION = "sdlc_criteria"

# ---------------------------------------------------------------- RAG
EMBED_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
CHUNK_SIZE = _int("CHUNK_SIZE", 900)          # target characters per chunk
CHUNK_OVERLAP = _int("CHUNK_OVERLAP", 150)    # characters carried into the next chunk

HOSPITAL_TOP_K_PER_QUERY = 5   # Agent 1: chunks per search query
HOSPITAL_MAX_CHUNKS = 12       # Agent 1: chunks passed to the LLM after merging
SDLC_TOP_K_PER_QUERY = 3       # Agent 3
SDLC_MAX_CHUNKS = 8

# ---------------------------------------------------------------- validation
SUPPORT_THRESHOLD = _float("SUPPORT_THRESHOLD", 0.35)  # min cosine similarity requirement vs cited chunk
GROUNDING_TARGET = _float("GROUNDING_TARGET", 0.80)    # below this the validator logs a warning (not shown on the website)
MAX_CORRECTION_ROUNDS = 1

# ---------------------------------------------------------------- vocabularies
SDLC_MODELS = ["Waterfall", "Iterative Waterfall", "V-Model", "Prototype", "RAD",
               "Incremental / Iterative", "Spiral", "Agile"]
REQUIREMENT_TYPES = ["functional", "non-functional", "security", "compliance"]
MOSCOW = ["Must", "Should", "Could", "Won't"]

# ISO/IEC 25010:2023 product quality characteristics (2011 names in brackets in the prompt)
QUALITY_ATTRIBUTES = [
    "Functional suitability",
    "Performance efficiency",
    "Compatibility",
    "Interaction capability",
    "Reliability",
    "Security",
    "Maintainability",
    "Flexibility",
    "Safety",
]

# Optional project context shown in the UI. Keys are used across the code.
CONTEXT_FIELDS = {
    "team_size": ("Team size", [
        "Small (1-3 people)", "Medium (4-8 people)", "Large (9+ people)"]),
    "timeline": ("Timeline", [
        "Under 3 months", "3-6 months", "6-12 months", "Over 12 months"]),
    "requirement_stability": ("How settled are the requirements?", [
        "Fixed and well understood", "Mostly fixed, some changes expected",
        "Evolving, likely to change often"]),
    "client_feedback": ("How often can the client give feedback?", [
        "Rarely available", "Monthly reviews", "Weekly or more often"]),
}
