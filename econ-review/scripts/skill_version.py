"""The Econ Review version, and whether it is the version that wrote a package.

A standalone install carries no plugin manifest, so the scripts keep their own
copy of the version. ``tests/test_native_plugin.py`` and
``validate_skill_package.py`` reject a copy that differs from the manifests.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


SKILL_VERSION = "0.4.0"
PACKAGE_NAME = "econ-review"


def recorded_skill_version(run: Any) -> str | None:
    """Return the skill version that finalized a package, if run.json names one."""

    provenance = run.get("provenance") if isinstance(run, dict) else None
    versions = provenance.get("package_versions") if isinstance(provenance, dict) else None
    value = versions.get(PACKAGE_NAME) if isinstance(versions, dict) else None
    return value if isinstance(value, str) else None


def keeps_earlier_wording(review_dir: Path, run: Any) -> bool:
    """Say whether another skill version finalized this package.

    Such a package keeps the wording of its own version. Its receipt hashes
    show that no file changed, so the generated files must not be compared with
    today's wording. Releases before 0.4.0 recorded no version. A draft, or a
    package without a receipt, always gets today's wording.
    """

    return (
        isinstance(run, dict)
        and run.get("status") == "complete"
        and (review_dir / "finalization.json").is_file()
        and recorded_skill_version(run) != SKILL_VERSION
    )
