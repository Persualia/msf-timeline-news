# "H · MSF Times" tab of the prototype artifact

The tab shows the editions the backend renders: `build.py` runs the real use case and renderer
(`GetEdition` + `JinjaFrontPageRenderer`) for every day of 2026 against the database of
`APP_DATABASE_URL` (the compose one on :5433 by default). The tab only displays them; nothing of
the front page is computed in JavaScript. It is the only UI of MSF Times, in plain
CSS/JS (no React): date with calendar, ← → and Hoy, sepia/white paper, the summary, "Abrir HTML",
"Descargar PDF" (the pre-generated PDF in S3, see `tools/paper-pdfs/`), the scaled preview and
the list of the edition's news.

```sh
uv --directory backend run --env-file ../.env python ../tools/artifact-msf-times/build.py \
    <saved copy of the published index.html> <out_dir>
```

It only reads: every transaction is `READ ONLY`, and a local server on 5432 (or a socket) is
refused, since that is the Homebrew PostgreSQL, not this project's database. Against a remote
database (Supabase) a full build takes about five minutes.

It also refreshes the copy the frontend serves at the site root,
<http://localhost:4321/#msf-times> (`astro dev`, and `dist/` after `astro build`):
`frontend/public/index.html`, as a complete document (its own minimal skeleton), and
`frontend/public/msf-times/`, replaced whole (both committed: Vercel builds from git, so commit
them after a rebuild). Nothing else in `frontend/public/`
(favicons...) is touched, and an `index.html` that is not a copy of the prototype makes it stop.
`--local-copy PATH` points it at another directory and `--no-local-copy` leaves it alone.

`<out_dir>` gets `index.html` (the page without the platform's document skeleton, its MSF Times
tab replaced) and the supporting files at their published paths:

- `msf-times/editions/MM.json`: every day of the month, in both papers (one head per paper and
  the body they share), with what the controls show: `total`, `years` (`[first, last, distinct]`),
  `pages` and `stories` (`[year, title, url, place]`, in reading order). The 29th of February, which 2026 lacks, is the edition of 2024-02-29.
- `msf-times/assets/`: `paper.css`, `fonts.css`, the woff2 fonts (OFL, see `fonts/LICENSES.txt`)
  and the paper texture, linked by every edition (`JinjaFrontPageRenderer(assets_url=...)`).

"Abrir HTML" opens the edition as a blob URL with a `<base>` pointing at the page, so it finds
those files. The build is deterministic and can start from a page that
already has the new tab.

- `tab.js`, `tab.css`: the tab, inserted by `build.py`.
