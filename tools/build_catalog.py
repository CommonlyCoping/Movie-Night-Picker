"""Build movies.json: a curated 3,000-film catalog.

    python3 tools/build_catalog.py

1940s-2020 (from two snapshots; downloaded into tools/cache/source/ if missing):
  rt.csv           Rotten Tomatoes movies, Kaggle "Rotten Tomatoes movies and critic
                   reviews" (Stefano Leone, CC0, scraped Oct 2020). Its movie_info
                   synopsis is trimmed to the first sentence or two for `desc`.
  raw_bechdel.csv  bechdeltest.com ratings via TidyTuesday 2021-03-09 (0-3 scale)
  Films must be in both; picked per decade by popularity (rating counts) so older
  decades aren't crowded out by recent blockbusters.

2020-2026 (optional; added when both caches exist):
  tools/cache/wikidata_recent.json  from tools/fetch_wikidata_recent.py (RT critic scores)
  tools/cache/tmdb_recent.json      from tools/fetch_tmdb_recent.py (details, needs a TMDB token)
  These films have no audience score (Wikidata doesn't carry it) and no Bechdel
  result (bechdeltest.com closed its API after early 2021): both are null.

Streaming (optional): tools/cache/providers_us.json from tools/fetch_providers.py adds
each film's US services as `stream`, its TMDB poster/backdrop image paths, and writes
catalog-info.json with the date.
"""
import csv, html, json, math, re, sys, unicodedata, urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "cache" / "source"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent / "movies.json"
SOURCES = {
    "rt.csv": "https://raw.githubusercontent.com/Shalabhsinghyadav01/rotten-tommato-project/main/rotten_tomatoes_movies.csv",
    "raw_bechdel.csv": "https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2021/2021-03-09/raw_bechdel.csv",
}
csv.field_size_limit(10**9)

# Films per decade from the 2020 snapshots. 2020 holds only films released Jan-Sep 2020.
QUOTA = {1940: 57, 1950: 84, 1960: 99, 1970: 148, 1980: 281, 1990: 557, 2000: 645, 2010: 645, 2020: 999}
# Extra films per release year from Wikidata + TMDB (2020 here is on top of the snapshot's 2020 films).
RECENT_QUOTA = {2020: 30, 2021: 75, 2022: 75, 2023: 75, 2024: 75, 2025: 75, 2026: 45}
RECENT_MIN_VOTES = 200   # TMDB vote count: keeps out films few people have heard of
RECENT_MIN_RUNTIME = 60  # minutes: keeps out shorts

# Rotten Tomatoes genre labels -> the friendlier labels the app shows.
GENRE = {
    "Action & Adventure": "Action & adventure", "Comedy": "Comedy", "Drama": "Drama",
    "Science Fiction & Fantasy": "Sci-fi & fantasy", "Horror": "Horror",
    "Mystery & Suspense": "Thriller & mystery", "Romance": "Romance", "Animation": "Animation",
    "Kids & Family": "Family", "Documentary": "Documentary",
    "Musical & Performing Arts": "Musical", "Western": "Western",
    "Art House & International": "Indie & international", "Classics": "Classic",
    "Cult Movies": "Cult",
}
# TMDB genre ids -> the same app labels.
TMDB_GENRE = {28: "Action & adventure", 12: "Action & adventure", 16: "Animation", 35: "Comedy",
              80: "Thriller & mystery", 99: "Documentary", 18: "Drama", 10751: "Family",
              14: "Sci-fi & fantasy", 878: "Sci-fi & fantasy", 27: "Horror", 10402: "Musical",
              9648: "Thriller & mystery", 53: "Thriller & mystery", 10749: "Romance", 37: "Western"}
RATING = {"G": "G", "PG": "PG", "PG-13": "PG-13", "R": "R", "NC17": "NC-17", "NC-17": "NC-17", "NR": "NR"}


def fetch_sources():
    SRC.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (SRC / name).exists():
            print(f"downloading {name} ...", file=sys.stderr)
            urllib.request.urlretrieve(url, SRC / name)


