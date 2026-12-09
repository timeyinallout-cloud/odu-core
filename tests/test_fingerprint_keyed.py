"""Keying changes who can do the arithmetic, not how many bits there are.

The honest claim is narrow, so these pin it down rather than letting the
feature imply more than it gives:

* a keyed fingerprint is still `length` bytes — keying adds no entropy
* it is standard HMAC-SHA-256, so `openssl dgst -sha256 -hmac` agrees and
  nobody has to trust this implementation to reproduce it
* the key actually participates: different keys give different phrases, and
  an unkeyed reader cannot reproduce a keyed one
"""
from __future__ import annotations

import hashlib
import hmac
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from odu_core.fingerprint import DEFAULT_BYTES, digest, fingerprint, matches, say

PAYLOAD = b"the same file, both ends of the phone"
KEY = b"a shared secret"


def test_keying_changes_the_answer():
    assert digest(PAYLOAD) != digest(PAYLOAD, key=KEY)


def test_a_different_key_changes_the_answer():
    assert digest(PAYLOAD, key=KEY) != digest(PAYLOAD, key=b"another secret")


def test_keying_adds_no_bits():
    """The security argument is about computability, not length."""
    for n in (1, 3, 8, 16):
        assert len(digest(PAYLOAD, length=n, key=KEY)) == n
        assert len(digest(PAYLOAD, length=n)) == n


def test_it_is_real_hmac_sha256_so_openssl_agrees():
    want = hmac.new(KEY, PAYLOAD, hashlib.sha256).digest()[:DEFAULT_BYTES]
    assert digest(PAYLOAD, key=KEY) == want


def test_unkeyed_is_still_a_plain_truncated_sha256():
    """Keying must not have changed the default path."""
    assert digest(PAYLOAD) == hashlib.sha256(PAYLOAD).digest()[:DEFAULT_BYTES]


def test_phrase_and_say_carry_the_key_through():
    assert fingerprint(PAYLOAD, key=KEY) != fingerprint(PAYLOAD)
    assert say(PAYLOAD, key=KEY, style="slug") != say(PAYLOAD, style="slug")


def test_matches_requires_the_same_key():
    assert matches(PAYLOAD, PAYLOAD, key=KEY)
    assert not matches(PAYLOAD, b"a different file", key=KEY)


def test_an_empty_key_is_refused_rather_than_silently_unkeyed():
    """b'' is falsy, so a careless `key=data.get('key')` would hash unkeyed."""
    with pytest.raises(ValueError):
        digest(PAYLOAD, key=b"")


def test_cli_key_file_matches_the_library(tmp_path):
    keyfile = tmp_path / "k"
    keyfile.write_bytes(KEY)
    target = tmp_path / "f"
    target.write_bytes(PAYLOAD)
    root = Path(__file__).resolve().parents[1]
    res = subprocess.run(
        [sys.executable, "-m", "odu_core.cli", "fingerprint", str(target),
         "-q", "--style", "slug", "--key-file", str(keyfile)],
        capture_output=True, text=True, cwd=root,
        env={"PYTHONPATH": str(root / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == say(PAYLOAD, key=KEY, style="slug")


def test_cli_labels_an_hmac_as_an_hmac(tmp_path):
    """A field called sha256_prefix holding an HMAC would be a lie."""
    import json
    keyfile = tmp_path / "k"
    keyfile.write_bytes(KEY)
    target = tmp_path / "f"
    target.write_bytes(PAYLOAD)
    root = Path(__file__).resolve().parents[1]
    env = {"PYTHONPATH": str(root / "src"), "PATH": "/usr/bin:/bin"}

    keyed = json.loads(subprocess.run(
        [sys.executable, "-m", "odu_core.cli", "fingerprint", str(target),
         "--json", "--key-file", str(keyfile)],
        capture_output=True, text=True, cwd=root, env=env).stdout)
    assert keyed["keyed"] is True
    assert "hmac_sha256_prefix" in keyed and "sha256_prefix" not in keyed

    plain = json.loads(subprocess.run(
        [sys.executable, "-m", "odu_core.cli", "fingerprint", str(target), "--json"],
        capture_output=True, text=True, cwd=root, env=env).stdout)
    assert plain["keyed"] is False
    # The old field name survives unkeyed, so existing consumers keep working.
    assert "sha256_prefix" in plain
