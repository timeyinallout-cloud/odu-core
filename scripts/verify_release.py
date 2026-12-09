#!/usr/bin/env python3
"""Check that release artefacts are the ones that were signed.

Needs no secret and no part of this project beyond the two files it reads, so
anyone who downloaded a release can run it. That is the whole point: a check
only the author can perform is not provenance, it is a claim.

Two things are verified, in this order, because the second is worthless
without the first:

1. ``SHA256SUMS.sig`` is a valid signature over ``SHA256SUMS`` by a key listed
   in ``signing/allowed_signers``.
2. Every file named in ``SHA256SUMS`` hashes to the digest recorded there.

**Why the key is corroborated by default.** ``signing/allowed_signers`` ships
inside the release, so anyone able to alter the artefacts can alter it in the
same breath: modify the data, rewrite ``SHA256SUMS``, substitute their own
public key, re-sign. That forgery is internally consistent and passed an
earlier draft of this script cleanly. It is caught only by comparing the key
against a channel the release does not control:

    https://api.github.com/users/timeyinallout-cloud/ssh_signing_keys

Served by GitHub, no authentication required. So this check is **on by
default** rather than offered as a flag — an opt-in safety check is one most
people never opt into, and the one case it defends against is the only case
that matters.

``--offline`` skips it for an air-gapped or network-restricted check, and says
plainly in the output what the result does and does not prove. A failure to
reach GitHub is reported as a problem, not quietly treated as a pass.

    python3 scripts/verify_release.py              # includes the key check
    python3 scripts/verify_release.py --offline    # signature + checksums only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

# Defaults to the tree this script sits in, which is what a third party gets
# when they extract a release and run it in place. --root retargets it.
DEFAULT_ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "file"
GITHUB_KEYS = "https://api.github.com/users/timeyinallout-cloud/ssh_signing_keys"

_CHUNK = 1 << 20


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def principals(allowed: Path) -> list[str]:
    out = []
    for line in allowed.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line.split(None, 1)[0])
    return out


def verify_signature(sums: Path, sig: Path, allowed: Path) -> list[str]:
    if not sig.exists():
        return [f"{sig.name} is missing — the release is unsigned"]
    if not allowed.exists():
        return ["signing/allowed_signers is missing — nothing to verify against"]
    names = principals(allowed)
    if not names:
        return ["signing/allowed_signers lists no principals"]

    for identity in names:
        with open(sums, "rb") as data:
            result = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", str(allowed),
                 "-I", identity, "-n", NAMESPACE, "-s", str(sig)],
                stdin=data, capture_output=True, text=True,
            )
        if result.returncode == 0:
            print(f"  signature OK — signed by {identity}")
            return []
    return [f"signature on {sums.name} is NOT valid for any principal in "
            f"signing/allowed_signers"]


def verify_checksums(root: Path, sums: Path) -> list[str]:
    problems = []
    checked = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            want, name = line.split(None, 1)
        except ValueError:
            problems.append(f"malformed line in {sums.name}: {line!r}")
            continue
        name = name.strip()
        path = root / name
        if not path.is_file():
            # Tolerate the build layout too, so `make verify-release` keeps
            # working in a checkout where the wheel sits under dist/.
            nested = [c for c in root.glob(f"*/{name}") if c.is_file()]
            if len(nested) == 1:
                path = nested[0]
            else:
                problems.append(f"{name}: listed in {sums.name} but missing")
                continue
        got = sha256(path)
        if got != want:
            problems.append(f"{name.strip()}: digest MISMATCH\n"
                            f"      expected {want}\n      got      {got}")
        else:
            checked += 1
    if not problems:
        print(f"  checksums OK — {checked} file(s)")
    return problems


def check_github(allowed: Path) -> list[str]:
    """Compare the shipped key against the one GitHub serves for the account."""
    try:
        with urllib.request.urlopen(GITHUB_KEYS, timeout=20) as resp:
            keys = {k["key"].strip() for k in json.load(resp)}
    except Exception as exc:                      # noqa: BLE001 - reported, not raised
        return [f"could not reach GitHub to corroborate the key: {exc}"]
    shipped = set()
    for line in allowed.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            parts = line.split()
            if len(parts) >= 3:
                shipped.add(" ".join(parts[1:3]))
    missing = shipped - keys
    if missing:
        return ["the key in signing/allowed_signers is NOT published by GitHub "
                "for this account — treat the release as untrusted"]
    print(f"  key corroborated by GitHub — {len(shipped)} key(s) match")
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--offline", action="store_true",
                    help="skip corroborating the signing key against GitHub. "
                         "The result then proves the release is internally "
                         "consistent, NOT that it came from this project.")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                    help="the extracted release to verify (default: this tree)")
    ap.add_argument("--allowed-signers", type=Path, default=None,
                    help="trust anchor to verify against. Defaults to "
                         "<root>/signing/allowed_signers, falling back to the "
                         "one shipped beside this script")
    args = ap.parse_args(argv)

    root = args.root.resolve()
    sums, sig = root / "SHA256SUMS", root / "SHA256SUMS.sig"
    # The trust anchor travels with this script, not with the directory being
    # checked: someone verifying a flat folder of downloaded assets has the
    # script from the extracted sdist and no signing/ beside the assets.
    if args.allowed_signers is not None:
        allowed = args.allowed_signers.resolve()
    else:
        allowed = root / "signing" / "allowed_signers"
        if not allowed.exists():
            allowed = DEFAULT_ROOT / "signing" / "allowed_signers"

    if not sums.exists():
        print(f"{sums} is missing — nothing to verify", file=sys.stderr)
        return 1

    problems = verify_signature(sums, sig, allowed)
    # Checksums are still worth reporting even if the signature failed: it tells
    # you whether you have a forgery or merely an unsigned build.
    problems += verify_checksums(root, sums)
    if args.offline:
        print("  key NOT corroborated (--offline) — this proves the release is "
              "internally consistent, not that it came from this project")
    else:
        problems += check_github(allowed)

    if problems:
        print(f"\n{len(problems)} problem(s):\n", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print("\nrelease verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
