#!/usr/bin/env python3
"""Write ``SHA256SUMS`` for the release artefacts and sign it.

A dataset whose whole argument is provenance should not be impossible to
check. Until now the published wheel, sdist and canonical JSON could be
altered anywhere between here and a reader with nothing to notice it: PyPI,
npm, the Zenodo deposit and the GitHub release all carried bare files.

What this gives and what it does not:

* It is **tamper-evidence, not tamper-proofing.** Anyone can still hand you a
  modified file; the point is that the modification is detectable by someone
  who never has to trust us.
* The signature is made with the **same SSH key that signs the commits**
  (``signing/allowed_signers``), so there is one key to find and one key to
  revoke, not a separate release keyring nobody remembers to rotate.
* Verifying needs no secret, so a third party can do it with
  ``scripts/verify_release.py`` and ``ssh-keygen``, both of which they already
  have. That matters more than elegance: a verification step requiring an
  unusual tool does not get run.

    python3 scripts/sign_release.py                  # sign the defaults
    python3 scripts/sign_release.py dist/*.whl       # or an explicit list
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

# Default to the checkout this script lives in. --root retargets it, which is
# what makes the pair testable without touching the real tree.
DEFAULT_ROOT = Path(__file__).resolve().parents[1]

# The signature covers a namespace so a signature made for one purpose cannot
# be replayed as another. "file" is ssh-keygen's documented convention for
# signing file contents; git uses "git" for its own.
NAMESPACE = "file"

# What a release consists of. The dataset is included deliberately: it is the
# artefact people cite by DOI, and it is the one most likely to be copied out
# of the package and passed around on its own.
DEFAULT_TARGETS = ("dist/*.whl", "dist/*.tar.gz", "data/odu_256.json")

_CHUNK = 1 << 20


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def collect(root: Path, patterns: list[str]) -> list[Path]:
    """Resolve the patterns to real files under `root`."""
    found: list[Path] = []
    for pattern in patterns:
        if any(ch in pattern for ch in "*?["):
            found.extend(sorted(root.glob(pattern)))
        else:
            found.append(root / pattern)
    out = [p for p in found if p.is_file()]
    # Sorted by name so the same inputs always produce byte-identical SHA256SUMS;
    # a checksum file that reorders itself makes diffs useless for review.
    return sorted(set(out), key=lambda p: str(p.relative_to(root)))


def signing_key(root: Path) -> Path | None:
    """The private key git is already configured to sign with, if any."""
    try:
        out = subprocess.run(["git", "config", "--get", "user.signingkey"],
                             cwd=root, capture_output=True, text=True, check=False)
    except OSError:
        return None
    raw = out.stdout.strip()
    if not raw:
        return None
    pub = Path(raw).expanduser()
    # ssh-keygen -Y sign wants the PRIVATE key; git is configured with the public one.
    priv = pub.with_suffix("") if pub.suffix == ".pub" else pub
    return priv if priv.exists() else None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = DEFAULT_ROOT
    key_override: Path | None = None
    rest: list[str] = []
    it = iter(argv)
    for arg in it:
        if arg == "--root":
            root = Path(next(it)).resolve()
        elif arg == "--key":
            key_override = Path(next(it)).expanduser()
        else:
            rest.append(arg)
    sums = root / "SHA256SUMS"
    sig = root / "SHA256SUMS.sig"
    files = collect(root, rest or list(DEFAULT_TARGETS))
    if not files:
        print("nothing to sign — build the release first (`make` and a build)",
              file=sys.stderr)
        return 1

    # Basenames, not repo-relative paths. SHA256SUMS has to describe the
    # release as it is DISTRIBUTED -- four files side by side in whatever
    # directory someone downloaded them into -- not the build tree they came
    # from. The first version recorded "dist/odu_core-1.1.0.whl" and
    # "data/odu_256.json", which meant the documented verify steps failed for
    # anyone who was not standing in a checkout.
    names = [p.name for p in files]
    if len(set(names)) != len(names):
        print("two inputs share a basename — SHA256SUMS would be ambiguous",
              file=sys.stderr)
        return 1
    lines = [f"{sha256(p)}  {p.name}\n" for p in files]
    sums.write_text("".join(lines), encoding="utf-8")
    print(f"wrote {sums.name} — {len(files)} file(s)")
    for line in lines:
        print(f"  {line.rstrip()}")

    key = key_override if key_override is not None else signing_key(root)
    if key is None:
        print("\nno signing key configured (git config user.signingkey) — "
              "SHA256SUMS written but NOT signed", file=sys.stderr)
        return 1

    sig.unlink(missing_ok=True)
    result = subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(sums)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(result.stderr.strip(), file=sys.stderr)
        return 1
    print(f"signed  {sig.name}  (namespace {NAMESPACE!r}, key {key})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
