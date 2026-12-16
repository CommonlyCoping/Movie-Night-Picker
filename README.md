# Movie night picker

Live site: https://commonlycoping.github.io/Movie-Night-Picker/

Each person sets their tastes and dealbreakers; the app picks one film that the whole group can live with,
from a curated catalog (2,550 films from the 1940s to 2020 now; 3,000 once the 2021–2026 step below runs).

## Files
- `index.html`: page and styles
- `app.js`: matching model. Dealbreakers combine strictly; tastes blend half average, half least-happy person;
  the pick is drawn with equal odds from the close matches (within 20 points of the best, or the top 20; at most 100)
- `sources.js`: data-source layer. The app only sees `window.ACTIVE_SOURCE.load()`, which returns Movie records
  (schema at the top of the file)
- `movies.json`: the catalog, built by the scripts in `tools/`
- `tools/build_catalog.py`: builds `movies.json` (quotas per decade/year at the top)
- `tools/fetch_wikidata_recent.py`: 2020–2026 films with Rotten Tomatoes critic scores, from Wikidata
- `tools/fetch_tmdb_recent.py`: details for those films from TMDB (needs a token)
- `tools/cache/`: fetched data (`source/` holds downloaded CSVs and isn't committed)

## Rebuilding the catalog
```
python3 tools/fetch_wikidata_recent.py   # needs query.wikidata.org
python3 tools/fetch_tmdb_recent.py       # needs api.themoviedb.org + a TMDB token
python3 tools/build_catalog.py           # downloads its two source CSVs on first run
```
`build_catalog.py` adds the 2021–2026 films only when both caches exist; otherwise it builds the 1940s–2020 part alone.

## Next step: films through 2026 (needs a TMDB token)
Status: the Wikidata cache is fetched and committed (2,988 candidates, 2020–2026). The TMDB step has not run yet,
and `fetch_tmdb_recent.py` is untested against the real API.
1. Get a TMDB "API Read Access Token" (themoviedb.org → Settings → API; the long token starting `eyJ`).
2. In Claude Code on the web, add it to the `movie-night-picker` cloud environment as a network secret for host
   `api.themoviedb.org`, header `Authorization`, prefix `Bearer`. Elsewhere: `export TMDB_TOKEN=...`.
3. Start a new session on that environment and run the three commands above, then check:
   the per-year counts printed by the build (quotas in `RECENT_QUOTA`), that the picks look like well-known films
   (`RECENT_MIN_VOTES` filters obscure ones), and spot-check descriptions.
4. Update the page copy in `index.html`: the film count in the `claude:search` meta and the
   "Where the data comes from" paragraph, which should then say films from late 2020 on come from Wikidata
   (critic scores, CC0) and TMDB, with the attribution "This product uses the TMDB API but is not endorsed or
   certified by TMDB", and that they have no audience score or Bechdel result.

## Data caveats
- Rotten Tomatoes snapshot from October 2020 (Kaggle, Stefano Leone, CC0): nothing after Sept 2020 from it,
  and some scores have drifted since. Descriptions are its synopses, trimmed.
- Bechdel ratings: bechdeltest.com via TidyTuesday (2021). bechdeltest.com has since retired its API and
  blocks automated access, and no newer public copy was found, so films after early 2021 are "not rated yet".
  For anyone with a Bechdel preference they count as halfway (step 1.5).
- Films from Wikidata/TMDB have no audience score; they pass the "Audience ≥" limit.
- Genres are RT's own for older films (broad: *It's a Wonderful Life* is tagged Sci-fi & fantasy) and TMDB's for newer ones.

## Hosting
A static site (no server code), published with GitHub Pages from the `main` branch root.
`.nojekyll` tells Pages to serve the files as-is. Open it through a web server, not by double-clicking
`index.html`: browsers block `fetch("movies.json")` from local files. For local testing: `python3 -m http.server`.
