
"""Repo Intel 2.1 — Developer Intelligence Workspace."""
from __future__ import annotations

import csv
import hmac
import html
import io
import json
import time
from pathlib import PurePosixPath

import pandas as pd
import streamlit as st

from repo_intel import config
from repo_intel.analysis_tools import language_counts
from repo_intel.analyzer import RepoAnalyzer
from repo_intel.chat import ask_repository
from repo_intel.depgraph import build_graph, to_dot
from repo_intel.github_client import GitHubClient, GitHubError, parse_repo_reference
from repo_intel.ratelimit import SlidingWindowLimiter
from repo_intel.selection import normalize_pins
from repo_intel.ziprepo import ZipRepositoryError, read_zip_repository

st.set_page_config(
    page_title="Repo Intel | Code Intelligence",
    page_icon="⌘",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =========================================================
# LIGHT THEME
# =========================================================

C = {
    "bg": "#F3F6FA",
    "sidebar": "#FFFFFF",
    "surface": "#FFFFFF",
    "surface2": "#F7F9FC",
    "border": "#E3EAF2",
    "text": "#142638",
    "muted": "#566A80",
    "accent": "#066B93",
    "accent2": "#356DF3",
    "good": "#0D7550",
    "warn": "#855407",
    "bad": "#B93243",
}

# =========================================================
# GLOBAL CSS
# =========================================================

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&display=swap');

:root {{
 --bg:{C['bg']};
 --sidebar:{C['sidebar']};
 --surface:{C['surface']};
 --surface2:{C['surface2']};
 --border:{C['border']};
 --text:{C['text']};
 --muted:{C['muted']};
 --accent:{C['accent']};
 --accent2:{C['accent2']};
 --good:{C['good']};
 --warn:{C['warn']};
 --bad:{C['bad']};
 color-scheme:light;
}}

html, body, [class*="css"] {{
    font-family:'DM Sans',sans-serif;
}}

.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {{
    background:var(--bg)!important;
    color:var(--text)!important;
}}

header[data-testid="stHeader"] {{
    background:var(--bg)!important;
    border-bottom:1px solid var(--border)!important;
}}

header[data-testid="stHeader"] *,
[data-testid="stToolbar"],
[data-testid="stDecoration"] {{
    background:var(--bg)!important;
    color:var(--text)!important;
}}

[data-testid="stHeader"] button {{
    color:var(--text)!important;
}}

.block-container {{
    max-width:1500px;
    padding-top:1.8rem;
    padding-bottom:4rem;
}}

section[data-testid="stSidebar"] {{
    background:#FFFFFF!important;
    border-right:1px solid var(--border);
}}

section[data-testid="stSidebar"] > div {{
    background:#FFFFFF!important;
    padding:1.3rem 1rem;
}}

section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
section[data-testid="stSidebar"] .stCaption {{
    color:var(--text)!important;
}}

h1,h2,h3,h4 {{
    font-family:'Space Grotesk',sans-serif;
    color:var(--text);
    letter-spacing:-.04em;
}}

p,li,label {{
    color:var(--text);
}}

.brand {{
    display:flex;
    align-items:center;
    gap:12px;
    padding:8px 4px 22px;
}}

.brand-icon {{
    width:43px;
    height:43px;
    border-radius:14px;
    display:grid;
    place-items:center;
    color:white;
    font-size:25px;
    font-weight:800;
    background:linear-gradient(135deg,#0B729C,#2F5CD1);
    box-shadow:0 5px 16px #3976ED25;
}}

.brand-name {{
    font-family:'Space Grotesk',sans-serif;
    font-size:1.25rem;
    font-weight:700;
    letter-spacing:-.05em;
    color:var(--text);
}}

.brand-caption,.section-label {{
    color:var(--muted);
    font-size:.65rem;
    font-weight:800;
    letter-spacing:.16em;
    text-transform:uppercase;
}}

.brand-caption {{
    font-size:.61rem;
    margin-top:2px;
}}

.section-label {{
    margin:19px 0 9px;
}}

.hero {{
    border:1px solid var(--border);
    border-radius:23px;
    padding:35px;
    background:
        radial-gradient(ellipse at 85% 15%,#3976ED12,transparent 42%),
        linear-gradient(135deg,#FFFFFF,#F7FAFE);
    margin-bottom:24px;
}}

.hero-kicker,.panel-label {{
    color:var(--accent);
    font-size:.68rem;
    font-weight:800;
    letter-spacing:.17em;
    text-transform:uppercase;
}}

.hero-title {{
    font-family:'Space Grotesk',sans-serif;
    font-size:clamp(2rem,4vw,3.35rem);
    line-height:1.08;
    font-weight:700;
    letter-spacing:-.065em;
    margin:15px 0 12px;
    color:var(--text);
}}

.hero-description {{
    color:var(--muted);
    font-size:.94rem;
    max-width:680px;
    line-height:1.7;
}}

.panel {{
    background:var(--surface);
    border:1px solid var(--border);
    border-radius:17px;
    padding:20px;
    margin-bottom:15px;
}}

.panel-title {{
    font-family:'Space Grotesk',sans-serif;
    font-size:1.12rem;
    font-weight:700;
    margin:5px 0 8px;
    color:var(--text);
}}

.muted {{
    color:var(--muted);
}}

.metric {{
    background:var(--surface);
    border:1px solid var(--border);
    border-radius:15px;
    padding:16px;
    min-height:112px;
}}

.metric-label {{
    color:var(--muted);
    font-size:.65rem;
    font-weight:800;
    letter-spacing:.12em;
    text-transform:uppercase;
}}

.metric-value {{
    font-family:'Space Grotesk',sans-serif;
    font-size:1.85rem;
    font-weight:700;
    margin-top:9px;
    color:var(--text);
    letter-spacing:-.05em;
}}

.metric-note {{
    color:var(--muted);
    font-size:.7rem;
    margin-top:2px;
}}

.status-pill {{
    display:inline-flex;
    align-items:center;
    gap:8px;
    border:1px solid var(--border);
    border-radius:30px;
    background:var(--surface);
    padding:7px 12px;
    color:var(--muted);
    font-size:.7rem;
    font-weight:700;
}}

.status-dot {{
    height:7px;
    width:7px;
    border-radius:50%;
    background:var(--good);
    display:inline-block;
}}

.finding {{
    border:1px solid var(--border);
    border-left:4px solid var(--warn);
    border-radius:0 12px 12px 0;
    background:var(--surface);
    padding:13px 15px;
    margin:10px 0;
}}

.finding.high {{
    border-left-color:var(--bad);
}}

.finding.medium {{
    border-left-color:var(--warn);
}}

.finding.low {{
    border-left-color:var(--good);
}}

.finding-title {{
    font-weight:700;
    margin-bottom:5px;
}}

/* BUTTONS */

.stButton > button,
[data-testid="stSidebar"] .stButton > button {{
    background:#FFFFFF!important;
    color:#066B93!important;
    border:1px solid #D5E5F0!important;
    border-radius:10px!important;
    font-weight:700!important;
    min-height:2.6rem;
    box-shadow:none!important;
}}

.stButton > button:hover,
[data-testid="stSidebar"] .stButton > button:hover {{
    background:#EDF7FC!important;
    color:#066B93!important;
    border-color:#066B93!important;
}}

.stDownloadButton button,
.stFormSubmitButton button {{
    border-radius:10px!important;
    font-weight:700!important;
    min-height:2.6rem;
    border:1px solid var(--border)!important;
}}

.stFormSubmitButton button[kind="primary"] {{
    background:linear-gradient(110deg,#0B729C,#2F5CD1)!important;
    color:white!important;
    border:0!important;
}}

/* INPUTS */

.stTextInput input,
.stTextArea textarea,
.stSelectbox div[data-baseweb="select"] {{
    border-radius:10px!important;
    background:#FFFFFF!important;
    color:var(--text)!important;
    border-color:var(--border)!important;
}}

.stFileUploader {{
    background:#F8FAFD!important;
    border:1px dashed #B8C9DA!important;
    border-radius:12px!important;
    padding:12px!important;
}}

div[data-testid="stExpander"],
div[data-testid="stChatMessage"] {{
    border:1px solid var(--border);
    border-radius:12px;
    background:var(--surface);
}}

[data-testid="stDataFrame"] {{
    border:1px solid var(--border);
    border-radius:12px;
}}

hr {{
    border-color:var(--border)!important;
}}

footer {{
    visibility:hidden;
}}

.connection-card {{
    background:#FFFFFF;
    border:1px solid var(--border);
    border-radius:20px 20px 0 0;
    padding:25px 25px 12px;
    box-shadow:0 8px 30px #14263808;
    margin-bottom:0;
}}

div[data-testid="stForm"] {{
    background:#FFFFFF!important;
    border:1px solid var(--border)!important;
    border-top:0!important;
    border-radius:0 0 20px 20px!important;
    padding:10px 25px 25px!important;
    box-shadow:0 8px 30px #14263808;
    margin-bottom:20px;
}}

.connection-heading {{
    font-family:'Space Grotesk',sans-serif;
    font-size:1.4rem;
    font-weight:700;
    letter-spacing:-.04em;
    color:var(--text);
}}

.feature-card {{
    background:#FFFFFF;
    border:1px solid var(--border);
    border-radius:14px;
    padding:16px;
    height:100%;
}}

.feature-icon {{
    color:var(--accent);
    font-size:1.2rem;
    font-weight:800;
}}

div[data-testid="stRadio"] label {{
    font-weight:600;
}}

input[type="radio"] {{
    accent-color:#066B93!important;
}}

[data-testid="stMarkdownContainer"] {{
    color:var(--text);
}}

/* HELP TOOLTIP FIX */

div[data-testid="stTooltipContent"],
div[role="tooltip"],
[data-baseweb="tooltip"] {{
    background:#FFFFFF!important;
    color:#142638!important;
    border:1px solid #D5E1ED!important;
    border-radius:10px!important;
    box-shadow:0 6px 22px rgba(20,38,56,0.15)!important;
}}

div[data-testid="stTooltipContent"] *,
div[role="tooltip"] *,
[data-baseweb="tooltip"] * {{
    color:#142638!important;
    background:transparent!important;
    opacity:1!important;
}}

.evidence {{
    font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
    font-size:.8rem;
    background:#EAF0F6;
    color:var(--text);
    border-left:3px solid var(--accent);
    border-radius:6px;
    padding:8px 10px;
    margin-top:4px;
    white-space:pre-wrap;
    overflow-x:auto;
}}
/* NATIVE WIDGETS: stay readable whatever the browser theme is */
pre, [data-testid="stCodeBlock"], [data-testid="stCode"] {{
    background:#EAF0F6!important;
}}
pre, pre code, code {{
    color:var(--text)!important;
}}
:not(pre) > code {{
    background:#EAF0F6!important;
    border-radius:6px;
    padding:.1em .35em;
}}
div[data-testid="stExpander"] details,
div[data-testid="stExpander"] summary,
div[data-testid="stExpander"] summary * {{
    background:var(--surface)!important;
    color:var(--text)!important;
}}
div[data-testid="stChatMessage"],
div[data-testid="stChatMessage"] * {{
    color:var(--text)!important;
}}
[data-testid="stChatInput"],
[data-testid="stChatInput"] > div,
[data-testid="stChatInput"] textarea {{
    background:#FFFFFF!important;
    color:var(--text)!important;
}}
[data-baseweb="popover"],
[data-baseweb="popover"] ul,
[data-baseweb="menu"],
[data-baseweb="menu"] li {{
    background:#FFFFFF!important;
    color:var(--text)!important;
}}
[data-baseweb="menu"] li:hover,
[data-baseweb="menu"] [aria-selected="true"] {{
    background:#EDF7FC!important;
}}
.stSelectbox div[data-baseweb="select"] *,
.stTextInput input,
.stTextArea textarea {{
    color:var(--text)!important;
}}
::placeholder {{
    color:var(--muted)!important;
    opacity:1!important;
}}
button[role="tab"] {{
    color:var(--muted)!important;
}}
button[role="tab"][aria-selected="true"] {{
    color:var(--accent)!important;
}}
[data-testid="stFileUploaderDropzone"],
[data-testid="stFileUploaderDropzone"] * {{
    background:#F8FAFD!important;
    color:var(--text)!important;
}}
[data-testid="stFileUploaderDropzone"] button {{
    background:#FFFFFF!important;
    border:1px solid var(--border)!important;
}}
[data-testid="stMetric"] *,
[data-testid="stProgress"] p,
[data-testid="stSliderThumbValue"],
[data-testid="stTickBarMin"],
[data-testid="stTickBarMax"],
[data-testid="stRadio"] p,
[data-testid="stCheckbox"] p {{
    color:var(--text)!important;
}}
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] * {{
    color:var(--muted)!important;
}}
@media(max-width:768px) {{
    .block-container {{
        padding-left:1rem;
        padding-right:1rem;
        padding-top:1rem;
    }}

    .hero {{
        padding:23px;
    }}

    .connection-card {{
        padding:20px 18px 10px;
    }}

    div[data-testid="stForm"] {{
        padding:10px 18px 20px!important;
    }}
}}
</style>
""", unsafe_allow_html=True)


# =========================================================
# SESSION STATE
# =========================================================

DEFAULTS = {
    "analysis_result": None,
    "active_repo": "",
    "chat_history": [],
    "selected_file": "",
    "last_error": "",
    "active_page": "Overview",
    "chat_error": "",
    "authenticated": False,
}

for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


# =========================================================
# ACCESS CONTROL AND USAGE LIMITS
# =========================================================

@st.cache_resource
def get_limiters():
    """Process-wide limiters shared by all sessions."""
    return {
        "analysis": SlidingWindowLimiter(config.ANALYSES_PER_HOUR),
        "question": SlidingWindowLimiter(config.QUESTIONS_PER_HOUR),
    }


def limit_message(kind: str, label: str) -> str:
    """Empty string if the action is allowed (and counted); else a message."""
    limiter = get_limiters()[kind]
    if limiter.allow():
        return ""
    minutes = int(limiter.retry_after() // 60) + 1
    return (
        f"This workspace reached its hourly limit for {label}. "
        f"Please try again in about {minutes} minute(s)."
    )


def require_access():
    """Block the app behind APP_PASSWORD when one is configured."""
    expected = config.APP_PASSWORD

    if not expected or st.session_state.get("authenticated"):
        return

    _, center, _ = st.columns([1, 1.6, 1])

    with center:
        st.markdown("## Repo Intel")
        st.caption("This workspace is password protected.")

        with st.form("login_form"):
            password = st.text_input("Password", type="password")
            unlock = st.form_submit_button("Unlock", type="primary")

        if unlock:
            if hmac.compare_digest(password.encode(), expected.encode()):
                st.session_state.authenticated = True
                st.rerun()

            time.sleep(1.0)  # slow down password guessing
            st.error("Incorrect password.")

    st.stop()


require_access()


# =========================================================
# HELPERS
# =========================================================

def metric(label, value, note=""):
    st.markdown(
        f'<div class="metric">'
        f'<div class="metric-label">{html.escape(str(label))}</div>'
        f'<div class="metric-value">{html.escape(str(value))}</div>'
        f'<div class="metric-note">{html.escape(str(note))}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def heading(label, title, description=""):
    st.markdown(
        f'<div class="panel-label">{html.escape(str(label))}</div>'
        f'<div class="panel-title">{html.escape(str(title))}</div>'
        f'<div class="muted" style="font-size:.82rem">'
        f'{html.escape(str(description))}</div>',
        unsafe_allow_html=True,
    )


def csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    text = str(value)
    if text and text[0] in "=+-@\t\r":
        return "'" + text
    return text


def build_summaries_csv(analyses: dict) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["file", "summary", "findings"])

    for path, item in analyses.items():
        writer.writerow([
            csv_safe(path),
            csv_safe(item.get("summary", "")),
            len(item.get("findings", [])),
        ])

    return buffer.getvalue().encode("utf-8")


def evidence_html(bug) -> str:
    """Quoted source lines that back a finding (already verified)."""
    text = str(bug.get("evidence", "")).strip()

    if not text:
        return ""

    return (
        '<div class="muted" style="margin-top:8px;">'
        "Evidence quoted from the source (verified):</div>"
        f'<div class="evidence">{html.escape(text)}</div>'
    )


def render_run_notes(result):
    """Show retrieval/analysis problems instead of hiding them."""
    if result.get("tree_truncated"):
        st.warning(
            "The file listing was cut short because the repository is very "
            "large, so some source files are missing from the tree."
        )

    errors = result.get("errors") or {}

    if errors:
        with st.expander(
            f"⚠ {len(errors)} item(s) could not be processed",
            expanded=False,
        ):
            st.code(
                "\n".join(f"{path}: {msg}" for path, msg in errors.items()),
                language="text",
            )


def run_analysis(meta, snapshot):
    if problem := config.llm_problem():
        raise ValueError(problem)

    if not snapshot.files:
        raise ValueError(
            "No supported source files were found."
        )

    with st.status(
        "Running repository intelligence workflow...",
        expanded=True,
    ) as status:

        st.write("**1 / 4 · Repository connected**")
        st.write(f"Connected to `{meta.full_name}`")

        st.write("**2 / 4 · Source files retrieved**")
        st.write(
            f"Downloaded {len(snapshot.files)} files for analysis "
            f"from {len(snapshot.candidate_paths)} eligible source files. "
            f"The repository inventory contains {len(snapshot.tree)} files."
        )

        if snapshot.errors:
            st.write(
                f"{len(snapshot.errors)} file(s) could not be retrieved "
                "and were skipped."
            )

        st.write("**3 / 4 · Analysing source code and reviewing for issues**")

        analyzer = RepoAnalyzer()
        progress = st.progress(0.0)

        def on_progress(done, total, path):
            progress.progress(
                done / total if total else 1.0,
                text=f"Analysing {path}" if path else "Analysis finished",
            )

        analyses, analysis_errors = analyzer.analyze_files(
            snapshot.files,
            on_progress,
        )

        finding_count = sum(
            len(item.findings)
            for item in analyses.values()
        )

        st.write(
            f"Review completed · {finding_count} potential findings"
            + (
                f" · {len(analysis_errors)} file(s) failed"
                if analysis_errors
                else ""
            )
        )

        st.write("**4 / 4 · Generating technical documentation**")

        summaries = {
            path: item.summary
            for path, item in analyses.items()
        }

        errors = {**snapshot.errors, **analysis_errors}

        try:
            docs = analyzer.document(meta, snapshot.tree, summaries)
        except Exception as exc:
            docs = ""
            errors["Documentation generation"] = str(exc)

        st.session_state.analysis_result = {
            "meta": meta.model_dump(),
             
            "tree": snapshot.tree,
            "candidate_paths": snapshot.candidate_paths,
            "languages": snapshot.languages,
            "language_stats_unit": snapshot.language_stats_unit,
            "files": [f.model_dump() for f in snapshot.files],
            "indexed_files": [
                f.model_dump() for f in snapshot.indexed_files
            ],
            "analyses": {
                path: item.model_dump()
                for path, item in analyses.items()
            },
            "docs": docs,
            "tree_truncated": snapshot.truncated,
            "errors": errors,
        }

        st.session_state.active_repo = meta.full_name
        st.session_state.chat_history = []
        st.session_state.chat_error = ""
        first_analysed = next(
            (f.path for f in snapshot.files if f.path in analyses),
            snapshot.files[0].path,
        )
        st.session_state.selected_file = first_analysed

        status.update(
            label=(
                "Repository analysis complete"
                if not errors
                else "Analysis complete with warnings"
            ),
            state="complete",
            expanded=False,
        )


# =========================================================
# SIDEBAR NAVIGATION
# =========================================================

pages = [
    "Overview",
    "Files",
    "Architecture",
    "Code Review",
    "Ask AI",
    "Documentation",
    "Settings",
]

icons = {
    "Overview": "◈",
    "Files": "▤",
    "Architecture": "⌘",
    "Code Review": "⌕",
    "Ask AI": "✳",
    "Documentation": "▧",
    "Settings": "⚙",
}

if st.session_state.pop("go_to_overview", False):
    st.session_state["active_page"] = "Overview"

with st.sidebar:
    st.markdown(
        "<div class='brand'>"
        "<div class='brand-icon'>⌘</div>"
        "<div><div class='brand-name'>Repo Intel</div>"
        "<div class='brand-caption'>CODE INTELLIGENCE SYSTEM</div>"
        "</div></div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="section-label">Workspace navigation</div>',
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Workspace",
        pages,
        format_func=lambda p: f"{icons[p]}   {p}",
        label_visibility="collapsed",
        key="active_page",
    )

    st.markdown("---")

    st.markdown(
        '<div class="section-label">Current repository</div>',
        unsafe_allow_html=True,
    )

    if st.session_state.analysis_result:
        st.markdown(
            '<div class="status-pill">'
            '<span class="status-dot"></span> Analysis complete</div>',
            unsafe_allow_html=True,
        )

        st.caption(st.session_state.active_repo)
    else:
        st.caption("No repository connected.")

    st.markdown("---")
    st.caption("REPO INTEL 2.1")
    st.caption("Light workspace · Groq-powered analysis")

    if st.button(
        "＋   New analysis",
        use_container_width=True,
        key="new_analysis_button",
    ):
        st.session_state.analysis_result = None
        st.session_state.active_repo = ""
        st.session_state.chat_history = []
        st.session_state.selected_file = ""
        st.session_state.go_to_overview = True
        st.rerun()


# =========================================================
# EMPTY WORKSPACE / CENTRAL CONNECTION
# =========================================================

result = st.session_state.analysis_result

if not result:
    st.markdown(
        """
        <div class="hero">
            <div class="hero-kicker">
                THE DEVELOPER INTELLIGENCE SYSTEM
            </div>
            <div class="hero-title">
                Understand your codebase.<br>
                See what others miss.
            </div>
            <div class="hero-description">
                Explore repository architecture, inspect source files,
                identify potential bugs and generate technical documentation.
                Connect a GitHub repository or upload a local ZIP to begin.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    spacer_left, center, spacer_right = st.columns([1, 2.1, 1])

    with center:
        st.markdown(
            """
            <div class="connection-card">
                <div class="panel-label">START A NEW INVESTIGATION</div>
                <div class="connection-heading">
                    Connect your repository
                </div>
                <p class="muted" style="font-size:.85rem">
                    Choose how you want to provide your project.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Outside the form so switching source updates the fields at once.
        source_type = st.radio(
            "Repository source",
            ["GitHub repository", "Upload ZIP"],
            horizontal=True,
        )

        with st.form("repository_connection_form"):

            repo_input = ""
            ref_input = ""
            uploaded_file = None

            if source_type == "GitHub repository":
                repo_input = st.text_input(
                    "GitHub repository",
                    placeholder=(
                        "owner/repository or "
                        "https://github.com/owner/repository"
                    ),
                    help=(
                        "Public repositories can be analysed using "
                        "your configured GitHub token."
                    ),
                )

                st.caption(
                    "Examples: psf/requests · "
                    "https://github.com/pallets/flask"
                )

            else:
                uploaded_file = st.file_uploader(
                    "Upload repository ZIP",
                    type=["zip"],
                    help=(
                        "Upload a ZIP archive containing your source code."
                    ),
                )

                st.caption(
                    f"Maximum upload: {config.MAX_ZIP_MB} MB. "
                    "Supported source files are filtered automatically."
                )

            max_files = st.slider(
                "Maximum files to analyse",
                min_value=1,
                max_value=30,
                value=8,
                help=(
                    "More files may require more AI requests and time."
                ),
            )

            with st.expander("Advanced options"):
                if source_type == "GitHub repository":
                    ref_input = st.text_input(
                        "Branch, tag or commit (optional)",
                        placeholder="main, v1.2.0 or a commit SHA",
                        help="Leave empty to use the default branch.",
                    )

                pinned_text = st.text_area(
                    "Always analyse these files (optional)",
                    placeholder="src/app.py\ncore/engine.py",
                    height=90,
                    help=(
                        "One path per line. Pinned files are analysed "
                        "first, before the automatic ranking."
                    ),
                )

            submitted = st.form_submit_button(
                "↗   Analyse repository",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            try:
                if source_type == "GitHub repository":
                    if not repo_input.strip():
                        st.error("Enter a GitHub repository first.")

                    elif problem := config.llm_problem():
                        st.error(problem)

                    elif message := limit_message("analysis", "new analyses"):
                        st.error(message)

                    else:
                        with st.spinner(
                            "Connecting to GitHub and downloading files..."
                        ):
                            gh = GitHubClient()
                            meta = gh.get_repo(
                                parse_repo_reference(repo_input),
                                ref_input,
                            )

                            if meta.private and not config.ALLOW_PRIVATE_REPOS:
                                raise GitHubError(
                                    "This repository is private. Private "
                                    "repositories are disabled here; set "
                                    "ALLOW_PRIVATE_REPOS=true to enable them."
                                )

                            snapshot = gh.fetch_sources(
                                meta,
                                max_files,
                                normalize_pins(pinned_text),
                            )

                        run_analysis(meta, snapshot)

                        st.session_state["go_to_overview"] = True
                        st.rerun()

                else:
                    if uploaded_file is None:
                        st.error("Choose a ZIP file first.")

                    elif problem := config.llm_problem():
                        st.error(problem)

                    elif message := limit_message("analysis", "new analyses"):
                        st.error(message)

                    else:
                        with st.spinner(
                            "Reading uploaded repository..."
                        ):
                            meta, snapshot = read_zip_repository(
                                uploaded_file.getvalue(),
                                uploaded_file.name,
                                max_files,
                                normalize_pins(pinned_text),
                            )

                        run_analysis(meta, snapshot)

                        st.session_state["go_to_overview"] = True
                        st.rerun()

            except (GitHubError, ZipRepositoryError) as exc:
                st.error(str(exc))

            except Exception as exc:
                st.error(f"Analysis failed: {exc}")

    st.write("")

    st.markdown(
        """
        <div style="text-align:center;margin:25px 0 16px;">
            <div class="section-label">WHAT YOU GET</div>
            <h3>One connected intelligence workspace</h3>
            <p class="muted">
                Everything you need to understand a software project.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    features = [
        ("◈", "Repository overview",
         "Metrics, languages and project insights."),
        ("▤", "Source explorer",
         "Inspect code and AI-generated summaries."),
        ("⌘", "Architecture",
         "Understand your directory structure."),
        ("⌕", "Code review",
         "Investigate potential bugs and risks."),
        ("✳", "Ask AI",
         "Ask questions using repository evidence."),
        ("▧", "Documentation",
         "Generate a technical project reference."),
    ]

    feature_cols = st.columns(3)

    for index, (icon, title, description) in enumerate(features):
        with feature_cols[index % 3]:
            st.markdown(
                f'<div class="feature-card">'
                f'<div class="feature-icon">{icon}</div>'
                f'<div style="font-weight:700;margin:8px 0 5px;">'
                f'{html.escape(title)}</div>'
                f'<div class="muted" style="font-size:.78rem;">'
                f'{html.escape(description)}</div></div>',
                unsafe_allow_html=True,
            )

    st.stop()


# =========================================================
# WORKSPACE HEADER + SHARED DATA
# =========================================================

meta = result["meta"]

st.markdown(
    f'''
    <div style="display:flex;justify-content:space-between;
    align-items:center;gap:12px;margin-bottom:22px;
    border-bottom:1px solid var(--border);padding-bottom:17px;">
        <div>
            <div class="section-label" style="margin:0 0 5px;">
                REPOSITORY INTELLIGENCE / WORKSPACE
            </div>
            <div style="font-family:'Space Grotesk';font-size:1.8rem;
            font-weight:700;letter-spacing:-.05em;">
                {html.escape(page)}
            </div>
            <div class="muted" style="font-size:.82rem;">
                {html.escape(st.session_state.active_repo)}
            </div>
        </div>
        <div class="status-pill">
            <span class="status-dot"></span> ANALYSED
        </div>
    </div>
    ''',
    unsafe_allow_html=True,
)

analyses = result.get("analyses", {})
files = result.get("files", [])

findings = [
    (path, bug)
    for path, item in analyses.items()
    for bug in item.get("findings", [])
]

high = sum(
    bug.get("severity") == "high"
    for _, bug in findings
)

medium = sum(
    bug.get("severity") == "medium"
    for _, bug in findings
)

low = len(findings) - high - medium

langs = result.get("languages") or language_counts(
    path for path in result.get("tree", [])
)

language_unit = result.get("language_stats_unit", "files")


# =========================================================
# OVERVIEW
# =========================================================

if page == "Overview":
    st.markdown(
        f'''
        <div class="hero" style="padding:24px 27px;">
            <div class="hero-kicker">ACTIVE REPOSITORY</div>
            <div class="hero-title" style="font-size:2.15rem;">
                {html.escape(meta.get('full_name', 'Repository'))}
            </div>
            <div class="hero-description">
                {html.escape(meta.get('description') or
                'No repository description provided.')}
            </div>
        </div>
        ''',
        unsafe_allow_html=True,
    )

    cols = st.columns(5)

    overview_values = [
        ("Stars", f"{meta.get('stars', 0):,}", "GitHub stars"),
        ("Files reviewed", str(len(analyses)), "Selected source files"),
        ("Findings", str(len(findings)), "AI review suggestions"),
        ("Languages", str(len(langs)), "Repository-wide languages and file types"),
        ("Open issues", f"{meta.get('open_issues', 0):,}",
         "GitHub metadata"),
    ]

    for col, (label, value, note) in zip(cols, overview_values, strict=False):
        with col:
            metric(label, value, note)

    left, right = st.columns([1.15, .85], gap="large")

    with left:
        st.markdown(
            '<div class="panel">',
            unsafe_allow_html=True,
        )

        heading(
            "REPOSITORY COMPOSITION",
            "Language distribution",

        (
            "Repository-wide language byte distribution from GitHub."
            if language_unit == "bytes"
            else "File-type distribution across the repository inventory."
        ),
        )

        if langs:
            st.bar_chart(
                pd.DataFrame({"Files": langs}),
                horizontal=True,
                height=270,
            )
        else:
            st.info("No language data available.")

        st.markdown("</div>", unsafe_allow_html=True)

    with right:
        st.markdown(
            '<div class="panel">',
            unsafe_allow_html=True,
        )

        heading(
            "REVIEW SIGNALS",
            "Potential issue distribution",
            "AI-generated findings require manual verification.",
        )

        a, b, c = st.columns(3)

        with a:
            metric("High", str(high))

        with b:
            metric("Medium", str(medium))

        with c:
            metric("Low", str(low))

        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            '<div class="panel">',
            unsafe_allow_html=True,
        )

        heading(
            "PROJECT METADATA",
            "Repository details",
        )

        st.write("**Default branch**")
        st.code(meta.get("default_branch", "main"))

        st.write("**License**")
        st.write(meta.get("license_name", "Not specified"))

        st.write("**Forks**")
        st.write(f"{meta.get('forks', 0):,}")

        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "AI INTELLIGENCE",
        "File-level insights",
        "Summaries from files actually inspected.",
    )

    for path, item in list(analyses.items())[:8]:
        with st.expander(path):
            st.write(item.get("summary", "No summary available."))

    st.markdown("</div>", unsafe_allow_html=True)

    render_run_notes(result)


# =========================================================
# FILE EXPLORER
# =========================================================

elif page == "Files":
    paths = sorted(set(result.get("tree", [])), key=str.lower)
    errors = result.get("errors") or {}

    heading(
        "SOURCE EXPLORER",
        "Repository file browser",
        "Find a file, understand its purpose, review potential issues, and inspect its source.",
    )

    if not paths:
        st.info("No source files were returned for this repository.")
    else:
        analysed_paths = set(analyses)
        failed_paths = set(errors)
        not_analysed = set(paths) - analysed_paths - failed_paths

        # 01 ? Repository summary
        summary_values = [
            ("Downloaded", len(paths), "Files in repository inventory"),
            ("AI analysed", len(analysed_paths.intersection(paths)), "Files with AI summaries"),
            ("Review findings", len(findings), "Potential issues flagged"),
            (
                "Not analysed",
                len(not_analysed) + len(failed_paths.intersection(paths)),
                "Skipped or failed files",
            ),
        ]

        summary_cols = st.columns(4)
        for col, (label, value, note) in zip(
            summary_cols, summary_values, strict=False
        ):
            with col:
                metric(label, f"{value:,}", note)

        st.divider()

        # 02 ? File navigation
        heading(
            "01 / FILE NAVIGATION",
            "Find a repository file",
            "Search by filename or folder, or select a file directly.",
        )

        navigation_col, selection_col = st.columns([1.5, 1])

        with navigation_col:
            file_query = st.text_input(
                "Search repository",
                placeholder="e.g. cli.py, tests, config...",
                key="file_explorer_search",
            ).strip().lower()

        visible_paths = [
            item for item in paths if file_query in item.lower()
        ]

        if st.session_state.selected_file not in paths:
            st.session_state.selected_file = paths[0]

        with selection_col:
            quick_selected = st.selectbox(
                "Selected file",
                options=paths,
                index=paths.index(st.session_state.selected_file),
                format_func=lambda item: PurePosixPath(item).name,
                key="file_quick_select",
            )

        if quick_selected != st.session_state.selected_file:
            st.session_state.selected_file = quick_selected

        st.caption(
            f"Showing {len(visible_paths):,} matching files "
            f"out of {len(paths):,} repository files."
        )

        grouped_paths = {}
        for item in visible_paths:
            parent = str(PurePosixPath(item).parent)
            if parent == ".":
                parent = "Repository root"
            grouped_paths.setdefault(parent, []).append(item)

        with st.expander(
            f"Browse folders ? {len(grouped_paths):,} folders",
            expanded=bool(file_query),
        ):
            if not visible_paths:
                st.info("No files match your search.")
            else:
                folder_columns = st.columns(3)

                for index, (folder, folder_paths) in enumerate(
                    sorted(grouped_paths.items(), key=lambda item: item[0].lower())
                ):
                    with folder_columns[index % 3]:
                        selected_in_folder = (
                            st.session_state.selected_file in folder_paths
                        )

                        with st.expander(
                            f"?? {folder} ? {len(folder_paths)}",
                            expanded=selected_in_folder,
                        ):
                            for item in sorted(folder_paths, key=str.lower):
                                is_selected = (
                                    item == st.session_state.selected_file
                                )
                                file_label = (
                                    "? " if is_selected else "? "
                                ) + PurePosixPath(item).name

                                if st.button(
                                    file_label,
                                    key="file_pick_" + str(abs(hash(item))),
                                    use_container_width=True,
                                    type="primary" if is_selected else "secondary",
                                    help=item,
                                ):
                                    st.session_state.selected_file = item
                                    st.rerun()

        st.divider()

        # 03 ? Selected file workspace
        selected = st.session_state.selected_file

        source = next(
            (item for item in files if item.get("path") == selected),
            None,
        )

        if source is None:
            st.info(
                "This file is present in the repository inventory, "
                "but its source content was not downloaded for this analysis."
            )
            st.caption(
                "The AI analysis limit controls downloaded source files, "
                "not the completeness of the repository inventory."
            )
        else:
            analysis = analyses.get(selected, {})
            content = source.get("content", "") or ""
            extension = (
                PurePosixPath(selected).suffix.lower().lstrip(".") or "text"
            )
            line_count = len(content.splitlines())
            file_size = source.get("size", len(content.encode("utf-8")))
            status = (
                "AI analysed"
                if selected in analyses
                else (
                    "Retrieval failed"
                    if selected in errors
                    else "Downloaded"
                )
            )

            heading(
                "02 / SELECTED FILE",
                PurePosixPath(selected).name,
                str(PurePosixPath(selected).parent),
            )

            st.code(selected, language="text")

            detail_cols = st.columns(4)
            detail_values = [
                ("Language", extension.upper()),
                ("File size", f"{file_size:,} bytes"),
                ("Lines", f"{line_count:,}"),
                ("Status", status),
            ]

            for col, (label, value) in zip(
                detail_cols, detail_values, strict=False
            ):
                with col:
                    metric(label, value, "")

            if selected in errors:
                st.warning(
                    "This file could not be analysed: " + str(errors[selected])
                )

            if analysis.get("truncated"):
                st.warning(
                    "This is a long file. Only the retrieved excerpt was sent "
                    "for AI analysis; the source preview may also be limited."
                )
                st.caption(
                    "only its first part was sent for AI analysis; the complete file remains listed in the repository inventory."
                )

            # 04 ? AI summary
            st.divider()
            heading(
                "03 / AI FILE INTELLIGENCE",
                "File overview",
                "Understand the selected file's purpose and responsibilities.",
            )

            if analysis:
                with st.container(border=True):
                    st.write(
                        analysis.get("summary")
                        or "No AI summary is available for this file."
                    )
            else:
                st.info(
                    "This file was downloaded but does not have "
                    "an AI-generated summary."
                )

            # 05 ? Organized file workspace
            st.divider()

            overview_tab, review_tab, source_tab = st.tabs(
                [
                    "File details",
                    f"Code review ({len(analysis.get('findings', []))})",
                    "Source code",
                ]
            )

            with overview_tab:
                heading(
                    "FILE INFORMATION",
                    "File details",
                    "Metadata and AI analysis coverage for this file.",
                )

                info_left, info_right = st.columns(2)

                with info_left:
                    with st.container(border=True):
                        st.markdown("**File location**")
                        st.code(selected, language="text")
                        st.markdown("**File type**")
                        st.write(extension.upper())

                with info_right:
                    with st.container(border=True):
                        st.markdown("**File statistics**")
                        st.write(f"Size: **{file_size:,} bytes**")
                        st.write(f"Lines: **{line_count:,}**")
                        st.write(f"Analysis status: **{status}**")

                heading(
                    "ANALYSIS COVERAGE",
                    "AI inspection status",
                )

                if analysis:
                    st.success(
                        "AI summary and code review are available for this file."
                    )
                elif selected in errors:
                    st.error(
                        "Analysis failed. Review the processing error above."
                    )
                else:
                    st.warning(
                        "Source is available, but AI analysis was not run "
                        "for this file."
                    )

                if analysis.get("dropped_findings"):
                    st.caption(
                        f"{analysis['dropped_findings']} finding(s) were "
                        "discarded because their quoted code could not "
                        "be verified in the source."
                    )

            with review_tab:
                bugs = analysis.get("findings", [])

                heading(
                    "04 / REVIEW RESULTS",
                    "Potential code issues",
                    "AI findings are hypotheses and should be verified "
                    "against source code and tests.",
                )

                if not bugs:
                    if analysis:
                        st.success(
                            "No potential findings were flagged in this file. "
                            "This does not prove the file is bug-free."
                        )
                    else:
                        st.info(
                            "No AI review is available because this file "
                            "was not analysed."
                        )

                for bug in bugs:
                    severity = str(
                        bug.get("severity", "low")
                    ).lower()

                    if severity not in {"high", "medium", "low"}:
                        severity = "low"

                    st.markdown(
                        f'<div class="finding {severity}">'
                        f'<div class="finding-title">'
                        f'{html.escape(severity.upper())} ? '
                        f'{html.escape(str(bug.get("title", "Potential issue")))}'
                        f'<span class="muted" style="font-weight:500;">'
                        f' ? {html.escape(str(bug.get("confidence", "medium")))} confidence'
                        f'</span></div>'
                        f'<div class="muted">'
                        f'{html.escape(str(bug.get("line_hint", "No line reference provided")))}'
                        f'</div>'
                        f'<div style="margin-top:7px;">'
                        f'{html.escape(str(bug.get("explanation", "")))}'
                        f'</div>'
                        f'{evidence_html(bug)}'
                        f'<div class="muted" style="margin-top:9px;">'
                        f'<b>Suggested fix:</b> '
                        f'{html.escape(str(bug.get("suggested_fix", "Not provided")))}'
                        f'</div></div>',
                        unsafe_allow_html=True,
                    )

            with source_tab:
                heading(
                    "05 / SOURCE VIEW",
                    "Source code",
                    "Inspect the downloaded source with syntax highlighting.",
                )

                if content:
                    language_aliases = {
                        "py": "python",
                        "js": "javascript",
                        "ts": "typescript",
                        "tsx": "tsx",
                        "jsx": "jsx",
                        "yml": "yaml",
                        "md": "markdown",
                        "sh": "bash",
                        "htm": "html",
                    }
                    code_language = language_aliases.get(
                        extension, extension
                    )

                    st.caption(
                        f"Previewing {min(len(content), 30000):,} "
                        f"of {len(content):,} characters."
                    )
                    st.code(
                        content[:30000],
                        language=code_language,
                        line_numbers=True,
                    )
                else:
                    st.info("No source content is available for preview.")

            # 06 ? Ask AI about this file
            st.divider()

            with st.expander("Ask AI about this file"):
                local_q = st.text_input(
                    "Your question",
                    key="file_question",
                    placeholder="What does this file do?",
                )

                if st.button(
                    "Ask about selected file",
                    key="ask_file",
                ) and local_q.strip():
                    if message := limit_message("question", "questions"):
                        st.error(message)
                    else:
                        try:
                            with st.spinner("Reviewing file context..."):
                                answer = ask_repository(
                                    local_q,
                                    result,
                                    [],
                                    focus_file=selected,
                                )
                            st.markdown(answer)
                        except Exception as exc:
                            st.error(f"Unable to answer: {exc}")

    render_run_notes(result)


# =========================================================
# ARCHITECTURE
# =========================================================

elif page == "Architecture":
    tree_paths = sorted(set(result.get("tree", [])))

    analysed_paths = {
        f.get("path", "")
        for f in files
    }

    # Build a nested directory structure.
    directory_map = {}

    for path in tree_paths:
        parts = PurePosixPath(path).parts

        if not parts:
            continue

        current = directory_map

        for part in parts[:-1]:
            current = current.setdefault(part, {})

        current.setdefault("__files__", []).append(parts[-1])

    top_directories = {
        name: content
        for name, content in directory_map.items()
        if name != "__files__"
        and isinstance(content, dict)
    }

    root_files = directory_map.get("__files__", [])

    def count_files(node):
        total = len(node.get("__files__", []))

        for name, child in node.items():
            if (
                name != "__files__"
                and isinstance(child, dict)
            ):
                total += count_files(child)

        return total

    def render_tree_lines(node, prefix=""):
        lines = []
        entries = []

        for name, child in node.items():
            if name != "__files__":
                entries.append((name, child, True))

        for name in node.get("__files__", []):
            entries.append((name, None, False))

        entries.sort(
            key=lambda item: (
                not item[2],
                item[0].lower(),
            )
        )

        for index, (name, child, is_directory) in enumerate(entries):
            last = index == len(entries) - 1

            connector = "└── " if last else "├── "

            if is_directory:
                lines.append(
                    f"{prefix}{connector}📁 {name}/"
                )

                extension = "    " if last else "│   "

                lines.extend(
                    render_tree_lines(
                        child,
                        prefix + extension,
                    )
                )

            else:
                lines.append(
                    f"{prefix}{connector}📄 {name}"
                )

        return lines

    # 01 — Repository statistics

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "STRUCTURE INTELLIGENCE",
        "Repository architecture",
        "A structured view of the actual repository directories and files.",
    )

    st.markdown(
        '<div class="status-pill">'
        '<span class="status-dot"></span> STRUCTURE ANALYSED</div>',
        unsafe_allow_html=True,
    )

    st.markdown("<br>", unsafe_allow_html=True)

    st.markdown("### 01 / Repository statistics")

    total_files = len(tree_paths)
    total_directories = len(top_directories)

    analysed_count = len(
        analysed_paths.intersection(tree_paths)
    )

    stats = st.columns(4)

    with stats[0]:
        metric(
            "Total files",
            f"{total_files:,}",
            "Files in retrieved tree",
        )

    with stats[1]:
        metric(
            "Directories",
            f"{total_directories:,}",
            "Top-level folders",
        )

    with stats[2]:
        metric(
            "Analysed files",
            f"{analysed_count:,}",
            "Files inspected by AI",
        )

    with stats[3]:
        metric(
            "Other files",
            f"{max(0, total_files - analysed_count):,}",
            "Not included in AI analysis",
        )

    st.markdown("</div>", unsafe_allow_html=True)

    # 02 — Directory overview

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "02 / DIRECTORY INTELLIGENCE",
        "Main repository directories",
        "Folders are grouped using their actual paths.",
    )

    if top_directories:
        descriptions = {
            "src": "Main application source code",
            "tests": "Automated tests and test fixtures",
            "docs": "Project documentation",
            "examples": "Example applications and tutorials",
            ".github": "GitHub workflows and project templates",
            ".devcontainer": "Development container configuration",
            "scripts": "Automation and utility scripts",
            "config": "Application configuration",
        }

        folder_columns = st.columns(3)

        for index, (folder, node) in enumerate(
            top_directories.items()
        ):
            with folder_columns[index % 3]:
                st.markdown(
                    f'<div class="feature-card" style="min-height:125px;">'
                    f'<div class="feature-icon">📁</div>'
                    f'<div style="font-weight:700;margin:9px 0 4px;">'
                    f'{html.escape(folder)}</div>'
                    f'<div style="font-size:1.25rem;font-weight:800;">'
                    f'{count_files(node):,} files</div>'
                    f'<div class="muted" style="font-size:.75rem;">'
                    f'{html.escape(descriptions.get(folder, "Repository directory"))}'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )

    else:
        st.info("No top-level directories were found.")

    st.markdown("</div>", unsafe_allow_html=True)

    # 03 — Directory relationship diagram

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "03 / STRUCTURAL MAP",
        "Directory relationship diagram",
        "Shows parent-child directory relationships, not runtime dependencies.",
    )

    if tree_paths:
        dot_lines = [
            "digraph Repository {",
            'graph [bgcolor="transparent", rankdir="TB", nodesep="0.45", ranksep="0.65"];',
            'node [shape="box", style="rounded,filled", fontname="Arial", fontsize="11", color="#DCE6F0", fillcolor="#FFFFFF", fontcolor="#142638", margin="0.18,0.12"];',
            'edge [color="#8AA8CC", penwidth="1.4", arrowsize="0.65"];',
            'root [label="REPOSITORY", fillcolor="#EAF4FB", color="#168BB7", penwidth="1.8"];',
        ]

        for index, (folder, node) in enumerate(
            top_directories.items()
        ):
            folder_id = f"folder_{index}"
            safe_folder = folder.replace('"', "'")

            dot_lines.append(
                f'{folder_id} [label="{safe_folder}\\n{count_files(node)} files"];'
            )

            dot_lines.append(
                f"root -> {folder_id};"
            )

            children = [
                name
                for name, value in node.items()
                if name != "__files__"
                and isinstance(value, dict)
            ]

            for child_index, child in enumerate(
                sorted(children)[:8]
            ):
                child_id = f"child_{index}_{child_index}"
                safe_child = child.replace('"', "'")

                dot_lines.append(
                    f'{child_id} [label="{safe_child}", fillcolor="#F3F8FC"];'
                )

                dot_lines.append(
                    f"{folder_id} -> {child_id};"
                )

        if root_files:
            dot_lines.append(
                f'root_files [label="Root files\\n{len(root_files)} files", fillcolor="#F3F8FC"];'
            )

            dot_lines.append("root -> root_files;")

        dot_lines.append("}")


    else:
        st.info("No repository structure is available.")

    st.caption(
        "The diagram is inferred from file paths. "
        "It does not claim that one module imports or calls another."
    )

    st.markdown("</div>", unsafe_allow_html=True)

    # 04 — Import dependency graph

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    dep_sources = {
        f["path"]: f.get("content", "")
        for f in (
            result.get("files", [])
            + result.get("indexed_files", [])
        )
    }

    dep_graph = build_graph(dep_sources)

    heading(
        "04 / IMPORT GRAPH",
        "Module dependencies",
        f"Built from import statements in {len(dep_sources)} downloaded files "
        "(Python and JavaScript/TypeScript).",
    )

    dep_dot = to_dot(dep_graph)

    if dep_dot:

        left_dep, right_dep = st.columns(2)

        with left_dep:
            st.markdown("**Most depended-on modules**")
            st.code(
                "\n".join(
                    f"{count:>3}  {path}"
                    for path, count in dep_graph.fan_in().most_common(6)
                ),
                language="text",
            )

        with right_dep:
            st.markdown("**Most used external packages**")
            st.code(
                "\n".join(
                    f"{count:>3}  {name}"
                    for name, count in dep_graph.external.most_common(6)
                )
                or "None detected",
                language="text",
            )
    else:
        st.info(
            "No import relationships were found between the downloaded "
            "files. Only Python and JavaScript/TypeScript are parsed."
        )

    st.caption(
        "Only imports between downloaded files are drawn, so the graph grows "
        "with the number of analysed and index-only files."
    )

    st.markdown("</div>", unsafe_allow_html=True)

    # 05 — Core components

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "05 / COMPONENT EXPLORER",
        "Important source components",
        "Explore the source directory and its immediate subdirectories.",
    )

    source_folder = next(
        (
            name
            for name in top_directories
            if name.lower() in {"src", "app", "source"}
        ),
        None,
    )

    if source_folder:
        source_node = top_directories[source_folder]

        components = [
            (name, child)
            for name, child in source_node.items()
            if name != "__files__"
            and isinstance(child, dict)
        ]

        if components:
            component_columns = st.columns(2)

            for index, (name, node) in enumerate(components):
                with component_columns[index % 2]:
                    st.markdown(
                        f"**📦 {source_folder}/{name}**"
                    )

                    st.caption(
                        f"{count_files(node)} files in this component directory"
                    )

                    with st.expander("Explore component files"):
                        st.code(
                            "\n".join(
                                render_tree_lines(node)[:100]
                            ) or "No files found.",
                            language="text",
                        )

        direct_files = source_node.get("__files__", [])

        if direct_files:
            st.markdown("**Direct source files**")

            st.code(
                "\n".join(sorted(direct_files)),
                language="text",
            )

    else:
        st.info(
            "No conventional source directory such as src, app or source "
            "was identified. Explore the complete repository tree below."
        )

    st.markdown("</div>", unsafe_allow_html=True)

    # 05 — Complete searchable repository tree

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "06 / REPOSITORY MAP",
        "Complete file tree",
        f"Browse {total_files:,} retrieved repository files.",
    )

    search_tree = st.text_input(
        "Search repository files",
        placeholder="Search for flask, test, config, README...",
        key="architecture_tree_search",
    )

    if search_tree.strip():
        matching_paths = [
            path
            for path in tree_paths
            if search_tree.strip().lower() in path.lower()
        ]

        st.caption(
            f"{len(matching_paths)} matching files"
        )

        if matching_paths:
            st.code(
                "\n".join(matching_paths),
                language="text",
            )
        else:
            st.info("No matching files found.")

    else:
        if root_files:
            with st.expander(
                f"📁 Root files ({len(root_files)})",
                expanded=False,
            ):
                st.code(
                    "\n".join(sorted(root_files)),
                    language="text",
                )

        for folder, node in top_directories.items():
            with st.expander(
                f"📁 {folder} · {count_files(node)} files",
                expanded=False,
            ):
                st.code(
                    "\n".join(render_tree_lines(node))
                    or "This directory is empty.",
                    language="text",
                )

    render_run_notes(result)

    st.markdown("</div>", unsafe_allow_html=True)

    # 06 — Analysis coverage

    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "07 / ANALYSIS COVERAGE",
        "AI inspection coverage",
        "Compares files retrieved from the repository with files inspected by AI.",
    )

    coverage = (
        analysed_count / total_files * 100
        if total_files
        else 0
    )

    st.progress(
        min(1.0, coverage / 100),
        text=f"{coverage:.1f}% of retrieved files analysed",
    )

    coverage_left, coverage_right = st.columns(2)

    with coverage_left:
        metric(
            "Analysed",
            f"{analysed_count:,}",
            "Files with AI analysis",
        )

    with coverage_right:
        metric(
            "Not analysed",
            f"{max(0, total_files - analysed_count):,}",
            "Retrieved files without AI analysis",
        )

    st.caption(
        "Analysis coverage is based on the retrieved file tree. "
        f"Ask AI can also search {len(result.get('indexed_files', []))} extra "
        "downloaded file(s) that were not AI-analysed."
    )

    st.markdown("</div>", unsafe_allow_html=True)


