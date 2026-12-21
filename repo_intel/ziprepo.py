"""Safe reading of repository ZIP uploads.

Nothing is ever extracted to disk; entries are read in memory with strict
limits so a hostile archive cannot exhaust memory or escape a directory.
"""

from __future__ import annotations

import hashlib
import io
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

from . import config
from .analysis_tools import detect_primary_language
from .models import RepoMeta, RepoSnapshot, SourceFile
from .selection import Candidate, is_candidate, rank_candidates

MAX_COMPRESSION_RATIO = 1000


class ZipRepositoryError(ValueError):
    """The uploaded archive cannot be used; the message is safe to show."""


def _clean_name(raw_name: str) -> PurePosixPath | None:
    path = PurePosixPath(raw_name.replace("\\", "/"))
    if not path.parts or path.is_absolute() or ".." in path.parts:
        return None
    if re.match(r"^[A-Za-z]:$", path.parts[0]):  # Windows drive letter
        return None
    return path


def _strip_common_root(paths: list[PurePosixPath]) -> int:
    """Number of leading path parts to drop (1 for ``project/…`` archives)."""
    if paths and all(len(p.parts) > 1 for p in paths):
        first = {p.parts[0] for p in paths}
        if len(first) == 1:
            return 1
    return 0


def read_zip_repository(
    raw: bytes,
    filename: str,
    max_files: int,
    pinned: list[str] | None = None,
) -> tuple[RepoMeta, RepoSnapshot]:
    """Read *raw* ZIP bytes and return repository metadata and a snapshot."""
    if not 1 <= max_files <= 50:
        raise ZipRepositoryError("Choose between 1 and 50 files to analyse.")
    if len(raw) > config.MAX_ZIP_MB * 1024 * 1024:
        raise ZipRepositoryError(
            f"ZIP upload is too large. Maximum upload size is {config.MAX_ZIP_MB} MB."
        )

    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ZipRepositoryError("The uploaded file is not a valid ZIP archive.") from exc

    stem = Path(filename or "").stem
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", stem).strip("-") or "uploaded-repository"

    with archive:
        entries = archive.infolist()
        if len(entries) > config.MAX_ZIP_ENTRIES:
            raise ZipRepositoryError(
                f"This ZIP contains too many entries. Limit: {config.MAX_ZIP_ENTRIES:,}."
            )

        # Pass 1: collect candidates. Skipped folders such as node_modules are
        # never counted against any limit.
        usable: list[tuple[PurePosixPath, zipfile.ZipInfo]] = []
        for info in entries:
            if info.is_dir():
                continue
            path = _clean_name(info.filename)
            if path is None:
                continue
            if stat.S_ISLNK(info.external_attr >> 16):
                continue
            usable.append((path, info))

        drop = _strip_common_root([p for p, _ in usable])
        candidates: list[Candidate] = []
        info_by_path: dict[str, zipfile.ZipInfo] = {}
        capped = False
        for path, info in usable:
            display = PurePosixPath(*path.parts[drop:]).as_posix()
            if not is_candidate(display, info.file_size):
                continue
            if len(candidates) >= config.MAX_ZIP_CANDIDATES:
                capped = True
                break
            candidates.append(Candidate(path=display, size=info.file_size))
            info_by_path[display] = info

        ranked = rank_candidates(candidates, pinned)
        if not ranked:
            raise ZipRepositoryError(
                "No supported source files were found in this ZIP. Check that it "
                "contains files such as .py, .js, .html or .md."
            )

        # Pass 2: read the files that will be analysed, then extra files that
        # are only kept for Ask AI search and the import graph.
        def read_one(candidate: Candidate):
            info = info_by_path[candidate.path]
            if (
                info.compress_size
                and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO
            ):
                return None, "Skipped: suspicious compression ratio."
            try:
                with archive.open(info) as handle:
                    data = handle.read(config.MAX_FILE_BYTES + 1)
            except (RuntimeError, zipfile.BadZipFile, OSError, NotImplementedError) as exc:
                return None, f"Could not read file from ZIP: {exc}"
            if len(data) > config.MAX_FILE_BYTES:
                return None, "Skipped: file is larger than the size limit."
            if b"\x00" in data[:8192]:
                return None, "Skipped: looks like a binary file."
            return (
                SourceFile(
                    path=candidate.path,
                    size=len(data),
                    content=data.decode("utf-8", errors="replace"),
                    sha=hashlib.sha256(data).hexdigest(),
                ),
                None,
            )

        files: list[SourceFile] = []
        indexed: list[SourceFile] = []
        errors: dict[str, str] = {}
        for candidate in ranked:
            if len(files) < max_files:
                source, error = read_one(candidate)
                if source:
                    files.append(source)
                else:
                    errors[candidate.path] = error
            elif len(indexed) < config.ZIP_INDEX_LIMIT:
                source, _ = read_one(candidate)
                if source:
                    indexed.append(source)
            else:
                break

        known = {c.path.lower() for c in ranked}
        for pin in pinned or []:
            if pin.lower() not in known:
                errors[pin] = "Pinned file not found among analysable files."

    if not files:
        raise ZipRepositoryError(
            "None of the source files in this ZIP could be read. "
            + (next(iter(errors.values())) if errors else "")
        )

    tree = [c.path for c in ranked]
    meta = RepoMeta(
        full_name=f"Local ZIP / {safe_name}",
        description="Repository uploaded from a local ZIP archive.",
        language=detect_primary_language(tree),
        default_branch="local ZIP",
    )
    return meta, RepoSnapshot(
        tree=tree,
        files=files,
        indexed_files=indexed,
        truncated=capped,
        errors=errors,
    )
