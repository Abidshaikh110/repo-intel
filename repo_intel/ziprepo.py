
"""Safe reading of repository ZIP uploads.

Nothing is extracted to disk. Entries are read in memory with strict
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
from .analysis_tools import detect_primary_language, language_counts
from .models import RepoMeta, RepoSnapshot, SourceFile
from .selection import Candidate, is_candidate, rank_candidates

MAX_COMPRESSION_RATIO = 1000


class ZipRepositoryError(ValueError):
    """The uploaded archive cannot be used; the message is safe to show."""


def _clean_name(raw_name: str) -> PurePosixPath | None:
    path = PurePosixPath(raw_name.replace("\\", "/"))

    if not path.parts or path.is_absolute() or ".." in path.parts:
        return None

    if re.match(r"^[A-Za-z]:$", path.parts[0]):
        return None

    return path


def _strip_common_root(paths: list[PurePosixPath]) -> int:
    """Return 1 when all files share a common top-level directory."""
    if paths and all(len(path.parts) > 1 for path in paths):
        first = {path.parts[0] for path in paths}

        if len(first) == 1:
            return 1

    return 0


def read_zip_repository(
    raw: bytes,
    filename: str,
    max_files: int,
    pinned: list[str] | None = None,
) -> tuple[RepoMeta, RepoSnapshot]:
    """Read ZIP bytes and return metadata plus a repository snapshot."""

    if not 1 <= max_files <= 50:
        raise ZipRepositoryError("Choose between 1 and 50 files to analyse.")

    if len(raw) > config.MAX_ZIP_MB * 1024 * 1024:
        raise ZipRepositoryError(
            f"ZIP upload is too large. Maximum upload size is "
            f"{config.MAX_ZIP_MB} MB."
        )

    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ZipRepositoryError(
            "The uploaded file is not a valid ZIP archive."
        ) from exc

    stem = Path(filename or "").stem
    safe_name = (
        re.sub(r"[^A-Za-z0-9_.-]+", "-", stem).strip("-")
        or "uploaded-repository"
    )

    with archive:
        entries = archive.infolist()

        if len(entries) > config.MAX_ZIP_ENTRIES:
            raise ZipRepositoryError(
                f"This ZIP contains too many entries. "
                f"Limit: {config.MAX_ZIP_ENTRIES:,}."
            )

        # Pass 1: collect safe file entries.
        usable: list[tuple[PurePosixPath, zipfile.ZipInfo]] = []

        for info in entries:
            if info.is_dir():
                continue

            path = _clean_name(info.filename)

            if path is None:
                continue

            # Ignore symbolic links.
            if stat.S_ISLNK(info.external_attr >> 16):
                continue

            usable.append((path, info))

        drop = _strip_common_root([path for path, _ in usable])

        # Keep the complete safe inventory independently of AI candidates.
        all_paths: set[str] = set()

        candidates: list[Candidate] = []
        info_by_path: dict[str, zipfile.ZipInfo] = {}

        seen_paths: set[str] = set()
        candidate_capped = False

        for path, info in usable:
            display = PurePosixPath(*path.parts[drop:]).as_posix()

            if not display or display == ".":
                continue

            # Avoid duplicate normalized paths.
            if display in seen_paths:
                continue

            seen_paths.add(display)
            # Exclude generated and dependency/cache directories from
            # the visible inventory as well as from AI candidate selection.
            parts = PurePosixPath(display).parts
            if {part.lower() for part in parts[:-1]} & config.SKIP_PARTS:
                continue

            all_paths.add(display)

            if not is_candidate(display, info.file_size):
                continue

            # Continue collecting inventory after the candidate limit.
            # Only the AI-eligible candidate list is capped.
            if len(candidates) >= config.MAX_ZIP_CANDIDATES:
                candidate_capped = True
                continue

            candidates.append(
                Candidate(
                    path=display,
                    size=info.file_size,
                )
            )
            info_by_path[display] = info

        ranked = rank_candidates(candidates, pinned)

        if not ranked:
            raise ZipRepositoryError(
                "No supported source files were found in this ZIP. "
                "Check that it contains files such as .py, .js, .html or .md."
            )

        # Ranked candidates appear first for compatibility with existing
        # selection logic. Every other safe file remains in the inventory.
        ranked_paths = [candidate.path for candidate in ranked]

        complete_tree = ranked_paths + sorted(
            all_paths - set(ranked_paths)
        )

        # Pass 2: read selected files and bounded extra search files.
        def read_one(candidate: Candidate):
            info = info_by_path[candidate.path]

            if (
                info.compress_size
                and info.file_size / info.compress_size
                > MAX_COMPRESSION_RATIO
            ):
                return None, "Skipped: suspicious compression ratio."

            try:
                with archive.open(info) as handle:
                    data = handle.read(config.MAX_FILE_BYTES + 1)

            except (
                RuntimeError,
                zipfile.BadZipFile,
                OSError,
                NotImplementedError,
            ) as exc:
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

        known = {candidate.path.lower() for candidate in ranked}

        for pin in pinned or []:
            if pin.lower() not in known:
                errors[pin] = (
                    "Pinned file not found among analysable files."
                )

        # ZIP language statistics count every safe inventory file.
        languages = language_counts(complete_tree)

    if not files:
        raise ZipRepositoryError(
            "None of the source files in this ZIP could be read. "
            + (next(iter(errors.values())) if errors else "")
        )

    meta = RepoMeta(
        full_name=f"Local ZIP / {safe_name}",
        description="Repository uploaded from a local ZIP archive.",
        language=detect_primary_language(complete_tree),
        default_branch="local ZIP",
    )

    return meta, RepoSnapshot(
        tree=complete_tree,
        candidate_paths=ranked_paths,
        languages=languages,
        language_stats_unit="files",
        files=files,
        indexed_files=indexed,
        truncated=candidate_capped,
        errors=errors,
    )
