# Changelog

## 2.3

### New
- **Evidence-checked findings:** findings must quote exact lines from the file; ones that do not match are discarded and counted. Findings now carry a confidence level, and the evidence is shown in the UI and exports.
- **Ask AI search:** BM25 keyword search over every downloaded file (analysed and index-only), file tree in context, answers cite `path:Lstart-Lend`.
- **Import dependency graph** (Python, JS/TS) with most depended-on modules and external packages.
- **Branch / tag / commit selector** (resolved to an immutable commit) and **pinned files**.
- **Ollama provider** for fully local analysis (`LLM_PROVIDER=ollama`).
- Index-only files (`INDEX_EXTRA_FILES`, capped without a token to protect GitHub's anonymous quota).

### Fixed
- The "Repository source" radio was inside a form, so choosing *Upload ZIP* did nothing until you pressed Analyse.
- Pinned-path parsing no longer strips leading dots from names such as `.github/ci.yml`.

### Tooling
- `LICENSE` (MIT), `Dockerfile` (non-root, healthcheck), `requirements.lock`, ruff config + pre-commit hooks, CI now runs ruff.
- Tests: 104 -> 157.

## 2.2

### Security / deployment
- Optional `APP_PASSWORD` gate; private repositories refused unless `ALLOW_PRIVATE_REPOS=true`; process-wide hourly limits for analyses and questions.
- Upload limit now consistent (50 MB, configurable) in both Streamlit config and code; `.env` is no longer needed in archives.
- Prompt-delimiter tags in repository text are neutralised before being sent to the model.
- CSV exports neutralise spreadsheet formula injection.

### Reliability
- Empty files no longer abort the whole analysis (GitHub returns empty content for 0-byte files).
- One failing file never loses the others; failures are listed in the UI, CLI output and exports.
- Files are fetched by immutable blob SHA (consistent with the listed tree) and in parallel.
- Secondary GitHub rate limits and HTTP 429 are detected; rate-limit detection for Groq uses status codes instead of matching "429" in text.
- Ask AI now uses the same retrying, model-aware client as the analyzer; errors stay visible and failed questions are removed from history.
- Documentation failure no longer discards completed file analysis.
- Cache: keyed by prompt version, clip size, model and path; atomic writes; expired entries pruned; `CACHE_TTL_SECONDS=0` disables it; a read-only disk no longer breaks analysis.
- Reasoning options (`reasoning_effort`, `include_reasoning`) are only sent to `gpt-oss` models.

### Quality of results
- Shared, deterministic file ranking for GitHub and ZIP: source first; lockfiles/minified/generated/empty files excluded; tests, docs, examples and data ranked lower.
- ZIP reader: skipped folders (e.g. `node_modules`) no longer count toward limits, the shared top-level folder is stripped, language is detected from code (not `.md`), cache/IDE folders are ignored.
- Long files are flagged as truncated (to the user and to the model).
- Ask AI: focus file gets the full analysis clip; smaller default context to stay inside token limits.

### Readability / theme
- Pinned a light Streamlit theme in `.streamlit/config.toml`; native widgets (code blocks, chat bubbles, dropdowns, expanders, file uploader, tabs) no longer turn dark with the OS/browser and swallow the app's dark text.
- Darkened muted text, accent, status colors and button gradients to meet WCAG AA (4.5:1); added CSS overrides for native widgets and tests that guard the palette.

### Code health
- Core logic moved out of the 2,400-line `app.py` into testable modules; `config` no longer imports Streamlit.
- Removed dead code (unused alphabetical-chain graph, empty stubs now implemented, unused methods).
- Progress steps now reflect reality (4 steps, not a fake "bug detection" step).
- Pinned dependency ranges; `pytest` moved to `requirements-dev.txt`; CI workflow added.
- Test suite grown from 8 to 104 tests, including headless end-to-end UI tests.
