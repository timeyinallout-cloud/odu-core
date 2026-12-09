#!/usr/bin/env python3
"""Check that numbers stated in the documentation are still true.

    python3 scripts/check_claims.py

Documentation goes stale silently. The staleness gate in CI compares generated
files against their sources, but nothing catches a sentence that was true when
written and is not any more — a README claiming 129 tests, a roadmap counting
221 unnamed figures when there are 202, a release guide saying the project is
unpublished after it has been published.

Ten such claims were found by hand on 2026-08-01. This makes the checkable
subset automatic. It cannot judge prose, so `docs/audit.md` covers the rest.

Every claim below is a regex over the docs paired with a live value. A match
that disagrees fails the run; a claim with no match at all also fails, because
that means the sentence was reworded and the check is no longer watching
anything.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import tomllib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def live_values() -> dict[str, int | str]:
    """Compute what is actually true right now."""
    from odu_core.data import verification_summary

    dataset = json.loads((ROOT / "data" / "odu_256.json").read_text(encoding="utf-8"))
    named = sum(1 for o in dataset["odu"] if o["traditionalName"])

    db = ROOT / "kb" / "odu.db"
    citations = sources = 0
    if db.exists():
        con = sqlite3.connect(db)
        citations = con.execute("SELECT COUNT(*) FROM verse").fetchone()[0]
        sources = con.execute("SELECT COUNT(*) FROM source").fetchone()[0]
        con.close()

    py = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-q", "--collect-only"],
        cwd=ROOT, capture_output=True, text=True,
    )
    n_py = re.search(r"(\d+) tests? collected", py.stdout)

    ts_dir = ROOT / "ts" / "test"
    n_ts = sum(
        len(re.findall(r"^test\(", f.read_text(encoding="utf-8"), re.M))
        for f in ts_dir.glob("*.test.js")
    ) if ts_dir.exists() else 0

    v = verification_summary()
    return {
        "python_tests": int(n_py.group(1)) if n_py else -1,
        "ts_tests": n_ts,
        "named": named,
        "unnamed": 256 - named,
        "citations": citations,
        "sources": sources,
        "verified": v["verified"],
        "spec": dataset["specVersion"],
    }


# (file, human label, regex capturing one number, key into live_values)
CLAIMS: list[tuple[str, str, str, str]] = [
    ("README.md",          "test counts",      r"make test\s+# Python \((\d+)\)", "python_tests"),
    ("README.md",          "ts test counts",   r"TypeScript \((\d+)\) suites",      "ts_tests"),
    ("README.md",          "verified figures", r"\*\*(\d+) of 16\*\*|`(\d+) of 16`", "verified"),
    ("CONTRIBUTING.md",    "test counts",      r"make test\s+# (\d+) Python",      "python_tests"),
    ("CONTRIBUTING.md",    "ts test counts",   r"Python \+ (\d+) TypeScript",       "ts_tests"),
    ("CONTRIBUTING.md",    "figures sourced",  r"—\s*(\d+) of 256\s*—",            "named"),
    ("RELEASING.md",       "test counts",      r"make test\s+# (\d+) Python",      "python_tests"),
    ("RELEASING.md",       "ts test counts",   r"Python \+ (\d+) TypeScript",       "ts_tests"),
    ("RELEASING.md",       "names sourced",    r"(\d+) of 256 traditional names",  "named"),
    ("ROADMAP.md",         "test counts",      r"(\d+) Python \+ \d+ TS tests",   "python_tests"),
    ("ROADMAP.md",         "ts test counts",   r"\d+ Python \+ (\d+) TS tests",    "ts_tests"),
    ("ROADMAP.md",         "citations",        r"\| (\d+) sourced verse citations", "citations"),
    ("ROADMAP.md",         "unnamed figures",  r"remaining (\d+) compound names",  "unnamed"),
    ("docs/content-plan.md", "names sourced",  r"names, at (\d+) of 256",          "named"),
    # The episode scripts speak their numbers as words, so the markers in
    # their front matter are what gets compared. A film about refusing to
    # state unverified claims must not open on a stale test count.
    ("docs/scripts/03-verifying.md", "script python tests",
     r"python-tests:\s*(\d+)", "python_tests"),
    ("docs/scripts/03-verifying.md", "script ts tests",
     r"ts-tests:\s*(\d+)", "ts_tests"),
    ("docs/scripts/03-verifying.md", "script unnamed figures",
     r"unnamed:\s*(\d+)", "unnamed"),
]

# Phrases that were true once and would be false now. Any hit is a failure.
FORBIDDEN: list[tuple[str, str]] = [
    (r"bit patterns are unverified", "verification is complete"),
    (r"repository is local-only",    "the repository is public"),
    (r"nothing here is published",   "v1.0.0 is released"),
    # Written broadly on purpose. The first version of this matched only the
    # two exact phrasings that had just been corrected, so it was guaranteed to
    # catch nothing new -- and promptly missed "registries are still
    # deliberately untouched" four lines into RELEASING.md. Guard the claim,
    # not the sentence you happened to fix.
    (r"registr\w*[^.]{0,60}untouched|untouched[^.]{0,60}registr",
     "odu-core 1.0.0 is on PyPI and npm"),
    (r"not (yet )?(run|published|uploaded) (yet)?.{0,20}(pypi|npm|registr)",
     "odu-core 1.0.0 is on PyPI and npm"),
    (r"no remote",                   "a remote is configured"),
]

# docs/audit.md quotes the forbidden phrases as examples of what went stale —
# a file documenting the audit has to be able to name what it caught. Scripts
# and the changelog are historical narrative by design.
SKIP = {
    "CHANGELOG.md", "docs/scripts", "docs/audit.md",
    "docs/release-notes-", "data/", "ts/dist", "node_modules",
}


def check_ci_page() -> list[str]:
    """The published CI explainer must match the workflow it describes.

    It is prose about a YAML file, so it goes stale the moment a gate is added.
    That happened once: a seventh gate landed and the page still said six. The
    ordinary/provenance split had also been wrong since the page was written —
    the total was checked, the breakdown never was.
    """
    page = ROOT / "docs" / "ci-explained.html"
    workflow = ROOT / ".github" / "workflows" / "ci.yml"
    if not page.exists() or not workflow.exists():
        return []

    html = page.read_text(encoding="utf-8")
    yml = workflow.read_text(encoding="utf-8")

    # Steps that are actual gates, not environment setup.
    steps = re.findall(r"^\s+- name: (.+)$", yml, re.M)
    gates = [s for s in steps if s.strip() != "Install"]

    blocks = re.findall(r'<div class="gate( provenance)?">', html)
    ordinary = sum(1 for b in blocks if not b)
    provenance = sum(1 for b in blocks if b)

    words = {3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight"}
    out = []
    if len(blocks) != len(gates):
        out.append(
            f"docs/ci-explained.html: describes {len(blocks)} gates, the workflow "
            f"runs {len(gates)} ({', '.join(gates)})"
        )
    stated = re.search(
        r"(\w+) gates run in order.*?(\w+) are ordinary.*?(\w+) exist", html, re.S
    )
    if not stated:
        out.append("docs/ci-explained.html: gate summary sentence not found")
    else:
        total, ordn, prov = stated.groups()
        if (total, ordn, prov) != (words.get(len(blocks)), words.get(ordinary),
                                   words.get(provenance)):
            out.append(
                f"docs/ci-explained.html: says {total}/{ordn} ordinary/{prov} "
                f"provenance, body has {words.get(len(blocks))}/"
                f"{words.get(ordinary)}/{words.get(provenance)}"
            )

    # The footer names the runtimes. It said "Python 3.13, Node 24" for an hour
    # after both were bumped, because nothing compared it to the workflow.
    runners = re.search(r"<div>Runners:(.*?)</div>", html, re.S)
    if not runners:
        out.append("docs/ci-explained.html: Runners line not found — this check "
                   "is watching nothing")
    else:
        line = runners.group(1)
        matrix = re.search(r"python-version:\s*\[([^\]]+)\]", yml)
        if matrix:
            vs = sorted(
                {v.strip().strip("\"'") for v in matrix.group(1).split(",") if v.strip()},
                key=lambda v: tuple(int(p) for p in v.split(".")),
            )
            for edge in (vs[0], vs[-1]):
                if edge not in line:
                    out.append(
                        f"docs/ci-explained.html: Runners line does not mention "
                        f"Python {edge}, which ci.yml tests"
                    )
        node = re.search(r'node-version:\s*"?([0-9.]+)"?', yml)
        if node and f"Node {node.group(1)}" not in line:
            out.append(
                f"docs/ci-explained.html: Runners line does not say "
                f"'Node {node.group(1)}', which is what ci.yml installs"
            )
    return out


def check_python_support() -> list[str]:
    """pyproject's Python claims must match the versions CI actually runs.

    `classifiers` and `requires-python` are claims about which interpreters
    work. Until 2026-12-08 CI tested exactly one version while the metadata
    claimed three, so two of the three were assertions nobody had checked --
    the same shape of unverified claim this whole script exists to catch, in
    the project's own packaging. Fails if the matrix and the classifiers drift
    apart in either direction, so adding a classifier without testing it is as
    loud as testing a version without claiming it.
    """
    pyproject = ROOT / "pyproject.toml"
    workflow = ROOT / ".github" / "workflows" / "ci.yml"
    if not pyproject.exists() or not workflow.exists():
        return []

    def key(v: str) -> tuple[int, ...]:
        return tuple(int(part) for part in v.split("."))

    yml = workflow.read_text(encoding="utf-8")
    found = re.search(r"python-version:\s*\[([^\]]+)\]", yml)
    if not found:
        return [
            ".github/workflows/ci.yml: no python-version matrix found — this "
            "check is watching nothing. Update check_python_support()."
        ]
    tested = sorted(
        {v.strip().strip("\"'") for v in found.group(1).split(",") if v.strip()},
        key=key,
    )

    project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
    prefix = "Programming Language :: Python :: "
    claimed = sorted(
        {
            c[len(prefix):]
            for c in project.get("classifiers", [])
            if c.startswith(prefix) and "." in c[len(prefix):]
        },
        key=key,
    )

    out = []
    if tested != claimed:
        out.append(
            f"pyproject.toml: classifiers claim Python "
            f"{', '.join(claimed) or '(none)'} but ci.yml tests "
            f"{', '.join(tested)}"
        )

    floor = str(project.get("requires-python", "")).strip()
    match = re.fullmatch(r">=\s*(\d+\.\d+)", floor)
    if not match:
        out.append(
            f"pyproject.toml: requires-python {floor!r} is not a plain '>=X.Y' "
            f"floor, so it cannot be compared against the matrix"
        )
    elif tested and match.group(1) != tested[0]:
        out.append(
            f"pyproject.toml: requires-python is >={match.group(1)} but the "
            f"oldest version ci.yml tests is {tested[0]}"
        )
    return out


def check_package_versions() -> list[str]:
    """The three version sites must agree, and match the spec's major.

    The version is hardcoded in pyproject.toml, src/odu_core/__init__.py and
    ts/package.json, with nothing previously comparing them -- a bump that
    updated two of three would ship a package whose own CLI contradicted its
    metadata, and nothing would have said so.

    It also enforces the half of the version policy that actually protects
    consumers: major tracks the data spec, so any 1.x.y must carry spec 1.z.
    Minor and patch are free, which is what lets a fix ship without pretending
    the bit conventions changed.
    """
    pyproject = ROOT / "pyproject.toml"
    init = ROOT / "src" / "odu_core" / "__init__.py"
    pkg = ROOT / "ts" / "package.json"
    dataset = ROOT / "data" / "odu_256.json"
    if not all(p.exists() for p in (pyproject, init, pkg, dataset)):
        return []

    out: list[str] = []
    found: dict[str, str] = {}

    version = tomllib.loads(pyproject.read_text(encoding="utf-8"))\
        .get("project", {}).get("version")
    if version:
        found["pyproject.toml"] = version

    m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']',
                  init.read_text(encoding="utf-8"), re.M)
    if m:
        found["src/odu_core/__init__.py"] = m.group(1)

    ts_version = json.loads(pkg.read_text(encoding="utf-8")).get("version")
    if ts_version:
        found["ts/package.json"] = ts_version

    missing = {"pyproject.toml", "src/odu_core/__init__.py", "ts/package.json"} - found.keys()
    if missing:
        return [f"could not read a version from {', '.join(sorted(missing))} — "
                f"this check is watching nothing"]

    if len(set(found.values())) != 1:
        out.append("package versions disagree: "
                   + ", ".join(f"{k}={v}" for k, v in sorted(found.items())))

    spec = json.loads(dataset.read_text(encoding="utf-8")).get("specVersion", "")
    pkg_major = sorted(found.values())[0].split(".")[0]
    spec_major = spec.split(".")[0]
    if spec_major and pkg_major != spec_major:
        out.append(f"package major is {pkg_major} but the data spec is {spec} — "
                   f"major tracks the spec, so these cannot diverge")
    return out


def check_citation() -> list[str]:
    """CITATION.cff must name the version being released, with a real DOI.

    It sat at 1.0.0 through the whole 1.1.x cycle because nothing looked at it:
    it is not prose, so the FORBIDDEN sweep never read it, and it is not a
    numbered claim, so CLAIMS did not either. A citation file that names the
    wrong version is worse than none -- someone cites 1.0.0 and gets whatever
    the concept DOI resolves to today.

    Parsed by regex rather than a YAML library on purpose: this project ships
    no runtime dependencies, and CFF's top level is flat enough that a regex
    is honest here.
    """
    cff = ROOT / "CITATION.cff"
    pyproject = ROOT / "pyproject.toml"
    if not cff.exists() or not pyproject.exists():
        return []

    text = cff.read_text(encoding="utf-8")
    out: list[str] = []

    m = re.search(r"^version:\s*([0-9][^\s#]*)", text, re.M)
    if not m:
        return ["CITATION.cff: no top-level version: line — this check is "
                "watching nothing"]
    want = tomllib.loads(pyproject.read_text(encoding="utf-8"))\
        .get("project", {}).get("version")
    if want and m.group(1) != want:
        out.append(f"CITATION.cff: version says {m.group(1)}, package is {want}")

    doi = re.search(r"^doi:\s*(\S+)", text, re.M)
    if not doi:
        out.append("CITATION.cff: no top-level doi: line")
    elif not re.fullmatch(r"10\.\d{4,9}/\S+", doi.group(1)):
        out.append(f"CITATION.cff: doi {doi.group(1)!r} is not a DOI")
    return out


def check_cli_docstring() -> list[str]:
    """The CLI's own docstring must list every command it offers.

    It listed five of eight for a while — the three most recently added were
    invisible to anyone reading the module. A help text that omits a command
    is worse than no help text, because it reads as complete.
    """
    import subprocess

    src = (ROOT / "src" / "odu_core" / "cli.py").read_text(encoding="utf-8")
    documented = set(re.findall(r"^\s+odu (\w+)", src.split('"""')[1], re.M))

    run = subprocess.run(
        [sys.executable, "-m", "odu_core.cli", "--help"],
        cwd=ROOT, capture_output=True, text=True,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )
    listed = re.search(r"\{([a-z,]+)\}", run.stdout)
    if not listed:
        return ["cli.py: could not read the command list from --help"]
    actual = set(listed.group(1).split(","))

    out = []
    if missing := actual - documented:
        out.append(f"src/odu_core/cli.py: docstring omits {', '.join(sorted(missing))}")
    if phantom := documented - actual:
        out.append(f"src/odu_core/cli.py: docstring lists non-existent {', '.join(sorted(phantom))}")
    return out


