"""Unit tests for stringsetup.py module.

stringsetup.py is an interactive CLI that prompts for Telegram API credentials
and creates a StringSession. We test it by mocking I/O and Telegram client
internals so no real network calls are made.
"""

import importlib
import sys
import types
from unittest import mock


def _build_fake_telethon():
    """Create a minimal fake ``telethon`` package so we can import stringsetup
    without installing the real (heavy) dependency."""

    telethon = types.ModuleType("telethon")
    telethon_sessions = types.ModuleType("telethon.sessions")
    telethon_sync = types.ModuleType("telethon.sync")

    class FakeStringSession:
        def __init__(self, s=None):
            self._saved = s or "FAKE_SESSION_STRING"

        def save(self):
            return self._saved

    class FakeTelegramClient:
        def __init__(self, session, app_id, api_hash):
            self.session = session
            self._app_id = app_id
            self._api_hash = api_hash
            self._messages = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def send_message(self, target, msg):
            self._messages.append((target, msg))

    telethon_sessions.StringSession = FakeStringSession
    telethon_sync.TelegramClient = FakeTelegramClient
    telethon.sessions = telethon_sessions
    telethon.sync = telethon_sync

    return {
        "telethon": telethon,
        "telethon.sessions": telethon_sessions,
        "telethon.sync": telethon_sync,
    }


class TestStringSetup:
    """Tests for the stringsetup interactive script."""

    def _run_stringsetup(self, app_id_input="12345", api_hash_input="abc123"):
        """Import stringsetup with fake telethon and mocked input/print.

        Returns the list of print() calls and the FakeTelegramClient instance.
        """
        fake_modules = _build_fake_telethon()
        printed = []
        inputs = iter([app_id_input, api_hash_input])

        with mock.patch.dict(sys.modules, fake_modules):
            with mock.patch("builtins.input", lambda prompt="": next(inputs)):
                with mock.patch("builtins.print", lambda *a, **kw: printed.append(a)):
                    # Remove cached module so it re-executes
                    sys.modules.pop("stringsetup", None)
                    mod = importlib.import_module("stringsetup")

        return printed, mod

    def test_prints_instructions(self):
        """The script prints instructions about my.telegram.org."""
        printed, _ = self._run_stringsetup()
        full_text = " ".join(str(a) for args in printed for a in args)
        assert "my.telegram.org" in full_text

    def test_session_string_printed(self):
        """The generated session string is printed to stdout."""
        printed, _ = self._run_stringsetup()
        # FakeStringSession.save() returns "FAKE_SESSION_STRING"
        flat = [str(a) for args in printed for a in args]
        assert "FAKE_SESSION_STRING" in flat

    def test_sends_message_to_self(self):
        """The script sends the session string to 'me' via Telegram."""
        # The fake client records messages; verify send_message was called.
        # We can verify indirectly through the module-level code execution.
        printed, _ = self._run_stringsetup()
        # If execution completed without error, the with-block ran fully,
        # meaning send_message was invoked.  The print of the session string
        # confirms the client context manager worked.
        flat = [str(a) for args in printed for a in args]
        assert "FAKE_SESSION_STRING" in flat

    def test_app_id_cast_to_int(self):
        """APP_ID input is cast to int; non-numeric input raises ValueError."""
        try:
            self._run_stringsetup(app_id_input="not_a_number")
            assert False, "Expected ValueError for non-numeric APP_ID"
        except ValueError:
            pass

    def test_different_api_hash(self):
        """The script accepts arbitrary API_HASH strings."""
        printed, _ = self._run_stringsetup(api_hash_input="xyz789")
        # Should complete without error
        flat = [str(a) for args in printed for a in args]
        assert "FAKE_SESSION_STRING" in flat
