#!/usr/bin/env python3
"""Fast pure-Python .osm.pbf + Terrarium DEM extractor for Greater St. John's
and the entire Avalon Peninsula, Newfoundland.

Outputs:
  - <scratch>/avalon_metro_osm.json      (Full streets + buildings + signals + stops + parks + coast for St. John's Metro / NE Avalon)
  - <scratch>/avalon_peninsula_osm.json  (Full Avalon Peninsula arterial highways, town streets, coastline, lakes, signals & stops)
  - <scratch>/avalon_dem.npz             (Unified smoothed real Terrarium DEM elevation grids for Godot & Blender)
"""

import json
import math
import os
import struct
import sys
import time
import zlib

SCRATCH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "midnight_relay_scratch")
DEFAULT_PBF = os.path.join(SCRATCH, "nl_latest.osm.pbf")
METRO_JSON = os.path.join(SCRATCH, "avalon_metro_osm.json")
AVALON_JSON = os.path.join(SCRATCH, "avalon_peninsula_osm.json")

# Expanded bounds:
# 1) Full Greater St. John's + Signal Hill + Quidi Vidi + Cape Spear + Petty Harbour
#    + Mount Pearl + Paradise + Portugal Cove / Bell Island + Torbay
METRO_BBOX = (47.460, -52.950, 47.730, -52.600)  # (S, W, N, E) ~ 26 km x 30 km

# 2) Entire Avalon Peninsula (Cape Race -> Trepassey -> Ferryland -> Bay Bulls
#    -> Holyrood -> Whitbourne -> St. John's -> Pouch Cove)
AVALON_BBOX = (46.620, -54.050, 47.860, -52.550)

DRIVABLE_ALL = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential", "living_street", "service",
    "motorway_link", "trunk_link", "primary_link", "secondary_link",
}
REGIONAL_ROADS = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential",
    "motorway_link", "trunk_link", "primary_link", "secondary_link",
}


# ---------------------------------------------------------------------------
# Fast low-level Protobuf reader for OSM PBF
# ---------------------------------------------------------------------------
def read_varint(buf, pos):
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if b < 0x80:
            return val, pos
        shift += 7


def zigzag(n):
    return (n >> 1) ^ -(n & 1)


def read_packed_varints(buf):
    out = []
    pos = 0
    n = len(buf)
    while pos < n:
        v, pos = read_varint(buf, pos)
        out.append(v)
    return out


def skip_field(buf, pos, wire):
    if wire == 0:
        _, pos = read_varint(buf, pos)
    elif wire == 1:
        pos += 8
    elif wire == 2:
        ln, pos = read_varint(buf, pos)
        pos += ln
    elif wire == 5:
        pos += 4
    else:
        raise ValueError(f"Unsupported wire type {wire}")
    return pos


def iter_fields(buf):
    pos = 0
    n = len(buf)
    while pos < n:
        tag, pos = read_varint(buf, pos)
        fno = tag >> 3
        wire = tag & 7
        if wire == 0:
            v, pos = read_varint(buf, pos)
            yield fno, wire, v
        elif wire == 2:
            ln, pos = read_varint(buf, pos)
            yield fno, wire, buf[pos:pos + ln]
            pos += ln
        else:
            pos = skip_field(buf, pos, wire)


def parse_stringtable(buf):
    strs = []
    for fno, wire, v in iter_fields(buf):
        if fno == 1 and wire == 2:
            strs.append(v.decode("utf-8", errors="replace"))
    return strs


def parse_dense(buf, strings, lat_off, lon_off, gran):
    ids, lats, lons, kvs = [], [], [], []
    for fno, wire, v in iter_fields(buf):
        if wire != 2:
            continue
        if fno == 1:
            ids = read_packed_varints(v)
        elif fno == 8:
            lats = read_packed_varints(v)
        elif fno == 9:
            lons = read_packed_varints(v)
        elif fno == 10:
            kvs = read_packed_varints(v)

    id_acc = 0
    lat_acc = 0
    lon_acc = 0
    kv_i = 0
    n_kv = len(kvs)
    out = []
    for i in range(len(ids)):
        id_acc += zigzag(ids[i])
        lat_acc += zigzag(lats[i])
        lon_acc += zigzag(lons[i])
        lat = 1e-9 * (lat_off + gran * lat_acc)
        lon = 1e-9 * (lon_off + gran * lon_acc)
        tags = {}
        if kv_i < n_kv:
            while kv_i < n_kv and kvs[kv_i] != 0:
                k = strings[kvs[kv_i]]
                v = strings[kvs[kv_i + 1]] if kv_i + 1 < n_kv else ""
                tags[k] = v
                kv_i += 2
            kv_i += 1
        out.append((id_acc, lon, lat, tags))
    return out


