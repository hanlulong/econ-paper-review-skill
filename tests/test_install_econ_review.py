#!/usr/bin/env python3

from __future__ import annotations

import contextlib
import errno
import importlib.util
import hashlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path, PureWindowsPath
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "setup_econ_review.py"
ROOT_WRAPPER = ROOT / "scripts" / "install_econ_review.py"
SPEC = importlib.util.spec_from_file_location("install_econ_review", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


PLUGIN_ONLY_ROOTS = (".claude-plugin", ".codex-plugin", "skills")


def add_plugin_payload(skill: Path) -> None:
    """Give a synthetic source the native-plugin layout of the real package."""

    for manifest in (".claude-plugin", ".codex-plugin"):
        (skill / manifest).mkdir()
        (skill / manifest / "plugin.json").write_text(
            '{"name": "econ-review", "skills": "./skills/"}\n',
            encoding="utf-8",
        )
    for name in ("econ-review", "econ-review-setup"):
        (skill / "skills" / name).mkdir(parents=True)
        (skill / "skills" / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Synthetic adapter.\n---\n",
            encoding="utf-8",
        )


class InstallerFixture:
    def __init__(self, root: Path, *, doctor_exit: int = 0) -> None:
        self.root = root
        self.skill = root / "econ-review"
        scripts = self.skill / "scripts"
        scripts.mkdir(parents=True)
        (self.skill / "SKILL.md").write_text(
            "---\nname: econ-review\ndescription: Synthetic installer fixture.\n---\n\n# Fixture\n",
            encoding="utf-8",
        )
        (self.skill / "LICENSE").write_text("Synthetic license fixture.\n", encoding="utf-8")
        (self.skill / "requirements-core.txt").write_text("", encoding="utf-8")
        (scripts / "dependency_versions.py").write_text(
            "def require_compatible(path):\n    return []\n",
            encoding="utf-8",
        )
        (scripts / "pdf_ingestion.py").write_text(
            "import sys\n"
            "assert sys.argv[-1] == 'doctor'\n"
            "print('fixture doctor: complete')\n"
            f"raise SystemExit({doctor_exit})\n",
            encoding="utf-8",
        )


class CrossPlatformPathTests(unittest.TestCase):
    def test_platform_specific_runtime_locations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                MODULE.runtime_default("global", None, "Darwin"),
                Path(tmp) / "home" / "Library" / "Application Support" / "econ-review" / "runtime",
            )
            self.assertEqual(
                MODULE.runtime_default("global", None, "Linux"),
                Path(tmp) / "home" / ".local" / "share" / "econ-review" / "runtime",
            )
            self.assertEqual(
                MODULE.runtime_default("global", None, "Windows"),
                Path(tmp) / "home" / ".econ-review" / "runtime",
            )

    def test_windows_runtime_executable_and_non_admin_guidance(self) -> None:
        runtime = Path("runtime-root")
        self.assertEqual(
            MODULE.runtime_python_path(runtime, "Windows"),
            runtime / "Scripts" / "python.exe",
        )
        guidance = MODULE.poppler_guidance("Windows")
        self.assertIn("non-admin", guidance)
        self.assertIn("Conda", guidance)
        self.assertNotIn("administrator access", guidance)

    def test_windows_review_desk_launcher_uses_managed_runtime_and_forwards_args(self) -> None:
        runtime_python = Path(r"D:\econ-review\runtime\Scripts\python.exe")
        launcher = MODULE.review_desk_cmd_bytes(runtime_python).decode("utf-8")
        self.assertIn(f'"{runtime_python}"', launcher)
        self.assertIn('-I "%~dp0launch_review_desk.py" %*', launcher)
        self.assertIn("set PYTHONUTF8=1", launcher)
        self.assertTrue(launcher.endswith("exit /b %ERRORLEVEL%\r\n"))

    def test_windows_review_desk_launcher_escapes_percent_in_runtime_path(self) -> None:
        launcher = MODULE.review_desk_cmd_bytes(
            Path(r"D:\Profiles\100%Reviewer\runtime\Scripts\python.exe")
        ).decode("utf-8")
        self.assertIn(r"100%%Reviewer", launcher)

    def test_posix_review_desk_command_is_shell_safe(self) -> None:
        arguments = [
            Path("/tmp/$HOME runtime/bin/python"),
            "-I",
            Path("/tmp/$(touch should-not-run)/launch_review_desk.py"),
        ]
        command = MODULE.format_launch_command(arguments, system="Linux")
        self.assertEqual(shlex.split(command), [str(value) for value in arguments])
        self.assertIn("'/tmp/$HOME runtime", command)
        self.assertIn("'/tmp/$(touch should-not-run)", command)

    def test_windows_review_desk_command_is_pasteable_in_powershell(self) -> None:
        launcher = Path(r"D:\Review Roots\O'Brien $Reviewer\Review Desk\review-desk.cmd")
        command = MODULE.format_launch_command([launcher], system="Windows")
        self.assertEqual(
            command,
            r"& 'D:\Review Roots\O''Brien $Reviewer\Review Desk\review-desk.cmd'",
        )

        python = Path(r"C:\Program Files\Python\python.exe")
        script = Path(r"D:\Review Roots\Reviewer Name\Review Desk\launch_review_desk.py")
        self.assertEqual(
            MODULE.format_launch_command([python, "-I", script], system="Windows"),
            r"& 'C:\Program Files\Python\python.exe' '-I' "
            r"'D:\Review Roots\Reviewer Name\Review Desk\launch_review_desk.py'",
        )

    def test_default_windows_review_desk_paths_stay_below_classic_max_path(self) -> None:
        _manifest, records, digest = MODULE.verify_review_desk_bundle(
            ROOT / "econ-review" / "assets" / "review-desk.zip"
        )
        global_root = PureWindowsPath(
            "C:\\" + r"Users\ReviewerAccount12345\.econ-review\review-desk"
        )
        roots = (
            global_root,
            global_root.parent / "projects" / ("a" * 16) / "review-desk",
        )
        for root in roots:
            with self.subTest(root=str(root)):
                longest = max(
                    (
                        root / "versions" / digest / PureWindowsPath(str(record["path"]))
                        for record in records
                    ),
                    key=lambda path: len(str(path)),
                )
                self.assertLess(len(str(longest)), 260, str(longest))

    def test_review_desk_command_rejects_multiline_paths(self) -> None:
        with self.assertRaisesRegex(MODULE.InstallError, "line breaks"):
            MODULE.format_launch_command(["/tmp/review\ncommand"], system="Linux")

    def test_platform_specific_review_desk_locations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                MODULE.review_desk_default("global", None, "Darwin"),
                Path(tmp) / "home" / "Library" / "Application Support" / "econ-review" / "review-desk",
            )
            self.assertEqual(
                MODULE.review_desk_default("global", None, "Linux"),
                Path(tmp) / "home" / ".local" / "share" / "econ-review" / "review-desk",
            )
            self.assertEqual(
                MODULE.review_desk_default("global", None, "Windows"),
                Path(tmp) / "home" / ".econ-review" / "review-desk",
            )

    def test_windows_store_runtime_redirection_is_resolved(self) -> None:
        requested = Path("/profiles/reviewer/AppData/Local/econ-review/runtime")
        actual_python = Path(
            "/profiles/reviewer/AppData/Local/Packages/Python/LocalCache/Local/"
            "econ-review/runtime/Scripts/python.exe"
        )
        with mock.patch.object(MODULE.os.path, "realpath", return_value=str(actual_python)):
            actual_runtime, python = MODULE.resolve_runtime_location(requested, "Windows")
        self.assertEqual(actual_runtime, actual_python.parent.parent)
        self.assertEqual(python, actual_python)

    def test_windows_store_runtime_redirection_fails_closed_on_unexpected_layout(self) -> None:
        requested = Path("/profiles/reviewer/AppData/Local/econ-review/runtime")
        with mock.patch.object(
            MODULE.os.path,
            "realpath",
            return_value="/unexpected/location/interpreter.exe",
        ):
            with self.assertRaisesRegex(MODULE.InstallError, "unexpected location"):
                MODULE.resolve_runtime_location(requested, "Windows")

    def test_review_desk_bundle_paths_are_cross_platform_safe(self) -> None:
        for value in (
            "app/../escape.js",
            "app/name:stream.js",
            "app/CON.js",
            "app/trailing. ",
            "app/source.map",
            "app/node_modules/module.js",
            "app/reviews/private.json",
            "outside.js",
        ):
            with self.subTest(path=value):
                with self.assertRaises(MODULE.InstallError):
                    MODULE._safe_bundle_path(value)

    def test_local_runtime_is_shared_by_both_agent_installs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ):
            project = Path(tmp) / "project-root"
            runtime = MODULE.runtime_default("local", project, "Windows")
            self.assertEqual(runtime.parent.parent.parent, Path(tmp) / "home" / ".econ-review")
            self.assertEqual(runtime.name, "runtime")
            self.assertNotIn(project, runtime.parents)
            destinations = MODULE.installation_destinations("local", project, "all")
            self.assertEqual(
                [path for path, _ in destinations],
                [
                    project / ".claude" / "skills" / "econ-review",
                    project / ".agents" / "skills" / "econ-review",
                ],
            )

    def test_windows_project_scope_key_is_case_normalized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ):
            upper = MODULE.support_scope_root(
                "local",
                Path(tmp) / "ReviewProject",
                "Windows",
            )
            lower = MODULE.support_scope_root(
                "local",
                Path(tmp) / "reviewproject",
                "Windows",
            )
            self.assertEqual(upper, lower)

    def test_codex_destination_uses_agents_home_and_legacy_override_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {"CODEX_HOME": "relative-config"}, clear=True):
            self.assertEqual(
                MODULE.installation_destinations("global", None, "codex")[0][0],
                Path(tmp) / "home" / ".agents" / "skills" / "econ-review",
            )
            with self.assertRaisesRegex(MODULE.InstallError, "absolute path"):
                MODULE.legacy_codex_destinations()


