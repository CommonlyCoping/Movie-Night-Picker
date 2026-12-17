/* ============================================================================
   Movie data sources
   ----------------------------------------------------------------------------
   The app never touches raw data directly: it asks the ACTIVE source for a
   list of Movie records and works only with those. To swap in live data, add
   a source here that returns the same shape and change ACTIVE.

   Movie record (every source must return an array of these):
   {
     id:          string   unique, stable (used for "seen it" lists)
     title:       string
     year:        number
     genres:      string[] app labels, e.g. "Comedy", "Sci-fi & fantasy"
     runtime:     number   minutes
     rating:      "G" | "PG" | "PG-13" | "R" | "NC-17" | "NR"
     critics:     number|null  Rotten Tomatoes Tomatometer, 0-100
     audience:    number|null  Rotten Tomatoes audience score, 0-100 (null = unknown, passes the filter)
     certified:   boolean  RT "Certified Fresh"
     director:    string
     cast:        string[] top-billed, up to 3
     bechdel:     0-3|null (null = not rated yet) bechdeltest.com: 1 = two named women, 2 = who talk
                           to each other, 3 = about something besides a man
     bechdelId:   number|null  bechdeltest.com id, for the details link
     desc:        string   one- or two-sentence premise, spoiler-light
     popularity:  number   0-1, percentile within the film's own decade
     imdb:        string   IMDb id (tt...)
     stream:      string[] US services where it's included or free (optional; [] = rent/buy only)
     poster:      string   TMDB image path for the poster, e.g. "/abc.jpg" (optional; served from image.tmdb.org/t/p/<size>)
     backdrop:    string   TMDB image path for a wide still, shown on the TV (optional)
   }
   ========================================================================= */
(function () {
  /* Curated catalog: 3,000 films, 1940s-2026 in movies.json, built by tools/build_catalog.py */
  const catalog = {
    label: "Curated catalog",
    async load(onProgress) {
      const res = await fetch("movies.json");
      if (!res.ok) throw new Error("Couldn't load movies.json (" + res.status + ")");
      const reader = res.body && res.body.getReader ? res.body.getReader() : null;
      if (!reader) return res.json();
      const chunks = [];
      let got = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        got += value.length;
        onProgress && onProgress(got);
      }
      const text = new TextDecoder().decode(await new Blob(chunks).arrayBuffer());
      return JSON.parse(text);
    },
  };

  /* NOTE (Dec 2026): bechdeltest.com has retired the API this sketch calls, and
     new films now come in at build time instead (tools/fetch_wikidata_recent.py +
     tools/fetch_tmdb_recent.py -> movies.json). Kept as an example of a source.

     Live source: an UNTESTED sketch of the swap.
     TMDB (discover + details) -> OMDb (Rotten Tomatoes critics score)
     -> bechdeltest.com. Needs your own TMDB and OMDb keys, and must run on a
     host you control: the claude.ai artifact sandbox blocks calls to other
     sites, and these APIs don't all allow browser (CORS) requests, so in
     practice `base` should point at a small proxy you run. */
  function makeLiveSource({ tmdbKey, omdbKey, base = "", pages = 5 }) {
    const TMDB_GENRES = { 28: "Action & adventure", 12: "Action & adventure", 16: "Animation", 35: "Comedy",
      80: "Thriller & mystery", 99: "Documentary", 18: "Drama", 10751: "Family", 14: "Sci-fi & fantasy",
      27: "Horror", 10402: "Musical", 9648: "Thriller & mystery", 10749: "Romance", 878: "Sci-fi & fantasy",
      53: "Thriller & mystery", 37: "Western" };
    const get = (url) => fetch(base + url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    return {
      label: "Live: TMDB + OMDb + bechdeltest.com",
      async load(onProgress) {
        const list = [];
        for (let p = 1; p <= pages; p++) {
          const d = await get(`https://api.themoviedb.org/3/discover/movie?api_key=${tmdbKey}&sort_by=vote_count.desc&page=${p}`);
          if (d) list.push(...d.results);
        }
        const out = [];
        for (const m of list) {
          const det = await get(`https://api.themoviedb.org/3/movie/${m.id}?api_key=${tmdbKey}&append_to_response=credits,release_dates`);
          if (!det || !det.imdb_id) continue;
          const omdb = await get(`https://www.omdbapi.com/?i=${det.imdb_id}&apikey=${omdbKey}`);
          const bech = await get(`https://bechdeltest.com/api/v1/getMovieByImdbId?imdbid=${det.imdb_id.slice(2)}`);
          const rt = omdb && (omdb.Ratings || []).find((r) => r.Source === "Rotten Tomatoes");
          const us = (det.release_dates?.results || []).find((r) => r.iso_3166_1 === "US");
          const cert = us?.release_dates.map((d) => d.certification).find(Boolean) || "NR";
          out.push({
            id: det.imdb_id, title: det.title, year: +det.release_date.slice(0, 4),
            genres: [...new Set(det.genres.map((g) => TMDB_GENRES[g.id]).filter(Boolean))],
            runtime: det.runtime || 0, rating: cert, critics: rt ? parseInt(rt.Value) : null,
            audience: null, certified: false,
            director: det.credits?.crew.find((c) => c.job === "Director")?.name || "",
            cast: (det.credits?.cast || []).slice(0, 3).map((c) => c.name),
            bechdel: bech && bech.rating != null ? +bech.rating : null, bechdelId: bech?.id ? +bech.id : null,
            popularity: Math.min(1, Math.log10(det.vote_count + 1) / 4.5),
            desc: (det.overview || "").split(/(?<=[.!?])\s+/)[0],
          });
          onProgress && onProgress(out.length);
        }
        return out;
      },
    };
  }

  window.MovieSources = { catalog, makeLiveSource };
  window.ACTIVE_SOURCE = catalog; // e.g. makeLiveSource({ tmdbKey: "...", omdbKey: "...", base: "/proxy?u=" })
})();
