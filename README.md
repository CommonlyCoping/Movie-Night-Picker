# Movie night picker

Live site: https://commonlycoping.github.io/Movie-Night-Picker/

Each person sets their tastes and dealbreakers; the app picks one film that the whole group can live with,
from a curated catalog of 3,000 films from the 1940s to 2026.

## Files
- `index.html`: page and styles
- `favicon.svg`, `favicon-32.png`, `apple-touch-icon.png`: the remote-control tab icon (the PNGs are for browsers and iOS home screens that don't use SVG icons)
- `app.js`: matching model. Dealbreakers combine strictly; tastes blend half average, half least-happy person;
  the pick is drawn with equal odds from the close matches (within 20 points of the best, or the top 20; at most 100)
- `sources.js`: data-source layer. The app only sees `window.ACTIVE_SOURCE.load()`, which returns Movie records
  (schema at the top of the file)
- `movies.json`: the catalog, built by the scripts in `tools/`
- `tools/build_catalog.py`: builds `movies.json` (quotas per decade/year at the top)
- `tools/fetch_wikidata_recent.py`: 2020–2026 films with Rotten Tomatoes critic scores, from Wikidata
- `tools/fetch_tmdb_recent.py`: details for those films from TMDB (needs a token)
- `tools/fetch_providers.py`: US streaming availability and poster/backdrop image paths for every film (TMDB, streaming data from JustWatch); `tools/services.py`
  folds TMDB's variant service names together ("Starz Amazon Channel" → Starz)
- `catalog-info.json`: the date the streaming data is from (written by the build, shown in the app)
- `tools/cache/`: fetched data (`source/` holds downloaded CSVs and isn't committed)

## Rebuilding the catalog
```
python3 tools/fetch_wikidata_recent.py   # needs query.wikidata.org
python3 tools/fetch_tmdb_recent.py       # needs api.themoviedb.org + a TMDB token
python3 tools/build_catalog.py           # downloads its two source CSVs on first run
python3 tools/fetch_providers.py         # streaming availability + image paths for the films just built (~10 min)
python3 tools/build_catalog.py           # again, to merge the streaming data in
```
To refresh only the streaming data (services add and drop films monthly): run the last two commands.
`build_catalog.py` adds the 2021–2026 films only when both caches exist; otherwise it builds the 1940s–2020 part alone.

## Refreshing the newest films
The TMDB token lives in the `movie-night-picker` cloud environment as a network secret for `api.themoviedb.org`
(header `Authorization`, prefix `Bearer`); elsewhere use `export TMDB_TOKEN=...`. To pick up films released since
the last build, rerun the three commands above (TMDB lookups are cached, so only new films are fetched), check the
per-year counts the build prints (`RECENT_QUOTA`), and update the counts in `index.html` if they change.
Wikidata files most animated films as "animated film" rather than "film": the query includes both.
`tools/cache/tmdb_recent.json` isn't committed (raw TMDB data isn't republished in bulk), so a fresh checkout refetches it, which takes about 7 minutes.

## Data caveats
- Rotten Tomatoes snapshot from October 2020 (Kaggle, Stefano Leone, CC0): nothing after Sept 2020 from it,
  and some scores have drifted since. Descriptions are its synopses, trimmed.
- Bechdel ratings: bechdeltest.com via TidyTuesday (2021). bechdeltest.com has since retired its API and
  blocks automated access, and no newer public copy was found, so films after early 2021 are "not rated yet".
  For anyone with a Bechdel preference they count as halfway (step 1.5).
- Films from Wikidata/TMDB have no audience score; they pass the "Audience ≥" limit.
- Streaming: US only; a film counts as on a service when included with the subscription or free with ads
  (rentals/purchases don't). It's a snapshot (date in `catalog-info.json`); the app's "Where to stream" link is live.
- Genres are RT's own for older films (broad: *It's a Wonderful Life* is tagged Sci-fi & fantasy) and TMDB's for newer ones.

## Hosting
A static site (no server code), published with GitHub Pages from the `main` branch root.
`.nojekyll` tells Pages to serve the files as-is. Open it through a web server, not by double-clicking
`index.html`: browsers block `fetch("movies.json")` from local files. For local testing: `python3 -m http.server`.
