#!/usr/bin/env python3
"""Lo ejecuta GitHub Actions cada 5 minutos.

Descarga el feed de resultados de Teleamazonas (datos del CNE), arma las 12
dignidades (alcaldías y prefecturas de 6 ciudades), calcula el resumen de ADN,
detecta cambios de líder, agrega un corte al historial y escribe data.json.
Solo usa la biblioteca estándar de Python.
"""
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
FEED = "https://origin.teleamazonas.com/Elecciones2027/data/resultados.json"
ECU = timezone(timedelta(hours=-5))
ALCALDE, PREFECTO = 18, 17
CIUDADES = [  # ciudad, provincia, cod_provincia, cod_canton
    ("Quito", "Pichincha", 17, 60),
    ("Guayaquil", "Guayas", 9, 390),
    ("Cuenca", "Azuay", 1, 260),
    ("Esmeraldas", "Esmeraldas", 8, 560),
    ("Ambato", "Tungurahua", 18, 135),
    ("Loja", "Loja", 11, 300),
]
COORDS = {"Quito": [-0.1807, -78.4678], "Guayaquil": [-2.1709, -79.9224], "Cuenca": [-2.9001, -79.0059],
          "Esmeraldas": [0.9682, -79.6517], "Ambato": [-1.2491, -78.6168], "Loja": [-3.9931, -79.2042]}
MAX_CORTES = 300


def es_adn(p):
    p = (p or "").upper()
    return "ADN" in p or "ACCION DEMOCRATICA NACIONAL" in p or "ACCIÓN DEMOCRÁTICA NACIONAL" in p


def feed():
    req = urllib.request.Request(f"{FEED}?t={int(time.time())}", headers={"User-Agent": "Mozilla/5.0"})
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(req, timeout=30))
        except Exception:
            if i == 2:
                raise
            time.sleep(5)


def carrera(l, ciudad, provincia, dig):
    cands = sorted([{"candidato": c["nombre"].upper(), "partido": c["partido"].strip(), "votos": None,
                     "pct": c["porcentaje"], "adn": es_adn(c["partido"])} for c in l["candidatos"]],
                   key=lambda c: -c["pct"])
    lider = cands[0]
    seg = cands[1] if len(cands) > 1 else None
    adn = next((c for c in cands if c["adn"]), None)
    label = "Alcaldía" if dig == ALCALDE else "Prefectura"
    return {"id": f"{label}-{ciudad}", "fuente": "Teleamazonas (datos CNE)", "dignidad": label,
            "territorio": ciudad if dig == ALCALDE else provincia, "ciudad": ciudad,
            "candidatos": cands, "lider": lider,
            "margen_pp": round(lider["pct"] - seg["pct"], 2) if seg else None,
            "adn": adn, "adn_posicion": cands.index(adn) + 1 if adn else None,
            "actas_pct": l.get("escrutado") or 0,
            "corte": (l.get("actualizado") or "").replace("T", " ")[:16]}


def main():
    d = feed()
    idx = {}
    for g in d["dignidades"]:
        dig = PREFECTO if g["id"] == "prefectos" else ALCALDE
        for l in g["lugares"]:
            prov, canton = (int(x) for x in l["id"].split("-")[1:3])
            idx[(dig, prov, canton if dig == ALCALDE else 0)] = l
    carreras = []
    for dig in (ALCALDE, PREFECTO):
        for ciudad, provincia, cp, cc in CIUDADES:
            l = idx.get((dig, cp, cc if dig == ALCALDE else 0))
            if l and l.get("candidatos"):
                carreras.append(carrera(l, ciudad, provincia, dig))
    if not carreras:
        raise SystemExit("Feed sin datos")

    gana = [c for c in carreras if c["lider"]["adn"]]
    pierde = [c for c in carreras if c["adn"] and not c["lider"]["adn"]]
    con = [c["adn"]["pct"] for c in carreras if c["adn"]]
    resumen = {"ganando": len(gana), "perdiendo": len(pierde),
               "sin_candidato": len(carreras) - len(gana) - len(pierde), "total": len(carreras),
               "pct_adn": round(sum(con) / len(con), 2) if con else 0}

    cortes_path = BASE / "cortes.json"
    cortes = json.loads(cortes_path.read_text()) if cortes_path.exists() else []
    prev = cortes[-1]["carreras"] if cortes else {}
    cambios = []
    for c in carreras:
        antes = (prev.get(c["id"]) or {}).get("lider")
        if antes and antes != c["lider"]["candidato"]:
            cambios.append(f"{c['dignidad']} {c['territorio']}: {c['lider']['candidato'].title()} supera a {antes.title()}")

    ahora = datetime.now(ECU).strftime("%Y-%m-%dT%H:%M:%S")
    corte = {"t": ahora, "ganando": resumen["ganando"], "perdiendo": resumen["perdiendo"],
             "pct_adn": resumen["pct_adn"], "cambios": cambios,
             "actas_prom": round(sum(c["actas_pct"] for c in carreras) / len(carreras), 2),
             "carreras": {c["id"]: {"actas_pct": c["actas_pct"], "lider": c["lider"]["candidato"],
                                    "lider_pct": c["lider"]["pct"], "lider_adn": c["lider"]["adn"],
                                    "adn_pct": (c["adn"] or {}).get("pct")} for c in carreras}}

    # Solo se guarda un corte nuevo si los números cambiaron (evita cortes repetidos)
    if not cortes or cortes[-1]["carreras"] != corte["carreras"]:
        cortes.append(corte)
        cortes = cortes[-MAX_CORTES:]
        cortes_path.write_text(json.dumps(cortes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    snap = {"actualizado": ahora, "feed_generado": d.get("generado"), "carreras": carreras,
            "adn": resumen, "cambios": cambios}
    (BASE / "data.json").write_text(json.dumps({"snap": snap, "cortes": cortes, "coords": COORDS},
                                               ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(ahora, f"ADN lidera {resumen['ganando']}/{resumen['total']}", "cambios:", cambios or "ninguno")


if __name__ == "__main__":
    main()
