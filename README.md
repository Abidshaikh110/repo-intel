# Repo Intel 2.3

### AI-powered GitHub repository intelligence workspace

Repo Intel helps you understand an unfamiliar codebase. Point it at a public GitHub repository (or upload a ZIP) and it summarises the most important source files, flags potential issues, shows the project structure, writes technical documentation, and lets you ask questions about the code. Built with **Python, Streamlit, the GitHub REST API, LangChain and Groq**.

## Features

- **GitHub or ZIP input** – analyse any public repository by `owner/name` or URL, or a local ZIP. Optionally pick a **branch, tag or commit**, and **pin files** that must always be analysed.
- **Smart file selection** – real source code first; lockfiles, generated/minified/empty files and vendored folders are skipped; `docs/`, `examples/`, tests and data rank lower.
- **Evidence-checked findings** – every AI finding must quote the exact lines that prove it. Findings whose quote does not exist in the file are discarded automatically (and counted), and each finding shows its confidence.
- **Ask AI with search** – questions are answered from the most relevant code chunks (BM25 keyword search) across *every* downloaded file, not just the analysed ones, and answers cite `path:Lstart-Lend`.
- **Import dependency graph** – real module dependencies for Python and JavaScript/TypeScript, plus the most depended-on modules and most used external packages.
- **Architecture, file explorer, documentation generator, exports** (CSV, JSON, Markdown; CSV cells are protected against formula injection).
- **Two model providers** – Groq (hosted) or **Ollama** (fully local: your code never leaves your machine).
- **Robust by design** – one failing file never loses the rest, everything that could not be processed is listed, and rate limits are retried with the provider's own delay.
- **Safe to deploy** – optional password, private-repo guard, rolling rate limits, light theme with WCAG-AA contrast, Docker image.

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/Abidshaikh110/repo-intel.git
cd repo-intel
python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1
# macOS / Linux:       source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: Copy-Item .env.example .env
# edit .env and add GROQ_API_KEY
streamlit run app.py
```

Open http://localhost:8501.

### Using local models (Ollama)

```bash
pip install -r requirements-ollama.txt
ollama pull llama3.1
# .env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.1
```

Smaller local models follow the "quote exact evidence" rule less reliably, so expect more findings to be discarded than with larger hosted models.

### Docker

```bash
docker build -t repo-intel .
docker run -p 8501:8501 --env-file .env repo-intel
```

The image installs from `requirements.lock` (exact tested versions) and runs as a non-root user.

### Command line

```bash
python main.py psf/requests --max-files 8 --out report
```

Writes `DOCUMENTATION.md`, `BUGS.md` and `report.json` (including any files that could not be processed).

## Configuration

Settings come from environment variables / `.env`, or from Streamlit secrets when deployed. See [`.env.example`](.env.example) for the full list.

| Setting | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `groq` | `groq` or `ollama` |
| `GROQ_API_KEY` | – | Required when the provider is `groq` |
| `OLLAMA_MODEL` / `OLLAMA_BASE_URL` | `llama3.1` / `http://localhost:11434` | Used when the provider is `ollama` |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Any Groq chat model; reasoning options are applied only to `gpt-oss` models |
| `GITHUB_TOKEN` | – | Optional; raises GitHub rate limits |
| `MAX_FILE_BYTES` | 60000 | Largest file that is considered |
| `MAX_PROMPT_CHARS` | 12000 | Source characters per file sent to the model (capped at 8000; longer files are analysed from the start and flagged as truncated) |
| `CHAT_CONTEXT_CHARS` | 16000 | Evidence budget for each Ask AI question |
| `INDEX_EXTRA_FILES` | 30 | Extra files downloaded only for Ask AI search and the import graph (capped at 10 without a `GITHUB_TOKEN`) |
| `CACHE_TTL_SECONDS` | 604800 | Cache lifetime; **`0` disables the cache** |
| `MAX_ZIP_MB` | 50 | Maximum ZIP upload size |

## Deploying publicly – read this first

A shared deployment uses **your** Groq key and **your** GitHub token for every visitor. Before sharing the URL:

1. Set **`APP_PASSWORD`** so only people you trust can use it.
2. Use a GitHub token with **no private-repo access** (or none at all). As a second line of defence the app refuses private repositories unless `ALLOW_PRIVATE_REPOS=true`.
3. Keep **`ANALYSES_PER_HOUR`** and **`QUESTIONS_PER_HOUR`** at sensible values (process-wide rolling limits; `0` disables).
4. Consider `CACHE_TTL_SECONDS=0` so uploaded private code is never written to disk.
5. Never commit `.env` or `.streamlit/secrets.toml`.

## Privacy

Source code is sent to Groq for analysis. Do not upload code you are not allowed to share with a third-party AI provider. Cached results (summaries and findings, not source) are stored in `.repo_intel_cache/`.

## Project structure

```text
repo-intel/
├── app.py                  Streamlit UI
├── main.py                 CLI
├── repo_intel/
│   ├── config.py           settings (no Streamlit dependency)
│   ├── models.py           typed models (RepoMeta, SourceFile, RepoSnapshot, ...)
│   ├── selection.py        which files are worth analysing, and in what order
│   ├── github_client.py    GitHub API client + repo reference parsing
│   ├── ziprepo.py          safe in-memory ZIP reader
│   ├── llm.py              Groq client factory, retries, typed errors
│   ├── analyzer.py         per-file analysis, evidence verification, documentation, cache
│   ├── retrieval.py        BM25 keyword search over code chunks
│   ├── depgraph.py         import graph for Python and JS/TS
│   ├── chat.py             Ask AI context building (search) and answering
│   ├── analysis_tools.py   language detection and counts
│   └── ratelimit.py        sliding-window limiter
├── tests/                  pytest suite (unit + headless UI tests)
├── requirements.txt / requirements-ollama.txt / requirements-dev.txt / requirements.lock
├── Dockerfile · pyproject.toml (ruff) · .pre-commit-config.yaml
└── .github/workflows/ci.yml
```

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
python -m pytest -q
pre-commit install   # optional: lint on commit, tests on push
```

The suite needs no network or API keys: GitHub and the LLM are faked, and `tests/test_app.py` runs the real Streamlit script headlessly (every page, the analysis flow, the password gate, limits and error handling).

## Limitations

- AI findings are hypotheses, not proof of defects. Verify them manually.
- The directory diagram shows structure only. The import graph covers Python and JavaScript/TypeScript and only links files that were downloaded.
- Evidence checking proves a quoted line exists, not that the model's *reasoning* about it is right: findings are still hypotheses.
- Only the most relevant files (up to the slider limit) are AI-analysed, and very long files are analysed from the start only. Ask AI can additionally search the index-only files.
- Groq and GitHub rate limits apply; the app retries and reports clearly when they persist.

## Author

**Abid Ali** – Software Engineering | Python | AI & Machine Learning · [@Abidshaikh110](https://github.com/Abidshaikh110)
