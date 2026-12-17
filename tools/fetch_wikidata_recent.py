"""Fetch films from 2020 to the current year that have a Rotten Tomatoes Tomatometer score on Wikidata.

Writes tools/cache/wikidata_recent.json: one record per film with its IMDb id,
English title, release year, latest Tomatometer score and Wikidata sitelink
count (how many Wikipedias have an article on it: a decent popularity proxy).
Wikidata is CC0. Needs network access to query.wikidata.org.

Wikidata has no RT audience score, so films from this source have audience=None.
Bechdel results are not available for films after early 2021 (bechdeltest.com
closed its API), so these films are "not rated yet" in the app.
"""
import csv, datetime, io, json, sys, time, urllib.parse, urllib.request
from pathlib import Path

OUT = Path(__file__).parent / "cache" / "wikidata_recent.json"
UA = "movie-night-picker-build/1.0 (personal project)"
TOMATOMETER = "http://www.wikidata.org/entity/Q108403393"

QUERY = """
SELECT ?film ?imdb ?label ?date ?score ?method ?when ?links WHERE {
  # "film", "animated film", "live-action/animated film", "feature film", "3D film":
  # Wikidata files most Pixar/Disney/DreamWorks films as animated film, not film.
  VALUES ?kind { wd:Q11424 wd:Q202866 wd:Q25110269 wd:Q24869 wd:Q229390 }
  ?film wdt:P31 ?kind; wdt:P577 ?date.
  FILTER(?date >= "%d-01-01T00:00:00Z"^^xsd:dateTime && ?date < "%d-01-01T00:00:00Z"^^xsd:dateTime)
  ?film wdt:P345 ?imdb; wikibase:sitelinks ?links; p:P444 ?st.
  ?st ps:P444 ?score; pq:P447 wd:Q105584.
  OPTIONAL { ?st pq:P459 ?method }
  OPTIONAL { ?st pq:P585 ?when }
  OPTIONAL { ?film rdfs:label ?label FILTER(LANG(?label) = "en") }
}"""


def run(q):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q})
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"Accept": "text/csv", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))
        except Exception as e:  # Wikidata asks clients to back off on 429/timeouts
            print(f"  retry {attempt + 1}: {e}", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise SystemExit("Wikidata query kept failing")


films = {}
for year in range(2020, datetime.date.today().year + 1):  # through the current year
    rows = run(QUERY % (year, year + 1))
    print(f"{year}: {len(rows)} rows", file=sys.stderr)
    for r in rows:
        if r["method"] and r["method"] != TOMATOMETER:
            continue  # e.g. "average rating", not the percentage
        s = r["score"].strip()
        if not s.endswith("%"):
            continue
        f = films.setdefault(r["imdb"], {"imdb": r["imdb"], "wikidata": r["film"].rsplit("/", 1)[-1],
                                         "title": r["label"] or None, "year": year, "critics": None,
                                         "_when": "", "sitelinks": int(r["links"])})
        f["year"] = min(f["year"], int(r["date"][:4]))
        if r["label"] and not f["title"]:
            f["title"] = r["label"]
        if (r["when"] or "") >= f["_when"]:  # keep the most recent score
            f["critics"], f["_when"] = int(s.rstrip("%")), r["when"] or ""
    time.sleep(2)

# Second pass: each film's FIRST release date (so re-releases such as a 2025
# Interstellar reissue don't count as new films) and its title, which newer
# Wikidata items often keep as a language-neutral "mul" label instead of "en".
FIRST = """
SELECT ?film (MIN(?d) AS ?first) (SAMPLE(?en) AS ?enLabel) (SAMPLE(?mul) AS ?mulLabel) WHERE {
  VALUES ?film { %s }
  ?film wdt:P577 ?d.
  OPTIONAL { ?film rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?film rdfs:label ?mul FILTER(LANG(?mul) = "mul") }
} GROUP BY ?film"""
byq = {f["wikidata"]: f for f in films.values()}
qids = list(byq)
for i in range(0, len(qids), 250):
    for r in run(FIRST % " ".join("wd:" + q for q in qids[i:i + 250])):
        f = byq[r["film"].rsplit("/", 1)[-1]]
        f["year"] = int(r["first"][:4])
        f["title"] = r["enLabel"] or r["mulLabel"] or f["title"]
    time.sleep(2)
before = len(films)
films = {k: f for k, f in films.items() if f["year"] >= 2020}
print(f"dropped {before - len(films)} re-releases of pre-2020 films", file=sys.stderr)

out = sorted(films.values(), key=lambda f: (f["year"], -f["sitelinks"], f["imdb"]))  # imdb: stable order, small diffs
for f in out:
    f["scoreDate"] = f.pop("_when")[:10] or None
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("[\n" + ",\n".join(json.dumps(f, ensure_ascii=False) for f in out) + "\n]\n")
print(f"wrote {len(out)} films -> {OUT}", file=sys.stderr)
