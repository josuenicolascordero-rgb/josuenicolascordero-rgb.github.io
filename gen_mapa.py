#!/usr/bin/env python3
"""Genera mapa.json (provincias en SVG) desde geoBoundaries ECU ADM1 (CC0).

Ecuador continental en coordenadas directas (K unidades por grado) y Galápagos
en un recuadro reducido al oeste. Uso: python3 gen_mapa.py ruta/al/geojson
"""
import json
import math
import sys
import unicodedata
from pathlib import Path

K = 100.0
GAL_S = 0.42          # escala del recuadro de Galápagos
GAL_OX, GAL_OY = -150.0, 20.0  # esquina superior izquierda del recuadro


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def rings(g):
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    for poly in polys:
        for ring in poly:
            yield ring


def main(src):
    gj = json.loads(Path(src).read_text())
    main_f = [f for f in gj["features"] if norm(f["properties"]["shapeName"]) != "galapagos"]
    gal_f = [f for f in gj["features"] if norm(f["properties"]["shapeName"]) == "galapagos"]
    lons = [p[0] for f in main_f for r in rings(f["geometry"]) for p in r]
    lats = [p[1] for f in main_f for r in rings(f["geometry"]) for p in r]
    minlon, maxlon, maxlat, minlat = min(lons), max(lons), max(lats), min(lats)
    glons = [p[0] for f in gal_f for r in rings(f["geometry"]) for p in r]
    glats = [p[1] for f in gal_f for r in rings(f["geometry"]) for p in r]
    gminlon, gmaxlon, gmaxlat, gminlat = min(glons), max(glons), max(glats), min(glats)

    def proj(lon, lat, gal):
        if gal:
            return (GAL_OX + (lon - gminlon) * K * GAL_S, GAL_OY + (gmaxlat - lat) * K * GAL_S)
        return ((lon - minlon) * K, (maxlat - lat) * K)

    provs = []
    for f in main_f + gal_f:
        gal = f in gal_f
        d = []
        for ring in rings(f["geometry"]):
            pts, last = [], None
            for lon, lat in ring:
                x, y = proj(lon, lat, gal)
                if last is None or math.hypot(x - last[0], y - last[1]) >= 0.6:
                    pts.append((x, y)); last = (x, y)
            if len(pts) >= 4:
                d.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z")
        provs.append({"name": f["properties"]["shapeName"], "key": norm(f["properties"]["shapeName"]), "d": "".join(d)})

    gw, gh = (gmaxlon - gminlon) * K * GAL_S, (gmaxlat - gminlat) * K * GAL_S
    out = {"w": round((maxlon - minlon) * K, 1), "h": round((maxlat - minlat) * K, 1),
           "minlon": minlon, "maxlat": maxlat, "k": K,
           "gal": {"minlon": gminlon, "maxlat": gmaxlat, "s": GAL_S, "ox": GAL_OX, "oy": GAL_OY,
                   "w": round(gw, 1), "h": round(gh, 1)},
           "provs": provs}
    Path(__file__).resolve().parent.joinpath("mapa.json").write_text(json.dumps(out, separators=(",", ":")))
    print("mapa.json", len(provs), "provincias")


if __name__ == "__main__":
    main(sys.argv[1])
