# AGENTS.md

This repository is the archive of wahlwerk: published results as bundles, and the
makers that build each bundle from the published file. The layout is section 5 of
`../wahlwerk/docs/plan.md`, the format is `../wahlwerk/docs/bundle.md`.

- A file in `as_found/` is the publisher's file, byte for byte. Nothing writes to it.
- A bundle is built by its maker, never edited by hand. A correction goes into the
  maker.
- Every bundle names its source, the day it was retrieved, the licence and the
  checksum of the published file. A bundle without a licence says so.
- A maker raises when a total does not add up. It never drops or repairs a row
  silently.
- Python with `uv`, type hints, numpydoc docstrings.
- Commits carry the project identity (`wahlwerk`), no personal name, no co-author
  trailer, no session link and no "generated with" line.