def norm(t):
    t = html.unescape(t)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"\(\d{4}\)", "", t)
    t = re.sub(r"^(the|a|an) ", "", t.strip())
    t = re.sub(r", (the|a|an)$", "", t)
    return re.sub(r"[^a-z0-9]+", "", t)


ABBR = {"mr", "mrs", "ms", "dr", "st", "jr", "sr", "vs", "lt", "sgt", "capt", "col", "gen", "gov", "prof", "rev", "mt", "ft", "no", "u.s", "u.k", "d.c", "l.a", "e.t", "inc", "co"}


def short(text, soft=110, hard=260, cap=400):
    """First sentence (two if the first is very short) of a synopsis:
    enough to know the premise, stopping before later plot turns."""
    text = re.sub(r"\s+", " ", text or "").strip()
    out, start = "", 0
    for mt in re.finditer(r"[.!?][\"')\]]?(?=\s+[A-Z\"'(]|\s*$)", text):
        word = re.findall(r"[\w.]+$", text[start:mt.start()])
        w = word[0].lower().rstrip(".") if word else ""
        if w in ABBR or re.fullmatch(r"([a-z]\.)*[a-z]", w):  # abbreviations and initials like "J.J."
            continue
        sent = text[start:mt.end()].strip()
        if out and len(out) >= 60 and len(out) + len(sent) + 1 > hard:  # a very short opener ("New York, 1961.") always gets its next sentence
            break
        out = (out + " " + sent).strip()
        start = mt.end()
        if len(out) >= soft:
            break
    out = out or text  # no clean sentence end found
    if len(out) > cap:  # one very long sentence: end at the last clause break so it reads as a whole thought
        head = out[:hard]
        cut = max(head.rfind(sep) for sep in (", ", "; ", " -- "))
        out = (head[:cut] if cut > hard // 2 else head.rsplit(" ", 1)[0]).rstrip(",;- ") + "…"
    return out


def percentile(pool):
    """popularity = percentile within its own pool (0 = obscure, 1 = huge); pool is sorted best-first."""
    n = len(pool)
    for i, m in enumerate(pool):
        m["popularity"] = round(1 - i / max(n - 1, 1), 3)


# ---------------- 1940s-2020: the two snapshots ----------------
fetch_sources()
bech = defaultdict(list)
for r in csv.DictReader(open(SRC / "raw_bechdel.csv", encoding="utf-8")):
    bech[norm(r["title"])].append(r)


def bechdel_for(title, year):
    best = None
    for r in bech.get(norm(title), []):
        d = abs(int(r["year"]) - year)
        if d <= 1 and (best is None or d < best[0]):
            best = (d, r)
    return best[1] if best else None


cands = defaultdict(list)
for r in csv.DictReader(open(SRC / "rt.csv", encoding="utf-8")):
    date, rt, n_crit, n_aud = r["original_release_date"], r["tomatometer_rating"], r["tomatometer_count"], r["audience_count"]
    if not (date and rt and r["audience_rating"] and n_aud and r["runtime"]):
        continue
    year = int(date[:4])
    decade = year // 10 * 10
    if decade not in QUOTA or int(float(n_crit)) < 25:
        continue
    genres = [GENRE[g.strip()] for g in r["genres"].split(",") if g.strip() in GENRE]
    if not genres or genres == ["Documentary"]:
        continue
    b = bechdel_for(r["movie_title"], year)
    if not b:
        continue
    cands[decade].append(dict(
        id=r["rotten_tomatoes_link"].removeprefix("m/"),
        title=r["movie_title"], year=year, genres=genres,
        runtime=int(float(r["runtime"])), rating=RATING.get(r["content_rating"], "NR"),
        critics=int(float(rt)), audience=int(float(r["audience_rating"])),
        certified=r["tomatometer_status"] == "Certified-Fresh",
        director=r["directors"].split(",")[0].strip(),
        cast=[a.strip() for a in r["actors"].split(",")[:3] if a.strip()],
        bechdel=int(b["rating"]), bechdelId=int(b["id"]), desc=short(r["movie_info"]),
        imdb="tt" + b["imdb_id"].zfill(7),
        _pop=math.log10(float(n_aud) + 1) + 0.5 * math.log10(float(n_crit) + 1),
    ))

films = []
for dec, q in QUOTA.items():
    seen, pool = set(), sorted(cands[dec], key=lambda m: -m["_pop"])
    pool = [m for m in pool if not (m["id"] in seen or seen.add(m["id"]))]
    percentile(pool)
    films += pool[:q]
    print(f"{dec}s: {len(pool[:q])}/{q} from {len(pool)} candidates", file=sys.stderr)

# ---------------- 2020-2026: Wikidata + TMDB ----------------
wd_path, tm_path = HERE / "cache" / "wikidata_recent.json", HERE / "cache" / "tmdb_recent.json"
if wd_path.exists() and tm_path.exists():
    have = {m["imdb"] for m in films}
    tmdb = {t["imdb"]: t for t in json.loads(tm_path.read_text())}
    recent = defaultdict(list)
    for w in json.loads(wd_path.read_text()):
        t = tmdb.get(w["imdb"])
        if not t or w["imdb"] in have or w["year"] not in RECENT_QUOTA or w["critics"] is None:
            continue
        genres = list(dict.fromkeys(TMDB_GENRE[g] for g in t["genre_ids"] if g in TMDB_GENRE))
        if (not genres or genres == ["Documentary"] or (t["runtime"] or 0) < RECENT_MIN_RUNTIME
                or t["vote_count"] < RECENT_MIN_VOTES):
            continue
        recent[w["year"]].append(dict(
            id=w["imdb"], title=t["title"] or w["title"], year=w["year"], genres=genres,
            runtime=t["runtime"], rating=RATING.get(t["certification"] or "NR", "NR"),
            critics=w["critics"], audience=None, certified=False,
            director=t["director"] or "", cast=t["cast"][:3],
            bechdel=None, bechdelId=None, desc=short(t["overview"]), imdb=w["imdb"],
            _pop=math.log10(t["vote_count"] + 1) + 0.5 * math.log10(w["sitelinks"] + 1),
        ))
    pool2020s = []
    for y, q in RECENT_QUOTA.items():
        pool = sorted(recent[y], key=lambda m: -m["_pop"])
        films += pool[:q]
        pool2020s += pool
        print(f"{y} (Wikidata+TMDB): {len(pool[:q])}/{q} from {len(pool)} candidates", file=sys.stderr)
    percentile(sorted(pool2020s, key=lambda m: -m["_pop"]))
else:
    print("no 2021-2026 films: run fetch_wikidata_recent.py and fetch_tmdb_recent.py first", file=sys.stderr)

# ---------------- streaming availability (optional) ----------------
sys.path.insert(0, str(HERE))
from services import canon  # noqa: E402
prov_path = HERE / "cache" / "providers_us.json"
if prov_path.exists():
    prov = json.loads(prov_path.read_text())
    for m in films:
        m["stream"] = sorted({canon(s) for s in prov["films"].get(m["imdb"], [])})  # [] = rent/buy only
        img = prov.get("images", {}).get(m["imdb"]) or {}
        if img.get("poster"): m["poster"] = img["poster"]        # TMDB path, e.g. "/abc.jpg"
        if img.get("backdrop"): m["backdrop"] = img["backdrop"]
    (OUT.parent / "catalog-info.json").write_text(json.dumps(
        {"streamingAsOf": prov["asOf"], "streamingCountry": prov["country"]}) + "\n")
    print(f"streaming: {sum(1 for m in films if m['stream'])} of {len(films)} films on a service, as of {prov['asOf']}", file=sys.stderr)
else:
    print("no streaming data: run fetch_providers.py first", file=sys.stderr)

for m in films:
    m.pop("_pop", None)
films.sort(key=lambda m: (m["year"], m["title"]))
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("[\n" + ",\n".join(json.dumps(m, ensure_ascii=False) for m in films) + "\n]\n")
print(f"wrote {len(films)} films -> {OUT}", file=sys.stderr)
