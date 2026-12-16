# Movie night picker

Live site: https://commonlycoping.github.io/Movie-Night-Picker/

Each person sets their tastes and dealbreakers; the app picks one film from a curated 2,000-film catalog that the whole group can live with.

## Files
- `index.html`: page and styles
- `app.js`: matching model (hard limits → blended scores with a fairness floor → weighted draw from the top 10)
- `sources.js`: **data-source layer**. The app only sees `window.ACTIVE_SOURCE.load()`, which returns Movie records (schema documented at the top of the file)
- `movies.json`: the catalog
- `tools/build_catalog.py`: rebuilds `movies.json` from the source CSVs

## Swapping in live data
Add a source to `sources.js` that returns the same Movie shape, then point `ACTIVE_SOURCE` at it.
`makeLiveSource()` is an **untested sketch** for TMDB + OMDb (RT critics score) + bechdeltest.com: it needs your own API keys and must run on a host you control, ideally behind a small proxy, because the claude.ai artifact sandbox blocks outside requests.

## Rebuilding the catalog
```
curl -LO https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2021/2021-03-09/raw_bechdel.csv
curl -L -o rt.csv https://raw.githubusercontent.com/Shalabhsinghyadav01/rotten-tommato-project/main/rotten_tomatoes_movies.csv
python3 tools/build_catalog.py <folder with both CSVs>
```
Decade quotas live in `QUOTA` at the top of the script.

## Data caveats
- Rotten Tomatoes snapshot is from about 2020 (Kaggle, Stefano Leone, CC0): no newer films, and some scores have drifted since.
- Bechdel ratings are from bechdeltest.com via TidyTuesday (2021).
- Genres are RT's own, which are broad (e.g. *It's a Wonderful Life* is tagged Sci-fi & fantasy).

## Hosting
It's a static site (no server code), published with GitHub Pages from the `main` branch root.
`.nojekyll` tells Pages to serve the files as-is. Open it through a web server, not by double-clicking
`index.html`: browsers block `fetch("movies.json")` from local files. For local testing: `python3 -m http.server`.
