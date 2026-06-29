"""Unit tests for setup.updater module."""

import asyncio
import importlib
import os
import sys
import tempfile
from unittest import mock

import pytest

# Ensure the repo root is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _import_updater():
    """Import setup.updater while preventing the module-level
    ``loop.run_until_complete(update_requirements(...))`` from executing."""
    fake_loop = mock.MagicMock()
    with mock.patch("asyncio.get_event_loop", return_value=fake_loop):
        # Bust cache so a fresh import runs the module body with our mock.
        sys.modules.pop("setup.updater", None)
        mod = importlib.import_module("setup.updater")
    return mod


_updater = _import_updater()
lines_differnce = _updater.lines_differnce
runcmd = _updater.runcmd
update_requirements = _updater.update_requirements


# ---------------------------------------------------------------------------
# Helper to run async functions in tests
# ---------------------------------------------------------------------------

def _run(coro):
    """Run an async coroutine and return its result."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ===========================================================================
# lines_differnce tests
# ===========================================================================


class TestLinesDifference:
    """Tests for the lines_differnce function."""

    def test_identical_files(self, make_file):
        """No additions or removals when files are identical."""
        lines = ["requests", "flask", "pytest"]
        f1 = make_file(lines, "a.txt")
        f2 = make_file(lines, "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == []
        assert removals == []

    def test_additions_only(self, make_file):
        """Detect lines present in file2 but absent from file1."""
        f1 = make_file(["requests"], "a.txt")
        f2 = make_file(["requests", "flask"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == ["flask"]
        assert removals == []

    def test_removals_only(self, make_file):
        """Detect lines present in file1 but absent from file2."""
        f1 = make_file(["requests", "flask"], "a.txt")
        f2 = make_file(["requests"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == []
        assert removals == ["flask"]

    def test_additions_and_removals(self, make_file):
        """Both additions and removals in a single diff."""
        f1 = make_file(["requests", "flask"], "a.txt")
        f2 = make_file(["requests", "django"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert "django" in additions
        assert "flask" in removals

    def test_empty_files(self, make_file):
        """Empty files produce no diff."""
        f1 = make_file([], "a.txt")
        f2 = make_file([], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == []
        assert removals == []

    def test_first_file_empty(self, make_file):
        """All lines of file2 appear as additions when file1 is empty."""
        f1 = make_file([], "a.txt")
        f2 = make_file(["requests", "flask"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == ["requests", "flask"]
        assert removals == []

    def test_second_file_empty(self, make_file):
        """All lines of file1 appear as removals when file2 is empty."""
        f1 = make_file(["requests", "flask"], "a.txt")
        f2 = make_file([], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == []
        assert removals == ["requests", "flask"]

    def test_duplicate_lines(self, make_file):
        """Duplicate lines within a file are handled gracefully."""
        f1 = make_file(["requests", "requests"], "a.txt")
        f2 = make_file(["requests"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert additions == []

    def test_order_change_not_reported(self, make_file):
        """Re-ordering lines should only surface genuine additions/removals."""
        f1 = make_file(["alpha", "bravo", "charlie"], "a.txt")
        f2 = make_file(["charlie", "bravo", "alpha"], "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        # lines_differnce filters out lines that appear in both added/removed
        assert additions == []
        assert removals == []

    def test_multiline_large_diff(self, make_file):
        """Stress test with many lines."""
        lines_a = [f"pkg-{i}" for i in range(100)]
        lines_b = [f"pkg-{i}" for i in range(50, 150)]

        f1 = make_file(lines_a, "a.txt")
        f2 = make_file(lines_b, "b.txt")

        additions, removals = _run(lines_differnce(f1, f2))
        assert set(additions) == {f"pkg-{i}" for i in range(100, 150)}
        assert set(removals) == {f"pkg-{i}" for i in range(0, 50)}


# ===========================================================================
# runcmd tests
# ===========================================================================


class TestRuncmd:
    """Tests for the runcmd async helper."""

    def test_echo(self):
        """Simple echo command captures stdout."""
        stdout, stderr, returncode, pid = _run(runcmd("echo hello"))
        assert stdout == "hello"
        assert returncode == 0
        assert isinstance(pid, int)

    def test_returncode_on_failure(self):
        """Non-zero return code is propagated."""
        stdout, stderr, returncode, pid = _run(runcmd("false"))
        assert returncode != 0

    def test_stderr_captured(self):
        """Stderr output is captured separately."""
        stdout, stderr, returncode, pid = _run(
            runcmd("python3 -c \"import sys; sys.stderr.write('err\\n')\"")
        )
        assert "err" in stderr

    def test_multiword_command(self):
        """Commands with multiple arguments are handled correctly."""
        stdout, stderr, returncode, pid = _run(runcmd("echo one two three"))
        assert stdout == "one two three"
        assert returncode == 0

    def test_return_type(self):
        """Return value is a 4-tuple of (str, str, int, int)."""
        result = _run(runcmd("echo test"))
        assert isinstance(result, tuple)
        assert len(result) == 4
        stdout, stderr, rc, pid = result
        assert isinstance(stdout, str)
        assert isinstance(stderr, str)
        assert isinstance(rc, int)
        assert isinstance(pid, int)


# ===========================================================================
# update_requirements tests
# ===========================================================================


class TestUpdateRequirements:
    """Tests for the update_requirements function."""

    def test_installs_new_packages(self, make_file):
        """New packages in test file are pip-installed."""
        f1 = make_file(["requests"], "main.txt")
        f2 = make_file(["requests", "flask"], "test.txt")

        mock_run = mock.AsyncMock(return_value=("ok", "", 0, 1))
        with mock.patch.object(_updater, "runcmd", mock_run):
            _run(update_requirements(f1, f2))
            mock_run.assert_called_once_with("pip install flask")

    def test_no_install_when_identical(self, make_file):
        """No pip install calls when files are identical."""
        lines = ["requests", "flask"]
        f1 = make_file(lines, "main.txt")
        f2 = make_file(lines, "test.txt")

        mock_run = mock.AsyncMock()
        with mock.patch.object(_updater, "runcmd", mock_run):
            _run(update_requirements(f1, f2))
            mock_run.assert_not_called()

    def test_install_error_handled(self, make_file):
        """Exceptions during pip install are caught and printed."""
        f1 = make_file(["requests"], "main.txt")
        f2 = make_file(["requests", "badpkg"], "test.txt")

        mock_run = mock.AsyncMock(side_effect=Exception("install failed"))
        with mock.patch.object(_updater, "runcmd", mock_run):
            # Should not raise
            _run(update_requirements(f1, f2))

    def test_multiple_new_packages(self, make_file):
        """Multiple new packages each get their own pip install call."""
        f1 = make_file([], "main.txt")
        f2 = make_file(["flask", "django", "celery"], "test.txt")

        mock_run = mock.AsyncMock(return_value=("ok", "", 0, 1))
        with mock.patch.object(_updater, "runcmd", mock_run):
            _run(update_requirements(f1, f2))
            assert mock_run.call_count == 3
            calls = [c.args[0] for c in mock_run.call_args_list]
            assert "pip install flask" in calls
            assert "pip install django" in calls
            assert "pip install celery" in calls
