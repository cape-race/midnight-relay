#!/usr/bin/env python3
"""
Fetch real OpenStreetMap data for Downtown St. John's, Newfoundland.

Python 3 stdlib only. Queries the Overpass API (with mirror fallbacks) for
drivable roads, buildings, coastline, piers and parks inside the downtown
bounding box, and caches the raw Overpass JSON next to this script:

    blender/terrain/st_johns_osm.json

Usage:
    python3 fetch_st_johns_osm.py           # use cache if valid
    python3 fetch_st_johns_osm.py --force   # always re-download

Map data (c) OpenStreetMap contributors, ODbL 1.0.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(SCRIPT_DIR, "st_johns_osm.json")

# Downtown St. John's bounding box (south, west, north, east)
SOUTH = 47.5605
WEST = -52.7155
NORTH = 47.5710
EAST = -52.6975

USER_AGENT = "MidnightRelayGameBuilder/1.0"

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

# Additional community mirrors tried only after the spec-mandated primaries,
# so an at-capacity primary set does not block the build.
FALLBACK_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass.osm.jp/api/interpreter",
]

DRIVABLE = (
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential", "living_street", "service",
)

REQUIRED_STREETS = ("Water Street", "Duckworth Street", "Harbour Drive")


def build_query():
    bbox = f"{SOUTH},{WEST},{NORTH},{EAST}"
    return (
        "[out:json][timeout:45];\n"
        "(\n"
        f'  way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service)$"]({bbox});\n'
        f'  way["building"]({bbox});\n'
        f'  way["natural"="coastline"]({bbox});\n'
        f'  way["man_made"="pier"]({bbox});\n'
        f'  way["leisure"="park"]({bbox});\n'
        ");\n"
        "(._;>;);\n"
        "out body;\n"
    )


def load_cache(path):
    """Return parsed cache dict if it exists and has a non-empty element list."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        print(f"[fetch] Cache unreadable ({exc}); re-downloading.")
        return None
    if not isinstance(data, dict) or not data.get("elements"):
        print("[fetch] Cache has no 'elements'; re-downloading.")
        return None
    return data


def download(query, rounds=5):
    """Try every endpoint; on failure retry with exponential backoff.

    Primary endpoints (spec order) are tried first each round, then fallback
    community mirrors. Backoff doubles between rounds (8s, 16s, 32s, ...).
    """
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    all_urls = ENDPOINTS + FALLBACK_ENDPOINTS
    last_errors = []
    for attempt in range(rounds):
        last_errors = []
        for url in all_urls:
            print(f"[fetch] (round {attempt + 1}/{rounds}) POST {url} ...")
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    raw = resp.read()
                data = json.loads(raw.decode("utf-8"))
                if not data.get("elements"):
                    raise ValueError("response contained no elements")
                print(f"[fetch] OK from {url} ({len(raw) / 1024.0:.1f} KB)")
                return data
            except Exception as exc:  # network, HTTP, JSON or empty-result errors
                print(f"[fetch]   failed: {exc}")
                last_errors.append(f"{url}: {exc}")
        if attempt < rounds - 1:
            wait = 8 * (2 ** attempt)
            print(f"[fetch] All endpoints busy; waiting {wait}s before retry ...")
            time.sleep(wait)
    raise RuntimeError("All Overpass endpoints failed:\n  " + "\n  ".join(last_errors))


def summarize(data):
    elements = data["elements"]
    nodes = [e for e in elements if e.get("type") == "node"]
    ways = [e for e in elements if e.get("type") == "way"]

    roads, buildings, coast_pier, parks = [], [], [], []
    for w in ways:
        tags = w.get("tags", {})
        if tags.get("highway") in DRIVABLE:
            roads.append(w)
        if "building" in tags:
            buildings.append(w)
        if tags.get("natural") == "coastline" or tags.get("man_made") == "pier":
            coast_pier.append(w)
        if tags.get("leisure") == "park":
            parks.append(w)

    names = sorted({w["tags"]["name"] for w in roads if w.get("tags", {}).get("name")})

    print("=" * 64)
    print("Downtown St. John's OSM summary")
    print(f"  bbox (S,W,N,E):        {SOUTH}, {WEST}, {NORTH}, {EAST}")
    print(f"  nodes:                 {len(nodes)}")
    print(f"  ways (all):            {len(ways)}")
    print(f"  drivable road ways:    {len(roads)}")
    print(f"  building ways:         {len(buildings)}")
    print(f"  coastline/pier ways:   {len(coast_pier)}")
    print(f"  park ways:             {len(parks)}")
    print(f"  named streets ({len(names)}): {', '.join(names[:40])}"
          + (" ..." if len(names) > 40 else ""))
    missing = [s for s in REQUIRED_STREETS if s not in names]
    for s in REQUIRED_STREETS:
        print(f"  [{'x' if s in names else ' '}] {s}")
    print("=" * 64)
    return missing


def main(argv):
    force = "--force" in argv
    data = None if force else load_cache(CACHE_PATH)
    if data is not None:
        print(f"[fetch] Using cached {CACHE_PATH} (pass --force to re-download)")
    else:
        data = download(build_query())
        tmp_path = CACHE_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(tmp_path, CACHE_PATH)
        print(f"[fetch] Cached -> {CACHE_PATH}")

    missing = summarize(data)
    if missing:
        print(f"[fetch] WARNING: expected streets missing: {', '.join(missing)}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
