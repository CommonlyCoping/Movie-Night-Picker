"""Fold TMDB's many names for one streaming service into one ("Netflix Standard
with Ads" -> Netflix, "Starz Amazon Channel" -> Starz). Safe to apply twice."""
import re

CANON = [
    (r"^netflix", "Netflix"), (r"^amazon prime video|^prime video|^amazon video$|freevee", "Prime Video"),
    (r"^(hbo )?max\b|^hbo|^cinemax", "Max"), (r"^disney", "Disney+"), (r"^hulu", "Hulu"),
    (r"^peacock", "Peacock"), (r"^paramount|^showtime", "Paramount+"),
    (r"^apple tv( ?\+| plus)?$", "Apple TV"),  # Apple TV+ was renamed Apple TV in 2025
    (r"^tubi", "Tubi"), (r"^pluto", "Pluto TV"), (r"^(the )?roku channel", "The Roku Channel"),
    (r"^kanopy", "Kanopy"), (r"^hoopla", "Hoopla"), (r"^plex", "Plex"), (r"^criterion", "Criterion Channel"),
    (r"^mgm", "MGM+"), (r"^starz", "Starz"), (r"^amc\s*(\+|plus)", "AMC+"), (r"^shudder", "Shudder"),
    (r"^crunchyroll", "Crunchyroll"), (r"^fandango at home free|^vudu free", "Fandango at Home Free"),
    (r"^youtube (free|\(free\))", "YouTube (free)"), (r"^youtube tv", "YouTube TV"), (r"^fubo", "Fubo"),
    (r"^sling", "Sling TV"), (r"^philo", "Philo"), (r"^britbox", "BritBox"), (r"^acorn", "Acorn TV"),
    (r"^mubi", "MUBI"), (r"^shout! factory", "Shout! Factory TV"), (r"^lionsgate", "Lionsgate+"),
    (r"^sony pictures core", "Sony Pictures Core"), (r"^moviesphere", "MovieSphere+"), (r"^howdy", "Howdy"),
    (r"^broadway ?hd", "BroadwayHD"), (r"^vix", "ViX"), (r"^tru ?tv", "truTV"), (r"^fxnow", "FXNow"),
]


def canon(name):
    stripped = re.sub(r"\s+(amazon|apple tv|roku premium) channel$", "", name.strip(), flags=re.I).strip()
    low = stripped.lower()
    for pat, out in CANON:
        if re.search(pat, low):
            return out
    return stripped
