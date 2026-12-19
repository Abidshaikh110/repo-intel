# Repo Intel

Repo Intel is a Streamlit workspace for analysing public GitHub repositories with GitHub REST API and Groq.

## Features

- Repository metadata and selected source-file analysis
- AI summaries and potential code-review findings
- Directory-level architecture map inferred from the repository tree
- File explorer with source preview and file-focused AI questions
- Repository-wide Ask AI workspace with recent conversation context
- Generated documentation and CSV / JSON / Markdown exports
- Light and dark appearance modes
- Local caching to reduce repeated Groq requests
- Automatic retries for transient GitHub API failures

> AI findings are hypotheses, not proof of defects. Verify them manually. The architecture view is based on directory structure, not a verified runtime dependency graph.

## Setup (Windows PowerShell)

```powershell
cd "C:\Users\YOUR_USERNAME\path\to\repo-intel"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Add your Groq key to `.env`:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
GITHUB_TOKEN=
```

Keep `.env` private. Never commit it or share screenshots containing the key. A read-only GitHub token is optional and can help with API rate limits.

## Run

```powershell
streamlit run app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`.

## Test

```powershell
python -m pytest -q
```

## CLI

```powershell
python main.py psf/requests --max-files 8
```

## Notes

- Groq usage is subject to the limits of your Groq account and selected model.
- GitHub's unauthenticated API has rate limits. Network resets can still occur; Repo Intel retries some temporary GET failures automatically.
- The selected source-file count controls analysis cost and time.