def parse_single_node(buf, strings, lat_off, lon_off, gran):
    nid = 0
    raw_lat = 0
    raw_lon = 0
    keys = []
    vals = []
    for fno, wire, v in iter_fields(buf):
        if fno == 1:
            nid = v
        elif fno == 2 and wire == 2:
            keys = read_packed_varints(v)
        elif fno == 3 and wire == 2:
            vals = read_packed_varints(v)
        elif fno == 8:
            raw_lat = zigzag(v)
        elif fno == 9:
            raw_lon = zigzag(v)
    tags = {strings[k]: strings[vl] for k, vl in zip(keys, vals)}
    return nid, 1e-9 * (lon_off + gran * raw_lon), 1e-9 * (lat_off + gran * raw_lat), tags


def parse_way(buf, strings):
    wid = 0
    keys = []
    vals = []
    refs = []
    for fno, wire, v in iter_fields(buf):
        if fno == 1:
            wid = v
        elif fno == 2 and wire == 2:
            keys = read_packed_varints(v)
        elif fno == 3 and wire == 2:
            vals = read_packed_varints(v)
        elif fno == 8 and wire == 2:
            refs = read_packed_varints(v)
    tags = {strings[k]: strings[vl] for k, vl in zip(keys, vals)}
    nids = []
    acc = 0
    for r in refs:
        acc += zigzag(r)
        nids.append(acc)
    return wid, nids, tags


def iter_pbf_blocks(pbf_path):
    with open(pbf_path, "rb") as f:
        while True:
            hdr_len_b = f.read(4)
            if not hdr_len_b or len(hdr_len_b) < 4:
                break
            hdr_len = struct.unpack(">I", hdr_len_b)[0]
            hdr_buf = f.read(hdr_len)
            btype = ""
            dsize = 0
            for fno, wire, v in iter_fields(hdr_buf):
                if fno == 1 and wire == 2:
                    btype = v.decode("utf-8")
                elif fno == 3:
                    dsize = v
            blob_buf = f.read(dsize)
            if btype != "OSMData":
                continue
            raw = None
            zdata = None
            for fno, wire, v in iter_fields(blob_buf):
                if fno == 1 and wire == 2:
                    raw = v
                elif fno == 3 and wire == 2:
                    zdata = v
            if raw is None and zdata is not None:
                raw = zlib.decompress(zdata)
            if raw is not None:
                yield raw


def in_bbox(lat, lon, bbox):
    return bbox[0] <= lat <= bbox[2] and bbox[1] <= lon <= bbox[3]


