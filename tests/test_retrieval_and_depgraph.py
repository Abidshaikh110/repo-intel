from repo_intel.depgraph import build_graph, to_dot
from repo_intel.retrieval import BM25Index, chunk_file, tokenize

FILES = {
    "src/app/main.py": "import os\nimport requests\nfrom app import utils\nfrom .models import User\nfrom app.core.engine import run\n",
    "src/app/utils.py": "def helper():\n    pass\n",
    "src/app/models.py": "from . import utils\nclass User:\n    pass\n",
    "src/app/core/engine.py": "from ..utils import helper\n",
    "src/app/core/__init__.py": "",
    "web/src/index.ts": "import { a } from './lib/a'\nimport React from 'react'\nconst x = require('./b')\nimport('./lazy')\n",
    "web/src/lib/a.ts": "export const a = 1\n",
    "web/src/b.js": "import '@scope/pkg/deep'\nimport fs from 'node:fs'\n",
    "web/src/lazy.tsx": "export default 1\n",
}


# ------------------------------------------------------------- retrieval
def test_tokenize_splits_identifiers_and_drops_stopwords():
    tokens = tokenize("What does getUserName do in user_service?")
    assert {"get", "user", "name", "getusername", "service", "user_service".split("_")[0]} <= set(tokens)
    assert "what" not in tokens and "does" not in tokens


def test_chunks_are_overlapping_with_correct_line_numbers():
    content = "\n".join(f"line{i}" for i in range(1, 101))
    chunks = chunk_file("a.py", content)
    assert chunks[0].start_line == 1 and chunks[0].end_line == 40
    assert chunks[1].start_line == 33          # 8-line overlap
    assert chunks[-1].end_line == 100
    assert chunk_file("empty.py", "") == [] and chunk_file("blank.py", "\n\n") == []


def test_search_finds_the_right_file_and_lines():
    files = [
        {"path": "auth/login.py", "content": "def check_password(user, password):\n    return hash(password) == user.hash\n"},
        {"path": "db/connection.py", "content": "def connect(url):\n    return create_engine(url)\n"},
        {"path": "README.md", "content": "# Demo\nA small demo project.\n"},
    ]
    index = BM25Index.from_files(files)
    top = index.search("how is the password checked", k=3)
    assert top[0][1].path == "auth/login.py"
    assert index.search("database connection engine", k=1)[0][1].path == "db/connection.py"
    assert index.search("zzzz nothing matches", k=3) == []
    assert BM25Index([]).search("anything") == []


def test_path_words_match_even_when_content_does_not():
    files = [{"path": "src/routes.py", "content": "x = 1\n" * 5},
             {"path": "src/other.py", "content": "y = 2\n" * 5}]
    assert BM25Index.from_files(files).search("routes")[0][1].path == "src/routes.py"


# ------------------------------------------------------------ dependency graph
def test_python_imports_resolved_including_relative_and_src_layout():
    g = build_graph(FILES)
    assert ("src/app/main.py", "src/app/utils.py") in g.edges          # from app import utils
    assert ("src/app/main.py", "src/app/models.py") in g.edges         # from .models import User
    assert ("src/app/main.py", "src/app/core/engine.py") in g.edges    # absolute dotted
    assert ("src/app/models.py", "src/app/utils.py") in g.edges        # from . import utils
    assert ("src/app/core/engine.py", "src/app/utils.py") in g.edges   # from ..utils import helper


def test_js_ts_imports_resolved_with_extensions_and_dynamic_import():
    g = build_graph(FILES)
    assert ("web/src/index.ts", "web/src/lib/a.ts") in g.edges
    assert ("web/src/index.ts", "web/src/b.js") in g.edges             # require('./b')
    assert ("web/src/index.ts", "web/src/lazy.tsx") in g.edges         # import('./lazy')


def test_external_packages_counted_and_stdlib_ignored():
    g = build_graph(FILES)
    assert g.external["requests"] == 1 and g.external["react"] == 1
    assert g.external["@scope/pkg"] == 1
    assert "os" not in g.external and "node:fs" not in g.external and "fs" not in {k for k in g.external if k == "node:fs"}


def test_unparseable_and_self_imports_do_not_crash():
    g = build_graph({"a.py": "def broken(:\n", "b.py": "import b\n", "c.txt": "x"})
    assert g.edges == set()


def test_fan_in_and_dot_output():
    g = build_graph(FILES)
    assert g.fan_in()["src/app/utils.py"] == 3
    dot = to_dot(g)
    assert dot.startswith("digraph") and "->" in dot and dot.rstrip().endswith("}")
    assert to_dot(build_graph({"a.py": "x=1\n"})) == ""


def test_dot_labels_are_escaped():
    dot = to_dot(build_graph({'we"ird/a.py': "from . import b\n", 'we"ird/b.py': "x = 1\n"}))
    assert 'we"ird' not in dot       # a raw quote would break out of the DOT label
    assert "we'ird/a.py" in dot
