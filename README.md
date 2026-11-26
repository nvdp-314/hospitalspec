# HospitalSpec

HospitalSpec turns a one-line description of hospital software into a reviewed list of software requirements and a recommended SDLC (software development life cycle) model.

Type something like *"Software for prescription and drug-interaction checking"* and four AI agents, coordinated by CrewAI, work through it:

1. **Requirements:** functional, non-functional, security and compliance requirements, each linked to the passage in the hospital documents it came from.
2. **Analysis:** a MoSCoW priority with a reason for every requirement, its ISO/IEC 25010 quality attribute, and the conflicts, ambiguities and gaps in the list. The requirements are then revised once and analysed again.
3. **SDLC model:** Gemini picks one of eight models, plus a runner-up, and explains both.
4. **Validation:** a validator checks the whole result and can send work back to an agent once.

The result can be downloaded as a Markdown or JSON report.

Built for a Software Engineering course project.

---

## Requirements

- Windows 10/11 (64-bit), macOS or Linux
- **Python 3.12 or 3.13** (not 3.14, not 3.11 or older)
- About 3 GB of free disk space and an internet connection
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)
- Windows only: the [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe)

---

## Setup

### 1. Get the code

```bash
git clone https://github.com/nvdp-314/hospitalspec.git
cd hospitalspec
```

### 2. Install the packages

**Windows (PowerShell)**

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

This takes 5 to 15 minutes. In the commands below, use `.venv\Scripts\python` on Windows and `.venv/bin/python` on macOS/Linux.

### 3. Add your Gemini API key

```powershell
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

Open `.env` and set your key, with no quotes or spaces:

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
```

### 4. Build the document database (once)

```powershell
.venv\Scripts\python -m vectorstore.ingest
```

This reads the documents in `data/`, splits them into passages and stores them in `chroma_db/` so the agents can search them. The first run downloads a ~90 MB search model. Run it again whenever you change the documents.

### 5. Start the website

```powershell
.venv\Scripts\python -m streamlit run app.py
```

Open **http://localhost:8501**. Stop it with **Ctrl + C**.

---

## Usage

**Website:** describe the software in one line (optionally add team size, timeline, requirement stability and client feedback frequency) and press **Analyze**. A run takes one to three minutes. The results have five tabs: Requirements, Analysis, SDLC, Validator and Download report. If an agent fails, use **Retry from this stage**.

**Command line:**

```powershell
.venv\Scripts\python main.py "Software for managing outpatient appointments and doctor schedules"
.venv\Scripts\python main.py --resume <run id>
```

Other options: `--team-size`, `--timeline`, `--stability`, `--feedback`, `-v`. Every run is saved in `outputs/<run id>/`.

---

## How it works

| Agent | What it does |
|---|---|
| 1. Requirement Extractor | Searches the hospital documents and writes requirements that cite the passages they came from |
| 2. Requirement Analyst | Assigns MoSCoW priorities and quality attributes, and finds conflicts, ambiguities and gaps |
| 3. SDLC Recommender | Picks the SDLC model and a runner-up from Waterfall, Iterative Waterfall, V-Model, Prototype, RAD, Incremental / Iterative, Spiral and Agile |
| 4. Validator | Runs fixed checks and one Gemini consistency check, and can send work back once |

```
description + optional project context
        │
Agent 1  extract requirements
Agent 2  analyse
Agent 1  revise (fix conflicts, ambiguities, gaps)
Agent 2  analyse again
Agent 3  choose the SDLC model
Agent 4  validate ── problem found? ── send back once, re-run, validate again
        │
     report
```

A **CrewAI Flow** (`orchestrator/pipeline.py`) runs the steps. The agents share one in-memory context, which is saved to `outputs/<run id>/context.json` after every step so a failed run can resume.

Documents are split into ~900-character passages, embedded with `all-MiniLM-L6-v2` and stored in ChromaDB. Passages are given to Gemini with their IDs, so every requirement can cite its source.

**Built with:** Google Gemini (`google-genai`), CrewAI, ChromaDB, sentence-transformers, Pydantic, Streamlit.

---

## Project structure

```
hospitalspec/
├── app.py                       # website (Streamlit)
├── ui.py                        # website theme and animations
├── main.py                      # command-line version
├── config.py                    # settings and paths
├── requirements.txt
├── .env.example                 # template for your .env
├── .streamlit/config.toml
├── agents/
│   ├── base_agent.py            # shared Gemini call: JSON output, schema check, retries
│   ├── schemas.py               # expected shape of every Gemini answer
│   ├── formatting.py            # turns the shared context into prompt text
│   ├── requirement_extractor.py # Agent 1
│   ├── requirement_analyst.py   # Agent 2
│   ├── sdlc_recommender.py      # Agent 3
│   └── validator.py             # Agent 4
├── orchestrator/
│   ├── pipeline.py              # CrewAI Flow
│   └── report.py                # Markdown report
├── prompts/                     # one instruction file per Gemini step
├── vectorstore/                 # chunking, embeddings, ingest, search
├── data/
│   ├── hospital_docs/           # hospital specifications and regulations (PDF)
│   └── sdlc_criteria/           # guide to the eight SDLC models
├── evaluation/                  # test inputs and evaluation script
└── tests/                       # pytest tests
```

`chroma_db/` and `outputs/` are created locally and are not in the repository.

---

## Configuration

Set in `.env`:

| Setting | Default | What it does |
|---|---|---|
| `GEMINI_API_KEY` | – | Your Gemini key (required) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model used by the agents |
| `LLM_TEMPERATURE` | 0.2 | Lower gives more repeatable answers |
| `LLM_MAX_RETRIES` | 5 | Attempts per Gemini call |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 900 / 150 | Passage size in characters (re-run ingest after changing) |

---

## Tests and evaluation

```powershell
.venv\Scripts\python -m pytest                 # chunker tests, no API key needed
.venv\Scripts\python -m evaluation.run_eval    # 9 test inputs, writes evaluation/results.md and .csv
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `No matching distribution found for crewai` or `torch` | Wrong Python version. Delete `.venv` and recreate it with Python 3.12 or 3.13 |
| `WinError 126` or a missing `.dll` | Install the Visual C++ Redistributable |
| `An Application Control policy has blocked this file` (`WinError 4551`) | Windows Smart App Control is blocking compiled packages. Turn it off in *Windows Security → App & browser control → Smart App Control settings* and restart (it can't be re-enabled without reinstalling Windows), or run the project in WSL2 (Ubuntu) using the macOS/Linux steps |
| "The knowledge base is empty" | Run the ingest step and refresh the page |
| "GEMINI_API_KEY is not set" | `.env` is missing or misnamed (for example `.env.txt`) |
| `401` / `API key not valid` | Create a new key in AI Studio and paste it into `.env` |
| `404` model not found | Set `GEMINI_MODEL` to a model your key can use |
| `429` quota / `503` high demand | Gemini limit or load. The agents retry automatically; if a stage still fails, press **Retry from this stage** |
| `ModuleNotFoundError: No module named 'config'` | Run commands from inside the project folder |

---

## Limitations

- Gemini's answers vary between runs, including the SDLC choice.
- Requirement quality depends on what the source documents cover.
- Regulatory statements are not reviewed by an expert. This is decision support, not a compliance authority.