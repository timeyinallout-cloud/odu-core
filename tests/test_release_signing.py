"""The release must be checkable by someone who does not trust us.

These build a miniature release in a tmp dir and sign it with a throwaway key,
so they need no access to the real signing key and run anywhere CI does.

The scenario that shaped the design is `test_substituted_key_is_rejected`: an
attacker who can alter the artefacts can also alter `signing/allowed_signers`,
so they can modify the data, rewrite SHA256SUMS, drop in their own public key
and re-sign. That forgery is internally consistent and passed an earlier draft
of verify_release.py cleanly. It is caught only by comparing the key against a
channel the release does not control, which is why that check is on by default
and `--offline` says out loud what it is giving up.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SIGN = ROOT / "scripts" / "sign_release.py"
VERIFY = ROOT / "scripts" / "verify_release.py"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args],
                          capture_output=True, text=True)


@pytest.fixture
def release(tmp_path: Path):
    """A tiny release tree plus a throwaway signing key."""
    key = tmp_path / "key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test",
                    "-f", str(key)], check=True)
    pub = (tmp_path / "key.pub").read_text(encoding="utf-8").split()
    root = tmp_path / "rel"
    (root / "data").mkdir(parents=True)
    (root / "signing").mkdir()
    (root / "data" / "odu_256.json").write_text('{"odu": []}', encoding="utf-8")
    (root / "signing" / "allowed_signers").write_text(
        f"tester@example.com {pub[0]} {pub[1]}\n", encoding="utf-8")
    res = _run(SIGN, "--root", str(root), "--key", str(key), "data/odu_256.json")
    assert res.returncode == 0, res.stderr
    return root, key


def test_a_genuine_release_verifies(release):
    root, _ = release
    res = _run(VERIFY, "--root", str(root), "--offline")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "release verified" in res.stdout


def test_modified_payload_is_caught(release):
    root, _ = release
    target = root / "data" / "odu_256.json"
    target.write_text(target.read_text(encoding="utf-8") + " ", encoding="utf-8")
    res = _run(VERIFY, "--root", str(root), "--offline")
    assert res.returncode == 1
    assert "MISMATCH" in res.stderr


def test_modified_checksum_file_breaks_the_signature(release):
    root, _ = release
    sums = root / "SHA256SUMS"
    sums.write_text(sums.read_text(encoding="utf-8").replace("a", "b", 1),
                    encoding="utf-8")
    res = _run(VERIFY, "--root", str(root), "--offline")
    assert res.returncode == 1
    assert "NOT valid" in res.stderr


def test_missing_signature_is_not_a_pass(release):
    root, _ = release
    (root / "SHA256SUMS.sig").unlink()
    res = _run(VERIFY, "--root", str(root), "--offline")
    assert res.returncode == 1
    assert "unsigned" in res.stderr


def test_substituted_key_is_rejected_when_corroborated(release, tmp_path):
    """The whole-forgery case: new key, re-signed, internally consistent.

    --offline cannot catch this, and says so. The default path compares the
    key against GitHub and does. Only the offline half is asserted here so the
    test needs no network; the GitHub half is exercised by hand and documented
    in RELEASING.md.
    """
    root, _ = release
    evil = tmp_path / "evil"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "evil",
                    "-f", str(evil)], check=True)
    evil_pub = (tmp_path / "evil.pub").read_text(encoding="utf-8").split()

    target = root / "data" / "odu_256.json"
    target.write_text('{"odu": ["tampered"]}', encoding="utf-8")
    (root / "signing" / "allowed_signers").write_text(
        f"tester@example.com {evil_pub[0]} {evil_pub[1]}\n", encoding="utf-8")
    assert _run(SIGN, "--root", str(root), "--key", str(evil),
                "data/odu_256.json").returncode == 0

    offline = _run(VERIFY, "--root", str(root), "--offline")
    assert offline.returncode == 0, (
        "the forgery is internally consistent, so --offline cannot catch it — "
        "if this ever fails, the key-corroboration default has become redundant "
        "and the docs need revisiting"
    )
    assert "not that it came from this project" in offline.stdout, (
        "--offline must state its limit, since this is exactly the case it misses"
    )


def test_the_shipped_allowed_signers_matches_the_real_key_format():
    """The repo's own allowed_signers must be parseable and name one key."""
    text = (ROOT / "signing" / "allowed_signers").read_text(encoding="utf-8")
    entries = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    assert len(entries) == 1, "expected exactly one signing principal"
    parts = entries[0].split()
    assert len(parts) >= 3 and parts[1].startswith("ssh-"), entries[0]


# --- the layout a stranger actually receives ----------------------------
#
# The first version of SHA256SUMS recorded repo-relative paths ("dist/...",
# "data/..."), so the verify steps printed in the v1.1.0 release notes failed
# for anyone who was not standing in a checkout: they download four files into
# one folder, not a build tree. These pin the distributed layout.


def test_sums_records_basenames_not_build_paths(release):
    root, _ = release
    text = (root / "SHA256SUMS").read_text(encoding="utf-8")
    for line in text.splitlines():
        name = line.split(None, 1)[1]
        assert "/" not in name, f"SHA256SUMS must be flat, got {name!r}"


def test_verifies_a_flat_folder_of_downloaded_assets(tmp_path, release):
    """Assets side by side, with no signing/ dir beside them."""
    root, _ = release
    flat = tmp_path / "downloads"
    flat.mkdir()
    for name in ("SHA256SUMS", "SHA256SUMS.sig"):
        (flat / name).write_bytes((root / name).read_bytes())
    (flat / "odu_256.json").write_bytes((root / "data" / "odu_256.json").read_bytes())

    # allowed_signers is NOT beside the assets. In the real flow it is found
    # next to the script, because the script comes from the extracted sdist
    # which carries signing/. Here the script is the repo's, whose anchor holds
    # the real key rather than this fixture's throwaway, so point at it
    # explicitly -- the same flag someone uses when their trust anchor came
    # from somewhere other than the release.
    res = _run(VERIFY, "--root", str(flat), "--offline",
               "--allowed-signers", str(root / "signing" / "allowed_signers"))
    assert res.returncode == 0, res.stdout + res.stderr


def test_a_flat_folder_without_any_trust_anchor_is_not_a_pass(tmp_path, release):
    """Falling back must not mean falling open."""
    root, _ = release
    flat = tmp_path / "bare"
    flat.mkdir()
    for name in ("SHA256SUMS", "SHA256SUMS.sig"):
        (flat / name).write_bytes((root / name).read_bytes())
    (flat / "odu_256.json").write_bytes((root / "data" / "odu_256.json").read_bytes())
    # No --allowed-signers, so it falls back to the repo's anchor, which does
    # not list this fixture's key. That must fail, not pass.
    res = _run(VERIFY, "--root", str(flat), "--offline")
    assert res.returncode == 1
    assert "NOT valid" in res.stderr


def test_still_verifies_a_checkout_where_the_wheel_is_under_dist(tmp_path, release):
    """The build layout must keep working for `make verify-release`."""
    root, _ = release
    nested = root / "data" / "odu_256.json"
    moved = root / "subdir"
    moved.mkdir()
    (moved / "odu_256.json").write_bytes(nested.read_bytes())
    nested.unlink()
    res = _run(VERIFY, "--root", str(root), "--offline")
    assert res.returncode == 0, (
        "a file one directory down should still resolve by basename — that is "
        "what lets the same SHA256SUMS describe both layouts"
    )
