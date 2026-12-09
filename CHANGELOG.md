# Changelog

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

## 1.1.1 — 2026-12-09

**Fixes the verification steps shipped with 1.1.0, which did not work.**
Following them literally — extract the sdist, run
`scripts/verify_release.py` — failed with `SHA256SUMS is missing`, because
that file is a separate release asset and never travels inside the sdist. The
paths recorded in it were repo-relative as well, so even with the file in hand
nothing resolved unless you were standing in a checkout.

A verification procedure that only works for the person who already has the
build tree is not verification. `SHA256SUMS` now records plain filenames,
describing the release as it is distributed; the checker resolves a name one
directory down too, so a checkout keeps working; and the trust anchor is found
beside the script, which is what makes the extracted-sdist flow need nothing
extra. `--allowed-signers` overrides it.

**1.1.0's assets are left as published rather than replaced.** Moving a tag
that has already been released would undermine the thing this feature exists
to provide. Use 1.1.1.

## 1.1.0 — 2026-12-09

**The data spec is unchanged at 1.0.0.** Every byte still means what it meant;
`odu spec` prints `odu-core 1.1.0, data spec 1.0.0` and both numbers are
correct. This is the first release to use the minor component, and the version
policy above was clarified to say plainly what the CLI already did.

**Releases can now be verified by someone who does not trust us.**
`make sign-release` writes `SHA256SUMS` over the wheel, the sdist and the
canonical JSON and signs it with the same SSH key that signs the commits;
`make verify-release` checks it and needs no secret. The signing key is
corroborated against the list GitHub publishes for the account, by default
rather than on request — an attacker who can rewrite the artefacts can also
rewrite `signing/allowed_signers` and re-sign, and that forgery is otherwise
internally consistent. `--offline` skips the corroboration and says so.

**Keyed fingerprints.** `odu fingerprint --key-file` switches to
HMAC-SHA-256. It adds no bits — three bytes is still 24 — but an attacker
without the key cannot compute a colliding file at all, only guess. The key is
read from a file rather than an argument, because a secret in `argv` is visible
in `ps` and saved to shell history, and an empty key raises rather than
silently hashing unkeyed.

**Two new pages.** `web/learn.html` is a flashcard quiz over the 16 verified
principal figures only — the 240 compound figures carry `traditionalName: null`
and this teaches nothing that has not been checked. `web/print.html` renders
all 256 as a print- or engraving-ready card.

**Tested against every Python it claims.** CI ran one interpreter while the
metadata claimed three, so most of the range was an untested assertion. It now
runs 3.11 through 3.15, with classifiers to match and a check that fails if the
two drift apart. Actions, Python and Node runtimes were brought current.

**More of the prose is now checked.** `scripts/check_claims.py` gained guards
for the TypeScript test count, the ROADMAP counts, the supported Python
versions, and the three places the package version is written — which had
nothing comparing them. Several claims were stale and are now corrected: the
registries had been described as untouched since the packages were published in
August.

## 1.0.0 — 2026-07-28

First version resting on a verified foundation.

**Verified.** All 16 principal figures checked against Bascom (1969), Table 1
p. 4 and Table 3 column B p. 48, via Internet Archive controlled lending. Every
bit pattern and every seniority rank matched; no corrections were needed.

**Seniority relabelled** from `yoruba-nigerian` to `southwestern-yoruba`, which
is Bascom's own term. He found this order predominant in 42 of 86 lists drawn
from 61 sources — and recorded 21 other rankings. His own study follows the Ifẹ
variant, now carried in `alternativeOrders`.

**Added.** `traditionalName` and `elidedForm` on the 256, sourced rather than
generated. Attested name variants on the principal figures.

### Corrections made along the way

- An untraceable search-engine claim had Ọ̀sá and Òtúrúpọ̀n swapped. It was not
  acted on, and Bascom later confirmed the dataset was right.
- The contracted names were first recorded as primary, reading Bascom's
  parenthesis as deletion. It marks an *optional* vowel — the name keeps it.
  Corrected on the authority of a Yorùbá speaker; the elision is now a variant.

## 0.2.0 — 2026-07-28

Per-figure verification tracking replaced a single blanket disclaimer.

## 0.1.0 — 2026-07-28

Initial mapping. Bit patterns internally consistent but unverified against any
primary source — a state this version was explicit about.
