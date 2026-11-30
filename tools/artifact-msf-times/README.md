# "H · MSF Times" tab of the prototype artifact

The tab shows the editions the backend renders: `build.py` runs the real use case and renderer
(`GetEdition` + `JinjaFrontPageRenderer`) for every day of 2026 against the local compose
database. The tab only displays them; nothing of the front page is computed in JavaScript.

```sh
docker compose up -d postgres   # the compose database on :5433, never a local one on :5432
uv --directory backend run python ../tools/artifact-msf-times/build.py \
    <saved copy of the published index.html> <out_dir>
```

It also refreshes the copy the frontend dev server shows at
<http://localhost:4321/prototipo/index.html#msf-times>: `frontend/public/prototipo/` (git-ignored)
is replaced whole by the output, with `index.html` as a complete document (its own minimal
skeleton). `--local-copy PATH` points it elsewhere and `--no-local-copy` leaves it alone; a
directory that does not hold a copy of the prototype is never touched.

`<out_dir>` gets `index.html` (the page without the platform's document skeleton, its MSF Times
tab replaced) and the supporting files at their published paths:

- `msf-times/editions/MM.json`: every day of the month, in both papers (one head per paper and
  the body they share). The 29th of February, which 2026 lacks, is the edition of 2024-02-29.
- `msf-times/assets/`: `paper.css`, `fonts.css`, the woff2 fonts (OFL, see `fonts/LICENSES.txt`)
  and the paper texture, linked by every edition (`JinjaFrontPageRenderer(assets_url=...)`).

"Copiar HTML" puts those files back inline, so the copied document is self-contained like the
one `/api/on-this-day/paper` serves. The build is deterministic and can start from a page that
already has the new tab.

- `tab.js`, `tab.css`: the tab, inserted by `build.py`.
