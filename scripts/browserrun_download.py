"""Descarga reanudable de noticias MSF vía Cloudflare Browser Run.

Uso: python3 -I scripts/browserrun_download.py <urls.txt> <dir_salida> <.env> [max_nuevas]
Se detiene al alcanzar max_nuevas o si Cloudflare indica cuota diaria agotada (429 con retry-after largo).
Salta las URLs ya descargadas; respeta ~12 s entre peticiones y reintenta 429/5xx.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

urls_file, out_dir, env_file = map(Path, sys.argv[1:4])
max_new = int(sys.argv[4]) if len(sys.argv) > 4 else None
out_dir.mkdir(parents=True, exist_ok=True)

env = {}
for line in env_file.read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
endpoint = f"https://api.cloudflare.com/client/v4/accounts/{env['CF_ACCOUNT_ID']}/browser-run/content"
token = env["CF_API_TOKEN"]

SPACING = float(__import__("os").environ.get("SPACING", "12"))
urls = [u.strip() for u in urls_file.read_text().splitlines() if u.strip()]
failed_log = out_dir / "_fallidas.txt"
total = len(urls)
done = ok = fail = 0
last = 0.0


def fetch(url):
    req = urllib.request.Request(
        endpoint,
        data=json.dumps({"url": url}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


for i, url in enumerate(urls, 1):
    if max_new is not None and ok >= max_new:
        break
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    dest = out_dir / f"{slug}.html"
    if dest.exists() and dest.stat().st_size > 0:
        done += 1
        continue
    for attempt in range(5):
        wait = SPACING - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.time()
        try:
            data = fetch(url)
            if data.get("success") and data.get("result"):
                body = data["result"]
                if "Just a moment..." in body[:2000]:
                    raise RuntimeError("challenge de Cloudflare")
                dest.write_text(body, encoding="utf-8")
                ok += 1
                break
            raise RuntimeError(f"respuesta sin éxito: {data.get('errors')}")
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            retry_after = int(e.headers.get("retry-after") or 0)
            if e.code == 429 and retry_after > 600:
                print(
                    f"Cuota diaria agotada (retry-after {retry_after}s). "
                    f"FIN: nuevas={ok} ya_estaban={done} fallidas={fail} de {total}",
                    flush=True,
                )
                sys.exit(2)
            backoff = 60 * (attempt + 1) if e.code == 429 or e.code >= 500 else None
        except Exception as e:  # noqa: BLE001
            err = str(e)
            backoff = 30 * (attempt + 1)
        print(f"[{i}/{total}] intento {attempt + 1} falló ({err}): {url}", flush=True)
        if backoff is None:
            break
        time.sleep(backoff)
    if not dest.exists():
        fail += 1
        with failed_log.open("a", encoding="utf-8") as f:
            f.write(f"{url}\t{err}\n")
    if i % 25 == 0:
        print(
            f"[{i}/{total}] nuevas={ok} ya_estaban={done} fallidas={fail}", flush=True
        )

print(f"FIN: nuevas={ok} ya_estaban={done} fallidas={fail} de {total}", flush=True)