def main() -> int:
    live = live_values()
    problems: list[str] = []

    for filename, label, pattern, key in CLAIMS:
        path = ROOT / filename
        if not path.exists():
            problems.append(f"{filename}: missing, but a claim is registered for it")
            continue
        text = path.read_text(encoding="utf-8")
        found = [g for m in re.finditer(pattern, text) for g in m.groups() if g]
        if not found:
            problems.append(
                f"{filename}: no {label} claim found — the wording changed, so this "
                f"check is watching nothing. Update CLAIMS in check_claims.py."
            )
            continue
        expected = str(live[key])
        for got in found:
            if got != expected:
                problems.append(
                    f"{filename}: {label} says {got}, actual is {expected}"
                )

    for path in ROOT.rglob("*.md"):
        rel = path.relative_to(ROOT).as_posix()
        if any(s in rel for s in SKIP):
            continue
        text = path.read_text(encoding="utf-8").lower()
        for pattern, why in FORBIDDEN:
            if re.search(pattern, text):
                problems.append(f"{rel}: contains {pattern!r} — {why}")

    problems.extend(check_ci_page())
    problems.extend(check_python_support())
    problems.extend(check_package_versions())
    problems.extend(check_citation())
    problems.extend(check_cli_docstring())

    print("live values:", ", ".join(f"{k}={v}" for k, v in live.items()))
    print()
    if problems:
        print(f"{len(problems)} stale claim(s):\n", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        print(
            "\nFix the prose, or update CLAIMS if the wording legitimately changed.",
            file=sys.stderr,
        )
        return 1

    print(f"all {len(CLAIMS)} registered claims match, no forbidden phrases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
