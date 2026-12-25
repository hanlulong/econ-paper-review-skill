#!/usr/bin/env bash

set -euo pipefail

MODE="global"
PLATFORM=""
TARGET=""
DRY_RUN=0
MODE_SEEN=""
PLATFORM_SEEN=""
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
REPO_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." 2>/dev/null && pwd || true)"
TEMP_DIR=""
ACTIVE_STAGE=""
ACTIVE_BACKUP=""
ACTIVE_DESTINATION=""
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$"
BACKUP_ROOT="$HOME/.openeconai/backups/econ-review/$RUN_ID"
BACKUPS_CREATED=0

usage() {
  cat <<'EOF'
Install econ-review for Claude Code and/or Codex.

Usage:
  ./scripts/install.sh [--global | --local [directory]] [--all | --claude | --codex] [--dry-run]
  ./scripts/install.sh --setup [managed-setup options]

Examples:
  ./scripts/install.sh --global --codex
  ./scripts/install.sh --global --all
  ./scripts/install.sh --local /path/to/project --all
  ./scripts/install.sh --local . --codex --dry-run
  ./scripts/install.sh --setup --global --all --with-review-desk

The default command preserves the lightweight copy-only installer. --setup
delegates to the cross-platform Python installer, which creates or reuses a
managed core runtime and checks Poppler. Native Windows users should run:
  python scripts\install_econ_review.py --global --all --with-review-desk

The explicit --with-review-desk option installs a verified prebuilt viewer and
loopback-only Python launcher. It does not require Node.js or npm. Omit that
option to skip Review Desk.

Local checkouts install directly. Remote installation is disabled unless both
ECON_REVIEW_ARCHIVE_URL (HTTPS) and ECON_REVIEW_ARCHIVE_SHA256 (64 hex digits)
are supplied. The archive checksum, embedded release manifest, every file hash,
and every extraction path are verified before installation.
EOF
}

fail() {
  echo "econ-review installer: $*" >&2
  exit 1
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "$1 is required"
}

# Find a Python 3.10 or newer. On macOS, `python3` is often the system 3.9 even
# after a newer Python is installed, so also try the versioned names, including
# the ones uv installs in ~/.local/bin.
PYTHON=""
select_python() {
  local candidate
  for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10 \
    "${HOME:-}/.local/bin/python3.14" "${HOME:-}/.local/bin/python3.13" \
    "${HOME:-}/.local/bin/python3.12" "${HOME:-}/.local/bin/python3.11" \
    "${HOME:-}/.local/bin/python3.10"; do
    command -v "$candidate" >/dev/null 2>&1 || continue
    if "$candidate" - >/dev/null 2>&1 <<'PY'
import sys

raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY
    then
      PYTHON="$(command -v "$candidate")"
      return 0
    fi
  done
  return 1
}

SETUP_REQUESTED=0
SETUP_ARGS=()
for argument in "$@"; do
  if [ "$argument" = "--setup" ]; then
    SETUP_REQUESTED=1
  else
    SETUP_ARGS+=("$argument")
  fi
done
if [ "$SETUP_REQUESTED" -eq 1 ]; then
  select_python || fail "Python 3.10 or newer is required; on macOS, install Python 3.13 or 3.14 from https://www.python.org/downloads/macos/ or run 'brew install python@3.12' or 'uv python install 3.12', then rerun this script"
  [ -n "$REPO_ROOT" ] && [ -f "$REPO_ROOT/scripts/install_econ_review.py" ] \
    || fail "--setup requires a complete local checkout; run scripts/install_econ_review.py from the repository"
  # Bash before 4.4 (macOS ships 3.2) treats an empty array as unset under set -u.
  exec "$PYTHON" "$REPO_ROOT/scripts/install_econ_review.py" ${SETUP_ARGS[@]+"${SETUP_ARGS[@]}"}
fi

set_mode() {
  [ -z "$MODE_SEEN" ] || [ "$MODE_SEEN" = "$1" ] || fail "choose only one of --global and --local"
  MODE_SEEN="$1"
  MODE="$1"
}

