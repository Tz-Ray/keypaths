"""Skips CI must not take (test-side only).

A test that needs something a checkout may lack, the public site's clone,
skips locally.  Under CI (`CI=true`, which GitHub Actions sets) the
workflow provides it (`.github/workflows/ci.yml` checks the site out next
to this repository), so the same condition fails instead: a skip there
would hide a check the run claims to make.
"""
from __future__ import annotations

import os
from typing import NoReturn

import pytest


def in_ci() -> bool:
    """Whether this run is CI (GitHub Actions sets CI=true)."""
    return os.environ.get("CI") == "true"


def skip_or_fail_in_ci(reason: str) -> NoReturn:
    """pytest.skip(reason) locally; pytest.fail under CI."""
    if in_ci():
        pytest.fail(f"{reason} — CI provides it (.github/workflows/ci.yml), so this "
                    "check must run, not skip", pytrace=False)
    pytest.skip(reason)
