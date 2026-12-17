"""Fetch US streaming availability, poster and still image for every film in movies.json.

    python3 tools/fetch_providers.py

Uses TMDB's watch-provider data, which comes from JustWatch. Counts a film as
"on" a service when it's included with the subscription ("flatrate") or free
("free"/"ads"); rentals and purchases are ignored.

Writes:
  tools/cache/tmdb_ids.json       IMDb id -> TMDB id (so reruns skip the lookup)
  tools/cache/providers_us.json   {"asOf": date, "films": {imdb: [service, ...]},
                                   "images": {imdb: {"poster": path, "backdrop": path}}}
build_catalog.py merges the second file into movies.json as each film's `stream`,
`poster` and `backdrop` (TMDB image paths, served from image.tmdb.org).

Availability changes monthly: rerun this, then build_catalog.py, to refresh.
Auth as in fetch_tmdb_recent.py (network secret, or TMDB_TOKEN).
"""
import datetime, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
CAT, IDS, OUT = HERE.parent / "movies.json", HERE / "cache" / "tmdb_ids.json", HERE / "cache" / "providers_us.json"
RECENT = HERE / "cache" / "tmdb_recent.json"
API = "https://api.themoviedb.org/3"
HEADERS = {"Accept": "application/json", "User-Agent": "movie-night-picker-build/1.0"}
if os.environ.get("TMDB_TOKEN"):
    HEADERS["Authorization"] = "Bearer " + os.environ["TMDB_TOKEN"]
KINDS = ("flatrate", "free", "ads")

sys.path.insert(0, str(HERE))
from services import canon  # noqa: E402  (shared with build_catalog.py)


def get(path):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, headers=HEADERS), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit(f"TMDB refused the request ({e.code}): is the access token set up?")
            if e.code == 404:
                return None
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2 ** attempt)
    return None


films = json.loads(CAT.read_text())
ids = json.loads(IDS.read_text()) if IDS.exists() else {}
if RECENT.exists():
    for t in json.loads(RECENT.read_text()):
        ids.setdefault(t["imdb"], t["tmdb"])


def find(imdb):
    hits = ((get(f"/find/{imdb}?external_source=imdb_id") or {}).get("movie_results") or [])
    return imdb, (hits[0]["id"] if hits else None)


missing = [m["imdb"] for m in films if m["imdb"] not in ids]
print(f"{len(films)} films; looking up {len(missing)} TMDB ids", file=sys.stderr)
with ThreadPoolExecutor(8) as ex:
    for i, (imdb, tid) in enumerate(ex.map(find, missing), 1):
        ids[imdb] = tid
        if i % 500 == 0:
            print(f"  ids {i}/{len(missing)}", file=sys.stderr)
IDS.parent.mkdir(parents=True, exist_ok=True)
IDS.write_text(json.dumps(ids, indent=0, sort_keys=True))

raw_names = {}


def providers(m):
    tid = ids.get(m["imdb"])
    if not tid:
        return m["imdb"], None, None
    d = get(f"/movie/{tid}?append_to_response=watch/providers") or {}
    imgs = {"poster": d.get("poster_path"), "backdrop": d.get("backdrop_path")}
    us = ((d.get("watch/providers") or {}).get("results") or {}).get("US") or {}
    names = []
    for kind in KINDS:
        for p in us.get(kind, []):
            raw_names[p["provider_name"]] = raw_names.get(p["provider_name"], 0) + 1
            names.append(canon(p["provider_name"]))
    return m["imdb"], sorted(set(names)), imgs


out, images = {}, {}
with ThreadPoolExecutor(8) as ex:
    for i, (imdb, names, imgs) in enumerate(ex.map(providers, films), 1):
        if names is not None:
            out[imdb] = names
        if imgs and (imgs["poster"] or imgs["backdrop"]):
            images[imdb] = imgs
        if i % 500 == 0:
            print(f"  providers {i}/{len(films)}", file=sys.stderr)

OUT.write_text(json.dumps({"asOf": datetime.date.today().isoformat(), "country": "US", "films": out, "images": images},
                          indent=0, sort_keys=True))
print(f"wrote availability for {len(out)} films ({sum(1 for v in out.values() if v)} streamable) -> {OUT}", file=sys.stderr)
print("raw provider names seen (most common):", file=sys.stderr)
for n, c in sorted(raw_names.items(), key=lambda x: -x[1])[:60]:
    print(f"  {c:5}  {n}  ->  {canon(n)}", file=sys.stderr)