class SupportSetupLockTests(unittest.TestCase):
    def test_lock_paths_are_scope_bound_and_cross_platform(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                MODULE.support_lock_path("global", None, "Darwin"),
                Path(tmp)
                / "home"
                / "Library"
                / "Application Support"
                / "econ-review"
                / ".locks"
                / "global.lock",
            )
            upper = MODULE.support_lock_path(
                "local",
                Path(tmp) / "ReviewProject",
                "Windows",
            )
            lower = MODULE.support_lock_path(
                "local",
                Path(tmp) / "reviewproject",
                "Windows",
            )
            self.assertEqual(upper, lower)
            self.assertRegex(upper.name, r"^project-[0-9a-f]{16}\.lock$")

    def test_lock_serializes_and_releases_the_same_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            with MODULE.support_setup_lock("global", None, timeout=0.1):
                with self.assertRaisesRegex(MODULE.InstallError, "another econ-review setup"):
                    with MODULE.support_setup_lock(
                        "global",
                        None,
                        timeout=0.02,
                        poll_interval=0.005,
                    ):
                        self.fail("a second writer acquired the same support scope")
            with MODULE.support_setup_lock("global", None, timeout=0.1) as lock_path:
                self.assertTrue(lock_path.is_file())

    def test_lock_serializes_across_processes(self) -> None:
        child_code = "\n".join(
            (
                "import importlib.util, sys, time",
                "from pathlib import Path",
                "spec = importlib.util.spec_from_file_location('setup_child', Path(sys.argv[1]))",
                "module = importlib.util.module_from_spec(spec)",
                "spec.loader.exec_module(module)",
                "with module.support_setup_lock('global', None, timeout=1):",
                "    print('locked', flush=True)",
                "    time.sleep(0.5)",
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            environment = os.environ.copy()
            environment.update(
                {
                    "HOME": str(home),
                    "USERPROFILE": str(home),
                    "XDG_DATA_HOME": str(home / ".local" / "share"),
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
            )
            child = subprocess.Popen(
                [sys.executable, "-c", child_code, str(SCRIPT)],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
            )
            try:
                assert child.stdout is not None
                self.assertEqual(child.stdout.readline().strip(), "locked")
                with mock.patch.object(MODULE.Path, "home", return_value=home), mock.patch.dict(
                    os.environ,
                    environment,
                    clear=True,
                ):
                    with self.assertRaisesRegex(MODULE.InstallError, "another econ-review setup"):
                        with MODULE.support_setup_lock(
                            "global",
                            None,
                            timeout=0.02,
                            poll_interval=0.005,
                        ):
                            self.fail("a second process acquired the same support scope")
                stdout, stderr = child.communicate(timeout=3)
                self.assertEqual(child.returncode, 0, stdout + stderr)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate()

    def test_lock_releases_when_the_mutation_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                with MODULE.support_setup_lock("global", None, timeout=0.1):
                    raise RuntimeError("synthetic failure")
            with MODULE.support_setup_lock("global", None, timeout=0.1):
                pass

    def test_windows_backend_locks_and_unlocks_one_byte(self) -> None:
        handle = mock.Mock()
        handle.fileno.return_value = 17
        windows = mock.Mock()
        windows.LK_NBLCK = 1
        windows.LK_UNLCK = 2
        with mock.patch.dict(sys.modules, {"msvcrt": windows}):
            self.assertTrue(MODULE._try_lock_support_file(handle, "Windows"))
            MODULE._unlock_support_file(handle, "Windows")
        self.assertEqual(
            windows.locking.call_args_list,
            [mock.call(17, windows.LK_NBLCK, 1), mock.call(17, windows.LK_UNLCK, 1)],
        )
        self.assertEqual(handle.seek.call_args_list, [mock.call(0), mock.call(0)])

    def test_windows_contention_is_reported_without_masking_other_errors(self) -> None:
        handle = mock.Mock()
        handle.fileno.return_value = 17
        windows = mock.Mock()
        windows.LK_NBLCK = 1
        windows.locking.side_effect = PermissionError(errno.EACCES, "busy")
        with mock.patch.dict(sys.modules, {"msvcrt": windows}):
            self.assertFalse(MODULE._try_lock_support_file(handle, "Windows"))

    @unittest.skipIf(os.name == "nt", "hard-link semantics vary across Windows filesystems")
    def test_lock_refuses_a_hard_link_without_modifying_its_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            MODULE.Path, "home", return_value=Path(tmp) / "home"
        ), mock.patch.dict(os.environ, {}, clear=True):
            lock_path = MODULE.support_lock_path("global", None)
            lock_path.parent.mkdir(parents=True)
            target = Path(tmp) / "keep.txt"
            target.write_text("do not modify", encoding="utf-8")
            lock_path.hardlink_to(target)
            before_mode = stat.S_IMODE(target.stat().st_mode)
            with self.assertRaisesRegex(MODULE.InstallError, "hard-linked setup lock"):
                with MODULE.support_setup_lock("global", None, timeout=0.1):
                    pass
            self.assertEqual(target.read_text(encoding="utf-8"), "do not modify")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), before_mode)


class ManagedInstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._support_home_context = tempfile.TemporaryDirectory()
        self.addCleanup(self._support_home_context.cleanup)
        self.support_home = Path(self._support_home_context.name) / "home"

    def run_installer(
        self,
        *arguments: str,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        merged = os.environ.copy()
        # Never let a developer's own client configuration leak into a test.
        merged.pop("CLAUDE_CONFIG_DIR", None)
        merged.pop("CODEX_HOME", None)
        merged["HOME"] = str(self.support_home)
        merged["XDG_DATA_HOME"] = str(self.support_home / ".local" / "share")
        if env:
            merged.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            text=True,
            capture_output=True,
            env=merged,
            cwd=cwd,
            check=check,
        )

    @staticmethod
    def source_snapshot(root: Path) -> dict[str, tuple[str, int, str]]:
        snapshot: dict[str, tuple[str, int, str]] = {}
        for path in sorted((root, *root.rglob("*"))):
            relative = "." if path == root else path.relative_to(root).as_posix()
            if path.is_dir():
                snapshot[relative] = ("directory", stat.S_IMODE(path.stat().st_mode), "")
            else:
                snapshot[relative] = (
                    "file",
                    stat.S_IMODE(path.stat().st_mode),
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                )
        return snapshot

    def test_managed_runtime_persists_windows_store_actual_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            requested = root / "LocalAppData" / "econ-review" / "runtime"
            actual = root / "Packages" / "Python" / "LocalCache" / "Local" / "econ-review" / "runtime"
            actual_python = actual / "Scripts" / "python.exe"
            actual_python.parent.mkdir(parents=True)
            actual_python.write_bytes(b"synthetic executable")

            def redirected(path: object) -> str:
                if str(path).replace("\\", "/").endswith("/runtime/Scripts/python.exe"):
                    return str(actual_python)
                return str(path)

            completed = subprocess.CompletedProcess([], 0, "", "")
            with mock.patch.object(MODULE.platform, "system", return_value="Windows"), \
                    mock.patch.object(MODULE.os.path, "realpath", side_effect=redirected), \
                    mock.patch.object(MODULE.subprocess, "run", return_value=completed), \
                    mock.patch.object(MODULE, "_run_quiet", return_value=completed), \
                    mock.patch.object(MODULE, "python_major_minor", return_value=(3, 11)), \
                    mock.patch.object(MODULE, "runtime_is_reusable", return_value=True):
                python = MODULE.ensure_runtime(
                    requested,
                    fixture.skill,
                    refresh=True,
                    dry_run=False,
                )

            self.assertEqual(python, actual_python)
            self.assertTrue((actual / ".econ-review-runtime.json").is_file())

    def test_dry_run_is_write_free_for_project_setup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--all",
                "--dry-run",
            )
            self.assertIn("Would create managed Python runtime", result.stdout)
            self.assertIn("Would run the core dependency and Poppler health check", result.stdout)
            self.assertFalse((project / ".econ-review").exists())
            self.assertFalse((project / ".claude").exists())
            self.assertFalse((project / ".agents").exists())
            self.assertFalse(
                (self.support_home / ".local" / "share" / "econ-review" / ".locks").exists()
            )

    def test_dry_run_never_executes_a_preexisting_target_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            runtime = root / "runtime"
            python = MODULE.runtime_python_path(runtime)
            python.parent.mkdir(parents=True)
            python.write_text("untrusted synthetic interpreter", encoding="utf-8")
            with mock.patch.object(
                MODULE,
                "_run_quiet",
                side_effect=AssertionError("dry run executed the target runtime"),
            ), mock.patch.object(
                MODULE.subprocess,
                "run",
                side_effect=AssertionError("dry run spawned a child process"),
            ):
                reuse_output = io.StringIO()
                with contextlib.redirect_stdout(reuse_output):
                    planned = MODULE.ensure_runtime(
                        runtime,
                        fixture.skill,
                        refresh=False,
                        dry_run=True,
                    )
                refresh_output = io.StringIO()
                with contextlib.redirect_stdout(refresh_output):
                    MODULE.ensure_runtime(
                        runtime,
                        fixture.skill,
                        refresh=True,
                        dry_run=True,
                    )
            self.assertEqual(planned, python)
            self.assertIn("Would verify and reuse or replace managed Python runtime", reuse_output.getvalue())
            self.assertIn("only if that runtime is replaced", reuse_output.getvalue())
            self.assertIn(f"Would replace managed Python runtime: {runtime}", refresh_output.getvalue())
            self.assertIn("Would install core requirements from: ", refresh_output.getvalue())

    def test_runtime_builder_preflight_runs_only_when_creation_is_needed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            runtime = root / "runtime"
            python = MODULE.runtime_python_path(runtime)
            python.parent.mkdir(parents=True)
            python.write_text("synthetic", encoding="utf-8")
            with mock.patch.object(MODULE, "runtime_is_reusable", return_value=True), \
                    mock.patch.object(MODULE, "require_runtime_builder") as preflight:
                reused = MODULE.ensure_runtime(
                    runtime,
                    fixture.skill,
                    refresh=False,
                    dry_run=False,
                    reuse_if_bound=True,
                )
            self.assertEqual(reused, python)
            preflight.assert_not_called()

            marker = runtime / "preserve-before-preflight"
            marker.write_text("keep", encoding="utf-8")
            with mock.patch.object(
                MODULE,
                "require_runtime_builder",
                side_effect=MODULE.InstallError("missing venv support"),
            ):
                with self.assertRaisesRegex(MODULE.InstallError, "missing venv"):
                    MODULE.ensure_runtime(
                        runtime,
                        fixture.skill,
                        refresh=True,
                        dry_run=False,
                    )
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_managed_setup_does_not_write_the_shared_pip_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            runtime = root / "runtime"

            def create_fixture_runtime(
                *_args: object,
                **_kwargs: object,
            ) -> subprocess.CompletedProcess[str]:
                python = MODULE.runtime_python_path(runtime)
                python.parent.mkdir(parents=True)
                python.write_text("fixture", encoding="utf-8")
                return subprocess.CompletedProcess([], 0, "", "")

            with mock.patch.object(MODULE, "require_runtime_builder"), mock.patch.object(
                MODULE.subprocess,
                "run",
                side_effect=create_fixture_runtime,
            ), mock.patch.object(
                MODULE,
                "_run_quiet",
                return_value=subprocess.CompletedProcess([], 0, "", ""),
            ) as quiet, mock.patch.object(
                MODULE,
                "python_major_minor",
                return_value=(3, 12),
            ), mock.patch.object(MODULE, "runtime_is_reusable", return_value=True):
                MODULE.ensure_runtime(
                    runtime,
                    fixture.skill,
                    refresh=False,
                    dry_run=False,
                )

            pip_command = quiet.call_args_list[0].args[0]
            self.assertIn("--no-cache-dir", pip_command)
            # Prefer wheels so platforms without the newest wheel need no compiler.
            self.assertIn("--prefer-binary", pip_command)

    def test_runtime_reuse_compares_the_managed_interpreter_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            runtime = root / "runtime"
            python = MODULE.runtime_python_path(runtime)
            python.parent.mkdir(parents=True)
            python.write_text("synthetic", encoding="utf-8")
            (runtime / ".econ-review-runtime.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1",
                        "requirements_sha256": MODULE.requirements_digest(
                            fixture.skill / "requirements-core.txt"
                        ),
                        "python_major_minor": [3, 11],
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(MODULE, "python_major_minor", return_value=(3, 11)), \
                    mock.patch.object(MODULE, "python_satisfies_core", return_value=True):
                self.assertTrue(MODULE.runtime_is_reusable(runtime, fixture.skill))

    def test_dependency_probe_rejects_managed_python_older_than_310(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            python = root / "python"
            python.write_text("synthetic", encoding="utf-8")
            with mock.patch.object(MODULE, "python_major_minor", return_value=(3, 9)), \
                    mock.patch.object(
                        MODULE,
                        "_run_quiet",
                        side_effect=AssertionError("old interpreter should not run dependency probes"),
                    ):
                self.assertFalse(MODULE.python_satisfies_core(python, fixture.skill))

    def test_support_only_setup_keeps_read_only_plugin_cache_unchanged(self) -> None:
        if os.name == "nt":
            self.skipTest("POSIX mode enforcement is covered by native Windows path tests")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "Plugin Cache With Spaces" / "0.2.0")
            assets = fixture.skill / "assets"
            assets.mkdir()
            shutil.copy2(ROOT / "econ-review" / "assets" / "review-desk.zip", assets)
            for path in fixture.skill.rglob("*"):
                path.chmod(0o555 if path.is_dir() else 0o444)
            fixture.skill.chmod(0o555)
            before = self.source_snapshot(fixture.skill)
            try:
                result = self.run_installer(
                    "--source",
                    str(fixture.skill),
                    "--support-only",
                    "--global",
                    "--with-review-desk",
                )
                self.assertIn("supporting setup is complete", result.stdout)
                self.assertEqual(self.source_snapshot(fixture.skill), before)
                self.assertFalse(any(path.name == "__pycache__" for path in fixture.skill.rglob("*")))
                self.assertFalse((self.support_home / ".claude" / "skills").exists())
                self.assertFalse((self.support_home / ".agents" / "skills").exists())
                with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                        mock.patch.dict(
                            os.environ,
                            {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                        ):
                    core_version = MODULE.requirements_digest(
                        fixture.skill / "requirements-core.txt"
                    )
                    descriptor = MODULE.support_descriptor_default(
                        "global",
                        None,
                        version_key=core_version,
                    )
                    desk = MODULE.review_desk_default("global", None)
                value = json.loads(descriptor.read_text(encoding="utf-8"))
                self.assertTrue(Path(value["python"]).is_file())
                self.assertNotIn(fixture.skill, Path(value["runtime"]).parents)
                self.assertTrue((desk / "launch_review_desk.py").is_file())
                self.assertEqual(stat.S_IMODE(descriptor.stat().st_mode), 0o600)
                resolved = self.run_installer(
                    "--source",
                    str(fixture.skill),
                    "--runtime-path",
                )
                self.assertEqual(Path(resolved.stdout.strip()), Path(value["python"]))
            finally:
                fixture.skill.chmod(0o755)
                for path in fixture.skill.rglob("*"):
                    path.chmod(0o755 if path.is_dir() else 0o644)

    def test_project_support_state_is_external_and_scope_bound(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--local",
                str(project),
            )
            self.assertFalse((project / ".econ-review").exists())
            global_lookup = self.run_installer(
                "--source",
                str(fixture.skill),
                "--runtime-path",
                check=False,
            )
            self.assertEqual(global_lookup.returncode, 2)
            local_lookup = self.run_installer(
                "--source",
                str(fixture.skill),
                "--runtime-path",
                "--local",
                str(project),
            )
            self.assertTrue(Path(local_lookup.stdout.strip()).is_file())

    def test_runtime_lookup_works_on_an_older_python(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            self.run_installer("--source", str(fixture.skill), "--support-only", "--global")
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ), \
                    mock.patch.object(MODULE.sys, "version_info", (3, 9, 6, "final", 0)), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(
                    MODULE.main(["--source", str(fixture.skill), "--runtime-path"]), 0
                )
                with self.assertRaisesRegex(MODULE.InstallError, "Python 3.10 or newer"):
                    MODULE.main(["--source", str(fixture.skill), "--support-only", "--global"])
            self.assertTrue(Path(stdout.getvalue().strip()).is_file())
            self.assertEqual("", stderr.getvalue())

    def test_failed_runtime_lookup_says_what_is_wrong(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            source = ("--source", str(fixture.skill))

            def lookup(*scope: str) -> str:
                result = self.run_installer(*source, "--runtime-path", *scope, check=False)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertEqual(1, len(result.stderr.strip().splitlines()), result.stderr)
                return result.stderr

            self.assertIn("No Econ Review runtime is recorded", lookup())
            self.run_installer(*source, "--support-only", "--local", str(project))
            self.assertIn("--local PROJECT", lookup())

            resolved = self.run_installer(*source, "--runtime-path", "--local", str(project))
            python = Path(resolved.stdout.strip())
            python.rename(python.with_name("moved-python"))
            self.assertIn("no longer works", lookup("--local", str(project)))
            python.with_name("moved-python").rename(python)

            (fixture.skill / "requirements-core.txt").write_text(
                "# requirements of a newer release\n", encoding="utf-8"
            )
            message = lookup("--local", str(project))
            self.assertIn("older requirements", message)
            self.assertIn("--support-only --local", message)

    def test_incompatible_support_revisions_coexist_without_replacing_prior_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--global",
            )
            first_key = MODULE.requirements_digest(
                fixture.skill / "requirements-core.txt"
            )
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ):
                first_runtime = MODULE.runtime_default(
                    "global",
                    None,
                    version_key=first_key,
                )
                first_descriptor = MODULE.support_descriptor_default(
                    "global",
                    None,
                    version_key=first_key,
                )
            marker = first_runtime / "keep-for-older-installed-copy.txt"
            marker.write_text("keep", encoding="utf-8")

            (fixture.skill / "requirements-core.txt").write_text(
                "# compatible but content-distinct support revision\n",
                encoding="utf-8",
            )
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--global",
            )
            second_key = MODULE.requirements_digest(
                fixture.skill / "requirements-core.txt"
            )
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ):
                second_runtime = MODULE.runtime_default(
                    "global",
                    None,
                    version_key=second_key,
                )
                second_descriptor = MODULE.support_descriptor_default(
                    "global",
                    None,
                    version_key=second_key,
                )
            self.assertNotEqual(first_runtime, second_runtime)
            self.assertTrue(first_descriptor.is_file())
            self.assertTrue(second_descriptor.is_file())
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_support_cleanup_requires_preview_or_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--global",
            )
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ):
                core_version = MODULE.requirements_digest(
                    fixture.skill / "requirements-core.txt"
                )
                descriptor = MODULE.support_descriptor_default(
                    "global",
                    None,
                    version_key=core_version,
                )
                runtime = MODULE.runtime_default(
                    "global",
                    None,
                    version_key=core_version,
                )
                desk = MODULE.review_desk_default("global", None)
                product_root = MODULE.support_data_root()
            desk.mkdir(parents=True)
            (desk / "desk-state").write_text("remove", encoding="utf-8")
            sibling = product_root / "keep-unrelated-user-data"
            sibling.write_text("keep", encoding="utf-8")
            direct_skill = root / "direct-skill-copy"
            direct_skill.mkdir()
            (direct_skill / "SKILL.md").write_text("keep", encoding="utf-8")
            refused = self.run_installer(
                "--source",
                str(fixture.skill),
                "--cleanup-support",
                check=False,
            )
            self.assertEqual(refused.returncode, 1)
            self.assertTrue(descriptor.exists())
            preview = self.run_installer(
                "--source",
                str(fixture.skill),
                "--cleanup-support",
                "--global",
                "--dry-run",
            )
            self.assertIn("Cleanup dry run complete; no files changed", preview.stdout)
            self.assertTrue(descriptor.exists())
            removed = self.run_installer(
                "--source",
                str(fixture.skill),
                "--cleanup-support",
                "--global",
                "--confirm-cleanup",
            )
            self.assertIn("support cleanup complete", removed.stdout)
            self.assertFalse(descriptor.exists())
            self.assertFalse(runtime.exists())
            self.assertFalse(desk.exists())
            self.assertEqual(sibling.read_text(encoding="utf-8"), "keep")
            self.assertTrue((direct_skill / "SKILL.md").is_file())

    @unittest.skipIf(os.name == "nt", "symlink creation is privilege-dependent on Windows")
    def test_support_cleanup_rejects_linked_default_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            outside = root / "outside-runtime"
            outside.mkdir()
            marker = outside / "keep"
            marker.write_text("safe", encoding="utf-8")
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ):
                runtime = MODULE.runtime_default("global", None)
            runtime.parent.mkdir(parents=True, exist_ok=True)
            runtime.symlink_to(outside, target_is_directory=True)
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--cleanup-support",
                "--global",
                "--dry-run",
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("refusing linked or junction managed runtime", result.stderr)
            self.assertEqual(marker.read_text(encoding="utf-8"), "safe")

    def test_local_support_cleanup_works_after_project_directory_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--local",
                str(project),
            )
            project.rmdir()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--cleanup-support",
                "--local",
                str(project),
                "--confirm-cleanup",
            )
            self.assertIn("support cleanup complete", result.stdout)

    def test_subprocess_isolation_blocks_cwd_pip_and_venv_shadowing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            manuscript = root / "manuscript"
            manuscript.mkdir()
            markers = (root / "venv-shadow-ran", root / "pip-shadow-ran")
            for name, marker in zip(("venv.py", "pip.py"), markers):
                (manuscript / name).write_text(
                    f"open({str(marker)!r}, 'w', encoding='utf-8').write('executed')\n",
                    encoding="utf-8",
                )
            self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--global",
                cwd=manuscript,
            )
            self.assertFalse(any(marker.exists() for marker in markers))

    def test_support_destinations_cannot_overlap_the_plugin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--support-only",
                "--runtime-dir",
                str(fixture.skill / "runtime"),
                "--dry-run",
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("must not overlap", result.stderr)

    def test_too_old_python_says_to_rerun_with_a_versioned_interpreter(self) -> None:
        with mock.patch.object(MODULE, "MINIMUM_PYTHON", (99, 0)):
            with self.assertRaises(MODULE.InstallError) as raised:
                MODULE.main(["--global", "--codex", "--dry-run"])
        message = str(raised.exception)
        self.assertIn("Python 3.10 or newer is required", message)
        self.assertIn("rerun the same command with that versioned interpreter", message)
        self.assertIn("python3.12 instead of python3", message)

    def test_support_only_rejects_ignored_agent_selectors(self) -> None:
        result = self.run_installer("--support-only", "--codex", "--dry-run", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not accept --claude or --codex", result.stderr)

    def test_managed_global_setup_is_idempotent_and_shared(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            runtime = root / "runtime"
            claude = root / "claude"
            codex = root / "codex"
            env = {
                "HOME": str(root / "home"),
                "CLAUDE_CONFIG_DIR": str(claude),
                "CODEX_HOME": str(codex),
            }
            arguments = (
                "--source",
                str(fixture.skill),
                "--runtime-dir",
                str(runtime),
                "--global",
                "--all",
            )
            first = self.run_installer(*arguments, env=env)
            self.assertIn("setup complete and ready", first.stdout)
            self.assertIn("Recorded managed runtime for Econ Review", first.stdout)
            self.assertIn(
                "Restart or reload Claude Code and Codex so they discover the installed skill.",
                first.stdout,
            )
            runtime_python = MODULE.runtime_python_path(runtime.absolute())
            self.assertTrue(runtime_python.is_file())
            destinations = (
                claude / "skills" / "econ-review",
                root / "home" / ".agents" / "skills" / "econ-review",
            )
            for destination in destinations:
                self.assertFalse((destination / ".econ-review-runtime.json").exists())
                metadata = json.loads(
                    (destination / ".econ-review-install.json").read_text(encoding="utf-8")
                )
                self.assertEqual(metadata["runtime_python"], str(runtime_python))
                self.assertTrue((destination / "SKILL.md").is_file())
                self.assertEqual(
                    (destination / "LICENSE").read_bytes(),
                    (fixture.skill / "LICENSE").read_bytes(),
                )
            marker = runtime / "preserve-on-reuse.txt"
            marker.write_text("keep", encoding="utf-8")
            second = self.run_installer(*arguments, env=env)
            self.assertIn("Reusing managed Python runtime", second.stdout)
            # Both skill copies plus the unchanged runtime record.
            self.assertEqual(second.stdout.count("Already current"), 3)
            self.assertIn("Already current managed runtime record for Econ Review", second.stdout)
            self.assertNotIn("Recorded managed runtime", second.stdout)
            self.assertIn(
                "No skill files changed. If Claude Code and Codex do not list Econ Review yet, "
                "restart or reload them.",
                second.stdout,
            )
            self.assertNotIn("so they discover", second.stdout)
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_copy_only_preserves_lightweight_behavior(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
            )
            self.assertIn("Lightweight copy-only installation complete", result.stdout)
            destination = project / ".agents" / "skills" / "econ-review"
            self.assertTrue((destination / "SKILL.md").is_file())
            self.assertEqual(
                (destination / "LICENSE").read_bytes(),
                (fixture.skill / "LICENSE").read_bytes(),
            )
            self.assertFalse((destination / ".econ-review-runtime.json").exists())
            self.assertFalse((project / ".econ-review").exists())

    def test_prebuilt_review_desk_installs_immutably_without_node(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            desk_root = root / "desk"
            bundle = ROOT / "econ-review" / "assets" / "review-desk.zip"
            arguments = (
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
                "--with-review-desk",
                "--review-desk-dir",
                str(desk_root),
                "--review-desk-bundle",
                str(bundle),
            )
            first = self.run_installer(*arguments, env={"PATH": ""})
            self.assertIn("Installed verified Review Desk", first.stdout)
            self.assertIn("ready without Node.js or npm", first.stdout)
            versions = list((desk_root / "versions").iterdir())
            self.assertEqual(len(versions), 1)
            installed = versions[0]
            manifest = installed / "bundle-manifest.json"
            self.assertEqual(installed.name, hashlib.sha256(manifest.read_bytes()).hexdigest())
            self.assertTrue((installed / "app" / "index.html").is_file())
            self.assertEqual(
                (installed / "app" / "LICENSE.txt").read_bytes(),
                (ROOT / "review-viewer" / "LICENSE").read_bytes(),
            )
            self.assertTrue((installed / "app" / "THIRD_PARTY_NOTICES.txt").is_file())
            self.assertTrue((installed / "app" / "third-party-licenses" / "manifest.json").is_file())
            self.assertTrue(
                (
                    installed
                    / "app"
                    / "third-party-licenses"
                    / "katex-fonts"
                    / "KATEX-FONTS-OFL-1.1.txt"
                ).is_file()
            )
            self.assertTrue((installed / "launch_review_desk.py").is_file())
            self.assertTrue((desk_root / "launch_review_desk.py").is_file())
            self.assertTrue((desk_root / "current.json").is_file())
            self.assertFalse((installed / "node_modules").exists())
            self.assertFalse(any(path.suffix == ".map" for path in installed.rglob("*")))
            check = subprocess.run(
                [sys.executable, str(desk_root / "launch_review_desk.py"), "--check"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn("integrity check passed", check.stdout)
            second = self.run_installer(*arguments, env={"PATH": ""})
            self.assertIn("Already current Review Desk", second.stdout)
            self.assertIn("Already current Review Desk launcher", second.stdout)
            self.assertEqual([path.name for path in (desk_root / "versions").iterdir()], [installed.name])

    def test_review_desk_dry_run_reports_a_current_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            desk_root = root / "desk"
            arguments = (
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
                "--with-review-desk",
                "--review-desk-dir",
                str(desk_root),
                "--review-desk-bundle",
                str(ROOT / "econ-review" / "assets" / "review-desk.zip"),
            )
            self.run_installer(*arguments)
            launcher = desk_root / "launch_review_desk.py"
            before = launcher.stat().st_mtime_ns
            dry = self.run_installer(*arguments, "--dry-run")
            self.assertIn("Would keep current Review Desk:", dry.stdout)
            self.assertIn(f"Would keep current Review Desk launcher: {launcher}", dry.stdout)
            # The installer prints the resolved project path; macOS temporary
            # folders sit behind the /var -> /private/var link.
            self.assertIn(
                f"Would keep current Codex (project): {project.resolve() / '.agents' / 'skills' / 'econ-review'}",
                dry.stdout,
            )
            self.assertIn("Review Desk launch command", dry.stdout)
            self.assertNotIn("Would already", dry.stdout)
            self.assertNotIn("Restart or reload", dry.stdout)
            self.assertEqual(launcher.stat().st_mtime_ns, before)

    def test_windows_review_desk_cmd_is_installed_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            desk_root = root / "desk"
            runtime_python = root / "runtime" / "Scripts" / "python.exe"
            bundle = ROOT / "econ-review" / "assets" / "review-desk.zip"
            MODULE.install_review_desk(
                bundle,
                desk_root,
                dry_run=False,
                runtime_python=runtime_python,
                system="Windows",
            )
            launcher = desk_root / MODULE.REVIEW_DESK_WINDOWS_LAUNCHER
            self.assertEqual(launcher.read_bytes(), MODULE.review_desk_cmd_bytes(runtime_python))
            before = launcher.stat().st_mtime_ns
            MODULE.install_review_desk(
                bundle,
                desk_root,
                dry_run=False,
                runtime_python=runtime_python,
                system="Windows",
            )
            self.assertEqual(launcher.stat().st_mtime_ns, before)

    def test_review_desk_dry_run_is_write_free(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            desk_root = root / "desk"
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
                "--with-review-desk",
                "--review-desk-dir",
                str(desk_root),
                "--review-desk-bundle",
                str(ROOT / "econ-review" / "assets" / "review-desk.zip"),
                "--dry-run",
            )
            self.assertIn("Would install verified Review Desk", result.stdout)
            self.assertIn("Review Desk launch command", result.stdout)
            self.assertFalse(desk_root.exists())
            self.assertFalse((project / ".agents").exists())

    def test_review_desk_bundle_tampering_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = ROOT / "econ-review" / "assets" / "review-desk.zip"
            tampered = root / "tampered.zip"
            shutil.copy2(source, tampered)
            rewritten = root / "rewritten.zip"
            with zipfile.ZipFile(tampered) as original, zipfile.ZipFile(rewritten, "w") as output:
                for info in original.infolist():
                    data = original.read(info.filename)
                    if info.filename == "app/index.html":
                        data += b"tampered"
                    output.writestr(info, data)
            with self.assertRaisesRegex(MODULE.InstallError, "does not match"):
                MODULE.verify_review_desk_bundle(rewritten)

            without_notice = root / "without-notice.zip"
            with zipfile.ZipFile(source) as original:
                manifest = json.loads(original.read(MODULE.REVIEW_DESK_MANIFEST_NAME))
                manifest["files"] = [
                    record
                    for record in manifest["files"]
                    if record["path"] != MODULE.REVIEW_DESK_THIRD_PARTY_NOTICE
                ]
                payloads = {
                    info.filename: (info, original.read(info.filename))
                    for info in original.infolist()
                    if info.filename
                    not in {MODULE.REVIEW_DESK_MANIFEST_NAME, MODULE.REVIEW_DESK_THIRD_PARTY_NOTICE}
                }
                manifest_info = original.getinfo(MODULE.REVIEW_DESK_MANIFEST_NAME)
            canonical = (
                json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            ).encode("utf-8")
            with zipfile.ZipFile(without_notice, "w") as output:
                output.writestr(manifest_info, canonical)
                for _name, (info, data) in payloads.items():
                    output.writestr(info, data)
            with self.assertRaisesRegex(MODULE.InstallError, "third-party notices"):
                MODULE.verify_review_desk_bundle(without_notice)

    def test_review_desk_rejects_unlisted_version_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "desk"
            bundle = ROOT / "econ-review" / "assets" / "review-desk.zip"
            installed = MODULE.install_review_desk(bundle, root, dry_run=False)
            manifest_bytes, records, _digest = MODULE.verify_review_desk_bundle(bundle)
            (installed / "hashlib.py").write_text("raise RuntimeError('shadowed')\n", encoding="utf-8")

            self.assertFalse(MODULE.review_desk_is_current(installed, manifest_bytes, records))
            with self.assertRaisesRegex(MODULE.InstallError, "fails verification"):
                MODULE.install_review_desk(bundle, root, dry_run=False)

    def test_review_desk_authenticates_version_launcher_before_exec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "desk"
            bundle = ROOT / "econ-review" / "assets" / "review-desk.zip"
            installed = MODULE.install_review_desk(bundle, root, dry_run=False)
            marker = Path(tmp) / "unverified-launcher-ran"
            (installed / "launch_review_desk.py").write_text(
                f"open({str(marker)!r}, 'w', encoding='utf-8').write('executed')\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, str(root / "launch_review_desk.py"), "--check"],
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("pre-launch authentication", result.stderr)
            self.assertFalse(marker.exists())

    def test_review_desk_stable_launcher_blocks_local_module_shadowing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "desk"
            bundle = ROOT / "econ-review" / "assets" / "review-desk.zip"
            MODULE.install_review_desk(bundle, root, dry_run=False)
            marker = Path(tmp) / "shadow-module-ran"
            (root / "json.py").write_text(
                f"open({str(marker)!r}, 'w', encoding='utf-8').write('executed')\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, str(root / "launch_review_desk.py"), "--check"],
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("integrity check passed", result.stdout)
            self.assertFalse(marker.exists())

    def test_review_desk_specific_paths_require_opt_in(self) -> None:
        result = self.run_installer("--review-desk-dir", "/synthetic/review-desk", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("require --with-review-desk", result.stderr)

    def test_missing_external_runtime_descriptor_is_repaired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            runtime = root / "runtime"
            arguments = (
                "--source",
                str(fixture.skill),
                "--runtime-dir",
                str(runtime),
                "--local",
                str(project),
                "--codex",
            )
            self.run_installer(*arguments)
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                    mock.patch.dict(
                        os.environ,
                        {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                    ):
                core_version = MODULE.requirements_digest(
                    fixture.skill / "requirements-core.txt"
                )
                descriptor = MODULE.support_descriptor_default(
                    "local",
                    project.resolve(),
                    version_key=core_version,
                )
            descriptor.unlink()
            marker = runtime / "unbound-runtime-must-not-run"
            marker.write_text("replace", encoding="utf-8")
            repaired = self.run_installer(*arguments)
            self.assertIn("Prepared managed Python runtime", repaired.stdout)
            self.assertFalse(marker.exists())
            self.assertEqual(
                json.loads(descriptor.read_text(encoding="utf-8"))["python"],
                str(MODULE.runtime_python_path(runtime.absolute())),
            )

    def local_runtime_descriptor(self, fixture: InstallerFixture, project: Path) -> Path:
        with mock.patch.object(MODULE.Path, "home", return_value=self.support_home), \
                mock.patch.dict(
                    os.environ,
                    {"XDG_DATA_HOME": str(self.support_home / ".local" / "share")},
                ):
            return MODULE.support_descriptor_default(
                "local",
                project.resolve(),
                version_key=MODULE.requirements_digest(fixture.skill / "requirements-core.txt"),
            )

    def test_rerun_and_dry_run_messages_describe_what_would_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            runtime = root / "runtime"
            arguments = (
                "--source",
                str(fixture.skill),
                "--runtime-dir",
                str(runtime),
                "--local",
                str(project),
                "--codex",
            )
            first = self.run_installer(*arguments)
            self.assertIn("Recorded managed runtime for Econ Review", first.stdout)
            self.assertIn("Restart or reload Codex so it discovers the installed skill.", first.stdout)
            descriptor = self.local_runtime_descriptor(fixture, project)
            recorded = descriptor.read_bytes()

            before = descriptor.stat()
            dry = self.run_installer(*arguments, "--dry-run")
            self.assertIn("Would keep current Codex (project)", dry.stdout)
            self.assertIn("Would keep current managed runtime record for Econ Review", dry.stdout)
            self.assertIn(
                f"Would verify and reuse or replace managed Python runtime: {runtime.absolute()}",
                dry.stdout,
            )
            self.assertIn("only if that runtime is replaced", dry.stdout)
            self.assertNotIn("Would already", dry.stdout)
            self.assertNotIn("Restart or reload", dry.stdout)
            after = descriptor.stat()
            self.assertEqual(after.st_mtime_ns, before.st_mtime_ns)
            self.assertEqual(after.st_ino, before.st_ino)

            if os.name != "nt":
                # The rewrite also restores private permissions on the record.
                descriptor.chmod(0o644)
            second = self.run_installer(*arguments)
            self.assertIn("Already current managed runtime record for Econ Review", second.stdout)
            self.assertNotIn("Recorded managed runtime", second.stdout)
            self.assertEqual(descriptor.read_bytes(), recorded)
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(descriptor.stat().st_mode), 0o600)
            self.assertIn(
                "No skill files changed. If Codex does not list Econ Review yet, restart or reload it.",
                second.stdout,
            )
            self.assertNotIn("so it discovers", second.stdout)

    def test_first_copy_for_both_clients_uses_the_plural_restart_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            arguments = ("--source", str(fixture.skill), "--local", str(project), "--all", "--copy-only")
            first = self.run_installer(*arguments)
            self.assertIn(
                "Restart or reload Claude Code and Codex so they discover the installed skill.",
                first.stdout,
            )
            self.assertNotIn("so it discovers", first.stdout)
            # Repairing one of the two copies counts as a change.
            (project / ".claude" / "skills" / "econ-review" / "SKILL.md").write_text(
                "edited", encoding="utf-8"
            )
            repaired = self.run_installer(*arguments)
            self.assertIn("Already current Codex (project)", repaired.stdout)
            self.assertIn("so they discover the installed skill", repaired.stdout)

    def test_modified_installed_file_is_repaired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            arguments = (
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
            )
            self.run_installer(*arguments)
            installed = project / ".agents" / "skills" / "econ-review" / "SKILL.md"
            installed.write_text("tampered", encoding="utf-8")
            result = self.run_installer(*arguments)
            self.assertIn("Installed Codex (project)", result.stdout)
            self.assertEqual(
                installed.read_text(encoding="utf-8"),
                (fixture.skill / "SKILL.md").read_text(encoding="utf-8"),
            )
            backups = list(
                (self.support_home / ".openeconai" / "backups" / "econ-review").rglob(
                    "SKILL.md"
                )
            )
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "tampered")

    def assert_standalone_layout(self, destination: Path) -> None:
        self.assertTrue((destination / "SKILL.md").is_file())
        for name in PLUGIN_ONLY_ROOTS:
            self.assertFalse(
                MODULE._path_present(destination / name),
                f"standalone install contains plugin payload: {name}",
            )

    def test_standalone_install_omits_native_plugin_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            add_plugin_payload(fixture.skill)
            project = root / "project"
            project.mkdir()
            arguments = (
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--all",
                "--copy-only",
            )
            self.run_installer(*arguments)
            for destination in (
                project / ".claude" / "skills" / "econ-review",
                project / ".agents" / "skills" / "econ-review",
            ):
                self.assert_standalone_layout(destination)
                state = json.loads(
                    (destination / ".econ-review-install.json").read_text(encoding="utf-8")
                )
                self.assertFalse(
                    any(
                        relative.split("/", 1)[0] in PLUGIN_ONLY_ROOTS
                        for relative in state["source_manifest"]
                    )
                )
            repeated = self.run_installer(*arguments)
            self.assertEqual(repeated.stdout.count("Already current"), 2)
            for client in (".claude-plugin", ".codex-plugin", "skills"):
                self.assertTrue((fixture.skill / client).is_dir())

    def test_setup_prints_and_records_the_installed_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            version_file = fixture.skill / "scripts" / "skill_version.py"
            version_file.write_text('SKILL_VERSION = "1.2.3"\n', encoding="utf-8")
            project = root / "project"
            project.mkdir()
            arguments = (
                "--source", str(fixture.skill), "--local", str(project), "--codex", "--copy-only",
            )
            state_path = (
                project / ".agents" / "skills" / "econ-review" / ".econ-review-install.json"
            )
            self.assertIn("Econ Review version: 1.2.3\n", self.run_installer(*arguments).stdout)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["skill_version"], "1.2.3")
            self.assertIn("Already current", self.run_installer(*arguments).stdout)

            # A copy installed before versions were recorded is not a user edit.
            state.pop("skill_version")
            state_path.write_text(json.dumps(state), encoding="utf-8")
            version_file.write_text('SKILL_VERSION = "1.2.4"\n', encoding="utf-8")
            updated = self.run_installer(*arguments)
            self.assertIn("Econ Review version: 1.2.4\n", updated.stdout)
            self.assertNotIn("Preserved", updated.stdout)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["skill_version"], "1.2.4")

    def test_plugin_shaped_standalone_install_is_migrated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            add_plugin_payload(fixture.skill)
            project = root / "project"
            project.mkdir()
            intact = project / ".agents" / "skills" / "econ-review"
            modified = project / ".claude" / "skills" / "econ-review"
            # Reproduce the 0.2.2 layout: a managed copy of the full plugin tree.
            files = MODULE.validate_source(fixture.skill)
            plugin_manifest = MODULE.file_manifest(fixture.skill, files)
            with mock.patch.object(MODULE.Path, "home", return_value=self.support_home):
                for destination in (intact, modified):
                    MODULE.install_one(
                        fixture.skill,
                        files,
                        plugin_manifest,
                        destination,
                        "legacy layout",
                        None,
                        dry_run=False,
                    )
            self.assertTrue((intact / ".codex-plugin" / "plugin.json").is_file())
            (modified / "skills" / "econ-review" / "SKILL.md").write_text(
                "local edit", encoding="utf-8"
            )

            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--all",
                "--copy-only",
            )

            self.assertIn("Installed Codex (project)", result.stdout)
            self.assertIn("Installed Claude Code (project)", result.stdout)
            self.assert_standalone_layout(intact)
            self.assert_standalone_layout(modified)
            backups = self.support_home / ".openeconai" / "backups" / "econ-review"
            preserved = list(backups.rglob("SKILL.md"))
            self.assertEqual(
                [path.read_text(encoding="utf-8") for path in preserved if path.parent.name == "econ-review"],
                ["local edit"],
            )
            self.assertEqual(result.stdout.count("Preserved modified prior copy"), 1)

    def test_unrecorded_plugin_shaped_copy_is_replaced_or_preserved_without_calling_it_modified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            add_plugin_payload(fixture.skill)
            project = root / "project"
            project.mkdir()
            identical = project / ".agents" / "skills" / "econ-review"
            edited = project / ".claude" / "skills" / "econ-review"
            # A copy made without install state (as scripts/install.sh did before 0.3.0).
            for destination in (identical, edited):
                shutil.copytree(fixture.skill, destination)
            (edited / "SKILL.md").write_text("local edit", encoding="utf-8")

            result = self.run_installer(
                "--source", str(fixture.skill), "--local", str(project), "--all", "--copy-only",
            )

            self.assert_standalone_layout(identical)
            self.assert_standalone_layout(edited)
            self.assertNotIn("Preserved modified prior copy", result.stdout)
            self.assertEqual(result.stdout.count("Preserved prior copy (it has no install record"), 1)
            backups = self.support_home / ".openeconai" / "backups" / "econ-review"
            preserved = [path for path in backups.rglob("SKILL.md") if path.read_text(encoding="utf-8") == "local edit"]
            self.assertEqual(len(preserved), 1)
            # Only the edited copy was backed up; the identical one was replaced in place.
            self.assertEqual(len({path.relative_to(backups).parts[0] for path in backups.rglob("SKILL.md")}), 1)

    def test_real_package_installs_as_a_valid_standalone_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            self.run_installer("--local", str(project), "--all", "--copy-only")
            validator = ROOT / "econ-review" / "scripts" / "validate_skill_package.py"
            for destination in (
                project / ".claude" / "skills" / "econ-review",
                project / ".agents" / "skills" / "econ-review",
            ):
                self.assert_standalone_layout(destination)
                for profile in ("auto", "standalone"):
                    validated = subprocess.run(
                        [sys.executable, str(validator), "--profile", profile, str(destination)],
                        text=True,
                        capture_output=True,
                        check=False,
                    )
                    self.assertEqual(validated.returncode, 0, validated.stdout + validated.stderr)

    def test_running_installed_scripts_does_not_make_the_next_update_back_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            arguments = ("--local", str(project), "--codex", "--copy-only")
            self.run_installer(*arguments)
            destination = project / ".agents" / "skills" / "econ-review"
            environment = os.environ.copy()
            environment.pop("PYTHONDONTWRITEBYTECODE", None)
            # INSTALL.md's verification step and every review run execute
            # bundled scripts from the installed tree, which writes bytecode.
            subprocess.run(
                [sys.executable, str(destination / "scripts" / "validate_skill_package.py"), str(destination)],
                text=True, capture_output=True, check=True, env=environment,
            )
            subprocess.run(
                [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import finalize_review",
                 str(destination / "scripts")],
                text=True, capture_output=True, check=True, env=environment,
            )
            self.assertTrue(any(destination.rglob("__pycache__")))
            backups = self.support_home / ".openeconai" / "backups" / "econ-review"
            result = self.run_installer(*arguments)
            self.assertIn("Already current Codex (project)", result.stdout)
            self.assertNotIn("Preserved", result.stdout)
            self.assertFalse(backups.exists())
            # The caches are not verified source, so a current copy drops them
            # (a planted header-matching .pyc would otherwise shadow the source).
            self.assertFalse(any(destination.rglob("__pycache__")))

            if os.name != "nt":
                subprocess.run(
                    [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import finalize_review",
                     str(destination / "scripts")],
                    text=True, capture_output=True, check=True, env=environment,
                )
                self.assertTrue(any(destination.rglob("__pycache__")))
                merged = {**os.environ, "HOME": str(self.support_home)}
                merged.pop("CLAUDE_CONFIG_DIR", None)
                merged.pop("CODEX_HOME", None)
                shell = subprocess.run(
                    ["bash", str(ROOT / "scripts" / "install.sh"), "--local", str(project), "--codex"],
                    text=True, capture_output=True, check=True, env=merged,
                )
                self.assertIn("Already current", shell.stdout)
                self.assertNotIn("Preserved", shell.stdout)
                self.assertFalse(any(destination.rglob("__pycache__")))
                # A byte-identical copy without install state is not a user edit either.
                (destination / ".econ-review-install.json").unlink()
                result = self.run_installer(*arguments)
                self.assertIn("Installed Codex (project)", result.stdout)
                self.assertNotIn("Preserved", result.stdout)
                self.assertFalse(backups.exists())

    def test_bytecode_cache_without_declared_source_still_counts_as_a_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            arguments = ("--local", str(project), "--codex", "--copy-only")
            self.run_installer(*arguments)
            cache = project / ".agents" / "skills" / "econ-review" / "scripts" / "__pycache__"
            cache.mkdir()
            (cache / "planted_module.cpython-312.pyc").write_bytes(b"not declared")
            result = self.run_installer(*arguments)
            self.assertIn("Installed Codex (project)", result.stdout)
            self.assertIn("Preserved modified prior copy", result.stdout)
            self.assertFalse(cache.exists())

    def test_unmarked_plugin_shaped_codex_legacy_copy_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            add_plugin_payload(fixture.skill)
            legacy = self.support_home / ".codex" / "skills" / "econ-review"
            shutil.copytree(fixture.skill, legacy)

            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
            )

            self.assert_standalone_layout(self.support_home / ".agents" / "skills" / "econ-review")
            self.assertFalse(legacy.exists())
            self.assertIn("Removed generated legacy Codex copy", result.stdout)

    def test_codex_global_install_migrates_only_codex_legacy_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            legacy = self.support_home / ".codex" / "skills" / "econ-review"
            shutil.copytree(fixture.skill, legacy)
            claude = self.support_home / ".claude" / "skills" / "econ-review"
            claude.mkdir(parents=True)
            sentinel = claude / "keep.txt"
            sentinel.write_text("other client", encoding="utf-8")

            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
            )

            current = self.support_home / ".agents" / "skills" / "econ-review"
            self.assertTrue((current / "SKILL.md").is_file())
            self.assertFalse(legacy.exists())
            self.assertIn("Removed generated legacy Codex copy", result.stdout)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "other client")

    def test_codex_global_install_ignores_invalid_claude_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
                env={"CLAUDE_CONFIG_DIR": "relative-other-client-path"},
            )
            self.assertIn("Installed Codex (global)", result.stdout)
            self.assertTrue(
                (self.support_home / ".agents" / "skills" / "econ-review" / "SKILL.md").is_file()
            )
            self.assertFalse((self.support_home / ".claude").exists())

    def test_aliased_codex_home_never_removes_current_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            alias = self.support_home / "alias"
            alias.mkdir(parents=True)
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
                env={"CODEX_HOME": str(alias / ".." / ".agents")},
            )
            current = self.support_home / ".agents" / "skills" / "econ-review"
            self.assertTrue((current / "SKILL.md").is_file())
            self.assertIn("Skipped aliased legacy Codex path", result.stdout)

    def test_cross_volume_preservation_moves_copy_outside_skill_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "external-volume" / "skills" / "econ-review"
            source.mkdir(parents=True)
            (source / "local-notes.md").write_text("preserve me", encoding="utf-8")
            destination = root / "backup-run" / "saved-copy"
            original_rename = MODULE.Path.rename

            def simulated_cross_volume(path: Path, target: Path) -> Path:
                if Path(target) == destination:
                    raise OSError(errno.EXDEV, "cross-device link")
                return original_rename(path, target)

            with mock.patch.object(
                MODULE,
                "_backup_destination",
                return_value=destination,
            ), mock.patch.object(
                MODULE.Path,
                "rename",
                autospec=True,
                side_effect=simulated_cross_volume,
            ):
                preserved = MODULE.preserve_inactive_copy(source)
            self.assertFalse(source.exists())
            self.assertEqual(
                (preserved / "local-notes.md").read_text(encoding="utf-8"),
                "preserve me",
            )
            self.assertNotIn("skills", preserved.relative_to(root / "external-volume").parts)
            self.assertFalse(destination.exists())

    @unittest.skipIf(os.name == "nt", "symlink creation is privilege-dependent on Windows")
    def test_install_never_follows_linked_central_backup_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            installed = self.support_home / ".claude/skills/econ-review"
            installed.mkdir(parents=True)
            (installed / "local-notes.md").write_text("preserve me", encoding="utf-8")
            outside = Path(tmp) / "outside-backups"
            outside.mkdir()
            self.support_home.mkdir(parents=True, exist_ok=True)
            (self.support_home / ".openeconai").symlink_to(
                outside, target_is_directory=True
            )
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--claude",
                "--copy-only",
            )
            self.assertTrue((installed / "SKILL.md").is_file())
            self.assertEqual(list(outside.rglob("local-notes.md")), [])
            preserved = list(
                (self.support_home / ".claude/.openeconai-inactive/econ-review").rglob(
                    "local-notes.md"
                )
            )
            self.assertEqual(len(preserved), 1)
            self.assertEqual(preserved[0].read_text(encoding="utf-8"), "preserve me")
            # The folder has no install record, so it is kept without being called modified.
            self.assertIn("Preserved prior copy (it has no install record", result.stdout)

    @unittest.skipIf(os.name == "nt", "symlink creation is privilege-dependent on Windows")
    def test_install_refuses_symlinked_canonical_destination_ancestor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            outside = Path(tmp) / "outside-agents"
            outside.mkdir()
            self.support_home.mkdir(parents=True)
            (self.support_home / ".agents").symlink_to(outside, target_is_directory=True)
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("refusing unsafe Codex", result.stderr)
            self.assertIn(f"is a link to {outside.resolve()}", result.stderr)
            self.assertIn("replace the link with a real folder", result.stderr)
            self.assertFalse((outside / "skills").exists())

    @unittest.skipIf(os.name == "nt", "symlink creation is privilege-dependent on Windows")
    def test_linked_client_folder_gets_advice_that_works(self) -> None:
        # (link, its target, advice in the message, environment and client that follow it)
        layouts = (
            (".claude", "dotfiles/claude", "Set CLAUDE_CONFIG_DIR to {target}",
             "{target}", "--claude"),
            (".claude/skills", "dotfiles/claude/skills", "Set CLAUDE_CONFIG_DIR to {parent}",
             "{parent}", "--claude"),
            (".claude/skills", ".agents/skills", "install with --codex", None, "--codex"),
        )
        for number, (link_name, target_name, advice, config_dir, client) in enumerate(layouts):
            with self.subTest(link=link_name, target=target_name), tempfile.TemporaryDirectory() as tmp:
                fixture = InstallerFixture(Path(tmp) / "source")
                home = Path(tmp).resolve() / f"home-{number}"
                target = home / target_name
                target.mkdir(parents=True)
                link = home / link_name
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(target, target_is_directory=True)
                names = {"target": target, "parent": target.parent}
                arguments = ("--source", str(fixture.skill), "--global", "--copy-only")

                refused = self.run_installer(
                    *arguments, "--claude", env={"HOME": str(home)}, check=False
                )
                self.assertEqual(refused.returncode, 1)
                self.assertIn(f"{link} is a link to {target}", refused.stderr)
                self.assertIn(advice.format(**names), refused.stderr)

                environment = {"HOME": str(home)}
                if config_dir:
                    environment["CLAUDE_CONFIG_DIR"] = config_dir.format(**names)
                self.run_installer(*arguments, client, env=environment)
                self.assertTrue((home / ".claude/skills/econ-review/SKILL.md").is_file())
                self.assertTrue(link.is_symlink())

    def test_case_only_codex_home_alias_never_removes_current_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            self.support_home.mkdir(parents=True)
            uppercase_home = Path(str(self.support_home).upper())
            try:
                same_home = os.path.samefile(self.support_home, uppercase_home)
            except OSError:
                same_home = False
            if not same_home:
                self.skipTest("test requires a case-insensitive filesystem")
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
                env={"CODEX_HOME": str(uppercase_home / ".AGENTS")},
            )
            current = self.support_home / ".agents" / "skills" / "econ-review"
            self.assertTrue((current / "SKILL.md").is_file())
            self.assertIn("Skipped aliased legacy Codex path", result.stdout)

    def test_installation_requires_an_explicit_client_selector(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = InstallerFixture(Path(tmp) / "source")
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--copy-only",
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("choose exactly one", result.stderr)
            self.assertFalse((self.support_home / ".claude").exists())
            self.assertFalse((self.support_home / ".agents").exists())

    def test_claude_global_install_leaves_all_codex_paths_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            current_codex = self.support_home / ".agents" / "skills" / "econ-review"
            legacy_codex = self.support_home / ".codex" / "skills" / "econ-review"
            for destination, value in (
                (current_codex, "current Codex"),
                (legacy_codex, "legacy Codex"),
            ):
                destination.mkdir(parents=True)
                (destination / "keep.txt").write_text(value, encoding="utf-8")

            self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--claude",
                "--copy-only",
            )

            self.assertTrue(
                (self.support_home / ".claude" / "skills" / "econ-review" / "SKILL.md").is_file()
            )
            self.assertEqual(
                (current_codex / "keep.txt").read_text(encoding="utf-8"),
                "current Codex",
            )
            self.assertEqual(
                (legacy_codex / "keep.txt").read_text(encoding="utf-8"),
                "legacy Codex",
            )

    def test_modified_codex_legacy_copy_is_preserved_outside_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            legacy = self.support_home / ".codex" / "skills" / "econ-review"
            shutil.copytree(fixture.skill, legacy)
            (legacy / "local-notes.md").write_text("preserve me", encoding="utf-8")

            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--global",
                "--codex",
                "--copy-only",
            )

            self.assertFalse(legacy.exists())
            backups = list(
                (self.support_home / ".openeconai" / "backups" / "econ-review").rglob(
                    "local-notes.md"
                )
            )
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "preserve me")
            self.assertIn("Preserved modified legacy Codex copy", result.stdout)

    def test_unlisted_installed_module_is_removed_before_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            (fixture.skill / "scripts" / "pdf_ingestion.py").write_text(
                "import hashlib\n"
                "import sys\n"
                "assert sys.argv[-1] == 'doctor'\n"
                "print('fixture doctor: complete')\n",
                encoding="utf-8",
            )
            project = root / "project"
            project.mkdir()
            arguments = (
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                "--copy-only",
            )
            self.run_installer(*arguments)
            destination = project / ".agents" / "skills" / "econ-review"
            marker = root / "shadow-module-ran"
            shadow = destination / "scripts" / "hashlib.py"
            shadow.write_text(
                f"open({str(marker)!r}, 'w', encoding='utf-8').write('executed')\n",
                encoding="utf-8",
            )

            result = self.run_installer(*arguments, "--check")

            self.assertIn("Installed Codex (project)", result.stdout)
            self.assertFalse(shadow.exists())
            self.assertFalse(marker.exists())

    def test_failed_runtime_refresh_restores_previous_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            runtime = root / "runtime"
            arguments = (
                "--source",
                str(fixture.skill),
                "--runtime-dir",
                str(runtime),
                "--local",
                str(project),
                "--codex",
            )
            self.run_installer(*arguments)
            marker = runtime / "preserved.txt"
            marker.write_text("previous runtime", encoding="utf-8")
            (fixture.skill / "requirements-core.txt").write_text(
                "this is not a valid requirement @@@\n",
                encoding="utf-8",
            )
            result = self.run_installer(*arguments, "--refresh-runtime", check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("no command output was echoed", result.stderr)
            self.assertIn("The cause is not one that setup recognizes", result.stderr)
            self.assertEqual(marker.read_text(encoding="utf-8"), "previous runtime")

    def test_unreachable_package_index_is_named_without_leaking_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            (fixture.skill / "requirements-core.txt").write_text("jsonschema\n", encoding="utf-8")
            project = root / "project"
            project.mkdir()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--local",
                str(project),
                "--codex",
                env={
                    # Port 9 (discard) refuses the connection at once.
                    "PIP_INDEX_URL": "http://reader:s3cret-token@127.0.0.1:9/simple",
                    "PIP_CONFIG_FILE": os.devnull,
                    "PIP_RETRIES": "1",
                    "NO_PROXY": "127.0.0.1",
                },
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("The package index could not be reached", result.stderr)
            self.assertIn("allow network access", result.stderr)
            self.assertNotIn("ready-made version", result.stderr)
            self.assertIn("-m pip install --dry-run", result.stderr)
            self.assertNotIn("s3cret-token", result.stdout + result.stderr)
            self.assertNotIn("127.0.0.1", result.stdout + result.stderr)
            self.assertFalse((project / ".agents").exists())

    def test_pip_failures_are_classified_in_fixed_words(self) -> None:
        # Fragments copied from pip 23.2.1 and 26.3.1, except the last four.
        unanswered = (
            "ERROR: Could not find a version that satisfies the requirement jsonschema (from versions: none)\n"
            "ERROR: No matching distribution found for jsonschema\n"
        )
        cases = (
            ("NewConnectionError('Failed to establish a new connection: [Errno 61] Connection refused')\n"
             + unanswered, "could not be reached"),
            ("NameResolutionError(\"Failed to resolve 'index.example'\")\n" + unanswered,
             "could not be reached"),
            ("SSLError(SSLCertVerificationError(1, '[SSL: CERTIFICATE_VERIFY_FAILED]'))\n" + unanswered,
             "certificate check"),
            ("OSError('Tunnel connection failed: 407 Proxy Authentication Required')\n" + unanswered,
             "proxy asks for a login"),
            ("WARNING: 401 Error, Credentials not correct for http://index.example/\n" + unanswered,
             "refused the login"),
            (unanswered, "offered no packages"),
            ("ERROR: Could not find a version that satisfies the requirement jsonschema==999 "
             "(from versions: 4.25.1, 4.26.0)\nERROR: No matching distribution found for jsonschema==999\n",
             "no ready-made version"),
            # The index answered, but every version needs a newer Python.
            ("ERROR: Ignored the following versions that require a different python version: "
             "13.0.0 Requires-Python >=3.11\n" + unanswered, "no ready-made version"),
            # A retry that recovered is not the cause when a build then fails.
            ("WARNING: Retrying after connection broken by 'ReadTimeoutError'\n"
             "error: subprocess-exited-with-error\nERROR: Failed building wheel for cryptography\n",
             "no ready-made version"),
            ("ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device\n",
             "disk is full"),
            ("something new", "not one that setup recognizes"),
        )
        for output, expected in cases:
            with self.subTest(expected=expected):
                reason = MODULE.pip_failure_reason(output + "https://reader:s3cret-token@index.example")
                self.assertIn(expected, reason)
                self.assertNotIn("s3cret-token", reason)
                self.assertNotIn("index.example", reason)

    def test_missing_poppler_is_reported_without_system_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source", doctor_exit=1)
            project = root / "project"
            project.mkdir()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--runtime-dir",
                str(root / "runtime"),
                "--local",
                str(project),
                "--codex",
                env={"PATH": str(root / "empty-path")},
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("Missing required Poppler commands", result.stdout)
            self.assertIn("non-admin setup", result.stdout)
            self.assertIn("PDF setup is incomplete", result.stdout)
            self.assertNotIn("sudo", result.stdout)

    def test_source_links_and_credential_files_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            secret = fixture.skill / ".env"
            secret.write_text("TOKEN=synthetic", encoding="utf-8")
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--copy-only",
                "--codex",
                env={"HOME": str(root / "home"), "CODEX_HOME": str(root / "codex")},
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("credential-bearing file", result.stderr)
            self.assertNotIn("TOKEN=synthetic", result.stderr)

    def test_source_license_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            (fixture.skill / "LICENSE").unlink()
            result = self.run_installer(
                "--source",
                str(fixture.skill),
                "--copy-only",
                "--codex",
                env={"HOME": str(root / "home"), "CODEX_HOME": str(root / "codex")},
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing a safe LICENSE", result.stderr)

    def test_bash_setup_flag_delegates_to_cross_platform_installer(self) -> None:
        if os.name == "nt":
            self.skipTest("Bash wrapper is not the native Windows entry point")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            result = subprocess.run(
                [
                    "bash",
                    str(ROOT / "scripts" / "install.sh"),
                    "--setup",
                    "--source",
                    str(fixture.skill),
                    "--local",
                    str(project),
                    "--codex",
                    "--dry-run",
                ],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn("Would create managed Python runtime", result.stdout)
            self.assertFalse((project / ".agents").exists())

    def test_bash_setup_flag_alone_reaches_the_installer_message(self) -> None:
        if os.name == "nt" or not Path("/bin/bash").is_file():
            self.skipTest("Bash wrapper is not the native Windows entry point")
        # macOS ships Bash 3.2, where an empty array under set -u is an error.
        result = subprocess.run(
            ["/bin/bash", str(ROOT / "scripts" / "install.sh"), "--setup"],
            text=True,
            capture_output=True,
            check=False,
            env={**os.environ, "HOME": str(self.support_home)},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("unbound variable", result.stderr)
        self.assertIn("choose exactly one of --claude, --codex, or --all", result.stderr)

    def test_root_python_wrapper_delegates_to_canonical_setup_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture = InstallerFixture(root / "source")
            project = root / "project"
            project.mkdir()
            arguments = (
                "--source",
                str(fixture.skill),
                "--copy-only",
                "--local",
                str(project),
                "--codex",
                "--dry-run",
            )
            environment = os.environ.copy()
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            canonical = subprocess.run(
                [sys.executable, str(SCRIPT), *arguments],
                text=True,
                capture_output=True,
                env=environment,
                check=True,
            )
            wrapper = subprocess.run(
                [sys.executable, str(ROOT_WRAPPER), *arguments],
                text=True,
                capture_output=True,
                env=environment,
                check=True,
            )
            self.assertEqual(wrapper.stdout, canonical.stdout)
            self.assertEqual(wrapper.stderr, canonical.stderr)


if __name__ == "__main__":
    unittest.main()
