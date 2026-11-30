#!/usr/bin/env python3
"""Lo ejecuta GitHub Actions cada 5 minutos.

Descarga el feed de resultados de Teleamazonas (datos del CNE) y arma, para las
24 provincias, la prefectura (23: Galápagos no elige prefecto) y la alcaldía de
la capital provincial. Calcula el resumen de ADN, detecta cambios de líder,
agrega un corte al historial cuando cambian los números y escribe data.json.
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
MAX_CORTES = 300

# provincia, código CNE, capital, código de cantón, [lat, lon] de la capital
PROVINCIAS = [
    ("Azuay", 1, "Cuenca", 260, [-2.9001, -79.0059]),
    ("Bolívar", 2, "Guaranda", 165, [-1.5926, -79.0010]),
    ("Cañar", 3, "Azogues", 235, [-2.7397, -78.8486]),
    ("Carchi", 4, "Tulcán", 5, [0.8119, -77.7173]),
    ("Cotopaxi", 5, "Latacunga", 100, [-0.9352, -78.6155]),
    ("Chimborazo", 6, "Riobamba", 195, [-1.6636, -78.6546]),
    ("El Oro", 7, "Machala", 350, [-3.2581, -79.9554]),
    ("Esmeraldas", 8, "Esmeraldas", 560, [0.9682, -79.6517]),
    ("Guayas", 9, "Guayaquil", 390, [-2.1709, -79.9224]),
    ("Imbabura", 10, "Ibarra", 30, [0.3517, -78.1223]),
    ("Loja", 11, "Loja", 300, [-3.9931, -79.2042]),
    ("Los Ríos", 12, "Babahoyo", 515, [-1.8022, -79.5344]),
    ("Manabí", 13, "Portoviejo", 440, [-1.0546, -80.4544]),
    ("Morona Santiago", 14, "Macas", 590, [-2.3087, -78.1114]),
    ("Napo", 15, "Tena", 620, [-0.9938, -77.8129]),
    ("Pastaza", 16, "Puyo", 680, [-1.4924, -78.0024]),
    ("Pichincha", 17, "Quito", 60, [-0.1807, -78.4678]),
    ("Tungurahua", 18, "Ambato", 135, [-1.2491, -78.6168]),
    ("Zamora Chinchipe", 19, "Zamora", 655, [-4.0669, -78.9566]),
    ("Galápagos", 20, "Puerto Baquerizo Moreno", 800, [-0.9017, -89.6103]),
    ("Sucumbíos", 21, "Nueva Loja", 625, [0.0847, -76.8828]),
    ("Orellana", 22, "Puerto Francisco de Orellana", 645, [-0.4664, -76.9871]),
    ("Santo Domingo de los Tsáchilas", 23, "Santo Domingo", 85, [-0.2530, -79.1754]),
    ("Santa Elena", 24, "Santa Elena", 410, [-2.2262, -80.8584]),
]


# Otras alcaldías (no capitales): provincia, ciudad, código de cantón, [lat, lon]
OTRAS = [
    ("Guayas", "Daule", 400, [-1.8607, -79.9779]),
    ("Guayas", "Samborondón", 425, [-1.9611, -79.7247]),
    ("Santa Elena", "Salinas", 405, [-2.2145, -80.9583]),
]


# Total de actas (JRV) por lugar según el CNE. Clave = id del lugar en el feed ("dignidad-provincia-cantón").
# Sirve para calcular el avance ponderado por tamaño, como el CNE.
ACTAS = {
    "2-1-0": 1967, "2-2-0": 601, "2-3-0": 606, "2-4-0": 494, "2-5-0": 1193, "2-6-0": 1265, "2-7-0": 1686,
    "2-8-0": 1431, "2-9-0": 9495, "2-10-0": 1240, "2-11-0": 1321, "2-12-0": 2120, "2-13-0": 4043, "2-14-0": 633,
    "2-15-0": 368, "2-16-0": 353, "2-17-0": 7130, "2-18-0": 1392, "2-19-0": 389, "2-21-0": 584, "2-22-0": 511,
    "2-23-0": 1245, "2-24-0": 878,
    "4-1-260": 1362, "4-2-165": 276, "4-3-235": 205, "4-4-5": 243, "4-5-100": 495, "4-6-195": 626, "4-7-350": 643,
    "4-8-560": 501, "4-9-390": 5886, "4-9-400": 432, "4-9-425": 214, "4-9-820": 564, "4-10-30": 544, "4-11-300": 600,
    "4-12-515": 415, "4-13-440": 784, "4-13-450": 642, "4-14-590": 89, "4-15-620": 222, "4-16-680": 262,
    "4-17-60": 6105, "4-18-135": 890, "4-19-655": 91, "4-20-800": 23, "4-21-625": 277, "4-22-645": 265,
    "4-23-85": 1097, "4-24-410": 430,
}


# Colores que se fijan a mano (tienen prioridad sobre el feed). Clave: texto que aparece en el nombre del partido.
COLOR_FIJO = {"PACHAKUTIK": "#2e9b47"}
COLOR_DEFAULT = "#8a8f99"
COLORES = {}  # partido -> color, se llena con el feed


def colores_partidos(d):
    """Un solo color por partido: el que más usa en el feed, salvo los fijados a mano."""
    from collections import Counter
    cnt = {}
    for g in d["dignidades"]:
        for l in g["lugares"]:
            for c in l["candidatos"]:
                if c.get("color"):
                    cnt.setdefault(c["partido"].strip().upper(), Counter())[c["color"].lower()] += 1
    out = {k: v.most_common(1)[0][0] for k, v in cnt.items()}
    for k in list(out) + [k for k in cnt]:
        for frag, col in COLOR_FIJO.items():
            if frag in k:
                out[k] = col
    return out


def color_de(partido):
    k = (partido or "").strip().upper()
    if k in COLORES:
        return COLORES[k]
    for frag, col in COLOR_FIJO.items():
        if frag in k:
            return col
    return COLOR_DEFAULT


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


def carrera(l, dignidad, prov, capital, otra=False, fuente="Teleamazonas (datos CNE)"):
    cands = sorted([{"candidato": c["nombre"].upper(), "partido": c["partido"].strip(),
                     "pct": c["porcentaje"], "adn": es_adn(c["partido"]), "color": color_de(c["partido"])}
                    for c in l["candidatos"]],
                   key=lambda c: -c["pct"])
    lider = cands[0]
    seg = cands[1] if len(cands) > 1 else None
    adn = next((c for c in cands if c["adn"]), None)
    return {"id": f"{dignidad}-{prov}" + (f"-{capital}" if otra else ""), "dignidad": dignidad, "provincia": prov,
            "otra": otra, "fuente": fuente,
            "territorio": capital if dignidad == "Alcaldía" else prov,
            "candidatos": cands, "lider": lider,
            "margen_pp": round(lider["pct"] - seg["pct"], 2) if seg else None,
            "adn": adn, "adn_posicion": cands.index(adn) + 1 if adn else None,
            "actas_pct": l.get("escrutado") or 0,
            "actas_total": l.get("actas_total") or ACTAS.get(l.get("id", "")),
            "corte": (l.get("actualizado") or "").replace("T", " ")[:16]}


def avance(cs):
    """% de actas escrutadas ponderado por el número de actas de cada lugar."""
    tot = sum(c["actas_total"] or 0 for c in cs)
    if not tot or any(not c["actas_total"] for c in cs):
        return round(sum(c["actas_pct"] for c in cs) / len(cs), 2) if cs else 0, None, None
    hechas = sum(c["actas_total"] * c["actas_pct"] / 100 for c in cs)
    return round(100 * hechas / tot, 2), round(hechas), tot


def resumen(cs):
    gana = [c for c in cs if c["lider"]["adn"]]
    pierde = [c for c in cs if c["adn"] and not c["lider"]["adn"]]
    con = [c["adn"]["pct"] for c in cs if c["adn"]]
    return {"ganando": len(gana), "perdiendo": len(pierde), "sin_candidato": len(cs) - len(gana) - len(pierde),
            "total": len(cs), "pct_adn": round(sum(con) / len(con), 2) if con else 0}


def main():
    d = feed()
    COLORES.update(colores_partidos(d))
    idx = {}
    for g in d["dignidades"]:
        dig = "Prefectura" if g["id"] == "prefectos" else "Alcaldía"
        for l in g["lugares"]:
            prov, canton = (int(x) for x in l["id"].split("-")[1:3])
            idx[(dig, prov, canton)] = l
    carreras = []
    for prov, cp, capital, cc, _ in PROVINCIAS:
        p = idx.get(("Prefectura", cp, 0))
        if p and p.get("candidatos"):
            carreras.append(carrera(p, "Prefectura", prov, capital))
        a = idx.get(("Alcaldía", cp, cc))
        if a and a.get("candidatos"):
            carreras.append(carrera(a, "Alcaldía", prov, capital))
    if not carreras:
        raise SystemExit("Feed sin datos")

    # Otras alcaldías: del feed si está; si no, del archivo extra.json que sube la Mac desde el CNE
    extra_path = BASE / "extra.json"
    extra = json.loads(extra_path.read_text()) if extra_path.exists() else {}
    otras = []
    for prov, ciudad, cc, _ in OTRAS:
        cp = next(x[1] for x in PROVINCIAS if x[0] == prov)
        l = idx.get(("Alcaldía", cp, cc))
        if l and l.get("candidatos"):
            otras.append(carrera(l, "Alcaldía", prov, ciudad, otra=True))
        elif extra.get(str(cc), {}).get("candidatos"):
            otras.append(carrera(extra[str(cc)], "Alcaldía", prov, ciudad, otra=True, fuente="CNE (consulta directa)"))

    pref = [c for c in carreras if c["dignidad"] == "Prefectura"]
    alc = [c for c in carreras if c["dignidad"] == "Alcaldía"]
    res = {"todas": resumen(carreras), "prefecturas": resumen(pref), "alcaldias": resumen(alc),
           "otras": resumen(otras) if otras else None}
    ep, eh, et = avance(pref)
    ea, ah, at = avance(alc)
    res["escrutinio"] = {"pais": ep, "pais_actas": eh, "pais_total": et,
                         "alcaldias": ea, "alcaldias_actas": ah, "alcaldias_total": at}
    carreras += otras

    cortes_path = BASE / "cortes.json"
    cortes = json.loads(cortes_path.read_text()) if cortes_path.exists() else []
    if cortes and "prefecturas" not in cortes[-1]:
        cortes = []  # historial del formato anterior (6 ciudades): se reinicia
    prev = cortes[-1]["carreras"] if cortes else {}
    cambios = []
    for c in carreras:
        antes = (prev.get(c["id"]) or {}).get("lider")
        if antes and antes != c["lider"]["candidato"]:
            cambios.append(f"{c['dignidad']} {c['territorio']}: {c['lider']['candidato'].title()} supera a {antes.title()}")

    ahora = datetime.now(ECU).strftime("%Y-%m-%dT%H:%M:%S")
    corte = {"t": ahora, "ganando": res["todas"]["ganando"], "perdiendo": res["todas"]["perdiendo"],
             "prefecturas": res["prefecturas"]["ganando"], "alcaldias": res["alcaldias"]["ganando"],
             "pct_adn": res["todas"]["pct_adn"], "cambios": cambios, "escrutado": ep,
             "actas_prom": round(sum(c["actas_pct"] for c in carreras if not c["otra"]) / (len(pref) + len(alc)), 2),
             "carreras": {c["id"]: {"actas_pct": c["actas_pct"], "lider": c["lider"]["candidato"],
                                    "lider_pct": c["lider"]["pct"], "lider_adn": c["lider"]["adn"],
                                    "adn_pct": (c["adn"] or {}).get("pct")} for c in carreras}}
    if not cortes or cortes[-1]["carreras"] != corte["carreras"]:
        cortes.append(corte)
        cortes = cortes[-MAX_CORTES:]
        cortes_path.write_text(json.dumps(cortes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    provs = [{"provincia": p, "capital": cap, "coords": ll,
              "otras": [{"ciudad": c, "coords": cl} for pp, c, _, cl in OTRAS if pp == p]} for p, _, cap, _, ll in PROVINCIAS]
    snap = {"actualizado": ahora, "feed_generado": d.get("generado"), "carreras": carreras,
            "resumen": res, "cambios": cambios}
    (BASE / "data.json").write_text(json.dumps({"snap": snap, "cortes": cortes, "provincias": provs},
                                               ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(ahora, f"ADN lidera {res['prefecturas']['ganando']}/{res['prefecturas']['total']} prefecturas y "
                 f"{res['alcaldias']['ganando']}/{res['alcaldias']['total']} alcaldías de capitales",
          "| cambios:", cambios or "ninguno")


if __name__ == "__main__":
    main()
