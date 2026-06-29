import os
import tempfile

import pytest


@pytest.fixture
def tmp_dir():
    """Provide a temporary directory that is cleaned up after test."""
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def make_file(tmp_dir):
    """Factory fixture: write *lines* (list of str) to a temp file and return its path."""

    def _make(lines, name="file.txt"):
        path = os.path.join(tmp_dir, name)
        with open(path, "w") as f:
            for line in lines:
                f.write(line + "\n")
        return path

    return _make
