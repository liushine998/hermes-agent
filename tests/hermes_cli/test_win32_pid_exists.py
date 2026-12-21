"""Tests for Windows dead-handle ERROR_ACCESS_DENIED disambiguation in win32_pid_exists."""

from __future__ import annotations

import ctypes
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from hermes_cli import _subprocess_compat as compat


def _patch_access_denied(monkeypatch, err_code: int):
    kernel32 = SimpleNamespace(
        OpenProcess=MagicMock(return_value=0),
        WaitForSingleObject=MagicMock(),
        CloseHandle=MagicMock(),
    )
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, use_last_error=False: kernel32)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: err_code)
    return kernel32


def test_access_denied_not_in_enum_processes_returns_false(monkeypatch):
    """Terminated EPROCESS with lingering handle returns ERROR_ACCESS_DENIED but is absent from EnumProcesses."""
    _patch_access_denied(monkeypatch, 5)
    monkeypatch.setattr(compat, "_win32_pid_in_enum_processes", lambda pid: False)
    assert compat.win32_pid_exists(39472) is False


def test_access_denied_in_enum_processes_returns_true(monkeypatch):
    """Live elevated/other-session process returns ERROR_ACCESS_DENIED and is present in EnumProcesses."""
    _patch_access_denied(monkeypatch, 5)
    monkeypatch.setattr(compat, "_win32_pid_in_enum_processes", lambda pid: True)
    assert compat.win32_pid_exists(39472) is True


def test_access_denied_enum_processes_unavailable_falls_back_true(monkeypatch):
    """If EnumProcesses fails, stay conservative and treat ERROR_ACCESS_DENIED as alive."""
    _patch_access_denied(monkeypatch, 5)
    monkeypatch.setattr(compat, "_win32_pid_in_enum_processes", lambda pid: None)
    assert compat.win32_pid_exists(39472) is True


def test_invalid_parameter_returns_false_without_enum(monkeypatch):
    """ERROR_INVALID_PARAMETER (87) short-circuits to False without calling EnumProcesses."""
    _patch_access_denied(monkeypatch, 87)
    called = []
    monkeypatch.setattr(compat, "_win32_pid_in_enum_processes", lambda pid: called.append(pid) or True)
    assert compat.win32_pid_exists(39472) is False
    assert called == []


@pytest.mark.parametrize("pid", [0, -1])
def test_non_positive_pid_returns_false(pid):
    assert compat.win32_pid_exists(pid) is False