set_platform() {
  [ -z "$PLATFORM_SEEN" ] || [ "$PLATFORM_SEEN" = "$1" ] || fail "choose only one of --all, --claude, and --codex"
  PLATFORM_SEEN="$1"
  PLATFORM="$1"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --global)
      set_mode global
      shift
      ;;
    --local)
      set_mode local
      shift
      if [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; then
        TARGET="$1"
        shift
      fi
      ;;
    --all)
      set_platform all
      shift
      ;;
    --claude)
      set_platform claude
      shift
      ;;
    --codex)
      set_platform codex
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    --*)
      fail "unknown option: $1"
      ;;
    *)
      fail "unexpected argument: $1"
      ;;
  esac
done

[ -n "$PLATFORM" ] || fail "choose exactly one of --claude, --codex, or --all"

if [ "$MODE" = "global" ]; then
  if { [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "claude" ]; } && [ -n "${CLAUDE_CONFIG_DIR:-}" ]; then
    case "$CLAUDE_CONFIG_DIR" in
      /*) ;;
      *) fail "CLAUDE_CONFIG_DIR must be an absolute path" ;;
    esac
  fi
  if { [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "codex" ]; } && [ -n "${CODEX_HOME:-}" ]; then
    case "$CODEX_HOME" in
      /*) ;;
      *) fail "CODEX_HOME must be an absolute path when inspected for legacy migration" ;;
    esac
  fi
fi

cleanup() {
  status=$?
  if [ -n "$ACTIVE_BACKUP" ] && [ -e "$ACTIVE_BACKUP" ] && [ -n "$ACTIVE_DESTINATION" ]; then
    rm -rf -- "$ACTIVE_DESTINATION"
    mv -- "$ACTIVE_BACKUP" "$ACTIVE_DESTINATION" || true
  elif [ -n "$ACTIVE_DESTINATION" ] && [ -n "$ACTIVE_STAGE" ] && [ ! -e "$ACTIVE_STAGE" ]; then
    # A signal may arrive after the stage was renamed but before the commit
    # markers were cleared. Restore the prior absence in that narrow window.
    rm -rf -- "$ACTIVE_DESTINATION"
  fi
  if [ -n "$ACTIVE_STAGE" ] && [ -e "$ACTIVE_STAGE" ]; then
    rm -rf -- "$ACTIVE_STAGE"
  fi
  if [ -n "$TEMP_DIR" ] && [ -d "$TEMP_DIR" ]; then
    rm -rf -- "$TEMP_DIR"
  fi
  return "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

validate_skill_tree() {
  "$PYTHON" - "$1" <<'PY'
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
if not root.is_dir() or root.is_symlink():
    raise SystemExit("source econ-review tree is missing or is a symbolic link")
skill = root / "SKILL.md"
if not skill.is_file() or skill.is_symlink():
    raise SystemExit("source econ-review tree is missing a safe SKILL.md")
try:
    text = skill.read_text(encoding="utf-8")
except UnicodeDecodeError as exc:
    raise SystemExit(f"SKILL.md is not UTF-8: {exc}")
if "\nname: econ-review\n" not in f"\n{text}":
    raise SystemExit("SKILL.md has the wrong name")
license_path = root / "LICENSE"
if not license_path.is_file() or license_path.is_symlink():
    raise SystemExit("source econ-review tree is missing a safe LICENSE")
try:
    license_text = license_path.read_text(encoding="utf-8")
except UnicodeDecodeError as exc:
    raise SystemExit(f"LICENSE is not UTF-8: {exc}")
if not license_text.strip():
    raise SystemExit("LICENSE must not be empty")
for current, directories, files in os.walk(root, followlinks=False):
    for name in [*directories, *files]:
        path = Path(current, name)
        if path.is_symlink():
            raise SystemExit(f"source tree contains a symbolic link: {path.relative_to(root)}")
        if (
            name == ".env"
            or (name.startswith(".env.") and name != ".env.example")
            or path.suffix.casefold() in {".key", ".pem", ".p12"}
        ):
            raise SystemExit(f"source tree contains a credential-bearing file: {path.relative_to(root)}")
PY
}

# Usage: discard_bytecode_caches DESTINATION
# A current copy may hold __pycache__ folders from running the installed
# scripts. They are not verified source, so delete them rather than let Python
# load bytecode in place of the checked .py files.
discard_bytecode_caches() {
  "$PYTHON" - "$1" <<'PY'
import os
import shutil
import stat
import sys
from pathlib import Path

root = Path(sys.argv[1])
caches = []
for current, directories, _files in os.walk(root, followlinks=False):
    for name in list(directories):
        path = Path(current) / name
        metadata = path.lstat()
        if name != "__pycache__" or stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            continue
        entries = list(path.iterdir())
        if all(
            stat.S_ISREG(entry.lstat().st_mode) and entry.name.endswith((".pyc", ".pyo"))
            for entry in entries
        ):
            caches.append(path)
            directories.remove(name)
for cache in caches:
    shutil.rmtree(cache)
PY
}

# Usage: skill_tree_is_current SOURCE DESTINATION [plugin-shaped]
# Compares DESTINATION with the standalone layout of SOURCE, which omits the
# native-plugin payload. "plugin-shaped" compares with the complete source
# tree instead, which is how releases before 0.3.0 copied standalone skills.
skill_tree_is_current() {
  "$PYTHON" - "$1" "$2" "${3:-standalone}" <<'PY'
import fnmatch
import hashlib
import os
import stat
import sys
from pathlib import Path

source, destination = map(Path, sys.argv[1:3])
plugin_shaped = sys.argv[3] == "plugin-shaped"
ignore_patterns = (
    ".DS_Store", "__pycache__", "*.pyc", "*.pyo",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
)
plugin_only_roots = {".claude-plugin", ".codex-plugin", "skills"}


def ignored(name):
    return any(fnmatch.fnmatch(name, pattern) for pattern in ignore_patterns)


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


# What running the installed skill or the Python installer leaves behind in a
# destination. Neither is a user edit, so neither makes an otherwise current
# copy look modified.
generated_root_files = {".econ-review-install.json", ".econ-review-runtime.json"}


def bytecode_cache(path):
    metadata = path.lstat()
    if path.name != "__pycache__" or stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        return False
    for entry in path.iterdir():
        entry_metadata = entry.lstat()
        if not stat.S_ISREG(entry_metadata.st_mode) or not entry.name.endswith((".pyc", ".pyo")):
            return False
        if not (path.parent / (entry.name.split(".", 1)[0] + ".py")).is_file():
            return False
    return True


def manifest(root, *, ignore_source_artifacts, ignore_run_artifacts=False):
    if not root.is_dir() or root.is_symlink():
        raise OSError("tree root is missing or unsafe")
    records = {}
    for current, directories, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        kept_directories = []
        for name in directories:
            if ignore_source_artifacts and ignored(name):
                continue
            if ignore_run_artifacts and bytecode_cache(current_path / name):
                continue
            if (
                ignore_source_artifacts
                and not plugin_shaped
                and current_path == root
                and name in plugin_only_roots
            ):
                continue
            path = current_path / name
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise OSError("tree contains an unsafe directory")
            relative = path.relative_to(root).as_posix()
            records[f"directory:{relative}"] = stat.S_IMODE(metadata.st_mode)
            kept_directories.append(name)
        directories[:] = kept_directories
        for name in files:
            if ignore_source_artifacts and ignored(name):
                continue
            if ignore_run_artifacts and current_path == root and name in generated_root_files:
                continue
            path = current_path / name
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                raise OSError("tree contains an unsafe file")
            relative = path.relative_to(root).as_posix()
            records[f"file:{relative}"] = (
                stat.S_IMODE(metadata.st_mode),
                metadata.st_size,
                digest(path),
            )
    return records


try:
    current = manifest(source, ignore_source_artifacts=True) == manifest(
        destination,
        ignore_source_artifacts=False,
        ignore_run_artifacts=True,
    )
except OSError:
    current = False
raise SystemExit(0 if current else 1)
PY
}

backup_name() {
  printf '%s' "$1" | sed 's#[^A-Za-z0-9._-]#_#g'
}

preserve_copy() {
  source_path="$1"
  original_path="$2"
  name="$(backup_name "$original_path")"
  name_length="${#name}"
  if [ "$name_length" -gt 160 ]; then
    name_offset=$((name_length - 160))
    name="${name:$name_offset:160}"
  fi
  path_hash="$("$PYTHON" - "$original_path" <<'PY'
import hashlib
import sys

print(hashlib.sha256(sys.argv[1].encode("utf-8")).hexdigest()[:12])
PY
)"
  name="$name-$path_hash"
  central_backup="$BACKUP_ROOT/$name"
  unsafe_ancestor="$(skill_destination_is_safe "$central_backup")" \
    && central_safe=1 \
    || central_safe=0
  if [ "$central_safe" -eq 1 ]; then
    if mkdir -p "$BACKUP_ROOT" && mv -- "$source_path" "$central_backup"; then
      BACKUPS_CREATED=1
      echo "Preserved prior copy: $central_backup"
      return 0
    fi
  fi
  original_parent="$(dirname -- "$original_path")"
  if [ "$(basename -- "$original_parent")" != "skills" ]; then
    return 1
  fi
  client_root="$(dirname -- "$original_parent")"
  local_backup="$client_root/.openeconai-inactive/econ-review/$RUN_ID/$name"
  unsafe_ancestor="$(skill_destination_is_safe "$local_backup")" \
    || return 1
  mkdir -p "$(dirname -- "$local_backup")" || return 1
  if mv -- "$source_path" "$local_backup"; then
    BACKUPS_CREATED=1
    echo "Preserved prior copy on its original volume: $local_backup"
    return 0
  fi
  return 1
}

paths_overlap() {
  "$PYTHON" - "$1" "$2" <<'PY'
import os
import sys
from pathlib import Path

try:
    if os.path.samefile(sys.argv[1], sys.argv[2]):
        raise SystemExit(0)
except OSError:
    pass


def forms(raw):
    path = Path(raw).expanduser()
    values = (path.absolute(), path.resolve(strict=False))
    return [os.path.normcase(os.path.normpath(str(value))) for value in values]


def contains(left, right):
    try:
        return os.path.commonpath((left, right)) in {left, right}
    except (OSError, ValueError):
        return False


first = forms(sys.argv[1])
second = forms(sys.argv[2])
raise SystemExit(0 if any(contains(left, right) for left in first for right in second) else 1)
PY
}

legacy_parent_is_safe() {
  "$PYTHON" - "$1" "$HOME" "${CODEX_HOME:-$HOME/.codex}" <<'PY'
import os
import stat
import sys
from pathlib import Path

legacy = Path(os.path.abspath(os.path.expanduser(sys.argv[1])))
home = Path(os.path.abspath(os.path.expanduser(sys.argv[2])))
configured = Path(os.path.abspath(os.path.expanduser(sys.argv[3])))
boundary = home if legacy == home or home in legacy.parents else configured
path = legacy.parent
while True:
    try:
        metadata = path.lstat()
    except OSError:
        pass
    else:
        attributes = getattr(metadata, "st_file_attributes", 0)
        if stat.S_ISLNK(metadata.st_mode) or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
            print(path)
            raise SystemExit(1)
    if path == boundary:
        break
    if boundary not in path.parents:
        print(path)
        raise SystemExit(1)
    path = path.parent
PY
}

skill_destination_is_safe() {
  "$PYTHON" - "$1" "$HOME" <<'PY'
import os
import stat
import sys
from pathlib import Path

destination = Path(os.path.abspath(os.path.expanduser(sys.argv[1])))
home = Path(os.path.abspath(os.path.expanduser(sys.argv[2])))
try:
    boundary = Path(os.path.commonpath((str(home), str(destination.parent))))
except ValueError:
    boundary = Path(destination.anchor)
candidate = boundary
for part in destination.parent.relative_to(boundary).parts:
    candidate = candidate / part
    try:
        metadata = candidate.lstat()
    except OSError:
        continue
    attributes = getattr(metadata, "st_file_attributes", 0)
    if (
        stat.S_ISLNK(metadata.st_mode)
        or attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        or not stat.S_ISDIR(metadata.st_mode)
    ):
        print(candidate)
        raise SystemExit(1)
PY
}

verify_and_extract_archive() {
  archive="$1"
  expected_sha="$2"
  destination="$3"
  "$PYTHON" - "$archive" "$expected_sha" "$destination" <<'PY'
import hashlib
import json
import re
import stat
import sys
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath

archive_path = Path(sys.argv[1])
expected_sha = sys.argv[2].lower()
destination = Path(sys.argv[3])
if archive_path.stat().st_size > 100 * 1024 * 1024:
    raise SystemExit("release archive exceeds the 100 MiB safety limit")
if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
    raise SystemExit("ECON_REVIEW_ARCHIVE_SHA256 must be exactly 64 hexadecimal digits")
actual_sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
if actual_sha != expected_sha:
    raise SystemExit(f"archive SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")

WINDOWS_RESERVED_BASENAMES = frozenset(
    {"con", "prn", "aux", "nul", "clock$"}
    | {f"com{number}" for number in range(1, 10)}
    | {f"lpt{number}" for number in range(1, 10)}
)

def safe_name(raw):
    if (
        not raw
        or "\\" in raw
        or ":" in raw
        or raw.startswith("/")
        or raw != unicodedata.normalize("NFC", raw)
        or any(ord(character) < 32 or ord(character) == 127 for character in raw)
    ):
        raise SystemExit(f"unsafe archive path: {raw!r}")
    path = PurePosixPath(raw)
    if (
        path.is_absolute()
        or ".." in path.parts
        or any(
            part in {"", "."}
            or part != part.strip()
            or part.endswith(".")
            or part.split(".", 1)[0].casefold() in WINDOWS_RESERVED_BASENAMES
            for part in path.parts
        )
    ):
        raise SystemExit(f"unsafe archive path: {raw!r}")
    if raw != path.as_posix():
        raise SystemExit(f"non-canonical archive path: {raw!r}")
    return path

with zipfile.ZipFile(archive_path) as archive:
    infos = archive.infolist()
    if not infos:
        raise SystemExit("release archive is empty")
    if len(infos) > 2000:
        raise SystemExit("release archive contains too many entries")
    if sum(info.file_size for info in infos) > 200 * 1024 * 1024:
        raise SystemExit("release archive exceeds the 200 MiB uncompressed safety limit")
    names = []
    folded = set()
    for info in infos:
        path = safe_name(info.filename)
        if info.flag_bits & 0x1:
            raise SystemExit(f"encrypted archive entry is not allowed: {info.filename}")
        if info.file_size > 20 * 1024 * 1024:
            raise SystemExit(f"archive entry exceeds the 20 MiB safety limit: {info.filename}")
        if info.is_dir():
            raise SystemExit(f"explicit directory entries are not allowed: {info.filename}")
        mode = info.external_attr >> 16
        kind = stat.S_IFMT(mode)
        if kind not in {0, stat.S_IFREG}:
            raise SystemExit(f"non-regular archive entry is not allowed: {info.filename}")
        folded_name = unicodedata.normalize("NFC", path.as_posix()).casefold()
        if folded_name in folded:
            raise SystemExit(f"duplicate or case-colliding archive entry: {info.filename}")
        folded.add(folded_name)
        names.append(path)
    roots = {path.parts[0] for path in names}
    if roots != {"econ-paper-review-skill"}:
        raise SystemExit("archive must contain exactly one econ-paper-review-skill root")
    manifest_name = "econ-paper-review-skill/RELEASE-MANIFEST.json"
    if manifest_name not in {path.as_posix() for path in names}:
        raise SystemExit("archive is missing RELEASE-MANIFEST.json")
    def reject_duplicate_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f"duplicate JSON key: {key}")
            value[key] = item
        return value
    def reject_json_constant(value):
        raise ValueError(f"non-standard JSON numeric constant: {value}")
    try:
        manifest = json.loads(
            archive.read(manifest_name),
            object_pairs_hook=reject_duplicate_pairs,
            parse_constant=reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"invalid release manifest: {exc}")
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"archive_format_version", "file_contract_sha256", "files", "package"}
        or manifest.get("archive_format_version") != 1
    ):
        raise SystemExit("unsupported release manifest format")
    if manifest.get("package") != "econ-paper-review-skill":
        raise SystemExit("release manifest has the wrong package name")
    contract_digest = manifest.get("file_contract_sha256")
    if not isinstance(contract_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", contract_digest):
        raise SystemExit("release manifest has an invalid file-contract hash")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise SystemExit("release manifest files must be a non-empty array")
    expected_names = {manifest_name}
    records = {}
    previous = ""
    for record in files:
        if not isinstance(record, dict) or set(record) != {"mode", "path", "sha256", "size"}:
            raise SystemExit("release manifest contains an invalid file record")
        relative = safe_name(record["path"] if isinstance(record.get("path"), str) else "")
        relative_name = relative.as_posix()
        if relative_name <= previous:
            raise SystemExit("release manifest file records must be sorted and unique")
        previous = relative_name
        digest = record.get("sha256")
        size = record.get("size")
        mode = record.get("mode")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise SystemExit(f"invalid file hash in release manifest: {relative_name}")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise SystemExit(f"invalid file size in release manifest: {relative_name}")
        if mode not in {0o644, 0o755}:
            raise SystemExit(f"invalid file mode in release manifest: {relative_name}")
        full_name = f"econ-paper-review-skill/{relative_name}"
        expected_names.add(full_name)
        records[full_name] = record
    actual_names = {path.as_posix() for path in names}
    if actual_names != expected_names:
        unexpected = sorted(actual_names - expected_names)
        missing = sorted(expected_names - actual_names)
        raise SystemExit(f"archive entries differ from manifest; unexpected={unexpected}, missing={missing}")
    if "econ-paper-review-skill/econ-review/SKILL.md" not in records:
        raise SystemExit("release manifest does not contain econ-review/SKILL.md")
    if "econ-paper-review-skill/econ-review/LICENSE" not in records:
        raise SystemExit("release manifest does not contain econ-review/LICENSE")
    contract_name = "econ-paper-review-skill/scripts/public-release-files.json"
    if contract_name not in records or records[contract_name]["sha256"] != contract_digest:
        raise SystemExit("release manifest file-contract hash does not match its file record")
    destination.mkdir(parents=True, exist_ok=False)
    for full_name, record in records.items():
        data = archive.read(full_name)
        if len(data) != record["size"]:
            raise SystemExit(f"file size mismatch: {full_name}")
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise SystemExit(f"file hash mismatch: {full_name}")
        relative = PurePosixPath(record["path"])
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
        target.chmod(record["mode"])
PY
}

find_source() {
  if [ -n "$REPO_ROOT" ] && [ -f "$REPO_ROOT/econ-review/SKILL.md" ]; then
    validate_skill_tree "$REPO_ROOT/econ-review" || fail "local source validation failed"
    SOURCE_DIR="$REPO_ROOT/econ-review"
    return
  fi

  require_command curl
  archive_url="${ECON_REVIEW_ARCHIVE_URL:-}"
  archive_sha="${ECON_REVIEW_ARCHIVE_SHA256:-}"
  [ -n "$archive_url" ] && [ -n "$archive_sha" ] || fail "remote installation is disabled; set both ECON_REVIEW_ARCHIVE_URL and ECON_REVIEW_ARCHIVE_SHA256"
  case "$archive_url" in
    https://*) curl_protocols=(--proto '=https' --proto-redir '=https') ;;
    file://*)
      [ "${ECON_REVIEW_ALLOW_INSECURE_TEST_URL:-0}" = "1" ] || fail "remote archive URL must use HTTPS"
      curl_protocols=(--proto '=file' --proto-redir '=file')
      ;;
    *) fail "remote archive URL must use HTTPS" ;;
  esac
  TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/econ-review.XXXXXX")"
  curl -fL --retry 2 --connect-timeout 15 --max-time 900 --max-filesize 104857600 \
    "${curl_protocols[@]}" "$archive_url" -o "$TEMP_DIR/release.zip" \
    || fail "failed to download release archive"
  verify_and_extract_archive "$TEMP_DIR/release.zip" "$archive_sha" "$TEMP_DIR/source" || fail "release archive verification failed"
  validate_skill_tree "$TEMP_DIR/source/econ-review" || fail "extracted skill validation failed"
  SOURCE_DIR="$TEMP_DIR/source/econ-review"
}

# Say where a refused link leads; the guide has the command for each layout.
link_note() {
  [ -L "$1" ] || return 0
  printf ' is a link to %s, and Econ Review does not write through links; see "A linked settings or skills folder" in INSTALL.md' "$(readlink "$1")"
}

install_one() {
  source_dir="$1"
  destination="$2"
  label="$3"

  unsafe_ancestor="$(skill_destination_is_safe "$destination")" \
    || fail "refusing unsafe $label ancestor: $unsafe_ancestor$(link_note "$unsafe_ancestor")"

  if skill_tree_is_current "$source_dir" "$destination"; then
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "Would keep current $label: $destination"
    else
      discard_bytecode_caches "$destination"
      echo "Already current $label: $destination"
    fi
    return
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "Would install $label: $destination"
    return
  fi
  [ ! -L "$destination" ] || fail "refusing to replace symbolic-link destination: $destination"
  parent="$(dirname "$destination")"
  mkdir -p "$parent"
  ACTIVE_STAGE="$(mktemp -d "$parent/.econ-review.stage.XXXXXX")"
  "$PYTHON" - "$source_dir" "$ACTIVE_STAGE" <<'PY'
import shutil
import sys
from pathlib import Path

source, stage = map(Path, sys.argv[1:])
artifact_patterns = shutil.ignore_patterns(
    ".DS_Store", "__pycache__", "*.pyc", "*.pyo",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
)
# A direct copy is a standalone skill. The native-plugin manifests and the
# skills/ adapters would make clients load it as a namespaced plugin.
plugin_only_roots = {".claude-plugin", ".codex-plugin", "skills"}


def ignore(directory, names):
    ignored = set(artifact_patterns(directory, names))
    if Path(directory) == source:
        ignored |= plugin_only_roots.intersection(names)
    return ignored


shutil.copytree(
    source,
    stage,
    dirs_exist_ok=True,
    symlinks=True,
    ignore=ignore,
)
PY
  validate_skill_tree "$ACTIVE_STAGE" || fail "staged package validation failed"

  ACTIVE_BACKUP=""
  if [ -e "$destination" ]; then
    ACTIVE_BACKUP="$(mktemp -d "$parent/.econ-review.backup.XXXXXX")"
    rmdir "$ACTIVE_BACKUP"
    mv -- "$destination" "$ACTIVE_BACKUP"
  fi
  ACTIVE_DESTINATION="$destination"
  if ! mv -- "$ACTIVE_STAGE" "$destination"; then
    rm -rf -- "$destination"
    if [ -n "$ACTIVE_BACKUP" ] && [ -e "$ACTIVE_BACKUP" ]; then
      mv -- "$ACTIVE_BACKUP" "$destination" || true
    fi
    fail "failed to install $label; previous installation restored"
  fi
  ACTIVE_STAGE=""
  if [ -n "$ACTIVE_BACKUP" ]; then
    if ! preserve_copy "$ACTIVE_BACKUP" "$destination"; then
      rm -rf -- "$destination"
      mv -- "$ACTIVE_BACKUP" "$destination" || true
      fail "failed to preserve the prior $label; the update was rolled back"
    fi
  fi
  ACTIVE_BACKUP=""
  ACTIVE_DESTINATION=""
  echo "Installed $label: $destination"
}

migrate_legacy_codex_copy() {
  current="$HOME/.agents/skills/econ-review"
  default_legacy="$HOME/.codex/skills/econ-review"
  configured_legacy="${CODEX_HOME:-$HOME/.codex}/skills/econ-review"
  seen_legacy=""
  if [ "$DRY_RUN" -eq 0 ]; then
    skill_tree_is_current "$SOURCE_DIR" "$current" \
      || fail "refusing legacy migration before the current Codex skill is verified"
  fi
  for legacy in "$default_legacy" "$configured_legacy"; do
    [ "$legacy" != "$seen_legacy" ] || continue
    seen_legacy="$legacy"
    [ -e "$legacy" ] || [ -L "$legacy" ] || continue
    if paths_overlap "$current" "$legacy"; then
      echo "Skipped aliased legacy Codex path that resolves to the current skill: $legacy"
      continue
    fi
    unsafe_ancestor="$(legacy_parent_is_safe "$legacy")" \
      || fail "refusing legacy migration through a linked or junction ancestor: $unsafe_ancestor"
    if skill_tree_is_current "$SOURCE_DIR" "$legacy" \
      || skill_tree_is_current "$SOURCE_DIR" "$legacy" plugin-shaped; then
      if [ "$DRY_RUN" -eq 1 ]; then
        echo "Would remove generated legacy Codex copy: $legacy"
      else
        rm -rf -- "$legacy"
        echo "Removed generated legacy Codex copy: $legacy"
      fi
      continue
    fi
    if [ "$DRY_RUN" -eq 1 ]; then
      echo "Would preserve modified legacy Codex copy: $legacy"
    elif ! preserve_copy "$legacy" "$legacy"; then
      fail "could not preserve modified legacy Codex copy: $legacy"
    fi
  done
  if [ "$DRY_RUN" -eq 0 ]; then
    skill_tree_is_current "$SOURCE_DIR" "$current" \
      || fail "the current Codex skill failed verification after legacy migration"
  fi
}

select_python || fail "Python 3.10 or newer is required; on macOS, install Python 3.13 or 3.14 from https://www.python.org/downloads/macos/ or run 'brew install python@3.12' or 'uv python install 3.12', then rerun this script"
require_command mktemp
require_command mv

SOURCE_DIR=""
find_source

if [ "$MODE" = "global" ]; then
  if [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "claude" ]; then
    install_one "$SOURCE_DIR" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/econ-review" "Claude Code (global)"
  fi
  if [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "codex" ]; then
    install_one "$SOURCE_DIR" "$HOME/.agents/skills/econ-review" "Codex (global)"
    migrate_legacy_codex_copy
  fi
else
  TARGET="${TARGET:-.}"
  [ -d "$TARGET" ] || fail "local target directory does not exist: $TARGET"
  TARGET="$(CDPATH= cd -- "$TARGET" && pwd)" || fail "cannot resolve local target directory: $TARGET"
  if [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "claude" ]; then
    install_one "$SOURCE_DIR" "$TARGET/.claude/skills/econ-review" "Claude Code (project)"
  fi
  if [ "$PLATFORM" = "all" ] || [ "$PLATFORM" = "codex" ]; then
    install_one "$SOURCE_DIR" "$TARGET/.agents/skills/econ-review" "Codex (project)"
  fi
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "econ-review dry run complete; no files changed."
else
  echo "econ-review installation complete."
  sed -n 's/^SKILL_VERSION = "\(.*\)"$/Econ Review version: \1/p' "$SOURCE_DIR/scripts/skill_version.py" 2>/dev/null || true
fi
if [ "$BACKUPS_CREATED" -eq 1 ]; then
  echo "Backup locations were reported with each preserved copy above."
fi
if [ "$DRY_RUN" -eq 0 ]; then
  case "$PLATFORM" in
    claude) echo "Restart or reload Claude Code so it discovers the installed skill." ;;
    codex) echo "Restart or reload Codex so it discovers the installed skill." ;;
    all) echo "Restart or reload Claude Code and Codex so they discover the installed skill." ;;
  esac
fi
