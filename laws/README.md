# Law texts

The original documents of the laws wahlwerk implements or cites: the PDF or page as
the publisher gave it, kept so that a provision can be read against the text the code
follows even after the publisher has replaced it.

## Layout

```
laws/<country>/<land>/<law and version>/
  source.toml      where each file comes from
  as_found/        the files, byte for byte, under their published names
```

The folder follows the id of the law version: `de.st.lwg.2021` lies in
`laws/de/st/lwg.2021/`, a federal law in `laws/de/bund/`. The law's page in
`wahlwerk/docs/laws/` lies in the same way, and the `Law` object in the code has the same
id. An earlier or later version of the same law is another id and another folder.

## source.toml

One table per file:

```toml
["2021_Wahlgesetz_LWG.pdf"]
title = "Wahlgesetz des Landes Sachsen-Anhalt (LWG)"
version = "Fassung der Bekanntmachung vom 18. Februar 2010, zuletzt geändert am 19. März 2021"
publisher = "Landtag von Sachsen-Anhalt"
url = "https://..."
retrieved = 2026-12-30
sha256 = "..."
licence = "..."
```

## Rules

- A file is stored as it was downloaded. Nothing edits it, and text recognition of a
  scan is kept beside it, never in its place.
- Every file is recorded in `source.toml` with its checksum. The file itself is
  committed only if it may be passed on; `licence` says why, or says that the file is
  kept on disk only. `.gitignore` leaves out every file that is not cleared.
- Books, papers and commentaries do not go in here. They are cited from
  `wahlwerk/docs/references.bib`.
- A published election result is not a law text. It stays in `as_found/` of its
  bundle.
