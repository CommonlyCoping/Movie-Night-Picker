"""Fetch TMDB details for the 2020-and-later films found by fetch_wikidata_recent.py.

    python3 tools/fetch_tmdb_recent.py

Writes tools/cache/tmdb_recent.json: title, genres, runtime, US age rating,
overview, director, top cast and vote count for each film, keyed by IMDb id.
Only the most popular candidates per year are looked up (a few times the
build's quota), and finished lookups are kept, so a rerun only fetches new ones.

Auth: a TMDB "API Read Access Token" sent as "Authorization: Bearer ...".
In a Claude cloud session it is a network secret for api.themoviedb.org, which
the proxy adds to each request. Anywhere else, set TMDB_TOKEN.

Data from TMDB: "This product uses the TMDB API but is not endorsed or certified by TMDB."
"""
import datetime, json, os, sys, time, urllib.error, urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
WD, OUT = HERE / "cache" / "wikidata_recent.json", HERE / "cache" / "tmdb_recent.json"
THIS_YEAR = datetime.date.today().year
# Candidates looked up per release year (the best known on Wikidata first); the build keeps fewer.
PER_YEAR = {2020: 120, **{y: 220 for y in range(2021, THIS_YEAR + 1)}}
# Vote counts climb for a year or two after release, and the build only takes films with
# enough votes, so films from this year and last are looked up again on every run.
REFRESH_FROM = THIS_YEAR - 1
API = "https://api.themoviedb.org/3"
HEADERS = {"Accept": "application/json", "User-Agent": "movie-night-picker-build/1.0"}
if os.environ.get("TMDB_TOKEN"):
    HEADERS["Authorization"] = "Bearer " + os.environ["TMDB_TOKEN"]


def get(path):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, headers=HEADERS), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit(f"TMDB refused the request ({e.code}): is the access token set up?")
            if e.code == 404:
                return None
            time.sleep(2 ** attempt)  # 429 or a server hiccup: back off
        except urllib.error.URLError:
            time.sleep(2 ** attempt)
    return None


done = {t["imdb"]: t for t in json.loads(OUT.read_text())} if OUT.exists() else {}
by_year = defaultdict(list)
for w in json.loads(WD.read_text()):
    by_year[w["year"]].append(w)
todo = [w for y, n in PER_YEAR.items() for w in sorted(by_year[y], key=lambda w: -w["sitelinks"])[:n]
        if w["imdb"] not in done or y >= REFRESH_FROM]
print(f"{len(done)} cached, {len(todo)} to fetch", file=sys.stderr)

for i, w in enumerate(todo, 1):
    found = get(f"/find/{w['imdb']}?external_source=imdb_id")
    hits = (found or {}).get("movie_results") or []
    if not hits:
        continue
    d = get(f"/movie/{hits[0]['id']}?append_to_response=credits,release_dates&language=en-US")
    if not d:
        continue
    us = next((r for r in (d.get("release_dates") or {}).get("results", []) if r["iso_3166_1"] == "US"), None)
    cert = next((x["certification"] for x in (us or {}).get("release_dates", []) if x.get("certification")), "")
    crew, cast = (d.get("credits") or {}).get("crew", []), (d.get("credits") or {}).get("cast", [])
    done[w["imdb"]] = {
        "imdb": w["imdb"], "tmdb": d["id"], "title": d.get("title"), "releaseDate": d.get("release_date"),
        "genre_ids": [g["id"] for g in d.get("genres", [])], "runtime": d.get("runtime"),
        "certification": cert, "overview": d.get("overview") or "",
        "director": next((c["name"] for c in crew if c.get("job") == "Director"), ""),
        "cast": [c["name"] for c in sorted(cast, key=lambda c: c.get("order", 99))[:3]],
        "vote_count": d.get("vote_count") or 0, "language": d.get("original_language"),
    }
    if i % 50 == 0:
        print(f"  {i}/{len(todo)}", file=sys.stderr)
        OUT.write_text("[\n" + ",\n".join(json.dumps(t, ensure_ascii=False) for t in done.values()) + "\n]\n")
    time.sleep(0.05)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("[\n" + ",\n".join(json.dumps(t, ensure_ascii=False) for t in done.values()) + "\n]\n")
print(f"wrote {len(done)} films -> {OUT}", file=sys.stderr)
