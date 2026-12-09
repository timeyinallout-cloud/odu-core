# Releasing

The repository is public and v1.0.0 is released and archived at
[`10.5281/zenodo.21743991`](https://doi.org/10.5281/zenodo.21743991), and
`odu-core` 1.0.0 is published on both [PyPI](https://pypi.org/project/odu-core/)
and [npm](https://www.npmjs.com/package/odu-core). These are the steps for the
next one, and the checks that must pass first.

## Version policy

**The major component tracks the data spec; minor and patch track the code.**
`spec_version()` is what downstream artifacts — encoded data, generated art,
mnemonic phrases — are meaningful against, so a consumer seeing **any** `1.x.y`
gets the same byte mapping from the Python package, the TypeScript package and
the JSON. That is the invariant worth protecting, and it is what the CLI means
when it prints `odu-core 1.1.0, data spec 1.0.0`: two numbers, deliberately.

Bump the **major** component whenever any of the four conventions changes
(which mark is 1, line order, which leg is the high nibble, seniority
tradition). Every byte value means something different after such a change, and
anything encoded under the old spec silently becomes wrong.

Bump **minor** for new behaviour and **patch** for fixes. Tying every release to
a spec change would mean a bug fix could never reach anyone, which was never the
intent — `scripts/check_claims.py` enforces the real rule: all three package
versions identical, and their major equal to the spec's major.

**The version lives in three files** — `pyproject.toml`,
`src/odu_core/__init__.py` and `ts/package.json`. Change all three together;
the claims check fails if they disagree.

## Before releasing

```sh
make clean && make          # rebuild every derived artifact from source
make test                   # 250 Python + 31 TypeScript tests
odu verify                  # must report 16 of 16 and exit 0
python3 scripts/ingest.py --check
git status --short          # must be empty: no stale derived files
make sign-release           # SHA256SUMS + SHA256SUMS.sig over the artefacts
make verify-release         # check them the way a stranger would
```

The pre-commit hook (`git config core.hooksPath .githooks`) runs most of this
already. CI in `.github/workflows/ci.yml` runs all of it plus a staleness check
on derived artifacts, and activates as soon as there is a remote.

## Python — PyPI

```sh
python3 -m pip install --quiet build twine
python3 -m build
python3 -m twine check dist/*
python3 -m twine upload dist/*
```

The canonical JSON ships inside the wheel via `force-include`, so an installed
copy reads the same bytes as a checkout.

## TypeScript — npm

```sh
cd ts && npm run build && npm pack --dry-run
npm publish                        # PUBLISHED 2026-08-15
```

`npm run build`, never bare `tsc` — a post-compile step fixes import extensions
in the declarations, and skipping it ships types no consumer can resolve.
`test/dist.test.js` fails the build if that step is missed.

## PUBLISHED 2026-08-15

Both registries carry 1.0.0:

* https://pypi.org/project/odu-core/
* https://www.npmjs.com/package/odu-core

Verified after publication by installing each from its registry into a scratch
project and importing it — not by trusting the upload's exit code. The npm side
resolves byte 0 to Ọ̀yẹ̀kú Méjì and byte 255 to Èjì Ogbè, orthography intact.

**npm 2FA note:** `npm publish` cannot prompt for an OTP when authenticated with
a web-login token — it fails straight to `E403`. Passing `--otp=` works, and so
does the browser re-auth flow npm offers on a fresh login, which is what
succeeded. A granular token with "bypass 2FA" also works but npm is restricting
those.

## Before the first publish

- [x] Decide the npm name. **Unscoped `odu-core`** (2026-08-14) — the scoped
      `@odu/core` would need an `odu` organisation created first, and the
      unscoped name is free and matches the PyPI name. `publishConfig.access`
      was removed with it: that field only means anything for scoped packages.
- [x] Confirm the PyPI name `odu-core` is free. Checked 2026-08-14: 404 on
      pypi.org, and `npm view odu-core` 404 likewise.
- [x] Add a remote and let CI run green once. Live since 2026-08-02.
- [x] Verify the tarball actually carries `data/`. It did not — `files: [dist,
      data]` resolves against `ts/`, while the JSON lives at the repo root, so
      the first tarball shipped 9 files with no JSON and failed on import. A
      `prepack` step now stages it and `test/pack.test.js` guards it. **Always
      install the tarball into a scratch project and import it before
      publishing**; a checkout cannot show this class of bug.
- [ ] Consider whether the compound-name data is complete enough to publish —
      54 of 256 traditional names are sourced; the rest remain `null`.

## Signing the release

`make sign-release` writes `SHA256SUMS` over the wheel, the sdist and
`data/odu_256.json`, then signs it with the SSH key configured in
`git config user.signingkey` — the same key that signs commits and tags.

**Upload `SHA256SUMS`, `SHA256SUMS.sig` and every file they name as release
assets** — including `data/odu_256.json`. A checksum line naming a file nobody
can download is not verifiable, which is how the v1.1.0 notes first shipped
steps that failed for everyone outside a checkout. They are
gitignored on purpose: they are derived, they change every release, and a
committed copy would go stale and be worse than none.

**Tag the release with a signed tag.** `tag.gpgsign` is set globally, so
`git tag -a v1.2.3 -m ...` signs by itself. Note that **`v1.0.0` is unsigned**
— it predates signing, and retagging a published release would break the
Zenodo deposit, so it stays as it is and this note records why.

### Checking it the way a stranger would

```sh
gh release download v1.1.0 --dir odu-1.1.0 && cd odu-1.1.0
tar xf odu_core-1.1.0.tar.gz
python3 odu_core-1.1.0/scripts/verify_release.py --root .
```

`SHA256SUMS` lists plain filenames, because that is how release assets arrive —
side by side in whatever folder you downloaded them into. The script comes from
the extracted sdist, which carries `signing/allowed_signers` with it, so the
trust anchor travels with the checker rather than having to be fetched
separately.

Signature, then checksums, then the signing key corroborated against
`https://api.github.com/users/timeyinallout-cloud/ssh_signing_keys`.

That third step is not optional padding. `signing/allowed_signers` travels
inside the release, so an attacker who can rewrite the artefacts can rewrite it
too and re-sign with their own key. The result is internally consistent and
passes signature-plus-checksum cleanly; only the out-of-band key comparison
catches it. It is therefore the default, and `--offline` prints what it is
giving up rather than quietly passing.

**If you rotate the signing key**, update `signing/allowed_signers`, add the new
key on GitHub *before* removing the old one, and re-sign the current release —
otherwise a verifier doing the right thing gets a failure from the right answer.