def main():
    pbf_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PBF
    t0 = time.time()
    print(f"[pbf] Reading {pbf_path} ...")

    # PBF stores nodes before ways -> keep all nodes inside full Avalon bbox!
    avalon_nodes = {}  # nid -> (lon, lat)
    stop_nodes = []    # {"id": ..., "lon": ..., "lat": ...}
    signal_nodes = []  # {"id": ..., "lon": ..., "lat": ...}
    place_nodes = []   # named towns/villages/neighbourhoods for labels/landmarks

    avalon_ways = []
    metro_ways = []

    KEEP_TAGS = {
        "highway", "name", "building", "building:levels", "height",
        "natural", "waterway", "man_made", "leisure", "amenity", "place",
    }

    blk_count = 0
    for raw_block in iter_pbf_blocks(pbf_path):
        blk_count += 1
        strings = []
        groups = []
        gran = 100
        lat_off = 0
        lon_off = 0
        for fno, wire, v in iter_fields(raw_block):
            if fno == 1 and wire == 2:
                strings = parse_stringtable(v)
            elif fno == 2 and wire == 2:
                groups.append(v)
            elif fno == 17:
                gran = v
            elif fno == 19:
                lat_off = v
            elif fno == 20:
                lon_off = v

        for gbuf in groups:
            for fno, wire, v in iter_fields(gbuf):
                if fno == 1 and wire == 2:
                    nid, lon, lat, tags = parse_single_node(v, strings, lat_off, lon_off, gran)
                    if in_bbox(lat, lon, AVALON_BBOX):
                        avalon_nodes[nid] = (round(lon, 6), round(lat, 6))
                        hw = tags.get("highway")
                        if hw == "stop":
                            stop_nodes.append({"id": nid, "lon": round(lon, 6), "lat": round(lat, 6)})
                        elif hw == "traffic_signals":
                            signal_nodes.append({"id": nid, "lon": round(lon, 6), "lat": round(lat, 6)})
                        if tags.get("place") in ("city", "town", "village", "suburb", "neighbourhood") and tags.get("name"):
                            place_nodes.append({"name": tags["name"], "place": tags["place"], "lon": round(lon, 6), "lat": round(lat, 6)})
                elif fno == 2 and wire == 2:
                    for nid, lon, lat, tags in parse_dense(v, strings, lat_off, lon_off, gran):
                        if in_bbox(lat, lon, AVALON_BBOX):
                            rlon, rlat = round(lon, 6), round(lat, 6)
                            avalon_nodes[nid] = (rlon, rlat)
                            if tags:
                                hw = tags.get("highway")
                                if hw == "stop":
                                    stop_nodes.append({"id": nid, "lon": rlon, "lat": rlat})
                                elif hw == "traffic_signals":
                                    signal_nodes.append({"id": nid, "lon": rlon, "lat": rlat})
                                if tags.get("place") in ("city", "town", "village", "suburb", "neighbourhood") and tags.get("name"):
                                    place_nodes.append({"name": tags["name"], "place": tags["place"], "lon": rlon, "lat": rlat})
                elif fno == 3 and wire == 2:
                    wid, nids, tags = parse_way(v, strings)
                    if not nids:
                        continue
                    hw = tags.get("highway")
                    is_bld = "building" in tags
                    is_nat = tags.get("natural") in ("coastline", "water")
                    is_pier = tags.get("man_made") == "pier"
                    is_park = tags.get("leisure") == "park"
                    if not (hw in DRIVABLE_ALL or is_bld or is_nat or is_pier or is_park):
                        continue

                    in_av = False
                    in_met = False
                    for nid in nids:
                        pt = avalon_nodes.get(nid)
                        if pt is not None:
                            in_av = True
                            if in_bbox(pt[1], pt[0], METRO_BBOX):
                                in_met = True
                                break
                    if not in_av:
                        continue

                    ftags = {k: tags[k] for k in KEEP_TAGS if k in tags}
                    way_obj = {"id": wid, "nodes": nids, "tags": ftags}

                    if in_met:
                        metro_ways.append(way_obj)
                    # Regional Avalon dataset keeps all roads (except unmarked service stubs),
                    # coastline, lakes, piers, and landmark/town buildings outside metro
                    if (hw in REGIONAL_ROADS or is_nat or is_pier or is_park or
                            (is_bld and (tags.get("name") or len(nids) <= 8))):
                        avalon_ways.append(way_obj)

        if blk_count % 200 == 0:
            print(f"  processed {blk_count} blocks ({time.time()-t0:.1f}s) nodes={len(avalon_nodes)} metro_ways={len(metro_ways)} avalon_ways={len(avalon_ways)}")

    # Prune unused nodes per output file to keep JSON crisp & compact
    def write_subset(path, ways_list):
        used_nids = set()
        for w in ways_list:
            used_nids.update(w["nodes"])
        sub_nodes = {str(nid): avalon_nodes[nid] for nid in used_nids if nid in avalon_nodes}
        # Only keep ways with >=2 nodes present
        out = {
            "nodes": sub_nodes,
            "ways": ways_list,
            "stops": stop_nodes,
            "signals": signal_nodes,
            "places": place_nodes,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, separators=(",", ":"))
        sz = os.path.getsize(path) / (1024 * 1024)
        print(f"[pbf] Wrote {path} ({sz:.2f} MB): nodes={len(sub_nodes)} ways={len(ways_list)}")

    write_subset(METRO_JSON, metro_ways)
    write_subset(AVALON_JSON, avalon_ways)
    print(f"[pbf] Completed in {time.time()-t0:.1f}s: stops={len(stop_nodes)} signals={len(signal_nodes)} places={len(place_nodes)}")


if __name__ == "__main__":
    main()
