#!/usr/bin/env python3
"""Create and verify a render-backed PDF transcription package.

Markdown is a reading surface. Page renders and typed page/bounding-box records
remain authoritative for tables, figures, equations, and uncertain glyphs.
Networking is forbidden by default. Mathpix is called only behind explicit
upload and retention authorization flags.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import inspect
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path, PurePath
from typing import Any, Iterable

try:
    from defusedxml import ElementTree as ET
except ModuleNotFoundError as exc:
    if __name__ != "__main__":
        raise
    raise SystemExit(
        f"PDF ingestion failed: the Python package {(exc.name or 'defusedxml').split('.')[0]} is not installed in "
        f"{sys.executable}. Run this command with REVIEW_PYTHON, the interpreter that "
        "setup_econ_review.py --runtime-path prints. If it prints none, run setup first."
    )


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from pdf_backends import (  # noqa: E402
    BackendError,
    docling_executable,
    docling_requirement_status,
    docling_runtime_version,
    mathpix_http_requirement_status,
    run_docling,
    run_mathpix,
)
from dependency_versions import (  # noqa: E402
    DependencyContractError,
    RequirementStatus,
    check_manifest,
    check_manifest_requirement,
    incompatibility_message,
    installed_distribution_version,
    require_compatible,
)
from pdf_reconciliation import (  # noqa: E402
    LARGE_BRACKET,
    build_page_packets,
    load_proposal_page_index,
    packet_errors,
)
from east_asian import (  # noqa: E402
    EXHIBIT_NUMBER,
    FORMAL_NUMBER_WORD,
    HAN,
    NUMBER_WORD,
    columns,
    east_asian_letters,
    is_unspaced,
    is_unspaced_letter,
    join_lines,
    mostly_east_asian,
    mostly_right_to_left,
    one_width,
    place_in_english,
    typeset_signs,
)
from safe_io import canonical_portable_path, strict_json_load  # noqa: E402

SKILL_ROOT = SCRIPT_DIR.parent
SCHEMA_PATH = SKILL_ROOT / "assets" / "pdf-ingestion.schema.json"
CORE_REQUIREMENTS = SKILL_ROOT / "requirements-core.txt"
MARKITDOWN_REQUIREMENTS = SKILL_ROOT / "requirements-markitdown.txt"
PIPELINE_VERSION = "0.4"
DEFAULT_OUTPUT_ROOT = Path("evidence/pdf-ingestion")
MIN_NATIVE_CHARACTERS = 24
# Above this share of unreadable glyphs a page's own text layer is not usable
# as reading text; below it, the native text is better than OCR.
MAX_DAMAGED_SHARE = 0.2
GLYPH_PLACEHOLDER = "\u25a1"
MAX_PAGES_DEFAULT = 500
MAX_BYTES_DEFAULT = 250_000_000
MAX_PAGES_HARD = 2_000
MAX_BYTES_HARD = 1_000_000_000
SOURCE_ANCHOR_KIND_BY_BLOCK = {
    "equation_candidate": "equation",
    "caption_table": "table_cell",
    "caption_figure": "figure",
}


class IngestionError(RuntimeError):
    pass


def validate_source_id(source_id: str) -> str:
    if not re.fullmatch(r"SRC-[0-9]{2,}", source_id):
        raise IngestionError("source ID must match SRC-[0-9]{2,}")
    return source_id


def source_block_id(source_id: str, number: int) -> str:
    return f"{validate_source_id(source_id)}-PDF-B{number:04d}"


def source_object_id(source_id: str, kind: str, number: int) -> str:
    return f"{validate_source_id(source_id)}-PDF-{kind}-{number:03d}"


def source_anchor_id(source_id: str, number: int) -> str:
    if number > 999_999:
        raise IngestionError("a PDF source cannot contain more than 999,999 anchors")
    digits = validate_source_id(source_id).split("-", 1)[1]
    return f"ANC-{digits}99{number:06d}"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def regular_file(path: Path, label: str) -> Path:
    if path.is_symlink():
        raise IngestionError(f"{label} must not be a symbolic link: {path}")
    try:
        mode = path.stat().st_mode
    except OSError as exc:
        raise IngestionError(f"cannot access {label}: {exc}") from exc
    if not stat.S_ISREG(mode):
        raise IngestionError(f"{label} must be a regular file: {path}")
    return path.resolve()


def safe_relative(value: str | Path) -> str:
    try:
        # ``Path.__str__`` uses backslashes on native Windows, while package
        # paths are deliberately POSIX-style on every platform.  Convert only
        # trusted local Path objects; raw strings with backslashes must still
        # fail closed as non-portable package paths.
        portable = value.as_posix() if isinstance(value, PurePath) else value
        return canonical_portable_path(portable)
    except ValueError as exc:
        raise IngestionError(f"path must be safe and relative: {value} ({exc})") from exc


def command_path(name: str, system: str | None = None) -> str | None:
    discovered = shutil.which(name)
    if discovered:
        return discovered
    executable_name = f"{name}.exe" if (system or os.name) in {"nt", "Windows"} else name
    sibling = Path(sys.executable).with_name(executable_name)
    return str(sibling) if sibling.is_file() and os.access(sibling, os.X_OK) else None


def run(command: list[str], *, timeout: int = 300, text: bool = False) -> subprocess.CompletedProcess[Any]:
    text_options = (
        {"text": True, "encoding": "utf-8", "errors": "replace"}
        if text
        else {"text": False}
    )
    # Resolve bare tool names exactly as the doctor does, so a tool beside the
    # interpreter that is not on PATH works in ingestion as well.
    executable = command[0]
    if not Path(executable).is_absolute():
        executable = command_path(executable) or executable
    try:
        return subprocess.run(
            [executable, *command[1:]],
            check=True,
            capture_output=True,
            timeout=timeout,
            env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
            **text_options,
        )
    except FileNotFoundError as exc:
        raise IngestionError(f"required command is unavailable: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise IngestionError(f"command timed out after {timeout}s: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", "replace")
        raise IngestionError(f"command failed ({command[0]}): {stderr.strip()}") from exc


def command_version(name: str, arguments: list[str]) -> str:
    executable = command_path(name)
    if not executable:
        return "unavailable"
    result = subprocess.run(
        [executable, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    value = (result.stdout or result.stderr).strip().splitlines()
    return value[0][:160] if value else "available-version-unknown"


def python_package_version(name: str) -> str | None:
    try:
        return installed_distribution_version(name)
    except DependencyContractError:
        return None


def markitdown_requirement_status() -> RequirementStatus:
    try:
        return check_manifest_requirement(MARKITDOWN_REQUIREMENTS, "markitdown")
    except DependencyContractError as exc:
        raise IngestionError(f"could not evaluate the MarkItDown version contract: {exc}") from exc


def ensure_core_python_runtime() -> list[RequirementStatus]:
    try:
        return require_compatible(CORE_REQUIREMENTS)
    except DependencyContractError as exc:
        raise IngestionError(
            f"Python dependency contract is not satisfied: {exc}; install {CORE_REQUIREMENTS}"
        ) from exc


def _doctor_python_line(status: RequirementStatus, profile: str, *, label: str | None = None) -> str:
    installed = status.installed_version or "unavailable"
    return f"{label or status.name}: {installed} ({profile}; {status.state}; requires {status.requirement})"


DOCTOR_COMMAND_SPECS = (
    ("pdftotext", ("-v",), True),
    ("pdftoppm", ("-v",), True),
    ("pdfinfo", ("-v",), True),
    ("pdffonts", ("-v",), False),
    ("tesseract", ("--version",), False),
)


def doctor_command_rows() -> list[tuple[str, str, bool]]:
    """Probe independent command versions concurrently and retain report order."""

    def probe(spec: tuple[str, tuple[str, ...], bool]) -> str:
        name, arguments, _required = spec
        return command_version(name, list(arguments))

    with ThreadPoolExecutor(max_workers=len(DOCTOR_COMMAND_SPECS)) as executor:
        versions = executor.map(probe, DOCTOR_COMMAND_SPECS)
        return [
            (name, version, required)
            for (name, _arguments, required), version in zip(DOCTOR_COMMAND_SPECS, versions)
        ]


def installed_ocr_languages() -> list[str]:
    listed = run(["tesseract", "--list-langs"], text=True)
    return [line.strip() for line in (listed.stdout + listed.stderr).splitlines() if re.fullmatch(r"\s*[\w/-]+\s*", line)]


def doctor() -> int:
    command_rows = doctor_command_rows()
    required_failure = False
    for name, version, required in command_rows:
        state = "required" if required else "optional"
        print(f"{name}: {version} ({state})")
        if required and version == "unavailable":
            required_failure = True
    if command_path("tesseract"):
        try:
            print(f"OCR languages: {', '.join(installed_ocr_languages())} (choose with --ocr-language)")
        except IngestionError as exc:
            print(f"OCR languages: unknown ({exc})")

    try:
        core_checks = check_manifest(CORE_REQUIREMENTS)
    except DependencyContractError as exc:
        print(f"python requirements: unsupported contract ({exc}) (required)")
        core_checks = []
        required_failure = True
    for status in core_checks:
        print(_doctor_python_line(status, "required"))
        if not status.compatible:
            required_failure = True

    optional_checks: list[tuple[str, RequirementStatus, bool]] = []
    try:
        optional_checks.append(("MarkItDown", markitdown_requirement_status(), bool(command_path("markitdown"))))
    except IngestionError as exc:
        print(f"MarkItDown: unsupported contract ({exc}) (optional; unsupported)")
    try:
        optional_checks.append(("Docling", docling_requirement_status(), bool(docling_executable())))
    except BackendError as exc:
        print(f"Docling: unsupported contract ({exc}) (optional; unsupported)")
    try:
        optional_checks.append(("Mathpix HTTP adapter", mathpix_http_requirement_status(), True))
    except BackendError as exc:
        print(f"Mathpix HTTP adapter: unsupported contract ({exc}) (optional; unsupported)")
    for label, status, command_available in optional_checks:
        if status.compatible and not command_available:
            print(
                f"{label}: {status.installed_version or 'unavailable'} "
                f"(optional; unavailable command; requires {status.requirement})"
            )
        else:
            print(_doctor_python_line(status, "optional", label=label))
    print("network: forbidden by default; Mathpix requires explicit upload and retention authorization")
    if required_failure:
        print(
            "PDF ingestion: ACTION NEEDED — refresh the managed runtime or make "
            "the required Poppler tools available, then run this check again"
        )
    else:
        print("PDF ingestion: READY")
    return 1 if required_failure else 0


def dereference(value: Any) -> Any:
    try:
        return value.get_object()
    except AttributeError:
        return value


def page_ranges(pages: Iterable[int]) -> str:
    ordered = sorted(set(pages))
    ranges: list[str] = []
    if not ordered:
        return ""
    start = previous = ordered[0]
    for page in ordered[1:]:
        if page == previous + 1:
            previous = page
            continue
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = page
    ranges.append(str(start) if start == previous else f"{start}-{previous}")
    return ", ".join(ranges)


def inspect_pdf_safety(pdf: Path) -> list[str]:
    """Inspect document structure without executing actions or opening attachments."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise IngestionError("pypdf is required for non-executing PDF safety inspection") from exc
    try:
        reader = PdfReader(str(pdf), strict=False)
    except Exception as exc:
        raise IngestionError(f"pypdf could not inspect the PDF safely: {exc}") from exc
    if reader.is_encrypted:
        raise IngestionError("encrypted PDFs are not ingested; provide an authorized unencrypted copy")
    warnings: set[str] = set()
    page_action_pages: set[int] = set()
    annotation_action_pages: set[int] = set()
    root = dereference(reader.trailer.get("/Root"))
    if isinstance(root, dict):
        if "/OpenAction" in root:
            warnings.add("non-executing inspection found a document OpenAction; it was not executed")
        if "/AA" in root:
            warnings.add("non-executing inspection found document additional actions; they were not executed")
        if "/AcroForm" in root:
            warnings.add("non-executing inspection found an interactive form; form actions were not executed")
        if "/AF" in root or "/Collection" in root:
            warnings.add("non-executing inspection found associated or portfolio files; attachments were not opened")
        names = dereference(root.get("/Names"))
        if isinstance(names, dict):
            if "/JavaScript" in names:
                warnings.add("non-executing inspection found document JavaScript; it was not executed")
            if "/EmbeddedFiles" in names:
                warnings.add("non-executing inspection found embedded files; attachments were not opened")
    try:
        for page_number, page in enumerate(reader.pages, 1):
            if "/AA" in page:
                page_action_pages.add(page_number)
            annotations = dereference(page.get("/Annots")) or []
            for reference in annotations:
                annotation = dereference(reference)
                if isinstance(annotation, dict) and ("/A" in annotation or "/AA" in annotation):
                    annotation_action_pages.add(page_number)
                    break
    except Exception as exc:
        warnings.add(f"non-executing annotation inspection was bounded: {type(exc).__name__}")
    if page_action_pages:
        warnings.add(
            f"non-executing inspection found page actions on pages {page_ranges(page_action_pages)}; they were not executed"
        )
    if annotation_action_pages:
        warnings.add(
            "non-executing inspection found annotation actions on pages "
            f"{page_ranges(annotation_action_pages)}; they were not executed"
        )
    return sorted(warnings)


def toolchain_for(args: argparse.Namespace) -> dict[str, Any]:
    ocr_available = bool(command_path("tesseract"))
    proposal_version = "unavailable"
    if args.markitdown_proposal:
        status = markitdown_requirement_status()
        if not status.compatible:
            raise IngestionError(incompatibility_message(status, optional=True))
        proposal_version = command_version("markitdown", ["--version"])
        if proposal_version == "unavailable":
            raise IngestionError(
                f"--markitdown-proposal requires the local markitdown command from {MARKITDOWN_REQUIREMENTS}"
            )
    semantic_backends: list[dict[str, str]] = []
    if args.semantic_backend in {"auto", "docling"}:
        try:
            docling_status = docling_requirement_status()
        except BackendError:
            docling_status = None
        if docling_status is not None and docling_status.compatible and docling_executable():
            semantic_backends.append({"name": "docling", "version": docling_runtime_version() or "unavailable"})
    if args.mathpix:
        semantic_backends.append({"name": "mathpix", "version": "v3/pdf"})
    return {
        "primary": {"name": "pdftotext-bbox-layout", "version": command_version("pdftotext", ["-v"])},
        "renderer": {"name": "pdftoppm", "version": command_version("pdftoppm", ["-v"])},
        "table_extractor": ({"name": "pdfplumber", "version": python_package_version("pdfplumber")}
                            if python_package_version("pdfplumber") else None),
        "ocr": ({"name": "tesseract-local", "version": command_version("tesseract", ["--version"])}
                if ocr_available else None),
        "proposal": ({"name": "markitdown", "version": proposal_version}
                     if args.markitdown_proposal else None),
        "semantic_backends": semantic_backends,
    }


def run_markitdown_proposal(pdf: Path) -> str:
    executable = command_path("markitdown")
    if not executable:
        raise IngestionError("--markitdown-proposal requires the local markitdown command")
    result = run([executable, str(pdf)], timeout=900)
    return result.stdout.decode("utf-8", "replace")


def private_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)


def private_write(path: Path, data: bytes) -> None:
    private_mkdir(path.parent)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        raise


def parse_pdfinfo(pdf: Path) -> dict[str, str]:
    result = run(["pdfinfo", str(pdf)], text=True)
    values: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip()
    return values


def pdf_security_preflight(pdf: Path, *, max_pages: int, max_bytes: int) -> tuple[int, bool, list[str]]:
    size = pdf.stat().st_size
    if size > max_bytes:
        raise IngestionError(f"PDF exceeds the configured {max_bytes}-byte limit")
    info = parse_pdfinfo(pdf)
    try:
        pages = int(info["Pages"])
    except (KeyError, ValueError) as exc:
        raise IngestionError("pdfinfo did not return a valid page count") from exc
    if pages < 1 or pages > max_pages:
        raise IngestionError(f"PDF page count {pages} is outside the configured 1..{max_pages} range")
    encrypted = info.get("Encrypted", "no").lower() not in {"no", "false", "none"}
    if encrypted:
        raise IngestionError("encrypted PDFs are not ingested; provide an authorized unencrypted copy")
    warnings: list[str] = []
    for key in ("JavaScript", "Form"):
        value = info.get(key, "none")
        if value.lower() not in {"no", "none", "false"}:
            warnings.append(f"PDF reports {key}={value}; embedded actions are not executed")
    return pages, encrypted, warnings


def renderer_stderr_warnings(value: str | bytes | None) -> list[str]:
    """Preserve distinct successful-renderer diagnostics as bounded warnings."""

    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if not isinstance(value, str):
        return []
    messages = dict.fromkeys(line.strip() for line in value.splitlines() if line.strip())
    return [f"pdftoppm renderer: {message}" for message in messages]


def render_pages(
    pdf: Path,
    destination: Path,
    dpi: int,
    expected_pages: int,
    *,
    warnings: list[str] | None = None,
) -> list[Path]:
    private_mkdir(destination)
    prefix = destination / "raw"
    completed = run(
        ["pdftoppm", "-png", "-r", str(dpi), str(pdf), str(prefix)],
        timeout=max(300, expected_pages * 12),
    )
    if warnings is not None:
        warnings.extend(renderer_stderr_warnings(completed.stderr))
    raw = sorted(destination.glob("raw-*.png"), key=lambda path: int(path.stem.rsplit("-", 1)[1]))
    if len(raw) != expected_pages:
        raise IngestionError(f"renderer produced {len(raw)} pages; PDF declares {expected_pages}")
    rendered: list[Path] = []
    for index, source in enumerate(raw, 1):
        target = destination / f"page-{index:04d}.png"
        source.rename(target)
        target.chmod(0o600)
        rendered.append(target)
    return rendered


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def float_attr(element: ET.Element, name: str) -> float:
    return round(float(element.attrib[name]), 3)


def xml_10_character_allowed(character: str) -> bool:
    codepoint = ord(character)
    return (
        codepoint in {0x09, 0x0A, 0x0D}
        or 0x20 <= codepoint <= 0xD7FF
        or 0xE000 <= codepoint <= 0xFFFD
        or 0x10000 <= codepoint <= 0x10FFFF
    )


def sanitize_poppler_xhtml(raw: bytes) -> tuple[str, dict[str, Any]]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise IngestionError(f"pdftotext bbox output is not UTF-8: {exc}") from exc
    forbidden = [character for character in text if not xml_10_character_allowed(character)]
    sanitized = "".join(character for character in text if xml_10_character_allowed(character))
    return sanitized, {
        "xml_forbidden_control_count": len(forbidden),
        "xml_forbidden_codepoints": sorted({f"U+{ord(character):04X}" for character in forbidden}),
        "raw_xhtml_sha256": sha256_bytes(raw),
        "parser_input_sha256": sha256_bytes(sanitized.encode("utf-8")),
        "action": "removed_xml_forbidden_controls_from_parser_input",
    }


def joined_pieces(words: list[dict[str, Any]]) -> list[str]:
    """The words of a line, with the pieces of a stretched Chinese or Japanese line put together.

    Poppler splits such a line where its characters stand a little apart. A
    wider gap separates the cells of a table or two names, and stays. So do the
    space between two English words in full-width letters, and a narrow gap
    between two numbers.
    """
    def widest(before: str, after: str) -> float:
        if re.search("[Ａ-Ｚａ-ｚ][．，：；？）]?$", before) and re.match("[Ａ-Ｚａ-ｚ]", after):
            return 0.08
        return 0.25 if re.search("[０-９]$", before) and re.match("[０-９]", after) else 0.5

    pieces: list[str] = []
    end: float | None = None
    for word in words:
        text, bbox = word["text"], word["bbox"]
        if not text:
            continue
        if (
            pieces and bbox and end is not None and is_unspaced(pieces[-1][-1]) and is_unspaced(text[0])
            and bbox[0] - end < widest(pieces[-1][-2:], text) * (bbox[3] - bbox[1])
        ):
            pieces[-1] += text
        else:
            pieces.append(text)
        end = bbox[2] if bbox else None
    return pieces