# =========================================================
# CODE REVIEW
# =========================================================

elif page == "Code Review":
    st.markdown("### Code review intelligence")

    a, b, c = st.columns(3)

    with a:
        metric(
            "All findings",
            str(len(findings)),
            "Inspected files",
        )

    with b:
        metric(
            "High severity",
            str(high),
            "Prioritise verification",
        )

    with c:
        metric(
            "Affected files",
            str(len({path for path, _ in findings})),
            "Files with findings",
        )

    dropped_total = sum(
        item.get("dropped_findings", 0)
        for item in analyses.values()
    )

    if dropped_total:
        st.caption(
            f"{dropped_total} AI finding(s) were discarded because the code "
            "they quoted does not exist in the file."
        )

    if not findings:
        st.success(
            "No potential issues were flagged in the inspected files. "
            "This is not proof that the repository is bug-free."
        )

    sorted_findings = sorted(
        findings,
        key=lambda item: {
            "high": 0,
            "medium": 1,
            "low": 2,
        }.get(item[1].get("severity"), 3),
    )

    for path, bug in sorted_findings:
        severity = bug.get("severity", "low")

        st.markdown(
            f'''
            <div class="finding {html.escape(severity)}">
                <div class="finding-title">
                    {html.escape(severity.upper())} ·
                    {html.escape(bug.get('title', 'Potential issue'))}
                    <span class="muted" style="font-weight:500;">· {html.escape(str(bug.get('confidence', 'medium')))} confidence</span>
                </div>
                <div class="muted">
                    {html.escape(path)} ·
                    {html.escape(bug.get('line_hint', ''))}
                </div>
                <div style="margin-top:7px;">
                    {html.escape(bug.get('explanation', ''))}
                </div>
                {evidence_html(bug)}
                <div class="muted" style="margin-top:8px;">
                    Suggested fix:
                    {html.escape(bug.get('suggested_fix', ''))}
                </div>
            </div>
            ''',
            unsafe_allow_html=True,
        )

    st.caption(
        "AI-generated findings are hypotheses. "
        "Verify each issue against the source code and tests."
    )


