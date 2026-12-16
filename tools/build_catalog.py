"""Build movies.json: a curated 2,000-film catalog.

Sources (download into a folder, pass it as argv[1]):
  rt.csv          Rotten Tomatoes movies, Kaggle "Rotten Tomatoes movies and critic
                  reviews" (Stefano Leone, CC0, scraped ~2020)
  (rt.csv's movie_info synopsis is trimmed to its first sentence or two for `desc`)
  raw_bechdel.csv bechdeltest.com ratings via TidyTuesday 2021-03-09 (0-3 scale)

Selection: films that appear in both sources, with enough reviews to be well known,
picked per decade by popularity (audience rating count) so older decades aren't
crowded out by recent blockbusters.
"""
import csv, html, json, math, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path

src = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent.parent / "movies.json"
csv.field_size_limit(10**9)

# How many films each decade contributes (sums to 2,000).
QUOTA = {1940: 57, 1950: 84, 1960: 99, 1970: 148, 1980: 281, 1990: 441, 2000: 445, 2010: 445}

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
RATING = {"G": "G", "PG": "PG", "PG-13": "PG-13", "R": "R", "NC17": "NC-17", "NR": "NR"}


def norm(t):
    t = html.unescape(t)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"\(\d{4}\)", "", t)
    t = re.sub(r"^(the|a|an) ", "", t.strip())
    t = re.sub(r", (the|a|an)$", "", t)
    return re.sub(r"[^a-z0-9]+", "", t)


bech = defaultdict(list)
for r in csv.DictReader(open(src / "raw_bechdel.csv", encoding="utf-8")):
    bech[norm(r["title"])].append(r)


ABBR = {"mr", "mrs", "ms", "dr", "st", "jr", "sr", "vs", "lt", "sgt", "capt", "col", "gen", "gov", "prof", "rev", "mt", "ft", "no", "u.s", "u.k", "d.c", "l.a", "e.t", "inc", "co"}


def short(text, soft=110, hard=260):
    """First sentence (two if the first is very short) of the RT synopsis:
    enough to know the premise, stopping before later plot turns."""
    text = re.sub(r"\s+", " ", text or "").strip()
    out, start = "", 0
    for mt in re.finditer(r"[.!?][\"')\]]?(?=\s+[A-Z\"'(])", text):
        word = re.findall(r"[\w.]+$", text[start:mt.start()])
        w = word[0].lower().rstrip(".") if word else ""
        if w in ABBR or re.fullmatch(r"([a-z]\.)*[a-z]", w):  # abbreviations and initials like "J.J."
            continue
        sent = text[start:mt.end()].strip()
        if out and len(out) + len(sent) + 1 > hard:
            break
        out = (out + " " + sent).strip()
        start = mt.end()
        if len(out) >= soft:
            break
    if not out:  # no clean sentence end found: cut at a word boundary
        if len(text) <= hard:
            out = text
        else:  # end at the last clause break (comma, semicolon, dash) so it reads as a whole thought
            head = text[:hard]
            cut = max(head.rfind(sep) for sep in (", ", "; ", " -- "))
            out = (head[:cut] if cut > hard // 2 else head.rsplit(" ", 1)[0]).rstrip(",;- ") + "…"
    return out


def bechdel_for(title, year):
    best = None
    for r in bech.get(norm(title), []):
        d = abs(int(r["year"]) - year)
        if d <= 1 and (best is None or d < best[0]):
            best = (d, r)
    return best[1] if best else None


cands = defaultdict(list)
for r in csv.DictReader(open(src / "rt.csv", encoding="utf-8")):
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
        _pop=math.log10(float(n_aud) + 1) + 0.5 * math.log10(float(n_crit) + 1),
    ))

films = []
for dec, q in QUOTA.items():
    seen, pool = set(), sorted(cands[dec], key=lambda m: -m["_pop"])
    pool = [m for m in pool if not (m["id"] in seen or seen.add(m["id"]))]
    pick = pool[:q]
    # popularity = percentile within its own decade's pool (0 = obscure, 1 = huge)
    n = len(pool)
    for i, m in enumerate(pool):
        m["popularity"] = round(1 - i / max(n - 1, 1), 3)
    films += pick
    print(f"{dec}s: {len(pick)}/{q} from {n} candidates", file=sys.stderr)

for m in films:
    m.pop("_pop")
films.sort(key=lambda m: (m["year"], m["title"]))
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("[\n" + ",\n".join(json.dumps(m, ensure_ascii=False) for m in films) + "\n]\n")
print(f"wrote {len(films)} films -> {out}", file=sys.stderr)
