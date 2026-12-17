"""Sanity checks run before the monthly refresh publishes anything.

    python3 tools/check_catalog.py [previous-movies.json]

Compares movies.json with the last committed version (git HEAD) unless a file is given.
Exits non-zero, so nothing is committed, if the catalog shrank, records are malformed,
or streaming data looks broken (for example TMDB returned nothing).
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
new = json.loads((ROOT / "movies.json").read_text())
if len(sys.argv) > 1:
    old = json.loads(Path(sys.argv[1]).read_text())
else:
    old = json.loads(subprocess.run(["git", "show", "HEAD:movies.json"], cwd=ROOT, check=True,
                                    capture_output=True, text=True).stdout)
problems = []

ids_new, ids_old = {m["id"] for m in new}, {m["id"] for m in old}
if len(ids_new) != len(new):
    problems.append("duplicate film ids")
gone = ids_old - ids_new
if gone:
    problems.append(f"{len(gone)} films disappeared, e.g. {sorted(gone)[:3]}")

NEEDED = {"id": str, "title": str, "year": int, "genres": list, "runtime": int, "rating": str,
          "critics": int, "director": str, "cast": list, "desc": str, "imdb": str, "stream": list}
bad = [m.get("title", m.get("id")) for m in new
       if any(not isinstance(m.get(k), t) for k, t in NEEDED.items()) or not m["genres"]]
if bad:
    problems.append(f"{len(bad)} malformed films, e.g. {bad[:3]}")


def on_service(films):
    return sum(1 for m in films if m.get("stream")) / max(len(films), 1)


def with_images(films):
    return sum(1 for m in films if m.get("backdrop") or m.get("poster")) / max(len(films), 1)


# Services shuffle films monthly, but not by a third in one go.
if on_service(new) < 0.67 * on_service(old):
    problems.append(f"films on a service fell from {on_service(old):.0%} to {on_service(new):.0%}")
if with_images(new) < 0.9 * with_images(old):
    problems.append(f"films with images fell from {with_images(old):.0%} to {with_images(new):.0%}")

info = json.loads((ROOT / "catalog-info.json").read_text())
if info.get("films") != len(new):
    problems.append("catalog-info.json doesn't match movies.json")

print(f"{len(old):,} -> {len(new):,} films (+{len(ids_new - ids_old)} new); "
      f"{on_service(new):.0%} on a service; {with_images(new):.0%} with images")
if problems:
    sys.exit("Not publishing:\n  " + "\n  ".join(problems))
print("All checks passed.")