# =========================================================
# ASK AI
# =========================================================

elif page == "Ask AI":
    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "REPOSITORY COPILOT",
        "Ask your codebase",
        "Answers use keyword search across every downloaded file, plus summaries and documentation, and cite file paths.",
    )

    suggestions = [
        "Explain the overall architecture",
        "Which files are most important?",
        "Identify security and reliability risks",
        "Describe the data flow",
    ]

    cols = st.columns(4)

    for i, suggestion in enumerate(suggestions):
        with cols[i]:
            if st.button(
                suggestion,
                key=f"suggest_{i}",
                use_container_width=True,
            ):
                st.session_state.chat_history.append({
                    "role": "user",
                    "content": suggestion,
                })

                st.session_state.pending_chat_question = suggestion
                st.rerun()

    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    if st.session_state.chat_error:
        st.error(st.session_state.chat_error)
        st.session_state.chat_error = ""

    prompt = st.chat_input(
        "Ask a question about this repository..."
    )

    pending = st.session_state.pop(
        "pending_chat_question",
        None,
    )

    question = prompt or pending

    if question:
        if prompt:
            st.session_state.chat_history.append({
                "role": "user",
                "content": question,
            })

            with st.chat_message("user"):
                st.markdown(question)

        answer = None

        with st.chat_message("assistant"):
            message = limit_message("question", "questions")

            if message:
                st.session_state.chat_error = message
            else:
                try:
                    with st.spinner(
                        "Reading repository evidence..."
                    ):
                        answer = ask_repository(
                            question,
                            result,
                            st.session_state.chat_history[:-1],
                        )

                    st.markdown(answer)

                except Exception as exc:
                    st.session_state.chat_error = (
                        f"Unable to answer: {exc}"
                    )

        if answer is not None:
            st.session_state.chat_history.append({
                "role": "assistant",
                "content": answer,
            })
        elif (
            st.session_state.chat_history
            and st.session_state.chat_history[-1]["role"] == "user"
        ):
            # Keep history consistent: drop the unanswered question.
            st.session_state.chat_history.pop()

        st.rerun()

    if (
        st.session_state.chat_history
        and st.button("Clear conversation")
    ):
        st.session_state.chat_history = []
        st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