def normalize_line(words: list[str]) -> str:
    text = " ".join(word for word in words if word)
    text = re.sub(r"\s+([,.;:!?%)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    return text.strip()


def page_rotations(pdf: Path, page_count: int) -> dict[int, int]:
    """Return each page's /Rotate value (0, 90, 180 or 270) as Poppler reports it."""
    if page_count < 1:
        return {}
    result = run(["pdfinfo", "-f", "1", "-l", str(page_count), str(pdf)], text=True)
    rotations: dict[int, int] = {}
    for line in result.stdout.splitlines():
        match = re.match(r"\s*Page\s+(\d+)\s+rot:\s*(-?\d+)", line)
        if match:
            rotations[int(match.group(1))] = int(match.group(2)) % 360
    return rotations


def clamp_bbox(bbox: list[float], width: float, height: float) -> list[float] | None:
    """Clip a box to the page; None when nothing of it lies on the page."""
    x0, y0, x1, y1 = bbox
    clipped = [
        round(min(max(x0, 0.0), width), 3), round(min(max(y0, 0.0), height), 3),
        round(min(max(x1, 0.0), width), 3), round(min(max(y1, 0.0), height), 3),
    ]
    if clipped[0] >= clipped[2] or clipped[1] >= clipped[3]:
        return None
    return clipped


def short_excerpt(text: str, limit: int = 40) -> str:
    value = " ".join(text.split())
    return value if len(value) <= limit else value[: limit - 3].rstrip() + "..."


def damaged_glyph(char: str) -> bool:
    """Whether a native character carries no readable meaning.

    U+F8E5 to U+F8FE are the pieces of tall brackets and braces. They are
    drawn correctly and say nothing about the rest of the page.
    """
    if char == "\ufffd":
        return True
    category = unicodedata.category(char)
    if category == "Co":
        return not 0xF8E5 <= ord(char) <= 0xF8FE
    return category == "Cc" and char not in "\n\t\r"


# Character positions of the TeX math-italic and math-symbol fonts that older
# PDFs expose as bare control codes, and of the Symbol font used by Word.
_TEX_MATH_ITALIC = dict(zip(
    [*range(0x00, 0x09), *range(0x0B, 0x0D), *range(0x0E, 0x20)],
    "ΓΔΘΛΞΠΣΥΦ" "αβ" "δεζηθικλμνξπρστυφχ",
))
_TEX_MATH_SYMBOLS = dict(zip(
    [*range(0x00, 0x09), *range(0x0E, 0x20)],
    "−·×∗÷⋄±∓⊕" "◦•≍≡⊆⊇≤≥⪯⪰∼≈⊂⊃≪≫≺≻",
))
_SYMBOL_FONT = {
    **dict(zip(range(0xF041, 0xF05B), "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ")),
    **dict(zip(range(0xF061, 0xF07B), "αβχδεφγηιϕκλμνοπθρστυϖωξψζ")),
    **{0xF000 + ord(char): char for char in "!%()+,./0123456789:;<=>?[]_{|}"},
    0xF020: "space", 0xF02A: "∗", 0xF02D: "−",
    0xF0A3: "≤", 0xF0A5: "∞", 0xF0B1: "±", 0xF0B3: "≥", 0xF0B4: "×", 0xF0B6: "∂",
    0xF0B7: "•", 0xF0B9: "≠", 0xF0BB: "≈", 0xF0CE: "∈", 0xF0E5: "∑", 0xF0F2: "∫",
}
# The equation font of the Hangul word processor, in which most Korean papers set their formulas.
_HANGUL_EQUATION_FONT = {
    **dict(zip(range(0xE000, 0xE01A), "ABCDEFGHIJKLMNOPQRSTUVWXYZ")),
    **dict(zip(range(0xE034, 0xE03E), "1234567890")),
    **dict(zip(range(0xE043, 0xE04E), "*()−=+[]{}|")),
    **dict(zip(range(0xE052, 0xE057), ",./<>")),
    **dict(zip(range(0xE085, 0xE09D), "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ")),
    **dict(zip(range(0xE09D, 0xE0B5), "αβγδεζηθικλμνξοπρστυφχψω")),
    **dict(zip(range(0xE0E5, 0xE0FF), "abcdefghijklmnopqrstuvwxyz")),
    0xE04F: ":", 0xE05C: "√", 0xE063: "wide hat", 0xE067: "∑", 0xE10E: "ε",
    **dict.fromkeys(range(0xE07C, 0xE082), LARGE_BRACKET),
}


# Names that TeX fonts use and the standard glyph list does not know.
_TEX_GLYPH_NAMES = {
    "epsilon1": "ε", "rho1": "ρ", "pi1": "ϖ", "lscript": "ℓ", "prime": "′", "latticetop": "⊤", "owner": "∋",
    "lessmuch": "≪", "greatermuch": "≫", "follows": "≻", "precedesequal": "⪯", "followsequal": "⪰",
    "similarequal": "≃", "equivasymptotic": "≍", "diamondmath": "⋄", "mapsto": "↦", "bardbl": "‖",
    "angbracketleft": "⟨", "angbracketright": "⟩", "floorleft": "⌊", "floorright": "⌋",
    "ceilingleft": "⌈", "ceilingright": "⌉", "summation": "∑", "product": "∏", "integral": "∫",
    "negationslash": "negating slash as in ≠",
}


def named_glyph(name: str) -> str | None:
    """The symbol a font's own glyph name stands for, or None when it says nothing."""
    from pdfminer.glyphlist import glyphname2unicode

    if re.match(
        r"(?:(?:paren|bracket|brace|floor|ceiling|angbracket)(?:left|right)|slash|backslash)(?:big|tp|bt|ex|mid)"
        r"|brace(?:left|right)?(?:mid|ex|htip)|vextend|arrowvertex", name, re.IGNORECASE,
    ):
        return LARGE_BRACKET
    if re.match(r"radical(?:big|bt|tp|vertex)", name, re.IGNORECASE):
        return "√"
    if re.match(r"(?:hat|tilde)wide", name):
        return "wide hat" if name.startswith("hat") else "wide tilde"
    base = re.sub(r"(?:display|text)$", "", name)
    symbol = _TEX_GLYPH_NAMES.get(base) or glyphname2unicode.get(base)
    return symbol if symbol and not any(damaged_glyph(char) for char in symbol) else None


def font_glyph_names(resources: Any, found: dict[str, dict[int, str] | None], depth: int = 0) -> None:
    """Collect the glyph names each font assigns to its codes, by font name.

    Acrobat Distiller and Ghostscript renumber the glyphs of an embedded font,
    so its name alone does not say what a code draws. An empty mapping means
    that a Type 1 font keeps its own numbering, None that the page does not
    settle the question.
    """
    resources = resources.get_object() if resources is not None else {}
    for font in (resources.get("/Font") or {}).get_object().values() if resources.get("/Font") else ():
        font = font.get_object()
        name = str(font.get("/BaseFont", "")).lstrip("/")
        encoding = font.get("/Encoding")
        encoding = encoding.get_object() if encoding is not None else None
        names: dict[int, str] | None = {} if font.get("/Subtype") == "/Type1" else None
        if isinstance(encoding, dict) and "/Differences" in encoding:
            names, code = {}, 0
            for item in encoding["/Differences"].get_object():
                item = item.get_object()
                if isinstance(item, str):
                    names[code] = str(item).lstrip("/")
                    code += 1
                else:
                    code = int(item)
        found[name] = names if name not in found or found[name] == names else None
    if depth < 5 and resources.get("/XObject"):
        for item in resources["/XObject"].get_object().values():
            item = item.get_object()
            if item.get("/Subtype") == "/Form" and item.get("/Resources") is not None:
                font_glyph_names(item["/Resources"], found, depth + 1)


def likely_glyph(char: str, font: str | None, names: dict[int, str] | None = None) -> str | None:
    """Name the symbol a known math font draws at this code, or return None.

    ``names`` holds the glyph names the PDF gives for a renumbered font. They
    replace the font's usual numbering altogether.
    """
    if not font:
        return None
    if names:
        return named_glyph(names[ord(char)]) if ord(char) in names else None
    name = font.rsplit("+", 1)[-1].casefold()
    if re.search(r"cmex|mathextension|(?:tx|px)ex", name):
        return LARGE_BRACKET if ord(char) < 0x20 else None
    if re.search(r"cmmi|mathitalic|(?:tx|px)mi", name):
        return _TEX_MATH_ITALIC.get(ord(char))
    if re.search(r"cmsy|cmbsy|mathsymbols|(?:tx|px)sy", name):
        return _TEX_MATH_SYMBOLS.get(ord(char))
    if name.startswith("symbol"):
        return _SYMBOL_FONT.get(ord(char))
    if name in {"hyhwpeq", "hancomeqn"}:
        return _HANGUL_EQUATION_FONT.get(ord(char))
    if re.match(r"(?:e-[a-z]+|o3)-pk", name):  # Founder, in Chinese journals.
        return {0xE010: ".", 0xE011: "-", 0xE012: "*"}.get(ord(char))
    return None


def glyph_fonts(pdf: Path, glyphs: list[dict[str, Any]]) -> None:
    """Fill ``likely`` for unreadable glyphs whose font identifies them."""
    located = [row for row in glyphs if row["bbox"] is not None]
    if not located:
        return
    try:
        import pdfplumber
        from pypdf import PdfReader

        reader = PdfReader(str(pdf), strict=False)
        with pdfplumber.open(pdf) as document:
            by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
            for row in located:
                by_page[row["page"]].append(row)
            for page_number, rows in by_page.items():
                page = document.pages[page_number - 1]
                characters = [
                    {**char, "bbox": from_page_corner(page, (char["x0"], char["top"], char["x1"], char["bottom"]))}
                    for char in page.chars
                    if char["text"].startswith("(cid:") or any(damaged_glyph(value) for value in char["text"])
                ]
                names: dict[str, dict[int, str] | None] = {}
                font_glyph_names(reader.pages[page_number - 1].get("/Resources"), names)
                for row in rows:
                    x0, y0, x1, y1 = row["bbox"]
                    fonts = {
                        char["fontname"] for char in characters
                        if char["text"] in {row["char"], f"(cid:{ord(row['char'])})"}
                        and x0 - 1 <= (char["bbox"][0] + char["bbox"][2]) / 2 <= x1 + 1
                        and char["bbox"][1] < y1 and char["bbox"][3] > y0
                    }
                    font = fonts.pop() if len(fonts) == 1 else None
                    # A code in the private-use area comes from the character
                    # map, not from the numbering of the font.
                    if font is not None and unicodedata.category(row["char"]) == "Co":
                        row["likely"] = likely_glyph(row["char"], font)
                    elif font is not None and names.get(font) is not None:
                        row["likely"] = likely_glyph(row["char"], font, names[font])
    except Exception:
        # The font only adds a hint. The removal itself stays recorded.
        return


def original_word_texts(raw: bytes) -> dict[int, str]:
    """Map the ordinal of each word that lost characters to its original text."""
    return {
        ordinal: html.unescape(match.group(1))
        for ordinal, match in enumerate(re.finditer(
            r"<word\b[^>]*>(.*?)</word>", typeset_signs(raw.decode("utf-8")), re.DOTALL,
        ))
        if any(not xml_10_character_allowed(character) for character in match.group(1))
    }


def whole_lines(lines: list[list[dict[str, Any]]]) -> list[list[dict[str, Any]]]:
    """Put the parts of a Chinese or Japanese line together again.

    The boxes of narrow full-width digits overlap. Poppler ends its line there,
    and may return the second part before the first.
    """
    def follows(before: dict[str, Any], after: dict[str, Any]) -> bool:
        if not (before["text"] and after["text"] and before["bbox"] and after["bbox"]):
            return False
        height = before["bbox"][3] - before["bbox"][1]
        return (
            is_unspaced(before["text"][-1]) and is_unspaced(after["text"][0])
            and abs(after["bbox"][1] - before["bbox"][1]) < 0.3 * height
            and -height < after["bbox"][0] - before["bbox"][2] < 0.3 * height
        )

    whole: list[list[dict[str, Any]]] = []
    first: list[int] = []
    for index, line in sorted(enumerate(lines), key=lambda row: row[1][0]["bbox"][0] if row[1] and row[1][0]["bbox"] else 0):
        start = next((row for row, words in enumerate(whole) if line and words and follows(words[-1], line[0])), None)
        if start is None:
            whole.append(list(line))
            first.append(index)
        else:
            whole[start].extend(line)
            first[start] = min(first[start], index)
    return [line for _, line in sorted(zip(first, whole), key=lambda row: row[0])]


# InDesign writes this mark, which prints nothing, where the lines below are to be indented.
INDENT_MARK = "\u200c\x07"


def read_page_layout(page: ET.Element, ordinals: dict[int, int], originals: dict[int, str]) -> list[dict[str, Any]]:
    """Read Poppler's blocks, lines and words, keeping each word's position."""
    blocks: list[dict[str, Any]] = []
    for element in page.iter():
        if local_name(element.tag) != "block":
            continue
        lines: list[list[dict[str, Any]]] = []
        for line in element:
            if local_name(line.tag) != "line":
                continue
            words = []
            for word in line:
                if local_name(word.tag) != "word":
                    continue
                text = word.text or ""
                original = originals.get(ordinals[id(word)], text)
                if INDENT_MARK in original:
                    original = original.replace(INDENT_MARK, "")
                    text = "".join(char for char in original if xml_10_character_allowed(char))
                words.append({
                    "text": text,
                    "original": original,
                    "bbox": [float_attr(word, name) for name in ("xMin", "yMin", "xMax", "yMax")]
                    if "xMin" in word.attrib else None,
                })
            lines.append(words)
        blocks.append({
            "bbox": [float_attr(element, name) for name in ("xMin", "yMin", "xMax", "yMax")],
            "lines": whole_lines(lines),
        })
    return blocks


def margin_line_numbers(layout: list[list[dict[str, Any]]]) -> list[list[dict[str, Any]]]:
    """Find the words that are margin line numbers, page by page.

    Line-numbered manuscripts print a column of numbers beside the text. The
    test is geometric: the numbers stand outside the prose, line up with each
    other, rise by a constant step, and mostly stand beside a line of prose, so
    the years or deciles in the first column of a wide table are not taken for
    line numbers. It must hold on a good share of the pages.
    """
    found: list[list[dict[str, Any]]] = [[] for _ in layout]
    prose: list[list[tuple[float, float, float, float]]] = []
    digits: list[list[dict[str, Any]]] = []
    for blocks in layout:
        lines = [
            [word for word in line if word["bbox"] is not None and word["text"].strip()]
            for block in blocks for line in block["lines"]
        ]
        digits.append([
            word for line in lines for word in line if re.fullmatch(r"\d{1,5}", word["text"].strip())
        ])
        extents = []
        for line in lines:
            words = [word for word in line if not re.fullmatch(r"\d{1,5}", word["text"].strip())]
            if (
                sum(1 for word in words if re.search(r"[A-Za-z]{2,}", word["text"])) >= 4
                or sum(east_asian_letters(word["text"]) for word in words) >= 10
            ):
                extents.append((
                    words[0]["bbox"][0], words[-1]["bbox"][2],
                    min(word["bbox"][1] for word in words), max(word["bbox"][3] for word in words),
                ))
        prose.append(extents)
    everywhere = [extent for extents in prose for extent in extents]
    if not everywhere:
        return found

    def column(page: int, side: str) -> list[dict[str, Any]]:
        extents = prose[page] if len(prose[page]) >= 5 else everywhere
        if side == "left":
            edge = sorted(extent[0] for extent in extents)[len(extents) // 10]
            rows = [word for word in digits[page] if word["bbox"][2] <= edge - 2]
        else:
            edge = sorted((extent[1] for extent in extents), reverse=True)[len(extents) // 10]
            rows = [word for word in digits[page] if word["bbox"][0] >= edge + 2]
        # Numbers may line up on either edge, so 9 and 10 share only one of them.
        aligned: list[dict[str, Any]] = []
        for index in (2, 0):
            if rows:
                middle = sorted(word["bbox"][index] for word in rows)[len(rows) // 2]
                aligned = max(
                    aligned, [word for word in rows if abs(word["bbox"][index] - middle) <= 3], key=len,
                )
        if len(aligned) < 0.8 * len(rows):
            return []
        return sorted(aligned, key=lambda word: word["bbox"][1])

    def steps(rows: list[dict[str, Any]]) -> list[int]:
        values = [int(word["text"]) for word in rows]
        return [after - before for before, after in zip(values, values[1:])]

    def beside_prose(page: int, rows: list[dict[str, Any]]) -> int:
        middles = [(word["bbox"][1] + word["bbox"][3]) / 2 for word in rows]
        return sum(1 for middle in middles if any(top <= middle <= bottom for _, _, top, bottom in prose[page]))

    for side in ("left", "right"):
        columns = [column(page, side) for page in range(len(layout))]
        strong = []
        for page, rows in enumerate(columns):
            changes = steps(rows)
            if len(rows) < 3:
                continue
            step, count = Counter(changes).most_common(1)[0]
            # Some manuscripts number only every fifth or tenth line.
            if len(rows) < 5 and step not in {5, 10}:
                continue
            span = [word["bbox"][1] for word in rows]
            if (
                step > 0 and count >= 0.8 * len(changes) and span[-1] - span[0] >= 100
                and beside_prose(page, rows) >= 0.5 * len(rows)
            ):
                strong.append(page)
        text_pages = sum(1 for extents in prose if len(extents) >= 5)
        if not strong or len(strong) < 0.3 * text_pages:
            continue
        usual = [
            sorted(edges)[len(edges) // 2]
            for index in (0, 2)
            for edges in [[word["bbox"][index] for page in strong for word in columns[page]]]
        ]
        for page, rows in enumerate(columns):
            if page in strong or (
                rows and all(change > 0 for change in steps(rows))
                and all(min(abs(word["bbox"][0] - usual[0]), abs(word["bbox"][2] - usual[1])) <= 3 for word in rows)
            ):
                found[page].extend(rows)
    return found


def word_box(words: list[dict[str, Any]]) -> list[float]:
    x0, y0, x1, y1 = zip(*(word["bbox"] for word in words))
    return [min(x0), min(y0), max(x1), max(y1)]


def apart(before: dict[str, Any], after: dict[str, Any]) -> bool:
    """Whether the gap between two words separates two columns or two cells.

    Chinese characters touch, and only a full-width mark can hang into the gap between two columns.
    """
    ends = before["text"][-1:], after["text"][:1]
    if any(is_unspaced(end) and not is_unspaced_letter(end) for end in ends):
        limit = 3
    else:
        limit = 4 if is_unspaced(ends[0]) else 8
    return after["bbox"][0] - before["bbox"][2] >= limit


def prose_boxes(line: list[dict[str, Any]]) -> list[list[float]]:
    """Where a line holds text: the whole line, a part of it in one column, or nothing in a row of numbers."""
    pieces = [line[:1]]
    for before, word in zip(line, line[1:]):
        if apart(before, word):
            pieces.append([word])
        else:
            pieces[-1].append(word)
    texts = ["".join(word["text"] for word in piece) for piece in pieces]
    return [
        word_box(piece) for piece, text in zip(pieces, texts)
        if sum(map(str.isalpha, text)) + east_asian_letters(text) >= 25
    ]


def halves(line: list[dict[str, Any]], gutter: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """The words left and right of the gutter, or None when the line crosses it."""
    left = [word for word in line if word["bbox"][2] <= gutter + 5]
    right = [word for word in line if word["bbox"][2] > gutter + 5]
    if right and (right[0]["bbox"][0] < gutter - 5 or (left and not apart(left[-1], right[0]))):
        return None
    return left, right


def overlong(line: list[dict[str, Any]], gutter: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """The halves for a line of one column that runs a little into the other one, or None for any other line."""
    before, after = gutter - line[0]["bbox"][0], line[-1]["bbox"][2] - gutter
    if after <= 30 and before > 3 * after:
        return line, []
    if before <= 30 and after > 3 * before:
        return [], line
    return None


def page_gutter(prose: list[list[float]]) -> float | None:
    """The middle between two columns of prose, or None when the page has one column."""
    few = len(prose) // 10
    middle = (sorted(box[0] for box in prose)[few] + sorted(box[2] for box in prose)[-1 - few]) / 2
    # The numbers of a reference list can stand left of most lines, so look at the gap itself.
    ends = sorted(box[2] for box in prose if box[2] <= middle + 30)
    starts = [box[0] for box in prose if box[0] >= middle - 30]
    if not ends or not starts:
        return None
    gutter = (ends[-1 - len(ends) // 10] + min(starts)) / 2
    left = sum(1 for box in prose if box[2] <= gutter + 5)
    right = sum(1 for box in prose if box[0] >= gutter - 5)
    return gutter if min(left, right) >= 6 and left + right >= 0.7 * len(prose) else None


def printed_order(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Top to bottom, and left to right within a printed row, such as an equation and its number."""
    rows: list[list[dict[str, Any]]] = []
    for block in sorted(blocks, key=lambda block: block["bbox"][1]):
        if rows and (block["bbox"][1] + block["bbox"][3]) / 2 <= rows[-1][0]["bbox"][3]:
            rows[-1].append(block)
        else:
            rows.append([block])
    return [block for row in rows for block in sorted(row, key=lambda block: block["bbox"][0])]


def paragraphs_alternate(boxes: list[list[float]], gutter: float) -> bool:
    """Whether Poppler goes back to the left column at a line above the end of what it read in the right one.

    Below a wide figure, it goes back to a line below that end. One or two lines
    are the names of authors, or the cells of a table.
    """
    runs = [list(run) for _, run in groupby(boxes, lambda box: box[0] >= gutter - 5)]
    return any(
        before[0][0] >= gutter - 5 and min(len(before), len(after)) >= 3
        and after[0][1] < max(box[3] for box in before) - (before[-1][3] - before[-1][1])
        for before, after in zip(runs, runs[1:])
    )


def read_by_column(
    blocks: list[dict[str, Any]], lines: dict[int, list[list[dict[str, Any]]]], gutter: float,
) -> tuple[list[dict[str, Any]], bool]:
    """Put the left column of a page before the right one, and say whether lines may still be out of order.

    Lines across both columns, such as a title, divide the page. Between two of
    them the blocks move only if Poppler jumps between the columns and full
    lines of prose stand in both. What stands above or below the caption of a
    table across both columns stays as it is, because the rows of a table
    belong together. A note ends the table. In an East Asian paper the caption
    stands above the table, so the lines above it are text.
    """
    prose = [box for block in blocks for line in lines[id(block)] for box in prose_boxes(line)]
    margin = min(box[0] for box in prose)
    width = gutter - margin
    printed = [line for block in blocks for line in lines[id(block)]]
    boxes = [word_box(line) for line in printed]
    wide: list[tuple[float, float, str]] = []
    for line, (x0, y0, x1, y1) in zip(printed, boxes):
        words = normalize_line(joined_pieces(line))
        across = halves(line, gutter) is None
        kind = ""
        caption = caption_candidate_kind(words)
        if caption:
            kind = caption.removeprefix("caption_")
        elif not across and (object_note({"raw_text": words}) or re.match(r"\*+\s*p\s*<", one_width(words))):
            kind = "note"
        if kind and not across:
            # On the left, both belong to a wide table or figure when nothing stands to their right.
            # The rows of the table can start close below its caption, and end closer above its note.
            below = 0 if kind == "note" else (y1 - y0) / 2
            above = below
            if kind != "note" and (kind == "figure" or x0 >= margin + 5):
                # Where the right column has ended, an exhibit below the left one belongs to that column.
                # A narrow one can stand between two widely spaced lines of the right column.
                across = any(box[0] >= gutter - 5 and box[1] > y1 for box in boxes)
                above = 1.2 * (y1 - y0)
                if kind == "figure":
                    # Beside a narrow figure, the text of the right column goes on.
                    end = max((box[3] for box in prose if box[0] < gutter - 5 and box[3] <= y0), default=0.0)
                    across = across and sum(box[0] >= gutter - 5 and end < box[1] < y0 for box in prose) < 3
            else:
                across = x0 < margin + 5
            across = across and x1 < gutter and not any(
                box[2] > gutter + 5 and box[1] < y1 + below and box[3] > y0 - above for box in boxes
            )
        elif kind == "figure":
            across = x0 < gutter - 30 and x1 > gutter + 30
        if across and (kind or (x0 < gutter - 30 and x1 > gutter + 30)):
            wide.append((y0, y1, kind))
    wide.sort()
    # Without the caption of a wide table or figure above it, a short note belongs to its column.
    limits = [
        (top, bottom, kind == "table") for (_, _, before), (top, bottom, kind) in zip([(0.0, 0.0, ""), *wide], wide)
        if kind != "note" or before in {"table", "figure"}
    ]
    east_asian = mostly_east_asian("".join(word["text"] for line in printed for word in line))
    unclear = False
    ordered = list(blocks)
    for (_, top, above), (bottom, _, below) in zip([(0.0, 0.0, False), *limits], [*limits, (math.inf, 0.0, False)]):
        def between(box: list[float], top: float = top, bottom: float = bottom) -> bool:
            return top <= (box[1] + box[3]) / 2 <= bottom

        # For each line of prose in Poppler's order: its column, and whether it fills it.
        text = [(box[0] >= gutter - 5, box[2] - box[0] >= 0.8 * width) for box in prose if between(box)]
        jumps = sum(1 for before, after in zip(text, text[1:]) if before[0] != after[0])
        paragraphs = paragraphs_alternate([box for box in prose if between(box)], gutter)
        # Of a few lines beside a table or figure, a third is enough.
        if not paragraphs and jumps < min(6, max(2, 0.3 * len(text))):
            continue
        filled = [[full for right, full in text if right == side] for side in (False, True)]
        if (
            above or (below and not east_asian) or (jumps < 0.3 * len(text) and not paragraphs)
            or any(sum(column) < max(min(4, len(column) - 1), 0.6 * len(column) - 1) for column in filled)
        ):
            unclear = True
            continue
        # Names side by side under a title stand well above the text and belong together.
        start = min(box[1] for box in prose if between(box)) - 25 if top else 0.0
        inside = {
            id(block): [halves(line, gutter) or overlong(line, gutter) for line in lines[id(block)]]
            for block in ordered if id(block) in lines and between(block["bbox"], start)
        }
        if any(None in parts and len({
            box[0] >= gutter - 5 for line in lines[block] for box in prose_boxes(line) if box[2] - box[0] >= 0.8 * width
        }) == 2 for block, parts in inside.items()):
            # One block holds lines of both columns and a line across them, so its place is not known.
            unclear = True
            continue
        columns: tuple[list[dict[str, Any]], list[dict[str, Any]]] = ([], [])
        others: list[dict[str, Any]] = []
        place = -1
        for block in ordered:
            parts = inside.get(id(block), [])
            if not parts or None in parts:
                others.append(block)
                # A block with both columns and a line across them stays in one piece.
                unclear = unclear or any(part and all(part) for part in parts)
                continue
            place = len(others) if place < 0 else place
            for side, column in enumerate(columns):
                kept = [part[side] for part in parts if part and part[side]]
                if kept:
                    column.append({"bbox": word_box([word for line in kept for word in line]), "lines": kept})
        if place >= 0:
            ordered = [*others[:place], *printed_order(columns[0]), *printed_order(columns[1]), *others[place:]]
    return ordered, unclear


def two_column_order(
    layout: list[list[dict[str, Any]]], line_numbers: list[list[dict[str, Any]]],
) -> tuple[list[list[dict[str, Any]]], list[bool]]:
    """Read a two-column paper one column at a time.

    When its lines are widely spaced, Poppler returns each line as a block,
    jumps between the columns, and sometimes joins the two in one line. A paper
    in one column stays as it is, because there two columns of text are a table.
    """
    pages = []
    for blocks, numbers in zip(layout, line_numbers):
        skip = {id(word) for word in numbers}
        pages.append({id(block): [
            words for line in block["lines"] if (words := sorted(
                (word for word in line if word["bbox"] and id(word) not in skip), key=lambda word: word["bbox"][0],
            ))
        ] for block in blocks})
    prose = [[box for lines in page.values() for line in lines for box in prose_boxes(line)] for page in pages]
    gutters = [page_gutter(boxes) if len(boxes) >= 12 else None for boxes in prose]
    unclear = [False] * len(layout)
    if 2 * sum(gutter is not None for gutter in gutters) < max(1, sum(len(boxes) >= 12 for boxes in prose)):
        return layout, unclear
    ordered = list(layout)
    known = [page for page, gutter in enumerate(gutters) if gutter is not None]
    for page, gutter in enumerate(gutters):
        if gutter is None and prose[page]:
            # A page with little text has its columns where the other left or right pages have them.
            gutter = gutters[min(known, key=lambda other: ((other - page) % 2, abs(other - page)))]
        if gutter is not None:
            ordered[page], unclear[page] = read_by_column(layout[page], pages[page], gutter)
    return ordered, unclear


# "2", "2.1", "II.", "(一)", "第1章" or "表 1", printed apart from the title that follows.
DETACHED_LABEL = re.compile(
    rf"(?:[1-9]\d?(?:\.\d{{1,2}})*|[IVX]{{1,4}}|[Ⅰ-Ⅻ]|{NUMBER_WORD}|{FORMAL_NUMBER_WORD}|\({NUMBER_WORD}\)"
    r"|[第제]\s*\d+\s*[章节節장절])[.、]?"
    rf"|(?P<exhibit>[<\[]?\s*(?:[表图圖図]|표|그림)\s*{EXHIBIT_NUMBER}(?:\s*\([a-z]\))?\s*[>\]]?[.:]?"
    rf"|(?i:[<\[]\s*(?:table|figure)\s*{EXHIBIT_NUMBER}\s*[>\]]))"
)


def join_labels(blocks: list[dict[str, Any]], skip: set[int]) -> list[dict[str, Any]]:
    """Put the number of a heading or caption back before its Chinese, Japanese, or Korean title.

    Poppler returns the two as separate blocks when the gap between them is
    wide. The first cells of a table row, which has more cells, are left alone.
    Some journals print the number of a table at the left margin and center the
    title, in Korean journals often an English one, in the line or the rest of it.
    A widely spaced "结 论" is two blocks as well.
    """
    def text(block: dict[str, Any]) -> str:
        return one_width("".join(
            normalize_line(joined_pieces([word for word in line if id(word) not in skip])) for line in block["lines"]
        ))

    # The box of a block can be much taller than its words.
    boxes = {
        id(block): word_box(words) if (words := [word for line in block["lines"] for word in line if word["bbox"]])
        else block["bbox"] for block in blocks
    }
    margin = max((box[2] for box in boxes.values()), default=0.0)

    def right_of(label: dict[str, Any]) -> list[dict[str, Any]]:
        _, top, x1, bottom = boxes[id(label)]
        row = [
            block for block in blocks for x0, y0, _, y1 in [boxes[id(block)]]
            if x0 >= x1 and min(bottom, y1) - max(top, y0) >= 0.5 * min(bottom - top, y1 - y0)
        ]
        return sorted(row, key=lambda block: boxes[id(block)][0])

    titles: dict[int, dict[str, Any]] = {}
    for label in blocks:
        if len(label["lines"]) != 1 or not (row := right_of(label)):
            continue
        title, *others = row
        number, words = text(label), text(title)
        box, (x0, y0, x1, y1) = boxes[id(title)], boxes[id(label)]
        match = DETACHED_LABEL.fullmatch(number)
        if match:
            fits = (number[0] in "<[" or east_asian_letters(words) >= 2) and columns(words) <= 80 and "。" not in words
        else:
            name = number[-1:] + words
            fits = len(name) == 2 and east_asian_heading(name) and east_asian_heading(number + words)
        centered = match and match["exhibit"] and any(
            abs(box[0] + box[2] - left - margin) <= 2 * (y1 - y0) for left in (x0, x1)
        )
        if (
            fits and len(title["lines"]) <= 2 and abs(box[1] - y0) < y1 - y0
            and (centered or box[0] - x1 <= 3 * (y1 - y0))
            # Not the cells of a table. The number of an equation in the other column is not one either.
            and all(columns(text(other)) >= 20 or re.fullmatch(r"\(\d{1,3}\)", text(other)) for other in others)
        ):
            titles[id(label)] = title
    taken = {id(title) for title in titles.values()}
    return [
        block if id(block) not in titles else {
            "bbox": [*map(min, block["bbox"][:2], titles[id(block)]["bbox"][:2]),
                     *map(max, block["bbox"][2:], titles[id(block)]["bbox"][2:])],
            "lines": [[*block["lines"][0], *titles[id(block)]["lines"][0]], *titles[id(block)]["lines"][1:]],
        }
        for block in blocks if id(block) not in taken
    ]


def marked_line(words: list[dict[str, Any]]) -> str:
    """The line as printed, with a visible box where a glyph is unreadable."""
    return normalize_line([
        "".join(
            GLYPH_PLACEHOLDER if not xml_10_character_allowed(char) or damaged_glyph(char) else char
            for char in word["original"]
        )
        for word in words
    ])


def parse_bbox_layout(
    pdf: Path, destination: Path, source_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    bbox_path = destination / "layout.xhtml"
    run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(pdf), str(bbox_path)])
    try:
        raw = bbox_path.read_bytes()
        sanitized, repairs = sanitize_poppler_xhtml(raw)
        root = ET.fromstring(typeset_signs(sanitized))
    except OSError as exc:
        raise IngestionError(f"cannot read pdftotext bbox output: {exc}") from exc
    except ET.ParseError as exc:
        raise IngestionError(f"cannot parse pdftotext bbox output: {exc}") from exc
    originals = original_word_texts(raw) if repairs["xml_forbidden_control_count"] else {}
    ordinals = {
        id(word): ordinal
        for ordinal, word in enumerate(node for node in root.iter() if local_name(node.tag) == "word")
    }
    pages: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    glyphs: list[dict[str, Any]] = []
    block_number = 0
    page_nodes = [node for node in root.iter() if local_name(node.tag) == "page"]
    rotations = page_rotations(pdf, len(page_nodes))
    layout = [read_page_layout(page, ordinals, originals) for page in page_nodes]
    line_numbers = margin_line_numbers(layout)
    layout = [
        join_labels(blocks, {id(word) for word in numbers}) for blocks, numbers in zip(layout, line_numbers)
    ]
    layout, unclear_order = two_column_order(layout, line_numbers)
    for page_number, page in enumerate(page_nodes, 1):
        width = float_attr(page, "width")
        height = float_attr(page, "height")
        rotation = rotations.get(page_number, 0)
        layout_warnings: list[str] = []
        if rotation in {90, 270}:
            # pdftotext reports the unrotated media box but places words in the
            # displayed (rotated) frame, which is also what pdftoppm renders.
            width, height = height, width
            layout_warnings.append(
                f"page is rotated {rotation} degrees (landscape); coordinates and the render use the displayed orientation"
            )
        elif rotation == 180:
            layout_warnings.append("page is rotated 180 degrees; coordinates and the render use the displayed orientation")
        if unclear_order[page_number - 1]:
            layout_warnings.append(
                "lines of the two columns, or of a table across both, may be out of order in the text of this page; "
                "read it from the page render"
            )
        overflow_blocks: list[str] = []
        offpage_blocks: list[str] = []
        unreadable: list[dict[str, Any]] = []
        numbers = line_numbers[page_number - 1]
        number_ids = {id(word) for word in numbers}
        pages.append({
            "page": page_number, "width": width, "height": height, "layout_warnings": layout_warnings,
            "unreadable_glyphs": unreadable,
            "margin_line_numbers": [
                {"number": int(word["text"]), "y0": word["bbox"][1], "y1": word["bbox"][3]} for word in numbers
            ],
        })
        for element in layout[page_number - 1]:
            lines: list[str] = []
            kept: list[dict[str, Any]] = []
            damaged_rows: list[dict[str, Any]] = []
            for line in element["lines"]:
                words = [word for word in line if id(word) not in number_ids]
                kept.extend(words)
                value = normalize_line(joined_pieces(words))
                if value:
                    lines.append(value)
                found = [
                    {"page": page_number, "char": char, "bbox": word["bbox"], "likely": None}
                    for word in words for char in word["original"]
                    if not xml_10_character_allowed(char) or damaged_glyph(char)
                ]
                if found:
                    glyphs.extend(found)
                    damaged_rows.append({
                        "block_id": None, "text": marked_line(words), "glyphs": found, "ocr_text": None,
                    })
            unreadable.extend(damaged_rows)
            text = "\n".join(lines).strip()
            if not text:
                continue
            raw_bbox = element["bbox"]
            boxes = [word["bbox"] for word in kept if word["bbox"] is not None]
            if boxes and len(kept) < sum(len(line) for line in element["lines"]):
                raw_bbox = [
                    min(box[0] for box in boxes), min(box[1] for box in boxes),
                    max(box[2] for box in boxes), max(box[3] for box in boxes),
                ]
            bbox = clamp_bbox(raw_bbox, width, height)
            if bbox is None:
                offpage_blocks.append(short_excerpt(text))
                continue
            if bbox != raw_bbox and not watermark(text, raw_bbox):
                overflow_blocks.append(short_excerpt(text))
            block_number += 1
            block_id = source_block_id(source_id, block_number)
            for row in damaged_rows:
                row["block_id"] = block_id
            blocks.append({
                "id": block_id,
                "page": page_number,
                "bbox": bbox,
                "raw_text": text,
                "page_width": width,
                "page_height": height,
            })
        if overflow_blocks:
            layout_warnings.append(
                f"{len(overflow_blocks)} text block(s) extend past the page edge and were clipped to the page box "
                "(for example an overfull table or equation); the exhibit is likely cut off in the PDF itself, so check "
                "the render and treat it as a layout defect: " + "; ".join(f"'{item}'" for item in overflow_blocks[:5])
            )
        if offpage_blocks:
            layout_warnings.append(
                f"{len(offpage_blocks)} text block(s) lie entirely outside the visible page and were excluded from the "
                "reading surface; readers of the PDF cannot see them: " + "; ".join(f"'{item}'" for item in offpage_blocks[:5])
            )
    glyph_fonts(pdf, glyphs)
    for page_row in pages:
        for row in page_row["unreadable_glyphs"]:
            row["glyphs"] = [
                {"codepoint": f"U+{ord(glyph['char']):04X}", "likely": glyph["likely"]} for glyph in row["glyphs"]
            ]
    bbox_path.unlink(missing_ok=True)
    return pages, blocks, repairs


# Brackets in a sentence with nothing in them. A table note such as "()内为标准误"
# means the brackets themselves, and "f()" is the name of a function.
EMPTY_BRACKETS = re.compile(r"(?<![A-Za-z_])[(（]\s*[)）](?!\s*[内內中、])")


def only_large_brackets(row: dict[str, Any]) -> bool:
    return all(glyph["likely"] == LARGE_BRACKET for glyph in row["glyphs"])


def closest_ocr_line(text: str, ocr_text: str) -> str | None:
    """The OCR line that reads most like a native line, or None when none does."""
    wanted = text.replace(GLYPH_PLACEHOLDER, "")
    best, line = max(
        ((SequenceMatcher(None, wanted, line, autojunk=False).ratio(), line)
         for line in ocr_text.splitlines() if line.strip()),
        default=(0.0, None),
    )
    return line.strip() if line is not None and best >= 0.5 else None


def unreadable_glyph_warnings(rows: list[dict[str, Any]]) -> list[str]:
    """Say which lines of a page lost a symbol, and what it probably was."""
    warnings: list[str] = []
    symbols = [row for row in rows if not only_large_brackets(row)]
    if symbols:
        count = sum(1 for row in symbols for glyph in row["glyphs"] if glyph["likely"] != LARGE_BRACKET)
        examples = []
        for row in symbols[:5]:
            likely = list(dict.fromkeys(
                glyph["likely"] for glyph in row["glyphs"] if glyph["likely"] not in {None, LARGE_BRACKET}
            ))
            single = [glyph["likely"] for glyph in row["glyphs"] if len(glyph["likely"] or "") == 1]
            if len(likely) > 3 and len(single) == len(row["glyphs"]) == row["text"].count(GLYPH_PLACEHOLDER):
                # A formula is easier to read in its place than as a list of symbols.
                parts = zip(row["text"].split(GLYPH_PLACEHOLDER), [*single, ""])
                likely = [f"'{short_excerpt(''.join(text + symbol for text, symbol in parts), 80)}'"]
            readings = [f"probably {', '.join(likely)}"] if likely else []
            if row["ocr_text"]:
                readings.append(f"OCR reads '{short_excerpt(row['ocr_text'], 80)}'")
            examples.append(
                f"{row['block_id'] or 'no block'} '{short_excerpt(row['text'], 80)}'"
                + (f" ({'; '.join(readings)})" if readings else "")
            )
        warnings.append(
            f"{count} symbol(s) could not be read from the text layer and are missing or wrong in the reading "
            f"surface ({GLYPH_PLACEHOLDER} marks each one here); check the page render before quoting this notation "
            "or calling it undefined: " + "; ".join(examples)
            + (f"; and {len(symbols) - 5} more line(s)" if len(symbols) > 5 else "")
        )
    brackets = sum(1 for row in rows for glyph in row["glyphs"] if glyph["likely"] == LARGE_BRACKET)
    if brackets:
        warnings.append(f"{brackets} large bracket(s) are missing from the reading surface; the render shows them")
    return warnings


def controls(text: str) -> list[str]:
    return sorted({f"U+{ord(char):04X}" for char in text if unicodedata.category(char) == "Cc" and char not in "\n\t\r"})


def caption_candidate_kind(text: str) -> str | None:
    """Return a candidate exhibit kind only for caption-like opening text.

    This is intentionally a conservative candidate detector, not a semantic
    assertion. It accepts ordinary and appendix/supplement caption prefixes,
    consumes the complete exhibit identifier, and rejects the common prose
    construction ``Table A.2 summarizes ...``. Captions without punctuation
    remain supported because many journal styles use ``Table 1 Title``.
    """
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    match = re.match(
        r"""
        ^
        (?:(?:
            (?:(?:online|web|internet)\s+)?
            (?:appendix|supplement(?:al|ary)?(?:\s+(?:appendix|material|information))?)
            |supporting\s+information
        )\s+)?
        (?P<kind>table|tab\.|figure|fig\.)\s+
        (?P<label>
            [A-Za-z]{1,4}[.-]?\d+(?:[.-]\d+)*
            |\d+(?:[.-]\d+)*(?:[A-Za-z])?
            |[IVXLCDMivxlcdm]{2,6}
            |[A-Za-z]
        )
        (?P<tail>(?:\s|[:.\-\u2013\u2014]).*)?
        $
        """,
        first,
        re.IGNORECASE | re.VERBOSE,
    )
    if not match:
        return east_asian_caption_kind(first)
    tail = match.group("tail") or ""
    if tail and tail[0].isspace():
        payload = tail.strip()
        if payload and payload[0] not in ":.-\u2013\u2014" and narrative_exhibit_reference(payload):
            return None
    # In a double-spaced manuscript each line is its own block, so a line may
    # start with the end of a sentence: "... in Table 5. We then ...".
    elif re.match(
        r"\.\s+(?:(?:We|However|Moreover|Furthermore|In (?:addition|contrast|columns?|panels?))\b|Columns? \()", tail,
    ):
        return None
    return "caption_table" if match.group("kind").casefold().startswith("tab") else "caption_figure"


# These patterns read lines whose full-width digits and signs are ordinary ones.
EAST_ASIAN_CAPTION = re.compile(
    r"(?P<open>[<〈《\[【〔(])?\s*(?:[续續続]|附录?|附錄|付録?|부록?)?\s*"
    r"(?P<kind>[图圖図]表|[表图圖図]|도표|표|그림|(?i:table|figure))\s*"
    rf"(?:[IVXⅠ-Ⅻ]+[.-])?(?P<number>{EXHIBIT_NUMBER}|[Ⅰ-Ⅻ])"
    r"(?:\s*(?P<close>[>〉》\]】〕)]))?(?P<tail>.*)"
)
# What follows the number when a sentence starts with it. The exceptions are
# words that start a title: 的士, 了解, はじめ, がん, のれん and とうもろこし.
EAST_ASIAN_SENTENCE = re.compile(
    r"\s*(?:[,。;)」』]|[A-Z]\s*部分(?!\s*:)|[为為是]\s*\d|所[示列]|可[以知见見]|中[的,可第列报報给給显顯各前数數结結]|的(?!士)"
    r"|(?:[和与與及或至到、~と]|および|및)\s*[<〈\[(]?\s*(?:附?[表图圖図표]|그림|第|\d)"
    rf"|(?:第|(?=\())(?:[\s\d()、~和与至到-]|{NUMBER_WORD})+[列行栏欄열행]"
    r"|(?:패널|(?i:panel))\s*[A-Z][가-힣]|참조[,.)]"
    rf"|[{HAN}]{{1,5}}了(?!解)"
    r"|は(?!じめ)|を|が(?!ん)|に|の(?!れん)|で|と(?!うも)|も|から|より)"
    r"|(?:\s*(?:은|는|을|를|에서|에서는)|이|가|에|에는|의|과|와|로|으로|부터|까지|도)(?=[\s,.)]|$)"
    r"|.*[다요]\.(?:\s|$)"
)
# These also start or end a title: 图6 展示效应, 表5 是否上市, 图5 为什么数字金融重要, 图7 传导机制。
EAST_ASIAN_VERB = re.compile(
    r"\s*(?:(?:显示|顯示|说明|說明)(?!性)|表明|报告|報告|汇报|匯報|给出|給出|列示|列出|展示|呈现|呈現|反映|绘制|繪製"
    r"|分别|分別|是(?!否)|[为為](?!什么|什麼|何)|.*。$)"
)


def east_asian_caption_kind(line: str) -> str | None:
    """Recognize a caption in Chinese, Japanese, or Korean, or an English one in brackets, as in "<Table 1>".

    A sentence taken for a caption costs one row that the reviewer marks as a
    false positive, and a missed caption hides an exhibit, so doubt keeps the
    caption.
    """
    line = re.sub(r"[‐-―−ー](?=\d)", "-", one_width(line))
    if re.fullmatch(r"\(?[续續続]上?表\)?", line.strip()):
        return "caption_table"  # The rest of a table, on the next page.
    line = re.sub(rf"^第\s*({EXHIBIT_NUMBER})\s*([表图圖図])", r"\2\1", line)
    match = EAST_ASIAN_CAPTION.match(line)
    if not match or (match["close"] and not match["open"]):
        return None
    tail, kind = match["tail"], match["kind"].casefold()
    if kind.isascii() and (
        not match["close"] or match["open"] in "【〔(" or (match["open"] == "[" and not tail.strip())
        or re.match(r"\s*[a-z,;]", tail)
    ):
        return None  # "(Table 1)" and "[Table 1]" also name a place in English text.
    if re.fullmatch(NUMBER_WORD, match["number"]) and tail[:1] not in {"", " ", ":", ".", "、"}:
        return None
    tail = re.sub(r"^\s*-?\s*\([a-z]\)", "", tail)
    if not tail.lstrip().startswith(":"):
        if EAST_ASIAN_SENTENCE.match(tail):
            return None
        if EAST_ASIAN_VERB.match(tail) and (not tail[0].isspace() or re.search("[,。].", tail)):
            return None
    return "caption_table" if kind in {"表", "표", "table"} else "caption_figure"


def narrative_exhibit_reference(text: str) -> bool:
    """Identify prose that starts immediately after an exhibit identifier."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if re.match(r"^(?:,|;|and\b|or\b|above\b|below\b)", normalized, re.IGNORECASE):
        return True
    # Without punctuation after the number, a caption starts with a capital
    # letter. "Table 5 collects ..." and "Figure 2 in Appendix B" are prose.
    if re.match(r"[a-z]", normalized) and not re.match(r"cont(?:inued|'d|\.|d\b)", normalized):
        return True
    narrative_verb = re.match(
        r"""^(?:
            summarize(?:s|d)?|provide(?:s|d)?|present(?:s|ed)?|report(?:s|ed)?|
            show(?:s|ed)?|depict(?:s|ed)?|display(?:s|ed)?|list(?:s|ed)?|
            describe(?:s|d)?|document(?:s|ed)?|illustrate(?:s|d)?|compare(?:s|d)?|
            plot(?:s|ted)?|contain(?:s|ed)?|give(?:s|n)?|examine(?:s|d)?|
            analy[sz]e(?:s|d)?|estimate(?:s|d)?|confirm(?:s|ed)?|indicate(?:s|d)?|
            reveal(?:s|ed)?|demonstrate(?:s|d)?|reproduce(?:s|d)?|extend(?:s|ed)?|
            use(?:s|d)?|cover(?:s|ed)?|include(?:s|d)?|is|are|was|were|has|have|
            can|could|may|might|will|would|should
        )\b""",
        normalized,
        re.IGNORECASE | re.VERBOSE,
    )
    return narrative_verb is not None


def clear_prose_with_incidental_math(text: str, equation_signals: int, alpha_words: int) -> bool:
    """Reject sentence-like prose whose inline equalities are not display math."""
    normalized = re.sub(r"\s+", " ", text).strip()
    without_note_marker = re.sub(r"^\d{1,3}\s+", "", normalized)
    sentence_ending = bool(re.search(r"[.!?][\"')\]]?$", without_note_marker))
    prose_opening = bool(re.match(
        r"^(?:the|this|these|those|we|our|their|results?|estimates?|analysis|specification|model)\b",
        without_note_marker,
        re.IGNORECASE,
    ))
    prose_verb = bool(re.search(
        r"\b(?:is|are|was|were|be|been|shows?|reports?|uses?|sets?|assumes?|"
        r"remains?|contains?|provides?|indicates?|suggests?|finds?|becomes?)\b",
        without_note_marker,
        re.IGNORECASE,
    ))
    word_heavy = alpha_words >= max(7, equation_signals * 2 + 3)
    return sentence_ending and (word_heavy or (prose_opening and prose_verb))


def categorical_legend_with_assignments(text: str) -> bool:
    """Reject plot legends that compare named categories with parenthetical values."""

    assignments = re.findall(r"\([A-Za-z][A-Za-z0-9_]*\s*=", text)
    title_words = re.findall(r"\b[A-Z][a-z]{2,}\b", text)
    display_operators = re.search(r"[∑∏∫√≤≥≈≡∂∆∇∞±×÷]", text)
    return len(assignments) >= 2 and len(title_words) >= 2 and display_operators is None


def without_east_asian_prose(text: str) -> str:
    """Drop the lines of Chinese, Japanese, or Korean prose, which may hold inline mathematics.

    The name of a variable, as in "创新 = α + β 数字金融 + ε", is not prose.
    """
    def prose(line: str) -> bool:
        letters = east_asian_letters(line)
        return letters > 0 and bool(
            re.search(r"[，、。；：！？︐︑︒]|[다요]\.", line) or (letters >= 6 and not EQUATION_OPERATOR.search(line))
        )

    return "\n".join(line for line in readable_equation(text).split("\n") if not prose(line))


def readable_equation(text: str) -> str:
    """The text with the symbols that the Hangul equation font draws at its private-use codes."""
    return text.translate({code: char for code, char in _HANGUL_EQUATION_FONT.items() if len(char) == 1})


def equation_candidate(text: str) -> bool:
    """Detect display-math candidates while excluding clear prose footnotes."""
    text = without_east_asian_prose(text)
    if categorical_legend_with_assignments(text):
        return False
    equation_signals = len(re.findall(
        r"[=∑∏∫√≤≥≈≡∂∆∇∞±×÷]|(?:\b(?:argmax|argmin|max|min)\b)", text,
    ))
    equation_label = bool(re.search(r"[(（][A-Za-z]?\d+(?:\.\d+)*[)）]\s*$", text))
    alpha_words = len(re.findall(r"\b[A-Za-z]{3,}\b", text)) + east_asian_letters(text)
    if equation_signals == 0:
        return False
    if clear_prose_with_incidental_math(text, equation_signals, alpha_words):
        math_line = any(
            len(re.findall(r"[=∑∏∫√≤≥≈≡∂∆∇∞±×÷]", line)) >= 1
            and len(re.findall(r"\b[A-Za-z]{3,}\b", line)) <= 3
            and not re.search(r"[.!?]\s*$", line.strip())
            for line in text.splitlines()
        )
        if not math_line:
            return False
    return (equation_label and equation_signals >= 1) or (
        equation_signals >= 2 and alpha_words <= 8 and len(text) <= 500
    )


def math_dominated_heading_text(text: str) -> bool:
    """Reject only strongly equation-dominated extracted heading fragments."""

    text = text.strip()
    tokens = re.findall(r"[^\W\d_]+", text, flags=re.UNICODE)
    long_words = [token for token in tokens if len(token) >= 3]
    variable_tokens = [token for token in tokens if len(token) <= 2]
    mathematical = sum(
        1
        for character in text
        if unicodedata.category(character) == "Sm"
        or character in "=<>+-*/^_"
        or "GREEK" in unicodedata.name(character, "")
    )
    indexed_notation = (
        len(tokens) >= 3
        and not long_words
        and any(character in text for character in ",()[]{}")
    )
    lone_math_symbol = len(text) == 1 and (
        unicodedata.category(text) == "Sm"
        or "GREEK" in unicodedata.name(text, "")
    )
    malformed_fragment = bool(re.fullmatch(r"[=+\-*/^_<>]+", text)) or lone_math_symbol
    math_dominated = (
        not long_words
        and (mathematical > 0 or indexed_notation)
    ) or (
        mathematical >= 2
        and len(variable_tokens) >= 2
        and len(long_words) <= 1
    )
    return malformed_fragment or math_dominated or indexed_notation


# "10 年间", "90 日後", "3 년 이내에" and "二、三线城市" start a line of a sentence, "0.052" and "67.74***"
# are cells of a table, and ".." is in a table of contents.
EAST_ASIAN_HEADING = re.compile(
    rf"(?!.*\.\.)(?:(?:{NUMBER_WORD}|{FORMAL_NUMBER_WORD})(?:[、.](?![二三四五六七八九][线線季产產])|\s)"
    rf"|\({NUMBER_WORD}\)|(?:附[录錄]|付録|부록)\s*(?:[A-Z]|\d+|{NUMBER_WORD})\s*[:、.\s]"
    rf"|第\s*(?:\d+|{NUMBER_WORD})\s*[章节節]\s|제\s*\d+\s*[장절]\s"
    r"|[1-9]\d?(?:[.-]\d{1,2})*[.、](?!\d)"
    r"|(?:(?:[1-9]|1\d)\s|[1-9]\d?(?:\.\d{1,2})+(?![\d(*])|(?:[IVX]{1,4}|[Ⅰ-Ⅻ])[.、\s])"
    r"(?!\s*(?:年(?!龄|齢|金)|月(?![次別别])|日(?![本常次程系内])|[个個家](?!体|體|人|庭|别|別|案|族|計|事|賃)"
    r"|[万萬亿億%]|倍(?!差)"
    r"|(?:년|월|일|시|분|개|명|회|배|건|개월|등급|단계|[조억만]\s?원?)(?=[은는이가을를의에로과와:\s]|$))))"
    r"[^。,;!?=]{1,40}[^。,;!?=.]"
)
EAST_ASIAN_HEADING_NAME = re.compile(
    r"(?:abstract|introduction|conclusion|appendix)(?: ?[A-Z\d]| ?[与與及和と][^。]{2,10})?"
    r"|参考文献|參考文獻|참고문헌|致谢|致謝|謝辞|内容提要|국문 ?abstract"
)


def east_asian_heading(text: str) -> bool:
    """Whether a short block is a numbered or an ordinary section title in Chinese, Japanese, or Korean."""
    if len(text) > 200 or east_asian_letters(text) < 2:
        return False
    title = re.sub(r"(?<=\d)[‐-―−ー](?=\d)", "-", join_lines(one_width(text)))
    name = place_in_english(re.sub(r"[\s:]", "", title))
    return bool(EAST_ASIAN_HEADING.fullmatch(title) or EAST_ASIAN_HEADING_NAME.fullmatch(name))


def watermark(text: str, bbox: list[float]) -> bool:
    """Whether a block is one letter of the large grey words that some Chinese journals print across a page."""
    return len(text) == 1 and is_unspaced_letter(text) and bbox[3] - bbox[1] >= 40


def classify_block(block: dict[str, Any], repeated: set[tuple[str, str]]) -> tuple[str, str]:
    text = block["raw_text"].strip()
    first = text.splitlines()[0]
    normalized = re.sub(r"\d+", "#", re.sub(r"\s+", " ", text.casefold())).strip()
    caption_kind = caption_candidate_kind(text)
    if caption_kind is not None:
        return caption_kind, "high"
    if (margin_zone(block), normalized) in repeated or watermark(text, block["bbox"]):
        return "header_footer", "high"
    if equation_candidate(text):
        return "equation_candidate", "medium"
    if block["bbox"][1] > block["page_height"] * 0.82 and columns(text) < 700:
        # A page number such as "— 13 —" can stand above the bottom margin.
        if re.fullmatch(r"([-–—―·•])\s*\d{1,4}\s*\1", one_width(text)):
            return "header_footer", "high"
        return "footnote", "medium"
    heading_patterns = (
        r"^(?:\d+(?:\.\d+)*|[A-Z])\s+[A-Z][^.!?。]{1,100}$",
        r"(?i)^(?:abstract|introduction|conclusion|references|bibliography|appendix)(?:\b|$)",
    )
    appendix_sentence = first.casefold().startswith("appendix ") and bool(re.search(r"[.!?]\s*$", text))
    if (
        len(text.splitlines()) <= 2
        and not appendix_sentence
        and not math_dominated_heading_text(first)
        and (any(re.match(pattern, first) for pattern in heading_patterns) or east_asian_heading(text))
    ):
        return "heading", "high"
    return "paragraph", "high"


EQUATION_NUMBER = re.compile(r"[(（]\s*(?!0)(?:[A-Z]{1,3}[.-]?)?\d{1,3}(?:[.-]\d{1,3}){0,2}\s*[a-z]?['′]{0,2}\s*[)）]")


EQUATION_OPERATOR = re.compile(r"[=<>≤≥≈≡∼∈+−∑∫]|\b(?:max|min)\b")


def equation_part(text: str) -> bool:
    """Whether a block could be part of a displayed equation rather than text.

    A block that mixes text with a line of mathematics counts, because Poppler
    often merges a displayed equation with the sentence above it.
    """
    text = without_east_asian_prose(text)
    if not text:
        return False

    def long_words(value: str) -> int:
        return len(re.findall(r"\b[A-Za-z]{4,}\b", value))

    if any(EQUATION_OPERATOR.search(line) and long_words(line) <= 2 for line in text.splitlines()):
        return True
    mathematical = any(
        unicodedata.category(char) == "Sm" or "GREEK" in unicodedata.name(char, "") for char in text
    )
    return long_words(text) <= (8 if mathematical else 2)


def numbered_equations(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Join each detached equation number to the blocks printed beside it.

    Poppler often returns the number at the right margin as its own block, so
    neither block looks like an equation. Returns the joined equations and the
    numbers with nothing to join. Column numbers in a table header stand in a
    row of several numbers, and superscripts such as K^(1) stand inside the
    text; both are left alone.
    """
    numbers = [row for row in rows if EQUATION_NUMBER.fullmatch(readable_equation(row["raw_text"]).strip())]

    def beside(a: dict[str, Any], b: dict[str, Any]) -> bool:
        top, bottom = max(a["bbox"][1], b["bbox"][1]), min(a["bbox"][3], b["bbox"][3])
        height = min(a["bbox"][3] - a["bbox"][1], b["bbox"][3] - b["bbox"][1])
        return bottom - top >= 0.4 * height

    joined: list[dict[str, Any]] = []
    alone: list[dict[str, Any]] = []
    for number in numbers:
        if any(other is not number and beside(number, other) for other in numbers):
            continue
        x0, x1 = number["bbox"][0], number["bbox"][2]
        # An equation number is flush with the right edge of its text column.
        column = [row for row in rows if columns(row["raw_text"]) >= 40 and abs(row["bbox"][2] - x1) <= 10]
        if not column and x1 < max(row["bbox"][2] for row in rows) - 3:
            continue
        column_left = min((row["bbox"][0] for row in column), default=0.0) - 20
        parts: list[dict[str, Any]] = []
        for row in sorted(rows, key=lambda row: -row["bbox"][2]):
            if row is number or row["bbox"][2] > x0 + 2 or row["bbox"][0] < column_left or not beside(number, row):
                continue
            gap = min((part["bbox"][0] for part in parts), default=row["bbox"][2]) - row["bbox"][2]
            if gap > 80 or not equation_part(row["raw_text"]) or row["kind"] not in {
                "paragraph", "equation_candidate", "footnote", "heading",
            }:
                break
            parts.append(row)
        if any(EQUATION_OPERATOR.search(readable_equation(part["raw_text"])) for part in parts):
            joined.append({"number": number, "parts": [row for row in rows if any(row is part for part in parts)]})
        else:
            alone.append(number)
    return joined, alone


def object_detector_contract() -> dict[str, str]:
    """Describe the exact candidate-classification implementation in use.

    The source digest makes same-request idempotence sensitive to detector
    behavior changes without making older v0.1/v0.2 packages unverifiable.
    Candidate records remain non-authoritative regardless of this provenance.
    """
    functions = (
        caption_candidate_kind,
        east_asian_caption_kind,
        translated_captions,
        narrative_exhibit_reference,
        clear_prose_with_incidental_math,
        categorical_legend_with_assignments,
        without_east_asian_prose,
        readable_equation,
        equation_candidate,
        math_dominated_heading_text,
        east_asian_heading,
        join_labels,
        read_by_column,
        two_column_order,
        classify_block,
        equation_part,
        numbered_equations,
        margin_line_numbers,
        nearly_empty_grid,
    )
    source = "\n\n".join(inspect.getsource(function) for function in functions)
    return {"version": "1", "source_sha256": sha256_bytes(source.encode("utf-8"))}


def margin_zone(block: dict[str, Any]) -> str:
    y0, y1, height = block["bbox"][1], block["bbox"][3], block["page_height"]
    if y1 < height * 0.12 or block.get("first_line"):
        return "top"
    return "bottom" if y0 > height * 0.88 else "body"


def repeated_margin_blocks(blocks: list[dict[str, Any]], page_count: int) -> set[tuple[str, str]]:
    """The running heads and page numbers, without their digits.

    A LaTeX page on A4 paper, or a journal page on a larger sheet, prints its
    running head below the usual margin, so the first line of each page counts.
    """
    for rows in page_blocks(blocks).values():
        end = min(row["bbox"][3] for row in rows)
        for row in rows:
            row["first_line"] = row["bbox"][1] < end and "\n" not in row["raw_text"]
    pages: dict[tuple[str, str], set[int]] = defaultdict(set)
    for block in blocks:
        zone = margin_zone(block)
        if zone == "body":
            continue
        value = re.sub(r"\d+", "#", re.sub(r"\s+", " ", block["raw_text"].casefold())).strip()
        pages[(zone, value)].add(block["page"])
    threshold = max(3, math.ceil(page_count * 0.2))
    return {key for key, found in pages.items() if len(found) >= threshold}


# The writing systems that Tesseract may find on a page, and the language data that can read them.
OCR_LANGUAGES = {
    "Han": ("chi_sim", "chi_tra", "jpn"), "Japanese": ("jpn", "chi_sim", "chi_tra"),
    "Korean": ("kor",), "Hangul": ("kor",), "Arabic": ("ara", "fas", "urd"), "Hebrew": ("heb",),
}
RIGHT_TO_LEFT_SCRIPTS = {"Arabic", "Hebrew"}
NO_FONT_DATA = (
    "Poppler has no data for a Chinese, Japanese, or Korean font of this PDF, so its text is neither in the text layer "
    "nor on the page render. Install the data (conda install -c conda-forge poppler-data, or apt install poppler-data) "
    "and run the ingestion again"
)


def unread_script(render: Path, language: str) -> str | None:
    """Name the script of a page when the OCR language cannot read it."""
    try:
        found = run(["tesseract", str(render), "stdout", "--psm", "0"], text=True).stdout
    except IngestionError:
        return None  # Too few words on the page, or no data for script detection.
    match = re.search(r"^Script: (\w+)", found, re.MULTILINE)
    script = match.group(1) if match else ""
    if script not in OCR_LANGUAGES or any(part.startswith(OCR_LANGUAGES[script]) for part in language.split("+")):
        return None
    # Script detection errs on a page with a few words, but there the OCR is
    # sure of its reading. On a page in another script it is not.
    table = run(
        ["tesseract", str(render), "stdout", "-l", language, "--psm", "1", "-c", "tessedit_create_tsv=1"], text=True,
    ).stdout
    rows = csv.DictReader(io.StringIO(table), delimiter="\t", quoting=csv.QUOTE_NONE)
    confidence = [float(row["conf"]) for row in rows if (row["text"] or "").strip()]
    return script if not confidence or sum(confidence) / len(confidence) < 50 else None


def glyph_texts(pdf: Path) -> dict[int, list[str]]:
    """What pdfplumber reads for each glyph, page by page.

    It marks a glyph with unknown meaning as (cid:N), where Poppler prints the
    number as if it were a character. It also has its own data for Chinese,
    Japanese, and Korean fonts, which Poppler may lack.
    """
    import pdfplumber

    texts: dict[int, list[str]] = {}
    try:
        with pdfplumber.open(pdf) as document:
            for number, page in enumerate(document.pages, 1):
                texts[number] = [char["text"] for char in page.chars if char["text"].strip()]
                page.close()
    except Exception:
        # pdfplumber cannot read every PDF that Poppler reads.
        return texts
    return texts


def pages_without_unicode(glyphs: dict[int, list[str]], native: dict[int, str]) -> set[int]:
    """Find the pages whose fonts do not say which characters they print.

    Poppler prints the numbers of their glyphs as characters. pdfplumber alone
    proves nothing: it cannot read the character map of many older Korean
    papers, which Poppler reads correctly. Numbers up to 255 also occur in the
    simple fonts of older English papers, so they count only beside larger ones.
    """
    def unknown(number: int, above: int) -> bool:
        codes = [int(code) for text in glyphs[number] for code in re.findall(r"\(cid:(\d+)\)", text)]
        large = [chr(code) for code in codes if code > 255]
        return (
            sum(code > above for code in codes) > MAX_DAMAGED_SHARE * len(glyphs[number])
            and 2 * sum(char in native.get(number, "") for char in large) >= len(large)
        )

    if not any(unknown(number, 255) for number in glyphs):
        return set()
    return {number for number in glyphs if unknown(number, 0)}


def extract_ocr(render: Path, language: str = "eng") -> str:
    result = run(["tesseract", str(render), "stdout", "-l", language, "--psm", "1"], timeout=300)
    return result.stdout.decode("utf-8", "replace").strip()


def page_blocks(blocks: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    result: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        result[block["page"]].append(block)
    # The blocks are already in reading order. A global y/x sort would interleave
    # same-height lines from two-column papers. Geometry-sensitive object
    # routines perform their own explicit directional sorts.
    return result


def build_markdown(
    pages: list[dict[str, Any]],
    blocks: list[dict[str, Any]],
    page_text: dict[int, tuple[str, str]],
    source_id: str,
) -> tuple[str, list[dict[str, Any]]]:
    by_page = page_blocks(blocks)
    pieces: list[str] = [
        "<!-- Generated by econ-review PDF ingestion. Rendered pages remain authoritative for visual and mathematical content. -->\n\n"
    ]
    position = len(pieces[0])
    output_blocks: list[dict[str, Any]] = []
    for page in pages:
        page_number = page["page"]
        header = f"<!-- PDF page {page_number} -->\n\n"
        pieces.append(header)
        position += len(header)
        rows = by_page.get(page_number, [])
        method = page_text[page_number][1]
        if method != "pdf_text_layer" or not rows:
            raw = page_text[page_number][0] if method == "ocr" else "[No usable text was recovered for this PDF page; inspect the page render.]"
            synthetic_count = sum(1 for row in output_blocks if row["kind"] in {"ocr_text", "bounded_page"})
            block_id = source_block_id(source_id, len(blocks) + synthetic_count + 1)
            marker = f"<!-- {block_id}; page={page_number}; bbox=0,0,{page['width']},{page['height']}; method={method} -->\n\n"
            pieces.append(marker)
            position += len(marker)
            start = position
            content = raw + "\n\n"
            pieces.append(content)
            position += len(content)
            output_blocks.append({
                "id": block_id, "page": page_number, "bbox": [0, 0, page["width"], page["height"]],
                "kind": "ocr_text" if method == "ocr" else "bounded_page", "raw_text": raw, "markdown_start": start,
                "markdown_end": start + len(raw), "sha256": sha256_bytes(raw.encode("utf-8")), "confidence": "low",
            })
            continue
        for row in rows:
            bbox = ",".join(str(value) for value in row["bbox"])
            # source_text.py passes over running heads when a sentence continues
            # on the next page, so the marker names them.
            running = "; kind=header_footer" if row["kind"] == "header_footer" else ""
            marker = f"<!-- {row['id']}; page={page_number}; bbox={bbox}; method=pdf_text_layer{running} -->\n\n"
            pieces.append(marker)
            position += len(marker)
            prefix = "## " if row["kind"] == "heading" else ""
            pieces.append(prefix)
            position += len(prefix)
            start = position
            raw = row["raw_text"]
            pieces.append(raw)
            position += len(raw)
            end = position
            pieces.append("\n\n")
            position += 2
            output_blocks.append({
                "id": row["id"], "page": page_number, "bbox": row["bbox"], "kind": row["kind"],
                "raw_text": raw, "markdown_start": start, "markdown_end": end,
                "sha256": sha256_bytes(raw.encode("utf-8")), "confidence": row["confidence"],
            })
    return "".join(pieces), output_blocks


def crop_render(render: Path, bbox: list[float], page_size: tuple[float, float], destination: Path) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        raise IngestionError(f"Pillow is required for object crops; install {SKILL_ROOT / 'requirements-core.txt'}") from exc
    with Image.open(render) as image:
        sx, sy = image.width / page_size[0], image.height / page_size[1]
        left = max(0, math.floor(bbox[0] * sx) - 12)
        top = max(0, math.floor(bbox[1] * sy) - 12)
        right = min(image.width, math.ceil(bbox[2] * sx) + 12)
        bottom = min(image.height, math.ceil(bbox[3] * sy) + 12)
        if right <= left or bottom <= top:
            raise IngestionError(f"invalid crop bounding box: {bbox}")
        cropped = image.crop((left, top, right, bottom)).convert("RGB")
        private_mkdir(destination.parent)
        cropped.save(destination, format="PNG", optimize=False)
        destination.chmod(0o600)


def overlaps(a: list[float], b: list[float], threshold: float = 0.4) -> bool:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return False
    intersection = (x1 - x0) * (y1 - y0)
    area = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return bool(area and intersection / area >= threshold)


EAST_ASIAN_NOTE = re.compile(
    r"\(?(?:注释?|註|주|说明|說明|(?:资料|資料|数据|數據)?(?:来源|來源)|資料|出所|出典|備考|자료|출처)\s*\d?\s*[:.)]"
)


def side_by_side(first: list[float], second: list[float]) -> bool:
    return first[2] <= second[0] or first[0] >= second[2]


# "1", "3-2", "A1", or "1(b)" in a caption such as "図1(b) ..." or "Table1 ...".
CAPTION_IDENTIFIER = re.compile(
    r"(?:(?<![a-z])|(?<=table)|(?<=figure)|(?<=fig))([a-z]?)[.-]?(\d+(?:[.-]\d+)*)(?:\(?([a-z])(?![a-z]))?"
)


def translated_captions(rows: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Find each caption that repeats the one directly above it in another language, and return both.

    Many journals in Chinese, Japanese, and Korean print "表1 ..." and below it
    "Table 1 ...", which is one table. "図1a" and "Figure 1b" are two figures.
    """
    captions = [
        (row, east_asian_caption_kind(row["raw_text"].strip().splitlines()[0]) is None, number.groups(default=""))
        for row in rows if row["kind"] in {"caption_table", "caption_figure"}
        if (number := CAPTION_IDENTIFIER.search(one_width(row["raw_text"]).casefold()))
    ]
    return [
        (row, above) for row, english, number in captions for above, other, same in captions
        if above["kind"] == row["kind"] and other != english and same[1] == number[1]
        # One of the two languages can leave a letter out: "附表1" and "Table A1".
        and all(not mine or not theirs or mine == theirs for mine, theirs in zip(number, same))
        and 0 <= row["bbox"][1] - above["bbox"][3] < 2 * (row["bbox"][3] - row["bbox"][1])
        and not side_by_side(above["bbox"], row["bbox"])
    ]


def object_note(block: dict[str, Any]) -> bool:
    """Return whether a block is a note/source line that belongs with an exhibit."""
    lines = [re.sub(r"\s+", " ", line).strip().casefold() for line in block.get("raw_text", "").splitlines()]
    return any(re.match(
        r"^(?:notes?|sources?|data\s+sources?|source\s+notes?|reading\s+note|"
        r"robust\s+standard\s+errors?|standard\s+errors?)\s*[:.]?",
        line,
    ) or EAST_ASIAN_NOTE.match(one_width(line)) for line in lines if line)


def prose_block(block: dict[str, Any], page_width: float) -> bool:
    """Identify body prose without treating dense table cells or chart labels as prose."""
    text = block.get("raw_text", "")
    letters = east_asian_letters(text)
    alpha_words = len(re.findall(r"\b[A-Za-z]{3,}\b", text)) + letters // 2
    x0, _, x1, _ = block["bbox"]
    if letters >= 30 and x1 - x0 >= page_width * 0.6:
        return True  # One line of about 40 characters; Poppler often returns each line as a block.
    return columns(text) >= 90 and alpha_words >= 15 and x1 - x0 >= page_width * 0.45


def visual_bbox(record: dict[str, Any]) -> list[float] | None:
    bbox = record.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        return None
    try:
        values = [float(value) for value in bbox]
    except (TypeError, ValueError):
        return None
    return values if values[2] > values[0] and values[3] > values[1] else None


def region_from_caption(
    block: dict[str, Any],
    kind: str,
    rows: list[dict[str, Any]],
    graphics: list[dict[str, Any]] | None = None,
) -> list[float]:
    """Infer an exhibit region from its caption and nearby page content.

    Captions may sit above or below their objects.  The prior implementation
    assumed figures were always above captions and inherited the caption's
    horizontal width for tables.  This routine instead selects an orientation
    from substantial PDF graphics and surrounding content, stops at prose,
    headings, or the next caption, and unions the full nearby content span.
    """
    # A caption printed in two languages is one caption.
    both = [block, *(row for row in rows if row.get("translates") == block["id"])]
    own = {row["id"] for row in both}
    x0, y0, x1, y1 = (pick(row["bbox"][side] for row in both) for side, pick in enumerate((min, min, max, max)))
    width, height = block["page_width"], block["page_height"]
    other_captions = [
        row for row in rows
        if row["id"] not in own and (row.get("kind") in {"caption_table", "caption_figure"} or "translates" in row)
    ]
    above_limit = max(
        (row["bbox"][3] for row in other_captions if row["bbox"][3] <= y0),
        default=height * 0.04,
    )
    below_limit = min(
        (row["bbox"][1] for row in other_captions if row["bbox"][1] >= y1),
        default=height * 0.96,
    )

    substantial: list[list[float]] = []
    for record in graphics or []:
        bbox = visual_bbox(record)
        if bbox is None:
            continue
        area_share = ((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])) / (width * height)
        if area_share >= 0.002 or record.get("kind") == "image":
            substantial.append(bbox)

    above_graphics = [bbox for bbox in substantial if bbox[3] <= y1 and bbox[1] >= above_limit]
    below_graphics = [bbox for bbox in substantial if bbox[1] >= y0 and bbox[3] <= below_limit]

    def graphic_score(boxes: list[list[float]]) -> float:
        return sum(((box[2] - box[0]) * (box[3] - box[1])) / (width * height) for box in boxes)

    def content_score(direction: str) -> float:
        score = 0.0
        for row in rows:
            if row["id"] in own or row.get("kind") == "header_footer":
                continue
            bx0, by0, bx1, by1 = row["bbox"]
            in_side = (
                above_limit <= by0 and by1 <= y1 if direction == "above"
                else y0 <= by0 and by1 <= below_limit
            )
            if not in_side or (prose_block(row, width) and not object_note(row)):
                continue
            score += min(0.03, max(0.0002, ((bx1 - bx0) * (by1 - by0)) / (width * height)))
        return score

    above_score = graphic_score(above_graphics) * 4 + content_score("above")
    below_score = graphic_score(below_graphics) * 4 + content_score("below")
    if y1 <= height * 0.30 and below_limit > y1 + height * 0.10:
        below_score += 0.12
    if y0 >= height * 0.70 and above_limit < y0 - height * 0.10:
        above_score += 0.12
    # Economics tables conventionally put their titles above the cells.  This
    # is only a weak prior and loses to concrete content/graphic evidence.
    if kind == "table":
        below_score += 0.08
    direction = "below" if below_score >= above_score else "above"
    areas = graphic_score(above_graphics), graphic_score(below_graphics)
    if kind == "figure" and min(areas) >= 0.8 * max(areas) > 0:
        # Two plots of one size, with the caption between them. A plot above the first caption of the page
        # and none below the last one, or a note directly below this caption, means that captions stand
        # below their plots. Otherwise the caption stands closer to its own plot.
        column = [x0, y0, x1, y1]
        captions = [column, *(
            row["bbox"] for row in other_captions
            if row["kind"] != "caption_table" and not side_by_side(row["bbox"], column)
        )]
        middles = [(box[1] + box[3]) / 2 for box in substantial if not side_by_side(box, column)]
        before = any(middle < min(box[1] for box in captions) for middle in middles)
        after = any(middle > max(box[3] for box in captions) for middle in middles)
        noted = any(
            -4 <= row["bbox"][1] - y1 < 12 and object_note(row) and not side_by_side(row["bbox"], column)
            for row in rows if row["id"] not in own
        )
        distances = y0 - max(box[3] for box in above_graphics), min(box[1] for box in below_graphics) - y1
        if before != after:
            direction = "above" if before else "below"
        elif noted:
            direction = "above"
        elif 2 * max(min(distances), 0) < max(distances):
            direction = "above" if distances[0] < distances[1] else "below"
    side_graphics = below_graphics if direction == "below" else above_graphics
    selected_rows: list[dict[str, Any]] = []

    if direction == "below":
        graphic_end = max((bbox[3] for bbox in side_graphics), default=y1)
        content_seen = bool(side_graphics)
        content_bottom = graphic_end
        for row in sorted(rows, key=lambda item: (item["bbox"][1], item["bbox"][0])):
            if row["id"] in own or row.get("kind") == "header_footer":
                continue
            by0, by1 = row["bbox"][1], row["bbox"][3]
            if by0 < y1 or by0 >= below_limit:
                continue
            if row.get("kind") in {"caption_table", "caption_figure"} or "translates" in row:
                break
            if content_seen and by0 - content_bottom > height * 0.035 and by0 >= graphic_end:
                break
            if row.get("kind") == "heading" and content_seen:
                break
            if prose_block(row, width) and not object_note(row) and content_seen and by0 >= graphic_end - 3:
                break
            selected_rows.append(row)
            content_seen = True
            content_bottom = max(content_bottom, by1)
        primary_boxes = [[x0, y0, x1, y1], *side_graphics, *[row["bbox"] for row in selected_rows]]
    else:
        graphic_start = min((bbox[1] for bbox in side_graphics), default=y0)
        content_seen = bool(side_graphics)
        content_top = graphic_start
        for row in sorted(rows, key=lambda item: (item["bbox"][1], item["bbox"][0]), reverse=True):
            if row["id"] in own or row.get("kind") == "header_footer":
                continue
            by0, by1 = row["bbox"][1], row["bbox"][3]
            if by1 > y0 or by1 <= above_limit:
                continue
            if row.get("kind") in {"caption_table", "caption_figure"} or "translates" in row:
                break
            if content_seen and content_top - by1 > height * 0.035 and by1 <= graphic_start:
                break
            if row.get("kind") == "heading" and content_seen:
                break
            if prose_block(row, width) and not object_note(row) and content_seen and by1 <= graphic_start + 3:
                break
            selected_rows.append(row)
            content_seen = True
            content_top = min(content_top, by0)
        # Notes and sources commonly follow a below-figure caption.  Attach
        # only consecutive note blocks, never ordinary body prose.
        for row in sorted(rows, key=lambda item: (item["bbox"][1], item["bbox"][0])):
            if row["id"] in own or row["bbox"][1] < y1 or row["bbox"][1] >= below_limit:
                continue
            if object_note(row):
                selected_rows.append(row)
                continue
            if row.get("kind") != "header_footer":
                break
        primary_boxes = [[x0, y0, x1, y1], *side_graphics, *[row["bbox"] for row in selected_rows]]

    left = min(box[0] for box in primary_boxes)
    top = min(box[1] for box in primary_boxes)
    right = max(box[2] for box in primary_boxes)
    bottom = max(box[3] for box in primary_boxes)
    return [
        max(0.0, left - 18), max(0.0, top - 4),
        min(width, right + 18), min(height, bottom + 4),
    ]


def detector_warning(detector: str, scope: str, exc: BaseException) -> str:
    """Record parser degradation compactly instead of silently dropping it."""
    detail = re.sub(r"\s+", " ", str(exc)).strip()[:240]
    suffix = f": {detail}" if detail else ""
    return f"{detector} failed for {scope} ({type(exc).__name__}){suffix}"


TABLE_SETTINGS = {
    "vertical_strategy": "lines", "horizontal_strategy": "lines",
    "snap_tolerance": 3, "join_tolerance": 3, "intersection_tolerance": 4,
}


def from_page_corner(page: Any, bbox: Iterable[float]) -> list[float]:
    """Measure from the corner of the page, as Poppler does. In some files the corner is not at zero."""
    left, top = page.bbox[:2]
    return [round(float(value) - corner, 3) for value, corner in zip(bbox, (left, top, left, top))]


def with_open_sides(page: Any, found: list[Any]) -> list[Any]:
    """Add the first and last column to tables with rules between their columns, but none at their sides.

    Chinese journals print such tables. The horizontal rules show how wide the
    table is. A panel title across all columns divides the grid, and the parts
    are put together again.
    """
    rules = [edge for edge in page.edges if edge["orientation"] == "h"]
    regions: list[tuple[list[float], list[Any]]] = []
    for table in sorted(found, key=lambda table: table.bbox[1]):
        x0, y0, x1, y1 = table.bbox
        width = 0.0
        while x1 - x0 > width:
            width = x1 - x0
            touching = [
                rule for rule in rules
                if y0 - 4 <= rule["top"] <= y1 + 4 and rule["x0"] <= x1 + 4 and rule["x1"] >= x0 - 4
            ]
            x0, x1 = min([x0, *(rule["x0"] for rule in touching)]), max([x1, *(rule["x1"] for rule in touching)])
        if width <= table.bbox[2] - table.bbox[0] + 10:
            regions.append(([], [table]))
            continue
        above = regions[-1][0] if regions else []
        if (
            above and abs(above[0] - x0) <= 3 and abs(above[2] - x1) <= 3 and 0 < y0 - above[3] <= 25
            # A caption can start to the left of its table.
            and not any(
                caption_candidate_kind(line) for start in (x0, max(page.bbox[0], x0 - 60))
                for line in (page.crop((start, above[3], x1, y0)).extract_text() or "").splitlines()
            )
        ):
            above[3] = y1
            regions[-1][1].append(table)
        else:
            regions.append(([x0, y0, x1, y1], [table]))
    whole: list[Any] = []
    for box, tables in regions:
        if box:
            left, top, right, bottom = page.bbox
            inside = page.crop((
                max(left, box[0] - 1), max(top, box[1] - 4), min(right, box[2] + 1), min(bottom, box[3] + 4),
            ))
            wide = inside.find_tables(table_settings={**TABLE_SETTINGS, "explicit_vertical_lines": [box[0], box[2]]})
            tables = wide if len(wide) == 1 else tables
        whole.extend(tables)
    return whole


def table_candidates(pdf: Path) -> tuple[dict[int, list[dict[str, Any]]], list[str]]:
    warnings: list[str] = []
    try:
        import pdfplumber
    except ImportError as exc:
        return {}, [detector_warning("table-grid detector", "the PDF", exc)]
    output: dict[int, list[dict[str, Any]]] = defaultdict(list)
    try:
        with pdfplumber.open(pdf) as document:
            for page_number, page in enumerate(document.pages, 1):
                try:
                    found = with_open_sides(page, page.find_tables(table_settings=TABLE_SETTINGS))
                except Exception as exc:
                    warnings.append(
                        detector_warning("table-grid detector", f"PDF page {page_number}", exc)
                    )
                    continue
                for table in found:
                    grid = [[cell and typeset_signs(cell) for cell in row] for row in table.extract() or []]
                    if len(grid) < 2 or max((len(row) for row in grid), default=0) < 2:
                        continue
                    bbox = from_page_corner(page, table.bbox)
                    output[page_number].append({"bbox": bbox, "grid": grid, "strategy": "pdfplumber_lines"})
    except Exception as exc:
        warnings.append(detector_warning("table-grid detector", "the PDF", exc))
    return output, warnings


def page_graphic_candidates(pdf: Path) -> tuple[dict[int, list[dict[str, Any]]], list[str]]:
    """Recover non-authoritative graphic extents used only to bound crops.

    Raster images and large vector containers are especially useful when a
    plot contains little extractable text.  All coordinates use pdfplumber's
    top-left page convention, matching Poppler's bbox output.
    """
    try:
        import pdfplumber
    except ImportError as exc:
        return {}, [detector_warning("graphic-extent detector", "the PDF", exc)]
    output: dict[int, list[dict[str, Any]]] = defaultdict(list)
    try:
        with pdfplumber.open(pdf) as document:
            for page_number, page in enumerate(document.pages, 1):
                for kind, objects in (
                    ("image", page.images), ("rect", page.rects), ("curve", page.curves),
                ):
                    for obj in objects:
                        try:
                            bbox = [
                                float(obj["x0"]), float(obj["top"]),
                                float(obj["x1"]), float(obj["bottom"]),
                            ]
                        except (KeyError, TypeError, ValueError):
                            continue
                        if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
                            continue
                        output[page_number].append({
                            "kind": kind,
                            "bbox": from_page_corner(page, bbox),
                        })
    except Exception as exc:
        return output, [detector_warning("graphic-extent detector", "the PDF", exc)]
    return output, []


def nearly_empty_grid(grid: list[list[Any]]) -> bool:
    """Whether a detected grid is a plot frame rather than a table.

    In five papers checked by hand, plot frames had text in at most 14 percent
    of their cells and real tables in at least 43 percent.
    """
    cells = [str(cell or "").strip() for row in grid for cell in row]
    filled = sum(1 for cell in cells if cell)
    return filled < 4 or filled < 0.25 * len(cells)


def rectangular(grid: list[list[Any]]) -> bool:
    return bool(grid) and len({len(row) for row in grid}) == 1


def markdown_table(grid: list[list[Any]]) -> str:
    rows = [[str(cell or "").replace("\n", " ").replace("|", "\\|").strip() for cell in row] for row in grid]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return "\n".join(lines) + "\n"


def create_objects(
    stage: Path,
    output_prefix: str,
    source_id: str,
    pdf: Path,
    pages: list[dict[str, Any]],
    raw_blocks: list[dict[str, Any]],
    rendered: list[Path],
    block_ids: dict[str, str],
    equation_groups: dict[int, list[dict[str, Any]]],
    notes: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Create crops and candidate records for tables, figures and equations.

    ``block_ids`` maps each native block to the block that carries its text in
    the reading surface: itself, or the page block when OCR replaced the page.
    ``notes`` receives remarks that do not limit the ingestion.
    """
    by_page = page_blocks(raw_blocks)
    detected_tables, table_detection_warnings = table_candidates(pdf)
    detected_graphics, graphic_detection_warnings = page_graphic_candidates(pdf)
    detection_warnings = table_detection_warnings + graphic_detection_warnings
    tables: list[dict[str, Any]] = []
    figures: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []
    page_by_number = {page["page"]: page for page in pages}
    empty_grid_pages: Counter[int] = Counter()

    def add_object(collection: list[dict[str, Any]], kind: str, page: int, bbox: list[float], caption: str | None,
                   transcription: dict[str, Any] | None, status: str, warnings: list[str]) -> None:
        number = len(collection) + 1
        object_id = source_object_id(source_id, kind, number)
        folder = {"TBL": "tables", "FIG": "figures", "EQ": "equations"}[kind]
        relative = Path("objects") / folder / f"{object_id}.png"
        destination = stage / relative
        metadata = page_by_number[page]
        clipped = clamp_bbox([float(value) for value in bbox], metadata["width"], metadata["height"])
        if clipped is None:
            clipped = [0.0, 0.0, float(metadata["width"]), float(metadata["height"])]
            warnings = [*warnings, "The detected region lies outside the visible page; the crop shows the whole page instead."]
        if clipped != [round(float(value), 3) for value in bbox]:
            warnings = [*warnings, "The detected region extends past the page edge and was clipped to the page box; check the render for cut-off content."]
        bbox = clipped
        crop_render(rendered[page - 1], bbox, (metadata["width"], metadata["height"]), destination)
        record = {
            "id": object_id, "page": page, "bbox": [round(value, 3) for value in bbox], "caption": caption,
            "crop_path": f"{output_prefix}/{relative.as_posix()}", "crop_sha256": sha256_file(destination),
            "transcription": transcription, "status": status, "warnings": warnings,
        }
        collection.append(record)

    for page in pages:
        page_number = page["page"]
        rows = by_page.get(page_number, [])
        used_table_boxes: list[list[float]] = []
        used_captions: set[str] = set()
        for candidate in detected_tables.get(page_number, []):
            bbox, grid = candidate["bbox"], candidate["grid"]
            nearby = [row for row in rows if row["kind"] == "caption_table" and abs(row["bbox"][1] - bbox[1]) < page["height"] * 0.25]
            if nearly_empty_grid(grid):
                # The closest caption says whether the frame is a table with
                # unreadable cells or the axes of a plot. A table caption
                # farther away still gets its own crop below.
                captions = [row for row in rows if row["kind"] in {"caption_table", "caption_figure"}]
                closest = min(
                    captions, default=None,
                    key=lambda row: max(row["bbox"][1] - bbox[3], bbox[1] - row["bbox"][3], 0.0),
                )
                if not nearby or closest is None or closest["kind"] == "caption_figure":
                    empty_grid_pages[page_number] += 1
                    continue
            # The caption of a table in the other column can stand just as near.
            own = min(nearby, default=None, key=lambda row: (
                side_by_side(row["bbox"], bbox), abs(row["bbox"][1] - bbox[1]),
            ))
            caption = own["raw_text"] if own else None
            used_captions.update({own["id"]} if own else ())
            table_number = len(tables) + 1
            table_id = source_object_id(source_id, "TBL", table_number)
            md_relative = Path("objects/tables") / f"{table_id}.md"
            csv_relative = Path("objects/tables") / f"{table_id}.csv"
            private_write(stage / md_relative, markdown_table(grid).encode("utf-8"))
            csv_path: str | None = None
            csv_sha256: str | None = None
            if rectangular(grid):
                buffer = io.StringIO(newline="")
                writer = csv.writer(buffer, lineterminator="\n")
                writer.writerows([[cell or "" for cell in row] for row in grid])
                private_write(stage / csv_relative, buffer.getvalue().encode("utf-8"))
                csv_path = f"{output_prefix}/{csv_relative.as_posix()}"
                csv_sha256 = sha256_file(stage / csv_relative)
            transcription = {
                "representation": "candidate_grid", "strategy": candidate["strategy"], "grid": grid,
                "markdown_path": f"{output_prefix}/{md_relative.as_posix()}",
                "markdown_sha256": sha256_file(stage / md_relative),
                "csv_path": csv_path, "csv_sha256": csv_sha256,
                "rectangular": rectangular(grid),
            }
            add_object(
                tables, "TBL", page_number, bbox, caption, transcription,
                "candidate_needs_visual_verification",
                ["A detected grid is not authoritative until every cell, header, span, note, and blank is checked against the crop."],
            )
            used_table_boxes.append(bbox)
        for caption in [row for row in rows if row["kind"] == "caption_table"]:
            if caption["id"] in used_captions or any(
                abs(caption["bbox"][1] - bbox[1]) < page["height"] * 0.25 or overlaps(caption["bbox"], bbox, 0.01)
                for bbox in used_table_boxes if not side_by_side(caption["bbox"], bbox)
            ):
                continue
            bbox = region_from_caption(caption, "table", rows, detected_graphics.get(page_number, []))
            add_object(
                tables, "TBL", page_number, bbox, caption["raw_text"], None, "bounded",
                ["Caption-driven table crop found, but no reliable rectangular grid was recovered; read the rendered crop directly."],
            )
        for caption in [row for row in rows if row["kind"] == "caption_figure"]:
            bbox = region_from_caption(caption, "figure", rows, detected_graphics.get(page_number, []))
            add_object(
                figures, "FIG", page_number, bbox, caption["raw_text"],
                {"representation": "rendered_region", "caption_block_id": block_ids[caption["id"]]},
                "candidate_needs_visual_verification",
                ["The crop is caption-driven and may need manual panel-boundary adjustment; vector figures are preserved through the render."],
            )
        groups = equation_groups.get(page_number, [])
        joined_ids = {row["id"] for group in groups for row in [group["number"], *group["parts"]]}
        candidates = [
            {
                "order": rows.index(group["parts"][0]), "block": max(group["parts"], key=lambda row: len(row["raw_text"])),
                "rows": [*group["parts"], group["number"]], "number": group["number"]["raw_text"].strip(),
            }
            for group in groups
        ]
        for order, row in enumerate(rows):
            if row["kind"] != "equation_candidate" or row["id"] in joined_ids:
                continue
            label = re.search(rf"(?:{EQUATION_NUMBER.pattern})\s*$", row["raw_text"])
            candidates.append({
                "order": order, "block": row, "rows": [row], "number": label.group(0).strip() if label else None,
            })
        for candidate in sorted(candidates, key=lambda item: item["order"]):
            boxes = [row["bbox"] for row in candidate["rows"]]
            bbox = [max(0.0, min(box[0] for box in boxes) - 18), max(0.0, min(box[1] for box in boxes) - 12),
                    min(page["width"], max(box[2] for box in boxes) + 18),
                    min(page["height"], max(box[3] for box in boxes) + 12)]
            add_object(
                equations, "EQ", page_number, bbox, None,
                {"representation": "raw_glyph_candidate",
                 "raw_unicode": "\n".join(row["raw_text"] for row in candidate["rows"]), "latex": None,
                 "equation_number": candidate["number"], "block_id": block_ids[candidate["block"]["id"]]},
                "bounded",
                ["Generic PDF extraction cannot verify mathematical semantics; the crop is authoritative until source TeX or manual render verification resolves it."],
            )
    if empty_grid_pages:
        notes.append(
            f"{sum(empty_grid_pages.values())} nearly empty grid(s) on PDF page(s) {page_ranges(empty_grid_pages)} look "
            "like plot frames and are not listed as tables; check the render if a table there is missing from the inventory"
        )
    return tables, figures, equations, detection_warnings


def symbol_inventory(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    occurrences: dict[str, list[dict[str, Any]]] = defaultdict(list)
    definition_candidates: dict[str, list[dict[str, Any]]] = defaultdict(list)
    math_blocks = {row["id"] for row in blocks if row["kind"] == "equation_candidate"}
    for block in blocks:
        text = block["raw_text"]
        symbols: set[str] = set()
        for char in text:
            category = unicodedata.category(char)
            name = unicodedata.name(char, "")
            if (
                category in {"Sm", "Sk"} or "GREEK" in name or char in "₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹"
                or (category == "Lm" and not is_unspaced_letter(char))
            ):
                symbols.add(char)
        if block["id"] in math_blocks:
            symbols.update(re.findall(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])", text))
        for symbol in symbols:
            context = re.sub(r"\s+", " ", text).strip()[:240]
            row = {"page": block["page"], "block_id": block["id"], "bbox": block["bbox"], "context": context}
            occurrences[symbol].append(row)
            escaped = re.escape(symbol)
            if re.search(rf"(?:where|let|denote[sd]?|define[sd]?|called)\s+[^.\n]{{0,80}}{escaped}|{escaped}\s+(?:is|denotes|represents)", text, re.I):
                definition_candidates[symbol].append(row)
    result: list[dict[str, Any]] = []
    confusable = {"l": "Latin l can resemble 1", "O": "Latin O can resemble zero", "v": "Latin v can resemble Greek nu",
                  "ν": "Greek nu can resemble Latin v", "−": "mathematical minus can be confused with a hyphen", "-": "hyphen can be used in place of mathematical minus"}
    for symbol in sorted(occurrences, key=lambda value: [ord(char) for char in value]):
        warnings: list[str] = []
        if symbol in confusable:
            warnings.append(confusable[symbol])
        normalized = unicodedata.normalize("NFC", symbol)
        if normalized != symbol:
            warnings.append("NFC normalization changes this glyph sequence; preserve the raw occurrence for verification")
        result.append({
            "symbol": symbol,
            "codepoints": [f"U+{ord(char):04X}" for char in symbol],
            "normalized": normalized,
            "occurrences": occurrences[symbol],
            "definition_candidates": definition_candidates.get(symbol, []),
            "warnings": warnings,
        })
    return result


def build_source_manifest(
    review_id: str, source_id: str, role: str, output_prefix: str, source_sha: str, markdown: str,
    blocks: list[dict[str, Any]], ingestion_sha: str, fingerprint: str,
) -> dict[str, Any]:
    source_path = f"{output_prefix}/source/original.pdf"
    markdown_path = f"{output_prefix}/manuscript.md"
    anchors: list[dict[str, Any]] = []
    for index, block in enumerate(blocks, 1):
        start, end = block["markdown_start"], block["markdown_end"]
        content = markdown[start:end]
        anchors.append({
            "id": source_anchor_id(source_id, index), "source_id": source_id,
            "kind": SOURCE_ANCHOR_KIND_BY_BLOCK.get(block["kind"], "text_span"),
            "start_char": start, "end_char": end, "content_sha256": sha256_bytes(content.encode("utf-8")),
            "locator": f"PDF p. {block['page']}, bbox {','.join(str(value) for value in block['bbox'])}, block {block['id']}",
        })
    anchors.append({
        "id": source_anchor_id(source_id, len(blocks) + 1),
        "source_id": source_id,
        "kind": "scope",
        "start_char": 0,
        "end_char": len(markdown),
        "content_sha256": sha256_bytes(markdown.encode("utf-8")),
        "locator": "Complete authenticated PDF extraction",
    })
    return {
        "schema_version": "0.1", "review_id": review_id,
        "sources": [{
            "id": source_id, "role": role, "path": source_path, "media_type": "application/pdf", "sha256": source_sha,
            "extraction": {
                "path": markdown_path, "sha256": sha256_bytes(markdown.encode("utf-8")), "normalization": "none",
                "ingestion_manifest_path": f"{output_prefix}/ingestion.json",
                "ingestion_manifest_sha256": ingestion_sha,
                "pipeline_fingerprint": fingerprint,
            },
        }],
        "anchors": anchors,
    }


def pipeline_fingerprint(
    configuration: dict[str, Any], toolchain: dict[str, Any], *, pipeline_version: str = PIPELINE_VERSION,
    detector_contract: dict[str, str] | None = None,
) -> str:
    payload = {
        "pipeline_version": pipeline_version, "configuration": configuration,
        "tools": toolchain,
        "normalization": (
            "raw UTF-8 blocks with LF line endings; no NFKC or dehyphenation; "
            "XML-forbidden controls removed only from Poppler XHTML parser input with hashes and counts recorded"
        ),
    }
    if pipeline_version not in {"0.1", "0.2"}:
        payload["detector_contract"] = detector_contract or object_detector_contract()
    return sha256_bytes(canonical_json(payload))


def validate_schema(value: dict[str, Any]) -> list[str]:
    try:
        import jsonschema
    except ImportError as exc:
        raise IngestionError(f"jsonschema is required; install {SKILL_ROOT / 'requirements-core.txt'}") from exc
    schema = strict_json_load(SCHEMA_PATH)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    return [f"{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}" for error in validator.iter_errors(value)]


def package_path(review_dir: Path, relative: str) -> Path:
    relative = safe_relative(relative)
    root = review_dir.resolve()
    target = root / relative
    if target.is_symlink():
        raise IngestionError(f"package artifact is a symbolic link: {relative}")
    try:
        target.resolve(strict=False).relative_to(root)
    except ValueError as exc:
        raise IngestionError(f"package artifact escapes review directory: {relative}") from exc
    return target


def infer_review_root(package_dir: Path, manifest: dict[str, Any]) -> Path:
    raw_source = manifest.get("source", {}).get("package_path")
    if not isinstance(raw_source, str):
        raise IngestionError("ingestion source.package_path is missing")
    source_relative = Path(safe_relative(raw_source))
    if len(source_relative.parts) < 3 or source_relative.parts[-2:] != ("source", "original.pdf"):
        raise IngestionError("ingestion source path must end in source/original.pdf")
    expected_package = source_relative.parent.parent
    review_dir = package_dir.resolve()
    for _ in expected_package.parts:
        review_dir = review_dir.parent
    expected = (review_dir / expected_package).resolve(strict=False)
    if expected != package_dir.resolve():
        raise IngestionError("ingestion package location does not match its declared package paths")
    return review_dir


def valid_bbox(bbox: Any, page: dict[str, Any]) -> bool:
    if not isinstance(bbox, list) or len(bbox) != 4 or not all(isinstance(value, (int, float)) for value in bbox):
        return False
    x0, y0, x1, y1 = bbox
    return 0 <= x0 < x1 <= page.get("width_points", 0) and 0 <= y0 < y1 <= page.get("height_points", 0)


def verified_image_shape(path: Path, label: str) -> tuple[int, int, str]:
    """Decode a declared raster enough to reject truncated or disguised assets."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise IngestionError(f"Pillow is required for image verification; install {SKILL_ROOT / 'requirements-core.txt'}") from exc
    try:
        with Image.open(path) as image:
            width, height = image.size
            image_format = str(image.format or "").upper()
            image.verify()
    except Exception as exc:
        raise IngestionError(f"{label} is not a decodable image: {exc}") from exc
    if width < 1 or height < 1:
        raise IngestionError(f"{label} has invalid pixel dimensions")
    return width, height, image_format


def verify_package(package_dir: Path, *, quiet: bool = False) -> list[str]:
    errors: list[str] = []
    try:
        package_dir = regular_file(package_dir / "ingestion.json", "ingestion manifest").parent
    except IngestionError as exc:
        errors.append(str(exc))
        if not quiet:
            print(f"PDF ingestion verification failed: {len(errors)} error(s)", file=sys.stderr)
            print(f"- {exc}", file=sys.stderr)
        return errors
    try:
        value = strict_json_load(package_dir / "ingestion.json")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [f"cannot read ingestion.json: {exc}"]
    try:
        schema_errors = validate_schema(value)
    except IngestionError as exc:
        schema_errors = [str(exc)]
    errors.extend(schema_errors)
    if schema_errors:
        if not quiet:
            print(f"PDF ingestion verification failed: {len(errors)} error(s)", file=sys.stderr)
            for error in errors:
                print(f"- {error}", file=sys.stderr)
        return errors
    try:
        review_dir = infer_review_root(package_dir, value)
    except IngestionError as exc:
        return [str(exc)]

    artifact_results: dict[str, bool] = {}

    def verify_artifact(path: Any, expected: Any, label: str) -> None:
        if not isinstance(path, str) or not isinstance(expected, str):
            errors.append(f"{label} path/hash declaration is incomplete")
            return
        try:
            observed = sha256_file(regular_file(package_path(review_dir, path), label))
        except (OSError, IngestionError) as exc:
            errors.append(str(exc))
            artifact_results[label] = False
        else:
            artifact_results[label] = observed == expected
            if observed != expected:
                errors.append(f"{label} hash mismatch")

    for path, expected, label in [
        (value.get("source", {}).get("package_path"), value.get("source", {}).get("sha256"), "source"),
        (value.get("markdown", {}).get("path"), value.get("markdown", {}).get("sha256"), "Markdown"),
    ]:
        verify_artifact(path, expected, label)
    artifacts: list[tuple[str, str, str]] = []
    for page in value.get("pages", []):
        artifacts.extend([
            (page.get("text_path"), page.get("text_sha256"), f"page {page.get('page')} text"),
            (page.get("native_text_path"), page.get("native_text_sha256"), f"page {page.get('page')} native text"),
            (page.get("render_path"), page.get("render_sha256"), f"page {page.get('page')} render"),
        ])
        if page.get("ocr_text_path") is not None or page.get("ocr_text_sha256") is not None:
            artifacts.append((page.get("ocr_text_path"), page.get("ocr_text_sha256"), f"page {page.get('page')} OCR text"))
        if (page.get("ocr_text_path") is None) != (page.get("ocr_text_sha256") is None):
            errors.append(f"page {page.get('page')} OCR path/hash must both be null or both be strings")
        selected = {
            "pdf_text_layer": (page.get("native_text_path"), page.get("native_text_sha256"), "extracted"),
            "ocr": (page.get("ocr_text_path"), page.get("ocr_text_sha256"), "ocr_fallback"),
            "none": (page.get("native_text_path"), page.get("native_text_sha256"), "bounded"),
        }.get(page.get("text_method"))
        if selected and (page.get("text_path"), page.get("text_sha256"), page.get("status")) != selected:
            errors.append(f"page {page.get('page')} selected text does not match its declared method/status")
    for collection in ("tables", "figures", "equations"):
        for row in value.get(collection, []):
            artifacts.append((row.get("crop_path"), row.get("crop_sha256"), row.get("id", collection)))
            transcription = row.get("transcription")
            if isinstance(transcription, dict):
                for field, hash_field, suffix in (
                    ("markdown_path", "markdown_sha256", "candidate Markdown"),
                    ("csv_path", "csv_sha256", "candidate CSV"),
                ):
                    if transcription.get(field) is not None or transcription.get(hash_field) is not None:
                        artifacts.append((transcription.get(field), transcription.get(hash_field), f"{row.get('id')} {suffix}"))
                    if (transcription.get(field) is None) != (transcription.get(hash_field) is None):
                        errors.append(f"{row.get('id')} {field}/{hash_field} must both be null or both be strings")
    proposal = value.get("proposal")
    if isinstance(proposal, dict):
        artifacts.append((proposal.get("path"), proposal.get("sha256"), "MarkItDown proposal"))
    proposals = value.get("proposals", []) if isinstance(value.get("proposals"), list) else []
    proposal_ids = [row.get("id") for row in proposals if isinstance(row, dict)]
    if len(proposal_ids) != len(set(proposal_ids)):
        errors.append("semantic proposal IDs are not unique")
    proposal_engines = [row.get("engine") for row in proposals if isinstance(row, dict)]
    if len(proposal_engines) != len(set(proposal_engines)):
        errors.append("semantic proposal engines are not unique")
    source_sha = value.get("source", {}).get("sha256")
    for proposal_row in proposals:
        if proposal_row.get("input_sha256") != source_sha:
            errors.append(f"{proposal_row.get('id')} input hash differs from the source PDF")
        processing = proposal_row.get("processing", {})
        if proposal_row.get("mode") == "remote":
            if processing.get("manuscript_uploaded") is not True or processing.get("user_authorized") is not True:
                errors.append(f"{proposal_row.get('id')} remote upload lacks affirmative authorization")
            if processing.get("credential_source") != "environment":
                errors.append(f"{proposal_row.get('id')} remote credentials must come from the environment")
            if processing.get("remote_deletion") != "confirmed":
                errors.append(f"{proposal_row.get('id')} remote deletion is not confirmed")
        else:
            if processing.get("manuscript_uploaded") is not False:
                errors.append(f"{proposal_row.get('id')} local backend cannot declare a manuscript upload")
            if processing.get("credential_source") != "none":
                errors.append(f"{proposal_row.get('id')} local backend cannot declare remote credentials")
        for index, artifact in enumerate(proposal_row.get("artifacts", []), 1):
            artifacts.append((
                artifact.get("path"), artifact.get("sha256"),
                f"{proposal_row.get('id', 'proposal')} artifact {index}",
            ))
    for path, expected, label in artifacts:
        verify_artifact(path, expected, label)

    page_pixel_shapes: dict[int, tuple[int, int]] = {}
    dpi = value.get("configuration", {}).get("dpi")
    for page in value.get("pages", []):
        label = f"page {page.get('page')} render"
        try:
            render = regular_file(package_path(review_dir, page.get("render_path")), label)
            width, height, image_format = verified_image_shape(render, label)
        except (OSError, IngestionError, TypeError) as exc:
            errors.append(str(exc))
            continue
        if image_format != "PNG":
            errors.append(f"{label} must be a PNG image")
        if isinstance(dpi, int):
            expected_width = page.get("width_points", 0) * dpi / 72
            expected_height = page.get("height_points", 0) * dpi / 72
            if abs(width - expected_width) > 2 or abs(height - expected_height) > 2:
                errors.append(f"{label} pixel dimensions do not match its PDF geometry and declared DPI")
        page_pixel_shapes[page.get("page")] = (width, height)

    for collection in ("tables", "figures", "equations"):
        for row in value.get(collection, []):
            label = f"{row.get('id')} crop"
            try:
                crop = regular_file(package_path(review_dir, row.get("crop_path")), label)
                width, height, image_format = verified_image_shape(crop, label)
            except (OSError, IngestionError, TypeError) as exc:
                errors.append(str(exc))
                continue
            if image_format != "PNG":
                errors.append(f"{label} must be a PNG image")
            page_shape = page_pixel_shapes.get(row.get("page"))
            if page_shape and (width > page_shape[0] or height > page_shape[1]):
                errors.append(f"{label} is larger than its declared source-page render")

    if value.get("schema_version") in {"0.2", "0.3", "0.4"}:
        configuration = value.get("configuration", {})
        if configuration.get("mathpix") != ("mathpix" in proposal_engines):
            errors.append("Mathpix configuration and proposal inventory disagree")
        if configuration.get("network_services") == "forbidden" and any(
            row.get("mode") == "remote" for row in proposals
        ):
            errors.append("a remote proposal exists although network services are forbidden")
        serialized = json.dumps(value, sort_keys=True).casefold()
        for forbidden_key in ('"app_key"', '"mathpix_app_key"', '"authorization"'):
            if forbidden_key in serialized:
                errors.append("ingestion manifest contains a forbidden credential field")
        reconciliation = value.get("reconciliation", {})
        verify_artifact(
            reconciliation.get("packets_path"), reconciliation.get("packets_sha256"),
            "reconciliation page packets",
        )
        if reconciliation.get("canonical_path") != value.get("markdown", {}).get("path"):
            errors.append("reconciliation canonical path differs from the evidence Markdown")
        if reconciliation.get("canonical_sha256") != value.get("markdown", {}).get("sha256"):
            errors.append("reconciliation canonical hash differs from the evidence Markdown")
        unresolved = reconciliation.get("unresolved", {})
        expected_unresolved = {
            "pages": sum(1 for row in value.get("pages", []) if row.get("status") == "bounded"),
            "tables": len(value.get("tables", [])),
            "figures": len(value.get("figures", [])),
            "equations": len(value.get("equations", [])),
        }
        if unresolved != expected_unresolved:
            errors.append("reconciliation unresolved counts differ from the package inventory")
        packets_path = reconciliation.get("packets_path")
        if isinstance(packets_path, str):
            try:
                packets = strict_json_load(package_path(review_dir, packets_path))
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError, IngestionError) as exc:
                errors.append(f"cannot read reconciliation page packets: {exc}")
            else:
                errors.extend(packet_errors(packets, value))
                expected_packets = build_page_packets(
                    source_sha256=value["source"]["sha256"], pages=value["pages"],
                    blocks=value["blocks"], tables=value["tables"], figures=value["figures"],
                    equations=value["equations"], proposals=value["proposals"],
                    proposal_page_index=load_proposal_page_index(
                        review_dir,
                        str(Path(value["source"]["package_path"]).parent.parent),
                        value["proposals"],
                    ),
                )
                if packets != expected_packets:
                    errors.append("reconciliation page packets are not reproducible from declared evidence")
        expected_reconciliation = "packets_ready"
        if reconciliation.get("status") != expected_reconciliation:
            errors.append("reconciliation status differs from the proposal inventory")

    markdown_path = value.get("markdown", {}).get("path")
    markdown = ""
    if isinstance(markdown_path, str):
        try:
            markdown = package_path(review_dir, markdown_path).read_text(encoding="utf-8")
        except (OSError, UnicodeError, IngestionError) as exc:
            errors.append(f"cannot read Markdown for span verification: {exc}")
        else:
            previous_end = -1
            for block in sorted(value.get("blocks", []), key=lambda row: row.get("markdown_start", -1)):
                start, end = block.get("markdown_start"), block.get("markdown_end")
                if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start or end > len(markdown):
                    errors.append(f"{block.get('id')} has invalid Markdown span")
                    continue
                if start < previous_end:
                    errors.append(f"{block.get('id')} Markdown span overlaps a prior block")
                previous_end = max(previous_end, end)
                if sha256_bytes(markdown[start:end].encode("utf-8")) != block.get("sha256"):
                    errors.append(f"{block.get('id')} Markdown span hash mismatch")
                if markdown[start:end] != block.get("raw_text"):
                    errors.append(f"{block.get('id')} raw text differs from its Markdown span")

    pages = value.get("pages", [])
    expected_pages = value.get("source", {}).get("page_count")
    if [row.get("page") for row in pages] != list(range(1, (expected_pages or 0) + 1)):
        errors.append("page inventory is not complete and ordered")
    page_by_number = {row.get("page"): row for row in pages if isinstance(row, dict)}
    source_id = value.get("source_id")
    expected_fingerprint = pipeline_fingerprint(
        {
            **value.get("configuration", {}),
            "source_id": source_id,
            "source_role": value.get("source_role"),
        },
        value.get("toolchain", {}),
        pipeline_version=value.get("schema_version", PIPELINE_VERSION),
        detector_contract=value.get("detector_contract"),
    )
    if value.get("pipeline_fingerprint") != expected_fingerprint:
        errors.append("pipeline fingerprint does not match the declared configuration and toolchain")
    blocks = value.get("blocks", []) if isinstance(value.get("blocks"), list) else []
    block_ids = [row.get("id") for row in blocks if isinstance(row, dict)]
    if len(block_ids) != len(set(block_ids)):
        errors.append("block IDs are not unique")
    block_by_id = {row.get("id"): row for row in blocks if isinstance(row, dict)}
    for block in blocks:
        block_id, page_number = block.get("id"), block.get("page")
        if not isinstance(block_id, str) or not block_id.startswith(f"{source_id}-PDF-B"):
            errors.append(f"block {block_id} is not qualified by source {source_id}")
        page = page_by_number.get(page_number)
        if page is None:
            errors.append(f"block {block_id} references unknown page {page_number}")
        elif not valid_bbox(block.get("bbox"), page):
            errors.append(f"block {block_id} has invalid or out-of-page bounds")

    for page in pages:
        for row in page.get("unreadable_glyphs", []):
            block = block_by_id.get(row.get("block_id"))
            if row.get("block_id") is not None and (block is None or block.get("page") != page.get("page")):
                errors.append(f"page {page.get('page')} unreadable glyph references unknown block {row.get('block_id')}")

    object_ids: list[str] = []
    for collection, kind in (("tables", "TBL"), ("figures", "FIG"), ("equations", "EQ")):
        for row in value.get(collection, []):
            object_id, page_number = row.get("id"), row.get("page")
            object_ids.append(object_id)
            if not isinstance(object_id, str) or not object_id.startswith(f"{source_id}-PDF-{kind}-"):
                errors.append(f"{collection} object {object_id} is not qualified by source {source_id}")
            page = page_by_number.get(page_number)
            if page is None:
                errors.append(f"object {object_id} references unknown page {page_number}")
            elif not valid_bbox(row.get("bbox"), page):
                errors.append(f"object {object_id} has invalid or out-of-page bounds")
            transcription = row.get("transcription")
            if isinstance(transcription, dict):
                reference = transcription.get("block_id") or transcription.get("caption_block_id")
                if reference is not None:
                    block = block_by_id.get(reference)
                    if block is None:
                        errors.append(f"object {object_id} references unknown block {reference}")
                    elif block.get("page") != page_number:
                        errors.append(f"object {object_id} references a block on another page")
    if len(object_ids) != len(set(object_ids)):
        errors.append("PDF object IDs are not unique")

    for symbol in value.get("symbols", []):
        for field in ("occurrences", "definition_candidates"):
            for occurrence in symbol.get(field, []):
                block = block_by_id.get(occurrence.get("block_id"))
                if block is None:
                    errors.append(f"symbol {symbol.get('symbol')} references unknown block {occurrence.get('block_id')}")
                elif occurrence.get("page") != block.get("page"):
                    errors.append(f"symbol {symbol.get('symbol')} occurrence page differs from its block")
                page = page_by_number.get(occurrence.get("page"))
                if page is not None and not valid_bbox(occurrence.get("bbox"), page):
                    errors.append(f"symbol {symbol.get('symbol')} occurrence has invalid bounds")

    fragment_path = package_dir / "source-manifest.generated.json"
    try:
        fragment = strict_json_load(regular_file(fragment_path, "generated source manifest"))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, IngestionError) as exc:
        errors.append(f"cannot verify generated source manifest: {exc}")
    else:
        sources = fragment.get("sources", []) if isinstance(fragment, dict) else []
        expected_source = sources[0] if len(sources) == 1 and isinstance(sources[0], dict) else {}
        extraction = expected_source.get("extraction", {}) if isinstance(expected_source.get("extraction"), dict) else {}
        if fragment.get("review_id") != value.get("review_id") or expected_source.get("id") != source_id:
            errors.append("generated source manifest identity differs from ingestion.json")
        if expected_source.get("role") != value.get("source_role"):
            errors.append("generated source manifest role differs from ingestion.json")
        if expected_source.get("sha256") != value.get("source", {}).get("sha256"):
            errors.append("generated source manifest source hash differs from ingestion.json")
        if extraction.get("path") != value.get("markdown", {}).get("path") or extraction.get("sha256") != value.get("markdown", {}).get("sha256"):
            errors.append("generated source manifest Markdown differs from ingestion.json")
        if extraction.get("ingestion_manifest_path") != f"{value.get('source', {}).get('package_path', '').rsplit('/source/original.pdf', 1)[0]}/ingestion.json":
            errors.append("generated source manifest ingestion path differs from package location")
        if extraction.get("ingestion_manifest_sha256") != sha256_file(package_dir / "ingestion.json"):
            errors.append("generated source manifest ingestion hash differs from ingestion.json")
        if extraction.get("pipeline_fingerprint") != value.get("pipeline_fingerprint"):
            errors.append("generated source manifest pipeline fingerprint differs from ingestion.json")
        anchors = fragment.get("anchors", []) if isinstance(fragment, dict) else []
        # v0.2 packages created before the coverage trust spine contain only
        # block anchors. Current packages add one full-extraction scope anchor;
        # both layouts remain verifiable, but only the latter can satisfy a new
        # full-review coverage v0.2 receipt without manual manifest repair.
        legacy_layout = len(anchors) == len(blocks)
        current_layout = len(anchors) == len(blocks) + 1
        if not (legacy_layout or current_layout) or len({row.get("id") for row in anchors if isinstance(row, dict)}) != len(anchors):
            errors.append("generated source manifest anchors are incomplete or not unique")
        expected_scope_count: int | None = None
        if current_layout:
            expected_scope_count = 1
        elif legacy_layout:
            expected_scope_count = 0
        scope_count = sum(
            1 for row in anchors
            if isinstance(row, dict) and row.get("kind") == "scope"
        )
        if expected_scope_count is not None and scope_count != expected_scope_count:
            errors.append(
                "generated source manifest must contain exactly one scope anchor in the current layout "
                "and none in the legacy block-only layout"
            )
        for index, (anchor, block) in enumerate(zip(anchors[:len(blocks)], blocks), 1):
            if not isinstance(anchor, dict):
                errors.append(f"generated source anchor {index} is not an object")
                continue
            if anchor.get("id") != source_anchor_id(source_id, index) or anchor.get("source_id") != source_id:
                errors.append(f"generated source anchor {index} is not source-qualified")
            expected_kind = SOURCE_ANCHOR_KIND_BY_BLOCK.get(block.get("kind"), "text_span")
            if anchor.get("kind") != expected_kind:
                errors.append(
                    f"generated source anchor {anchor.get('id')} kind differs from its canonical block"
                )
            if (anchor.get("start_char"), anchor.get("end_char"), anchor.get("content_sha256")) != (
                block.get("markdown_start"), block.get("markdown_end"), block.get("sha256"),
            ):
                errors.append(f"generated source anchor {anchor.get('id')} differs from its canonical block")
        if current_layout:
            scope = anchors[-1]
            if not isinstance(scope, dict) or (
                scope.get("id") != source_anchor_id(source_id, len(blocks) + 1)
                or scope.get("source_id") != source_id
                or scope.get("kind") != "scope"
                or scope.get("start_char") != 0
                or scope.get("end_char") != len(markdown)
                or scope.get("content_sha256") != value.get("markdown", {}).get("sha256")
            ):
                errors.append("generated source scope anchor differs from the authenticated Markdown extraction")

    quality = value.get("quality", {})
    parser_repairs = value.get("parser_repairs", {})
    repair_count = parser_repairs.get("xml_forbidden_control_count", 0)
    repair_codepoints = parser_repairs.get("xml_forbidden_codepoints", [])
    if repair_count == 0 and repair_codepoints:
        errors.append("parser repair codepoints must be empty when no forbidden controls were removed")
    if repair_count == 0 and parser_repairs.get("raw_xhtml_sha256") != parser_repairs.get("parser_input_sha256"):
        errors.append("parser XHTML hashes differ although no forbidden controls were removed")
    if repair_count > 0:
        if not repair_codepoints:
            errors.append("parser repair codepoints are missing for removed forbidden controls")
        if parser_repairs.get("raw_xhtml_sha256") == parser_repairs.get("parser_input_sha256"):
            errors.append("parser XHTML hashes must differ when forbidden controls were removed")
        if not any("XML-forbidden control" in warning for warning in quality.get("warnings", [])):
            errors.append("parser control repair is not disclosed in quality warnings")
    if quality.get("status") == "failed":
        errors.append("ingestion quality status is failed")
    if quality.get("page_count_match") is not ([row.get("page") for row in pages] == list(range(1, (expected_pages or 0) + 1))):
        errors.append("quality.page_count_match is inconsistent with the page inventory")
    if quality.get("all_pages_rendered") is not True:
        errors.append("quality.all_pages_rendered must be true for a committed ingestion")
    if quality.get("all_pages_have_text_or_boundary") is not all(row.get("status") in {"extracted", "ocr_fallback", "bounded"} for row in pages):
        errors.append("quality.all_pages_have_text_or_boundary is inconsistent with page states")
    expected_crop_state = all(isinstance(row.get("crop_sha256"), str) for key in ("tables", "figures", "equations") for row in value.get(key, []))
    if quality.get("object_crops_hashed") is not expected_crop_state:
        errors.append("quality.object_crops_hashed is inconsistent with object declarations")
    expected_span_state = all(
        isinstance(row.get("markdown_start"), int) and isinstance(row.get("markdown_end"), int)
        and 0 <= row["markdown_start"] < row["markdown_end"] <= len(markdown)
        and markdown[row["markdown_start"]:row["markdown_end"]] == row.get("raw_text")
        for row in blocks
    )
    if quality.get("anchor_spans_valid") is not expected_span_state:
        errors.append("quality.anchor_spans_valid is inconsistent with canonical Markdown")
    if not quiet:
        if errors:
            print(f"PDF ingestion verification failed: {len(errors)} error(s)", file=sys.stderr)
            for error in errors:
                print(f"- {error}", file=sys.stderr)
        else:
            print(f"PDF ingestion verified: {package_dir}")
    return errors


def require_package_folder(review_dir: Path) -> None:
    """Catch the reader folder being passed where the package folder belongs."""
    supporting = review_dir / "supporting"
    advice = f"pass {supporting} as the review folder, so that the evidence is stored with the review package"
    if supporting.is_dir():
        raise IngestionError(f"{review_dir} is the folder for the finished reports; {advice}")
    if review_dir.name == "review" and not (review_dir / "run.json").exists():
        print(f"Warning: new reviews keep their files in a supporting folder; {advice}.", file=sys.stderr)


def ingest(args: argparse.Namespace) -> Path:
    if not 1 <= args.max_pages <= MAX_PAGES_HARD:
        raise IngestionError(f"--max-pages must be between 1 and {MAX_PAGES_HARD}")
    if not 1 <= args.max_bytes <= MAX_BYTES_HARD:
        raise IngestionError(f"--max-bytes must be between 1 and {MAX_BYTES_HARD}")
    if not 60 <= args.docling_timeout <= 86_400:
        raise IngestionError("--docling-timeout must be between 60 and 86400 seconds")
    if not re.fullmatch(r"[A-Za-z0-9_+-]{1,64}", args.ocr_language):
        raise IngestionError("--ocr-language must be a Tesseract language code or plus-separated language list")
    if not 60 <= args.mathpix_timeout <= 86_400:
        raise IngestionError("--mathpix-timeout must be between 60 and 86400 seconds")
    if not 0.1 <= args.mathpix_poll_interval <= 60:
        raise IngestionError("--mathpix-poll-interval must be between 0.1 and 60 seconds")
    ensure_core_python_runtime()
    if args.semantic_backend == "docling":
        try:
            docling_status = docling_requirement_status()
        except BackendError as exc:
            raise IngestionError(str(exc)) from exc
        if not docling_status.compatible:
            raise IngestionError(incompatibility_message(docling_status, optional=True))
        if not docling_executable():
            raise IngestionError(
                f"optional backend Docling command is unavailable; install {SKILL_ROOT / 'requirements-docling.txt'}"
            )
    for required in ("pdfinfo", "pdftotext", "pdftoppm"):
        if not command_path(required):
            raise IngestionError(f"{required} is required; install Poppler and run the doctor command")
    if args.ocr != "never" and args.ocr_language != "eng" and command_path("tesseract"):
        # Tesseract itself reads the page in the other languages and reports success.
        missing = sorted(set(filter(None, args.ocr_language.split("+"))) - set(installed_ocr_languages()))
        if missing:
            raise IngestionError(
                f"Tesseract has no data for the OCR language {', '.join(missing)}; install it (brew install "
                "tesseract-lang, or a package such as tesseract-ocr-chi-sim with apt), or pass --ocr never when the "
                "PDF has a sound text layer"
            )
    source_id = validate_source_id(args.source_id)
    source = regular_file(args.pdf, "input PDF")
    if source.suffix.casefold() != ".pdf":
        raise IngestionError("input must use a .pdf extension")
    review_dir = args.review_dir.expanduser().absolute()
    if review_dir.is_symlink():
        raise IngestionError("review directory must not be a symbolic link")
    review_dir = review_dir.resolve()
    require_package_folder(review_dir)
    private_mkdir(review_dir)
    output = args.output if args.output is not None else DEFAULT_OUTPUT_ROOT / source_id
    output_rel = safe_relative(output)
    destination = package_path(review_dir, output_rel)
    source_sha = sha256_file(source)
    if args.mathpix and args.authorize_external_upload != "mathpix":
        raise IngestionError("Mathpix requires --authorize-external-upload mathpix")
    if args.mathpix and not args.accept_mathpix_retention:
        raise IngestionError("Mathpix requires --accept-mathpix-retention")
    if args.mathpix:
        try:
            requests_status = mathpix_http_requirement_status()
        except BackendError as exc:
            raise IngestionError(str(exc)) from exc
        if not requests_status.compatible:
            raise IngestionError(incompatibility_message(requests_status, optional=True))
    configuration = {
        "dpi": args.dpi, "ocr": args.ocr, "ocr_language": args.ocr_language,
        "max_pages": args.max_pages, "max_bytes": args.max_bytes,
        "markitdown_proposal": args.markitdown_proposal,
        "semantic_backend": args.semantic_backend,
        "allow_model_downloads": args.allow_model_downloads,
        "docling_formulas": args.docling_formulas,
        "docling_timeout": args.docling_timeout,
        "docling_device": args.docling_device,
        "mathpix": args.mathpix,
        "mathpix_timeout": args.mathpix_timeout,
        "mathpix_poll_interval": args.mathpix_poll_interval,
        "external_upload_authorization": args.authorize_external_upload,
        "mathpix_retention_accepted": args.accept_mathpix_retention,
        "network_services": "mathpix_authorized" if args.mathpix else "forbidden",
    }
    toolchain = toolchain_for(args)
    detector_contract = object_detector_contract()
    fingerprint = pipeline_fingerprint(
        {**configuration, "source_id": source_id, "source_role": args.role}, toolchain,
        detector_contract=detector_contract,
    )
    existing_manifest = destination / "ingestion.json"
    if existing_manifest.exists() and not args.force:
        try:
            existing = strict_json_load(existing_manifest)
        except Exception:
            existing = {}
        same_request = (
            existing.get("source", {}).get("sha256") == source_sha
            and existing.get("review_id") == args.review_id
            and existing.get("source_id") == source_id
            and existing.get("source_role") == args.role
            and existing.get("configuration") == configuration
            and existing.get("pipeline_fingerprint") == fingerprint
        )
        if same_request and not verify_package(destination, quiet=True):
            print(f"PDF ingestion already current: {destination}")
            return destination
        raise IngestionError(f"output already exists and differs or fails verification: {destination}; use --force to replace atomically")

    parent = destination.parent
    private_mkdir(parent)
    stage: Path | None = Path(tempfile.mkdtemp(prefix=f".{destination.name}.stage-", dir=parent))
    stage.chmod(0o700)
    backup: Path | None = None
    try:
        source_copy = stage / "source/original.pdf"
        private_mkdir(source_copy.parent)
        shutil.copyfile(source, source_copy)
        source_copy.chmod(0o600)
        page_count, encrypted, preflight_warnings = pdf_security_preflight(
            source_copy, max_pages=args.max_pages, max_bytes=args.max_bytes,
        )
        preflight_warnings.extend(inspect_pdf_safety(source_copy))
        renderer_warnings: list[str] = []
        rendered = render_pages(
            source_copy,
            stage / "renders",
            args.dpi,
            page_count,
            warnings=renderer_warnings,
        )
        no_font_data = any("Missing language pack" in warning for warning in renderer_warnings)
        if no_font_data:
            # Poppler adds one line for every piece of text that it left out.
            renderer_warnings = [
                warning for warning in renderer_warnings
                if "No font in show" not in warning and "Unknown font tag" not in warning
            ]
        preflight_warnings.extend(renderer_warnings)
        pages, raw_blocks, parser_repairs = parse_bbox_layout(source_copy, stage, source_id)
        if len(pages) != page_count:
            raise IngestionError(f"bbox extractor returned {len(pages)} pages; PDF declares {page_count}")
        if parser_repairs["xml_forbidden_control_count"]:
            preflight_warnings.append(
                "Poppler bbox XHTML contained "
                f"{parser_repairs['xml_forbidden_control_count']} XML-forbidden control character(s) "
                f"({', '.join(parser_repairs['xml_forbidden_codepoints'])}); removed only from parser input, "
                "while the original PDF and page renders remain authoritative"
            )
        repeated = repeated_margin_blocks(raw_blocks, page_count)
        for block in raw_blocks:
            block["kind"], block["confidence"] = classify_block(block, repeated)
        lost_symbols = {
            row["block_id"] for page in pages for row in page["unreadable_glyphs"] if not only_large_brackets(row)
        }
        for block in raw_blocks:
            if block["id"] in lost_symbols:
                block["confidence"] = "low"

        by_page = page_blocks(raw_blocks)
        for rows in by_page.values():
            for row, above in translated_captions(rows):
                row["kind"], row["translates"] = "paragraph", above["id"]
        equation_groups: dict[int, list[dict[str, Any]]] = {}
        for page in pages:
            joined, alone = numbered_equations(by_page.get(page["page"], []))
            equation_groups[page["page"]] = joined
            for group in joined:
                main = max(group["parts"], key=lambda row: len(row["raw_text"]))
                main["kind"] = "equation_candidate"
                if main["confidence"] == "high":
                    main["confidence"] = "medium"
                # A fragment such as "T X" can pass for a section heading.
                for part in group["parts"]:
                    if part["kind"] == "heading":
                        part["kind"] = "paragraph"
            if alone:
                page["layout_warnings"].append(
                    "no equation was found beside the equation number(s) "
                    + ", ".join(row["raw_text"].strip() for row in alone)
                    + "; read the equation from the page render"
                )
            empty = sum(len(EMPTY_BRACKETS.findall(row["raw_text"])) for row in by_page.get(page["page"], []))
            if empty:
                page["layout_warnings"].append(
                    f"{empty} pair(s) of brackets are empty in the text layer; the symbols in them are probably drawn as "
                    "pictures, and other symbols of this page may be missing too, so read them from the page render"
                )
        page_text: dict[int, tuple[str, str]] = {}
        page_records: list[dict[str, Any]] = []
        ocr_available = bool(command_path("tesseract"))
        glyphs = glyph_texts(source_copy)
        no_unicode = pages_without_unicode(
            glyphs, {number: "".join(row["raw_text"] for row in rows) for number, rows in by_page.items()},
        )
        lost_pages: list[int] = []
        right_to_left: list[int] = []
        overall_warnings = list(preflight_warnings)
        for page in pages:
            number = page["page"]
            native = "\n\n".join(row["raw_text"] for row in by_page.get(number, [])).strip()
            method = "pdf_text_layer"
            text = native
            ocr_text: str | None = None
            script: str | None = None
            warnings: list[str] = []
            warnings.extend(page.get("layout_warnings", []))
            native_controls = controls(native)
            if native_controls:
                warnings.append("native text contains control glyphs: " + ", ".join(native_controls))
            printed = re.sub(r"\s+", "", native)
            visible = len(printed)
            damaged = sum(1 for char in native if damaged_glyph(char))
            # Symbols that Poppler dropped are not in the native text any more.
            dropped = sum(
                1 for row in page["unreadable_glyphs"] for glyph in row["glyphs"]
                if glyph["likely"] != LARGE_BRACKET and not xml_10_character_allowed(chr(int(glyph["codepoint"][2:], 16)))
            )
            if number in no_unicode:
                text = ""
                warnings.append(
                    "the fonts of this page do not say which characters they print, so its text layer is nonsense "
                    "and is not used"
                )
            lost = (
                east_asian_letters("".join(glyphs.get(number, []))) - east_asian_letters(native) if no_font_data else 0
            )
            if lost > 0:
                warnings.append(f"{lost} character(s) of this page are missing: {NO_FONT_DATA}")
            if lost > (visible + lost) * MAX_DAMAGED_SHARE:
                text = ""
                lost_pages.append(number)
            unusable_native = number in no_unicode or columns(printed) < MIN_NATIVE_CHARACTERS or (
                damaged + dropped > (visible + dropped) * MAX_DAMAGED_SHARE
            )
            replace_native = args.ocr == "always" or (args.ocr == "auto" and unusable_native)
            # The render lacks the same characters, so OCR cannot find them.
            should_ocr = number not in lost_pages and (replace_native or (args.ocr == "auto" and damaged > 0))
            if should_ocr and ocr_available:
                ocr_text = extract_ocr(rendered[number - 1], args.ocr_language)
                script = unread_script(rendered[number - 1], args.ocr_language) if ocr_text and replace_native else None
                if script:
                    ocr_text = None
                    warnings.append(
                        f"this page is printed in {script} script, which the OCR language {args.ocr_language} cannot "
                        "read, so the OCR text is not used" + (
                            "" if script in RIGHT_TO_LEFT_SCRIPTS else "; run the ingestion again with --ocr-language "
                            f"and the language of the paper ({' or '.join(OCR_LANGUAGES[script])})"
                        )
                    )
                elif ocr_text and replace_native:
                    text = ocr_text
                    method = "ocr"
                    warnings.append("local OCR selected because native text was absent, sparse, damaged, or OCR was explicitly required")
                elif ocr_text:
                    for row in page["unreadable_glyphs"]:
                        row["ocr_text"] = closest_ocr_line(row["text"], ocr_text)
                    warnings.append(
                        f"native text was kept although {damaged} glyph(s) are unreadable; local OCR text is saved beside it for comparison"
                    )
                else:
                    warnings.append("local OCR returned no text; usable native text was retained when available")
            elif should_ocr and not ocr_available:
                warnings.append("local OCR was indicated but Tesseract is unavailable")
            if script in RIGHT_TO_LEFT_SCRIPTS or mostly_right_to_left(text or native):
                right_to_left.append(number)
            if not text:
                method = "none"
                warnings.append("no usable page text was recovered; use the page render")
            if method == "pdf_text_layer":
                warnings.extend(unreadable_glyph_warnings(page["unreadable_glyphs"]))
            page_text[number] = (text, method)
            native_rel = Path("pages") / f"page-{number:04d}.native.txt"
            private_write(stage / native_rel, (native + ("\n" if native else "")).encode("utf-8"))
            ocr_rel: Path | None = None
            if ocr_text is not None:
                ocr_rel = Path("pages") / f"page-{number:04d}.ocr.txt"
                private_write(stage / ocr_rel, (ocr_text + ("\n" if ocr_text else "")).encode("utf-8"))
            text_rel = ocr_rel if method == "ocr" and ocr_rel is not None else native_rel
            render_rel = Path("renders") / f"page-{number:04d}.png"
            replacement = text.count("�")
            # Pieces of tall brackets are private-use glyphs too, but they are
            # drawn correctly and need no check.
            private_use = sum(1 for char in text if unicodedata.category(char) == "Co" and damaged_glyph(char))
            if replacement:
                warnings.append(f"{replacement} Unicode replacement character(s) require render verification")
            if private_use:
                warnings.append(f"{private_use} private-use glyph(s) require render verification")
            status = "ocr_fallback" if method == "ocr" else "extracted" if method == "pdf_text_layer" else "bounded"
            page_records.append({
                "page": number, "width_points": page["width"], "height_points": page["height"],
                "text_method": method, "text_path": f"{output_rel}/{text_rel.as_posix()}",
                "text_sha256": sha256_file(stage / text_rel),
                "native_text_path": f"{output_rel}/{native_rel.as_posix()}",
                "native_text_sha256": sha256_file(stage / native_rel),
                "ocr_text_path": f"{output_rel}/{ocr_rel.as_posix()}" if ocr_rel is not None else None,
                "ocr_text_sha256": sha256_file(stage / ocr_rel) if ocr_rel is not None else None,
                "render_path": f"{output_rel}/{render_rel.as_posix()}", "render_sha256": sha256_file(stage / render_rel),
                "character_count": len(text), "replacement_character_count": replacement,
                "private_use_character_count": private_use, "status": status, "warnings": warnings,
                "unreadable_glyphs": page["unreadable_glyphs"], "margin_line_numbers": page["margin_line_numbers"],
            })
            overall_warnings.extend(f"page {number}: {warning}" for warning in warnings)
        if 2 * len(lost_pages) > page_count:
            raise IngestionError(f"most text of this PDF is missing: {NO_FONT_DATA}")
        if 2 * len(right_to_left) > page_count:
            raise IngestionError(
                "this manuscript is mostly in Arabic, Hebrew, or another script written from right to left. These "
                "languages are not supported: their text comes out of a PDF in reverse order, and the report cannot "
                "print it. If the paper also exists in a language written from left to right, use that version"
            )
        numbered_pages = [page["page"] for page in pages if page["margin_line_numbers"]]
        if numbered_pages:
            overall_warnings.append(
                f"margin line numbers on PDF page(s) {page_ranges(numbered_pages)} were left out of the reading surface; "
                "each page record lists them with their height on the page"
            )

        markdown, blocks = build_markdown(pages, raw_blocks, page_text, source_id)
        private_write(stage / "manuscript.md", markdown.encode("utf-8"))
        # When OCR text (or a boundary note) replaces a page, its native blocks
        # are not in the package. Records made from them point to the page block.
        emitted = {row["id"] for row in blocks}
        page_block = {row["page"]: row["id"] for row in blocks if row["kind"] in {"ocr_text", "bounded_page"}}
        block_ids = {row["id"]: row["id"] if row["id"] in emitted else page_block[row["page"]] for row in raw_blocks}
        for page in pages:
            for row in page["unreadable_glyphs"]:
                row["block_id"] = block_ids.get(row["block_id"])
        tables, figures, equations, detection_warnings = create_objects(
            stage, output_rel, source_id, source_copy, pages, raw_blocks, rendered,
            block_ids, equation_groups, overall_warnings,
        )
        overall_warnings.extend(detection_warnings)
        symbols = symbol_inventory(blocks)
        proposal: dict[str, Any] | None = None
        proposals: list[dict[str, Any]] = []
        if args.markitdown_proposal:
            proposal_text = run_markitdown_proposal(source_copy)
            proposal_relative = Path("proposals/markitdown.md")
            private_write(stage / proposal_relative, proposal_text.encode("utf-8"))
            proposal = {
                "path": f"{output_rel}/{proposal_relative.as_posix()}",
                "sha256": sha256_file(stage / proposal_relative),
                "engine": "markitdown", "version": toolchain["proposal"]["version"], "authoritative": False,
                "warnings": [
                    "This optional local proposal is not canonical evidence and must not replace render-backed verification."
                ],
            }
            proposals.append({
                "id": "PRP-MARKITDOWN", "engine": "markitdown",
                "version": toolchain["proposal"]["version"], "role": "semantic_structure",
                "mode": "local", "authoritative": False, "input_sha256": source_sha,
                "artifacts": [{
                    "path": proposal["path"], "sha256": proposal["sha256"],
                    "media_type": "text/markdown",
                }],
                "model_revisions": [],
                "processing": {
                    "manuscript_uploaded": False, "user_authorized": True,
                    "credential_source": "none", "retention_policy": None,
                    "remote_deletion": "not_applicable", "request_id": None,
                },
                "warnings": proposal["warnings"],
            })
        docling_warning: str | None = None
        if args.semantic_backend in {"auto", "docling"}:
            try:
                proposals.append(run_docling(
                    source_copy, stage, output_rel,
                    allow_model_downloads=args.allow_model_downloads,
                    enrich_formulas=args.docling_formulas,
                    timeout=args.docling_timeout,
                    device=args.docling_device,
                ))
            except BackendError as exc:
                if args.semantic_backend == "docling":
                    raise IngestionError(str(exc)) from exc
                docling_warning = f"Docling auto proposal was unavailable: {exc}"
                overall_warnings.append(docling_warning)
        if args.mathpix:
            try:
                proposals.append(run_mathpix(
                    source_copy, stage, output_rel,
                    app_id=os.environ.get("MATHPIX_APP_ID", ""),
                    app_key=os.environ.get("MATHPIX_APP_KEY", ""),
                    timeout=args.mathpix_timeout,
                    poll_interval=args.mathpix_poll_interval,
                    expected_pages=page_count,
                ))
            except BackendError as exc:
                raise IngestionError(str(exc)) from exc
        proposal_page_index = load_proposal_page_index(stage, output_rel, proposals)
        packets = build_page_packets(
            source_sha256=source_sha, pages=page_records, blocks=blocks,
            tables=tables, figures=figures, equations=equations, proposals=proposals,
            proposal_page_index=proposal_page_index,
        )
        packets_relative = Path("reconciliation/page-packets.json")
        private_write(stage / packets_relative, canonical_json(packets))
        bounded_pages = [row["page"] for row in page_records if row["status"] == "bounded"]
        if bounded_pages:
            overall_warnings.append("pages without usable text: " + ", ".join(map(str, bounded_pages)))
        if any(row["status"] == "bounded" for row in equations):
            overall_warnings.append("equation transcriptions remain render-backed and bounded until verified")
        manifest = {
            "schema_version": PIPELINE_VERSION, "review_id": args.review_id, "source_id": source_id,
            "source_role": args.role, "pipeline_fingerprint": fingerprint,
            "detector_contract": detector_contract,
            "parser_repairs": parser_repairs,
            "source": {"original_name": source.name, "package_path": f"{output_rel}/source/original.pdf",
                       "sha256": source_sha, "page_count": page_count, "encrypted": encrypted},
            "toolchain": toolchain,
            "configuration": configuration,
            "markdown": {"path": f"{output_rel}/manuscript.md", "sha256": sha256_file(stage / "manuscript.md"), "normalization": "none"},
            "pages": page_records, "blocks": blocks, "tables": tables, "figures": figures,
            "equations": equations, "symbols": symbols, "proposal": proposal,
            "proposals": proposals,
            "reconciliation": {
                "status": "packets_ready",
                "policy": "render_authority_native_glyph_preservation",
                "canonical_path": f"{output_rel}/manuscript.md",
                "canonical_sha256": sha256_file(stage / "manuscript.md"),
                "packets_path": f"{output_rel}/{packets_relative.as_posix()}",
                "packets_sha256": sha256_file(stage / packets_relative),
                "unresolved": {
                    "pages": len(bounded_pages),
                    "tables": len(tables),
                    "figures": len(figures),
                    "equations": len(equations),
                },
                "warnings": [
                    "Backend proposals have not been promoted automatically; reconcile disagreements against page renders before relying on load-bearing content."
                ] if proposals else [
                    "No semantic proposal backend ran; use native text only within its recorded evidence boundary."
                ],
            },
            "quality": {
                "status": "bounded" if bounded_pages or detection_warnings else "ready_for_review",
                "page_count_match": len(page_records) == page_count,
                "all_pages_rendered": len(rendered) == page_count,
                "all_pages_have_text_or_boundary": len(page_records) == page_count,
                "object_crops_hashed": all(row.get("crop_sha256") for rows in (tables, figures, equations) for row in rows),
                "anchor_spans_valid": all(markdown[row["markdown_start"]:row["markdown_end"]] == row["raw_text"] for row in blocks),
                "requires_visual_verification": True,
                "warnings": sorted(set(overall_warnings)),
            },
        }
        errors = validate_schema(manifest)
        if errors:
            raise IngestionError("generated ingestion manifest failed schema validation:\n- " + "\n- ".join(errors))
        ingestion_bytes = canonical_json(manifest)
        private_write(stage / "ingestion.json", ingestion_bytes)
        source_manifest = build_source_manifest(
            args.review_id, source_id, args.role, output_rel, source_sha, markdown, blocks,
            sha256_bytes(ingestion_bytes), manifest["pipeline_fingerprint"],
        )
        private_write(stage / "source-manifest.generated.json", canonical_json(source_manifest))

        if destination.exists():
            if destination.is_symlink() or not destination.is_dir():
                raise IngestionError(f"refusing unsafe existing output: {destination}")
            backup = parent / f".{destination.name}.backup-{os.getpid()}"
            if backup.exists():
                raise IngestionError(f"temporary backup already exists: {backup}")
            destination.rename(backup)
        stage.rename(destination)
        stage = None
        errors = verify_package(destination, quiet=True)
        if errors:
            if destination.exists():
                shutil.rmtree(destination)
            if backup and backup.exists():
                backup.rename(destination)
            raise IngestionError(
                "committed ingestion failed verification:\n- " + "\n- ".join(errors)
                + "\nThe new output was discarded. Retry once with --ocr never. If that fails as well, read the "
                "original PDF and its page renders directly, record the "
                "failed ingestion as a bounded limitation in the review, and report this message as a skill issue."
            )
        if backup and backup.exists():
            shutil.rmtree(backup)
        print(f"PDF ingestion created: {destination}")
        print(f"Markdown reading surface: {destination / 'manuscript.md'}")
        print(f"Pages: {page_count}; tables: {len(tables)}; figures: {len(figures)}; equation candidates: {len(equations)}")
        print("Semantic proposals: " + (", ".join(row["engine"] for row in proposals) if proposals else "none"))
        return destination
    finally:
        if stage is not None and stage.exists() and stage.is_dir():
            shutil.rmtree(stage, ignore_errors=True)
        if backup and backup.exists() and not destination.exists():
            backup.rename(destination)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Report local PDF ingestion capabilities")
    ingest_parser = commands.add_parser("ingest", help="Create a verified PDF transcription package")
    ingest_parser.add_argument("pdf", type=Path)
    ingest_parser.add_argument("review_dir", type=Path, help="Review package root")
    ingest_parser.add_argument("--review-id", required=True)
    ingest_parser.add_argument("--source-id", default="SRC-01")
    ingest_parser.add_argument(
        "--role", choices=("manuscript", "appendix", "supplement"), default="manuscript",
        help="Role written to the generated source-manifest fragment",
    )
    ingest_parser.add_argument(
        "--output", type=Path, default=None,
        help="Safe path relative to review_dir (default: evidence/pdf-ingestion/SOURCE-ID)",
    )
    ingest_parser.add_argument("--dpi", type=int, default=250, choices=range(150, 401), metavar="150..400")
    ingest_parser.add_argument("--ocr", choices=("auto", "never", "always"), default="auto")
    ingest_parser.add_argument(
        "--ocr-language", default="eng",
        help="Tesseract language code or plus-separated list used for local prose OCR (default: eng)",
    )
    ingest_parser.add_argument(
        "--max-pages", type=int, default=MAX_PAGES_DEFAULT,
        help=f"maximum source pages (default {MAX_PAGES_DEFAULT}; hard limit {MAX_PAGES_HARD})",
    )
    ingest_parser.add_argument(
        "--max-bytes", type=int, default=MAX_BYTES_DEFAULT,
        help=f"maximum PDF bytes (default {MAX_BYTES_DEFAULT}; hard limit {MAX_BYTES_HARD})",
    )
    ingest_parser.add_argument(
        "--markitdown-proposal", action="store_true",
        help="Write a non-authoritative local MarkItDown proposal when the command is installed",
    )
    ingest_parser.add_argument(
        "--semantic-backend", choices=("none", "auto", "docling"), default="auto",
        help="Local semantic proposal backend; auto records a bounded fallback when unavailable",
    )
    ingest_parser.add_argument(
        "--allow-model-downloads", action="store_true",
        help="Allow Docling to download model artifacts; the manuscript itself remains local",
    )
    ingest_parser.add_argument(
        "--docling-formulas", action="store_true",
        help="Enable Docling formula enrichment (slow on unsupported accelerators)",
    )
    ingest_parser.add_argument("--docling-timeout", type=int, default=1_200)
    ingest_parser.add_argument("--docling-device", choices=("auto", "cpu", "mps", "cuda", "xpu"), default="auto")
    ingest_parser.add_argument(
        "--mathpix", action="store_true",
        help="Upload the complete PDF to Mathpix v3/pdf as a non-authoritative premium proposal",
    )
    ingest_parser.add_argument(
        "--authorize-external-upload", choices=("mathpix",), default=None,
        help="Explicitly authorize the named remote provider to receive this PDF",
    )
    ingest_parser.add_argument(
        "--accept-mathpix-retention", action="store_true",
        help="Acknowledge Mathpix endpoint retention terms before upload",
    )
    ingest_parser.add_argument("--mathpix-timeout", type=int, default=1_800)
    ingest_parser.add_argument("--mathpix-poll-interval", type=float, default=2.0)
    ingest_parser.add_argument("--force", action="store_true", help="Atomically replace a stale ingestion package")
    check = commands.add_parser("check", help="Validate hashes, paths, pages, and Markdown spans")
    check.add_argument("package_dir", type=Path)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "doctor":
            return doctor()
        if args.command == "check":
            ensure_core_python_runtime()
            return 1 if verify_package(args.package_dir) else 0
        ingest(args)
        return 0
    except (IngestionError, OSError, ValueError) as exc:
        print(f"PDF ingestion failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    from cli_io import configure_utf8_stdio

    configure_utf8_stdio()
    raise SystemExit(main())