# =========================================================
# DOCUMENTATION
# =========================================================

elif page == "Documentation":
    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "GENERATED REFERENCE",
        "Technical documentation",
        "Generated from repository metadata, selected file tree and AI summaries.",
    )

    docs = (
        result.get("docs", "")
        or "No documentation was generated."
    )

    st.markdown(docs)
    st.markdown("</div>", unsafe_allow_html=True)

    st.download_button(
        "↓  Download DOCUMENTATION.md",
        docs,
        file_name="DOCUMENTATION.md",
        mime="text/markdown",
    )


# =========================================================
# SETTINGS AND EXPORTS
# =========================================================

elif page == "Settings":
    st.markdown(
        '<div class="panel">',
        unsafe_allow_html=True,
    )

    heading(
        "WORKSPACE CONFIGURATION",
        "Analysis information",
        "Details about the current repository analysis.",
    )

    st.write(
        f"**Repository:** `{meta.get('full_name')}`"
    )

    st.write("**AI provider:** Groq")

    st.write(
        f"**LLM provider:** `{config.LLM_PROVIDER}` · "
        f"**Configured model:** `{config.active_model()}`"
    )

    st.write(
        f"**Files analysed:** {len(files)}"
    )

    st.write(
        f"**File listing truncated:** "
        f"{'Yes' if result.get('tree_truncated') else 'No'}"
    )

    st.write(
        f"**Items that failed:** {len(result.get('errors') or {})}"
    )

    st.caption(
        "File analysis, documentation and follow-up questions "
        "use the provider and model set by LLM_PROVIDER, GROQ_MODEL and "
        "OLLAMA_MODEL (environment variable or Streamlit secret)."
    )

    st.markdown("</div>", unsafe_allow_html=True)

    summaries_csv = build_summaries_csv(analyses)

    report = {
        "repository": meta,
        "selected_files": [
            f["path"]
            for f in files
        ],
        "tree_truncated": result.get(
            "tree_truncated",
            False,
        ),
        "summaries": {
            path: item.get("summary", "")
            for path, item in analyses.items()
        },
        "errors": result.get("errors", {}),
        "findings": {
            path: item.get("findings", [])
            for path, item in analyses.items()
            if item.get("findings")
        },
    }

    c1, c2, c3 = st.columns(3)

    with c1:
        st.download_button(
            "↓  File summaries CSV",
            summaries_csv,
            "file_summaries.csv",
            "text/csv",
            use_container_width=True,
        )

    with c2:
        st.download_button(
            "↓  Analysis report JSON",
            json.dumps(report, indent=2),
            "report.json",
            "application/json",
            use_container_width=True,
        )

    with c3:
        bug_lines = [
            f"# Potential issues · {meta.get('full_name')}\n",
            "> AI-generated findings. Verify manually.\n",
        ]

        for path, bug in findings:
            bug_lines.append(
                f"## {path}\n"
                f"- **[{bug.get('severity', 'low').upper()}] "
                f"{bug.get('title', 'Potential issue')}** "
                f"({bug.get('line_hint', '')})\n"
                f"  - Evidence: {bug.get('explanation', '')}\n"
                f"  - Evidence: {str(bug.get('evidence', '')).strip().replace(chr(10), ' ⏎ ')}\n"
                f"  - Confidence: {bug.get('confidence', 'medium')}\n"
                f"  - Suggested fix: {bug.get('suggested_fix', '')}\n"
            )

        st.download_button(
            "↓  Code review Markdown",
            "\n".join(bug_lines),
            "BUGS.md",
            "text/markdown",
            use_container_width=True,
        )


# =========================================================
# FOOTER
# =========================================================

st.markdown(
    """
    <div style="border-top:1px solid var(--border);
    margin-top:35px;padding-top:16px;color:var(--muted);
    font-size:.68rem;">
        REPO INTEL 2.1 · DEVELOPER INTELLIGENCE SYSTEM
        <span style="float:right;">
            AI findings require human verification
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)


