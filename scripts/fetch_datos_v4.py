#!/usr/bin/env python3
"""
Recolector v4 — Panel Meteorológico y Geofísico.
Incluye: Open-Meteo, MET Norway, CAMS (aire), oleaje, FIRMS, sismos USGS+EMSC+CSN/Gael,
alertas MeteoChile/SENAPRED/RedMeteo/SHOA/NOAA/EMSC/SERNAGEOMIN, RedMeteo scraping,
OSM Overpass, INIA (metadatos), Copernicus/GDACS y grilla de viento.
"""
import csv
import os, html, io, json, math, re, time, unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

BASE = Path(__file__).resolve().parent.parent
PUBLIC = BASE / "public"
DATA = PUBLIC / "data" / "panel"
ENV_FILE = BASE / ".env"
TIMEOUT = 20
REINTENTOS = 2
PAUSA = 1.0

def load_env(path):
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env

ENV = load_env(ENV_FILE)
for _k in ("FIRMS_KEY", "CONTACT_EMAIL", "DMC_TOKEN", "RNVV_API_KEY"):
    if os.environ.get(_k):
        ENV[_k] = os.environ[_k]
FIRMS_KEY = ENV.get("FIRMS_KEY", "")
DMC_TOKEN = ENV.get("DMC_TOKEN", "")
RNVV_API_KEY = ENV.get("RNVV_API_KEY", "")
CONTACT = ENV.get("CONTACT_EMAIL", "contacto@localhost")
HEADERS = {"User-Agent": f"PanelMeteoCL/2.0 ({CONTACT})"}

COMUNAS = {
    "Talca":        {"lat": -35.4264, "lon": -71.6554, "costera": False},
    "Cumpeo":       {"lat": -35.26,   "lon": -71.27,   "costera": False},
    "Río Claro":    {"lat": -35.31,   "lon": -71.28,   "costera": False},
    "Molina":       {"lat": -35.12,   "lon": -71.28,   "costera": False},
    "Curicó":       {"lat": -34.98,   "lon": -71.24,   "costera": False},
    "Constitución": {"lat": -35.33,   "lon": -72.42,   "costera": True},
    "Chillán":      {"lat": -36.61,   "lon": -72.10,   "costera": False},
    "Talcahuano":   {"lat": -36.72,   "lon": -73.12,   "costera": True},
    "Hualpén":      {"lat": -36.80,   "lon": -73.15,   "costera": True},
    "Concepción":   {"lat": -36.83,   "lon": -73.05,   "costera": True},
    "Rapa Nui":     {"lat": -27.15,   "lon": -109.43,  "costera": True},
}
BBOXS_FIRMS = [
    (-74.0, -38.0, -70.5, -34.5),
    (-110.0, -28.0, -108.5, -26.0),
]
REDMETEO = [
    {"nombre": "Hualpén — Faro Punta Hualpén", "codigo": "RMCL0139", "lat": -36.80, "lon": -73.15},
    {"nombre": "Talcahuano — Capitanía de Puerto", "codigo": "RMCL0137", "lat": -36.72, "lon": -73.12},
    {"nombre": "Lirquén — Capitanía de Puerto", "codigo": "RMCL0136", "lat": -36.73, "lon": -72.98},
    {"nombre": "Talcahuano — Faro Isla Quiriquina", "codigo": "RMCL0138", "lat": -36.62, "lon": -73.07},
]
INIA = [
    {"nombre": "Río Claro — La Reserva", "zona": "Maule (Río Claro)", "url": "https://agromet.cl"},
    {"nombre": "Santa Rita — Porvenir",  "zona": "Maule (Molina)",    "url": "https://agromet.cl"},
]
VOLCANES = [
    {"nombre": "Descabezado Grande", "lat": -35.58, "lon": -70.75},
    {"nombre": "Cerro Azul", "lat": -35.65, "lon": -70.76},
    {"nombre": "Nevados de Chillán", "lat": -36.86, "lon": -71.38},
    {"nombre": "Copahue", "lat": -37.85, "lon": -71.17},
    {"nombre": "Planchón-Peteroa", "lat": -35.24, "lon": -70.57},
]
FUENTES_ALERTA = ["meteochile", "onemi", "redmeteo", "shoa", "noaa_tsunami", "emsc", "sernageomin"]

def limpiar(texto):
    if FIRMS_KEY:
        texto = texto.replace(FIRMS_KEY, "***")
    return texto

def describir_error(e):
    return limpiar(f"{type(e).__name__}: {e}")

def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s + ".json"

def _get(url, params=None, timeout=TIMEOUT):
    for intento in range(REINTENTOS + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
        except requests.RequestException:
            if intento == REINTENTOS:
                raise
            time.sleep(2 ** (intento + 1))
            continue
        if r.status_code >= 500 and intento < REINTENTOS:
            time.sleep(2 ** (intento + 1))
            continue
        r.raise_for_status()
        return r
    raise RuntimeError("agotados los reintentos")

def get_json(url, params=None, timeout=TIMEOUT):
    return _get(url, params, timeout).json()

def limpiar_html(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()

def parse_float(s):
    try:
        return float(str(s).replace(",", "."))
    except Exception:
        return None

# ---------- CLIMA ----------
def fetch_openmeteo(lat, lon):
    return get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 10,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,uv_index,cloud_cover,snowfall,snow_depth",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
                 "precipitation_probability_max,et0_fao_evapotranspiration,uv_index_max,"
                 "sunrise,sunset,daylight_duration,sunshine_duration,"
                 "wind_speed_10m_max,wind_gusts_10m_max",
    })


def validar_openmeteo(om):
    cur, d = om.get("current"), om.get("daily")
    if not isinstance(cur, dict) or not isinstance(d, dict):
        raise ValueError("respuesta sin current/daily")
    n = len(d.get("time", []))
    if n < 7:
        raise ValueError(f"pronóstico con solo {n} días")
    for k in ("temperature_2m_max", "temperature_2m_min", "precipitation_sum",
              "et0_fao_evapotranspiration", "uv_index_max", "weather_code"):
        if k not in d or len(d[k]) != n:
            raise ValueError(f"campo {k} ausente")
    t = cur.get("temperature_2m")
    if t is None or not (-50 <= t <= 50):
        raise ValueError(f"temperatura fuera de rango: {t}")
    return om

def fetch_openmeteo_hourly(lat, lon):
    return get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 3,
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,uv_index,cloud_cover",
    })


def fetch_met(lat, lon):
    d = get_json("https://api.met.no/weatherapi/locationforecast/2.0/compact",
                 {"lat": round(lat, 4), "lon": round(lon, 4)})
    s = d["properties"]["timeseries"][0]
    det = s["data"]["instant"]["details"]
    return {"temperatura": det.get("air_temperature"), "viento_ms": det.get("wind_speed"),
            "humedad": det.get("relative_humidity"), "hora_modelo": s["time"]}

def fetch_calidad_aire(lat, lon):
    base = {"latitude": lat, "longitude": lon, "timezone": "America/Santiago"}
    try:
        return get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
            **base,
            "current": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,"
                       "ozone,aerosol_optical_depth,dust,uv_index,us_aqi,european_aqi",
        })
    except Exception:
        return get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
            **base, "current": "pm10,pm2_5,uv_index,us_aqi,european_aqi",
        })

def fetch_oleaje(lat, lon):
    base = {"latitude": lat, "longitude": lon, "timezone": "America/Santiago"}
    try:
        return get_json("https://marine-api.open-meteo.com/v1/marine", {
            **base,
            "current": "wave_height,wave_period,wave_direction,swell_wave_height,sea_surface_temperature",
        })
    except Exception:
        return get_json("https://marine-api.open-meteo.com/v1/marine", {
            **base, "current": "wave_height,wave_period",
        })

# ---------- FIRMS ----------
def confiable(c):
    c = str(c).strip().lower()
    return c in ("h", "n") or (c.isdigit() and int(c) >= 50)

def fetch_firms():
    if not FIRMS_KEY:
        raise RuntimeError("falta FIRMS_KEY en .env")
    filas, vistos, cabecera_ok = [], set(), False
    for w, s, e, n in BBOXS_FIRMS:
        url = (f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
               f"{FIRMS_KEY}/VIIRS_SNPP_NRT/{w},{s},{e},{n}/1")
        texto = _get(url).text.strip()
        if not texto:
            continue
        cab = [c.strip().lower() for c in next(csv.reader([texto.splitlines()[0]]))]
        if "latitude" not in cab or "confidence" not in cab:
            raise ValueError("FIRMS no devolvió detecciones (revisar FIRMS_KEY)")
        cabecera_ok = True
        for f in csv.DictReader(io.StringIO(texto)):
            clave = (f.get("latitude"), f.get("longitude"), f.get("acq_date"), f.get("acq_time"))
            if clave in vistos:
                continue
            vistos.add(clave)
            try:
                lat, lon = float(f.get("latitude")), float(f.get("longitude"))
            except Exception:
                continue
            bright = parse_float(f.get("bright_ti4") or f.get("brightness"))
            frp = parse_float(f.get("frp"))
            filas.append({
                "lat": lat, "lon": lon, "brightness": bright, "frp": frp,
                "confidence": f.get("confidence"), "confiable": confiable(f.get("confidence")),
                "acq_date": f.get("acq_date"), "acq_time": f.get("acq_time"),
                "satellite": f.get("satellite"),
            })
    if not cabecera_ok:
        raise ValueError("FIRMS respondió vacío en todos los sectores")
    filas.sort(key=lambda x: (x.get("acq_date") or "", x.get("acq_time") or ""), reverse=True)
    return {
        "detecciones_24h": len(filas),
        "confiables": sum(1 for f in filas if f["confiable"]),
        "focos": filas[:250],
    }

# ---------- SISMOS ----------
def ts_desde_iso(s):
    if not s:
        return 0
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0

def parse_fecha_local(s):
    if not s:
        return 0, s
    s = str(s).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=ZoneInfo("America/Santiago"))
            return dt.timestamp(), dt.isoformat()
        except Exception:
            continue
    return 0, s

def fetch_usgs():
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    d = get_json("https://earthquake.usgs.gov/fdsnws/event/1/query", {
        "format": "geojson", "starttime": start, "minmagnitude": 4.0,
        "minlatitude": -56, "maxlatitude": -17,
        "minlongitude": -112, "maxlongitude": -60,
        "orderby": "time", "limit": 200,
    })
    out = []
    for f in d.get("features", []):
        p, c = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [])
        if len(c) < 2:
            continue
        t = p.get("time")
        iso = datetime.fromtimestamp(t / 1000, tz=timezone.utc).isoformat() if t else None
        out.append({
            "mag": p.get("mag"), "place": p.get("place"), "time": iso, "ts": (t / 1000 if t else 0),
            "lat": c[1], "lon": c[0], "depth": c[2] if len(c) > 2 else None,
            "source": "USGS", "url": p.get("url"),
        })
    return out

def fetch_emsc():
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
    d = get_json("https://www.seismicportal.eu/fdsnws/event/1/query", {
        "format": "json", "starttime": start, "minmag": 4.0,
        "minlat": -56, "maxlat": -17, "minlon": -112, "maxlon": -60, "limit": 100,
    })
    feats = d.get("features") if isinstance(d, dict) else None
    out = []
    for f in feats or []:
        p = f.get("properties", {})
        g = f.get("geometry", {}).get("coordinates", [])
        if len(g) < 2:
            continue
        tm = p.get("time") or p.get("lastupdate")
        ts = ts_desde_iso(tm) if isinstance(tm, str) else 0
        out.append({
            "mag": p.get("mag"), "place": p.get("place") or p.get("flynn_region"),
            "time": tm, "ts": ts, "lat": g[1], "lon": g[0],
            "depth": g[2] if len(g) > 2 else None, "source": "EMSC",
        })
    return out

def fetch_gael():
    d = get_json("https://api.gael.cloud/general/public/sismos")
    if not isinstance(d, list):
        return []
    out = []
    for it in d:
        mag = it.get("Magnitud") or it.get("magnitud")
        place = it.get("RefGeografica") or it.get("ref") or it.get("Lugar") or ""
        fecha = it.get("Fecha") or it.get("fecha") or ""
        lat = it.get("Latitud") or it.get("lat")
        lon = it.get("Longitud") or it.get("lon")
        if lat is None or lon is None:
            coords = str(it.get("Coordenadas") or it.get("coordenadas") or "")
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)", coords)
            if m:
                lat, lon = m.group(1), m.group(2)
        try:
            lat, lon = float(lat), float(lon)
        except Exception:
            continue
        ts, iso = parse_fecha_local(fecha)
        out.append({
            "mag": parse_float(mag), "place": place, "time": iso or fecha, "ts": ts,
            "lat": lat, "lon": lon, "depth": parse_float(it.get("Profundidad")),
            "source": "CSN/Gael",
        })
    return out

def fetch_sismos():
    eventos, errores = [], []
    for nombre, fn in (("usgs", fetch_usgs), ("emsc", fetch_emsc), ("csn", fetch_gael), ("csn_xor", fetch_csn_xor)):
        try:
            eventos.extend(fn())
        except Exception as e:
            errores.append(f"{nombre}: {describir_error(e)}")
    vistos, salida = set(), []
    eventos.sort(key=lambda e: e.get("ts") or 0, reverse=True)
    for e in eventos:
        try:
            mag = round(float(e.get("mag")), 1)
            lat, lon = round(float(e["lat"]), 1), round(float(e["lon"]), 1)
        except Exception:
            continue
        hora = int((e.get("ts") or 0) // 3600)
        clave = (lat, lon, mag, hora)
        if clave in vistos:
            continue
        vistos.add(clave)
        e["mag"] = mag
        salida.append(e)
        if len(salida) >= 150:
            break
    return salida, errores

# ---------- REDMETEO / INIA / OSM ----------
def parse_redmeteo_html(raw):
    # Quitamos tags SIN meter espacios para no romper números como 20.6
    txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = re.sub(r"\s+", " ", html.unescape(txt)).strip()

    res = {}
    m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*(?:°C|ºC)", txt, re.I)
    if not m:
        m = re.search(r"Temperatura[^0-9-]*(-?\d+(?:[.,]\d+)?)", txt, re.I)
    res["temperatura"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Humedad[^0-9]*([0-9]+(?:[.,][0-9]+)?)\s*%", txt, re.I) or re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*%", txt)
    res["humedad"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Viento[^0-9]*([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["viento"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Radiaci[oó]n[^0-9]*([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["radiacion"] = parse_float(m.group(1)) if m else None

    m = re.search(r"hace\s*(\d+)\s*minutos?", txt, re.I)
    res["hace_min"] = int(m.group(1)) if m else None

    m = re.search(r"\((\d{1,2}:\d{2}\s*CLT[^)]*)\)", txt, re.I)
    res["recibido"] = m.group(1) if m else None

    res["ok"] = any(res.get(k) is not None for k in ("temperatura", "humedad", "viento", "radiacion"))
    return res


def fetch_redmeteo():
    prev = leer_previo("redmeteo.json") or {}
    prev_por_cod = {e["codigo"]: e for e in prev.get("estaciones", []) if e.get("codigo")}
    estaciones = []
    for est in REDMETEO:
        item = {**est}
        url = f"https://redmeteo.cl/compartir.php?codigo={est['codigo']}"
        item["url"] = url
        try:
            r = _get(url, timeout=15)
            item.update(parse_redmeteo_html(r.text))
        except Exception as e:
            item["ok"] = False
            item["error"] = describir_error(e)
            if est["codigo"] in prev_por_cod:
                item = {**prev_por_cod[est["codigo"]], "error": describir_error(e)}
        estaciones.append(item)
    return estaciones


def fetch_inia():
    out = []
    for est in INIA:
        item = {**est, "ok": False, "nota": "Sin API pública; revisar agromet.cl"}
        out.append(item)
    return out

def fetch_osm():
    query = """[out:json][timeout:25];
    (
      node["man_made"="monitoring_station"]["monitoring:weather"="yes"](-38.0,-74.0,-34.5,-70.5);
      node["man_made"="weather_station"](-38.0,-74.0,-34.5,-70.5);
      node["man_made"="monitoring_station"]["monitoring:weather"="yes"](-28.0,-110.0,-26.0,-108.5);
      node["man_made"="weather_station"](-28.0,-110.0,-26.0,-108.5);
    );
    out body;"""
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": query},
                      headers=HEADERS, timeout=30)
    r.raise_for_status()
    d = r.json()
    out = []
    for el in d.get("elements", []):
        if el.get("type") == "node" and el.get("lat") is not None and el.get("lon") is not None:
            tags = el.get("tags", {})
            out.append({
                "id": el.get("id"), "lat": el["lat"], "lon": el["lon"],
                "nombre": tags.get("name") or "Estación OSM",
                "operador": tags.get("operator") or tags.get("network") or "",
            })
    return out[:100]

METAR_IDS = [
    {"icao": "SCTL", "nombre": "Talca / Panguilemo", "zona": "Maule", "lat": -35.42, "lon": -71.62},
    {"icao": "SCIC", "nombre": "Curicó / General Freire", "zona": "Maule", "lat": -34.97, "lon": -71.22},
    {"icao": "SCIE", "nombre": "Concepción / Carriel Sur", "zona": "Biobío", "lat": -36.77, "lon": -73.06},
    {"icao": "SCCH", "nombre": "Chillán", "zona": "Ñuble", "lat": -36.58, "lon": -72.03},
    {"icao": "SCIP", "nombre": "Rapa Nui / Mataveri", "zona": "Valparaíso (insular)", "lat": -27.16, "lon": -109.42},
]


def fetch_metar():
    ids = ",".join(x["icao"] for x in METAR_IDS)
    d = get_json("https://aviationweather.gov/api/data/metar", {"ids": ids, "format": "json"})
    if isinstance(d, dict):
        d = d.get("data") or d.get("features") or []
    by_icao = {}
    for x in (d if isinstance(d, list) else []):
        icao = str(x.get("icaoId") or x.get("icao") or x.get("station_id") or "").upper().strip()
        if icao:
            by_icao[icao] = x
    out = []
    for est in METAR_IDS:
        x = by_icao.get(est["icao"], {})
        out.append({
            **est,
            "ok": bool(x),
            "temp": x.get("temp"),
            "dewp": x.get("dewp"),
            "wdir": x.get("wdir"),
            "wspd": x.get("wspd"),
            "altim": x.get("altim"),
            "raw": x.get("rawOb") or x.get("raw_text"),
            "reportTime": x.get("reportTime") or x.get("obsTime") or x.get("observation_time"),
        })
    return out


# ---------- ALERTAS ----------
def ventanas_region(txt, regiones):
    low = txt.lower()
    out = []
    for reg in regiones:
        for m in re.finditer(re.escape(reg.lower()), low):
            a, b = max(0, m.start() - 220), min(len(low), m.end() + 220)
            win = low[a:b]
            if any(k in win for k in ["alerta", "emergencia", "evacuaci", "incendio", "precauci", "amarilla", "naranja", "roja"]):
                if "sin alerta" not in win and "no hay alerta" not in win:
                    out.append(txt[a:b][:240])
    return list(dict.fromkeys(out))[:5]

def leer_meteochile():
    import subprocess
    urls = [
        "https://www.meteochile.gob.cl/PortalDMC-web/index.xhtml",
        "https://www.meteochile.gob.cl/PortalDMC-web/avisos.xhtml",
        "https://www.meteochile.gob.cl",
    ]
    headers_nav = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    }
    for url in urls:
        try:
            r = requests.get(url, headers=headers_nav, timeout=10)
            if r.status_code in (403, 405, 429):
                out = subprocess.run(
                    ["curl", "-sL", "--max-time", "12", "-A", headers_nav["User-Agent"], url],
                    capture_output=True, text=True
                )
                if out.returncode != 0 or not out.stdout.strip():
                    continue
                txt = limpiar_html(out.stdout)
            else:
                r.raise_for_status()
                txt = limpiar_html(r.text)
            al = ventanas_region(txt, ["Maule", "Biobío", "Biobio", "Valparaíso", "Valparaiso", "Rapa Nui"])
            if al:
                return {"estado": "con_alerta", "alertas": al, "info": "Lectura del sitio público de MeteoChile"}
            return {"estado": "sin_alerta", "alertas": [], "info": "MeteoChile consultado; sin avisos explícitos para las zonas"}
        except Exception:
            continue
    return {"estado": "sin_datos", "alertas": [], "info": "MeteoChile no respondió desde este entorno (timeout/bloqueo). Revisar enlace oficial."}


def leer_senapred():
    regiones = ["Maule", "Biobío", "Biobio", "Valparaíso", "Valparaiso", "Rapa Nui"]
    try:
        d = get_json("https://sig.senapred.cl/arcgis/rest/services/Visor_Senapred/Alertas/MapServer/0/query",
                     {"where": "1=1", "outFields": "*", "returnGeometry": "false", "f": "json", "resultRecordCount": "50"}, timeout=15)
        feats = d.get("features", [])
        al = []
        for ft in feats:
            blob = " ".join(str(v) for v in (ft.get("attributes") or {}).values() if v is not None)
            if any(reg.lower() in blob.lower() for reg in regiones) and any(k in blob.lower() for k in ["alerta", "emergencia", "incendio"]):
                al.append(blob[:240])
        if feats:
            return {"estado": "con_alerta" if al else "sin_alerta", "alertas": al[:5],
                    "info": f"{len(feats)} eventos en ArcGIS SENAPRED"}
    except Exception:
        pass
    err = None
    for url in ["https://www.senapred.cl/alertas/", "https://www.senapred.cl/"]:
        try:
            r = _get(url, timeout=15)
            txt = limpiar_html(r.text)
            al = ventanas_region(txt, regiones)
            if al:
                return {"estado": "con_alerta", "alertas": al, "info": "Lectura del sitio público de SENAPRED"}
            return {"estado": "sin_alerta", "alertas": [], "info": "SENAPRED consultado; sin alertas detectadas para las zonas"}
        except Exception as e:
            err = e
    raise RuntimeError(describir_error(err))

def leer_shoa():
    import subprocess
    urls = [
        "https://snamchile.cl/",
        "https://www.shoa.cl/php/tsunami.php",
        "https://www.shoa.cl/alerta-de-tsunami",
        "https://www.shoa.cl/",
    ]
    headers_nav = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    }
    for url in urls:
        try:
            out = subprocess.run(
                ["curl", "-sL", "--max-time", "12", "-A", headers_nav["User-Agent"], url],
                capture_output=True, text=True
            )
            if out.returncode == 0 and out.stdout.strip():
                txt = limpiar_html(out.stdout)
                low = txt.lower()
                if "no hay alerta" in low or "sin alerta" in low or "normalidad" in low:
                    return {"estado": "sin_alerta", "alertas": [], "info": "SHOA/SNAM: sin alerta de tsunami detectada"}
                if "alerta de tsunami" in low or "amenaza de tsunami" in low or "evacuación" in low or "evacuacion" in low:
                    return {"estado": "con_alerta", "alertas": ["Posible alerta de tsunami: revisar boletín SHOA/SNAM"], "info": "SHOA/SNAM consultado"}
                return {"estado": "sin_alerta", "alertas": [], "info": "SHOA/SNAM consultado; sin alerta vigente detectada"}
        except Exception:
            continue
    return {"estado": "sin_datos", "alertas": [], "info": "SHOA/SNAM bloqueó la lectura automática desde la nube (405/WAF). Revisar enlace oficial."}


def leer_noaa_tsunami():
    feeds = ["https://www.tsunami.gov/events/xml/PAAQAtom.xml", "https://www.tsunami.gov/events/xml/PHEBAtom.xml"]
    entradas, err = [], None
    for url in feeds:
        try:
            r = _get(url, timeout=15)
            root = ET.fromstring(r.text)
            ns = {"a": "http://www.w3.org/2005/Atom"}
            for e in root.findall("a:entry", ns) or root.findall("entry"):
                def ft(tag):
                    el = e.find(f"a:{tag}", ns) if ns else None
                    return (el.text if el is not None and el.text else (e.findtext(tag) or "")).strip()
                entradas.append({"title": ft("title"), "summary": ft("summary"), "updated": ft("updated")})
        except Exception as e:
            err = e
    if not entradas and err:
        raise RuntimeError(describir_error(err))
    activas = []
    for ent in entradas:
        blob = (ent["title"] + " " + ent["summary"]).lower()
        if any(k in blob for k in ["tsunami warning", "tsunami watch", "tsunami advisory"]) and "chile" in blob:
            activas.append(ent["title"][:160])
    if activas:
        return {"estado": "con_alerta", "alertas": activas[:3], "info": "Boletines PTWC/NTWC con mención a Chile"}
    ultimo = entradas[0]["title"][:120] if entradas else "sin boletines recientes"
    return {"estado": "sin_alerta", "alertas": [], "info": f"Sin alerta para Chile en PTWC/NTWC; último: {ultimo}"}

def leer_emsc():
    eventos = fetch_emsc()
    if not eventos:
        return {"estado": "sin_alerta", "alertas": [], "info": "EMSC sin sismos M4+ recientes en la región"}
    eventos.sort(key=lambda e: e.get("ts") or 0, reverse=True)
    top = eventos[:3]
    info = "; ".join(f"M{e['mag']} {e['place']}" for e in top)
    return {"estado": "sin_alerta", "alertas": [], "info": f"Últimos EMSC: {info}"}

def leer_sernageomin():
    import re
    url = "https://www.sernageomin.cl/alertas-volcanicas/"
    headers_nav = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
    }
    r = requests.get(url, headers=headers_nav, timeout=15)
    r.raise_for_status()
    txt = limpiar_html(r.text)
    low = txt.lower()

    # Detectar Nevados de Chillán (CVNCh) que es el volcán activo de la zona Maule/Biobío/Ñuble
    alertas = []
    if "nevados de chillán" in low or "cvnch" in low:
        # Buscar si hay alerta técnica vigente (amarilla, naranja, roja, o EAV >= 2)
        ventana = ""
        m = re.search(r"nevados de chillán", low)
        if m:
            ventana = low[max(0, m.start()-400): m.end()+400]

        if any(k in ventana for k in ["alerta técnica amarilla", "alerta amarilla", "amarilla vigente"]):
            alertas.append("Nevados de Chillán: Alerta Técnica Amarilla")
        elif any(k in ventana for k in ["alerta técnica naranja", "alerta naranja"]):
            alertas.append("Nevados de Chillán: Alerta Técnica Naranja")
        elif any(k in ventana for k in ["alerta técnica roja", "alerta roja"]):
            alertas.append("Nevados de Chillán: Alerta Técnica Roja")
        elif "eav 3" in ventana or "eav 4" in ventana or "eav 5" in ventana:
            alertas.append("Nevados de Chillán: EAV 3-5 (erupción activa)")

    # Otros volcanes de la zona: Descabezado Grande / Cerro Azul (Maule)
    for nombre, clave in [("Descabezado Grande", "descabezado grande"), ("Cerro Azul", "cerro azul")]:
        if clave in low:
            m = re.search(clave, low)
            ventana = low[max(0, m.start()-300): m.end()+300]
            if any(k in ventana for k in ["alerta técnica amarilla", "alerta amarilla"]):
                alertas.append(f"{nombre}: Alerta Técnica Amarilla")
            elif any(k in ventana for k in ["alerta técnica naranja", "alerta naranja"]):
                alertas.append(f"{nombre}: Alerta Técnica Naranja")
            elif any(k in ventana for k in ["alerta técnica roja", "alerta roja"]):
                alertas.append(f"{nombre}: Alerta Técnica Roja")

    if alertas:
        return {"estado": "con_alerta", "alertas": list(dict.fromkeys(alertas))[:5],
                "info": "Lectura de SERNAGEOMIN/OVDAS (alertas vigentes)"}

    # Si no se detectó alerta explícita, informar que el volcán de la zona está en nivel base
    return {"estado": "sin_alerta", "alertas": [],
            "info": "SERNAGEOMIN consultado; Nevados de Chillán sin alerta técnica vigente (nivel base)"}


def leer_redmeteo_alert():
    d = leer_previo("redmeteo.json") or {}
    ests = d.get("estaciones", [])
    ok = [e for e in ests if e.get("ok")]
    if not ests:
        raise RuntimeError("sin datos de RedMeteo")
    info = f"{len(ok)}/{len(ests)} estaciones con datos"
    if ok and ok[0].get("temperatura") is not None:
        info += f"; {ok[0]['nombre']}: {ok[0]['temperatura']}°C"
    return {"estado": "sin_alerta", "alertas": [], "info": info}

LECTORES_ALERTA = {
    "meteochile": leer_meteochile,
    "onemi": leer_senapred,
    "redmeteo": leer_redmeteo_alert,
    "shoa": leer_shoa,
    "noaa_tsunami": leer_noaa_tsunami,
    "emsc": leer_emsc,
    "sernageomin": leer_sernageomin,
}

# ---------- COPERNICUS / GDACS / VIENTO ----------
def fetch_gdacs():
    r = _get("https://www.gdacs.org/xml/rss.xml", timeout=20)
    root = ET.fromstring(r.text)
    out = []
    for it in root.findall(".//item"):
        title = (it.findtext("title") or "").strip()
        desc = limpiar_html(it.findtext("description") or "")
        pub = (it.findtext("pubDate") or "").strip()
        link = (it.findtext("link") or "").strip()
        blob = (title + " " + desc).lower()
        if "chile" in blob or "rapa nui" in blob or "easter island" in blob:
            out.append({"titulo": title[:180], "descripcion": desc[:260], "fecha": pub, "link": link})
    return out[:20]

def fetch_ems():
    out = []
    try:
        r = _get("https://emergency.copernicus.eu/mapping/list-of-activations", timeout=20)
        txt = limpiar_html(r.text)
        for m in re.finditer(r"Chile", txt, re.I):
            frag = txt[max(0, m.start() - 160): m.end() + 160]
            out.append({"titulo": frag[:240]})
            if len(out) >= 10:
                break
    except Exception:
        pass
    return out

def fetch_viento_grid():
    coords = []
    for i in range(8):
        lat = round(-38.0 + i * 0.5, 2)
        for j in range(9):
            lon = round(-74.0 + j * 0.5, 2)
            coords.append((lat, lon))
    for i in range(5):
        lat = round(-28.0 + i * 0.5, 2)
        for j in range(4):
            lon = round(-110.0 + j * 0.5, 2)
            coords.append((lat, lon))
    puntos = []
    for start in range(0, len(coords), 25):
        chunk = coords[start:start + 25]
        try:
            d = get_json("https://api.open-meteo.com/v1/forecast", {
                "latitude": ",".join(str(c[0]) for c in chunk),
                "longitude": ",".join(str(c[1]) for c in chunk),
                "current": "wind_speed_10m,wind_direction_10m",
                "timezone": "America/Santiago",
            })
            items = d if isinstance(d, list) else [d]
            for c, it in zip(chunk, items):
                cur = it.get("current") or {}
                if cur.get("wind_speed_10m") is not None:
                    puntos.append({
                        "lat": c[0], "lon": c[1],
                        "velocidad": cur.get("wind_speed_10m"),
                        "direccion": cur.get("wind_direction_10m"),
                    })
        except Exception:
            continue
    return puntos

# ---------- INDICADORES Y GUARDADO ----------
def indicadores(om):
    d, cur = om["daily"], om["current"]
    heladas = sum(1 for t in d["temperature_2m_min"][:3] if t is not None and t < 2)
    et0 = d["et0_fao_evapotranspiration"][:7]
    lluvia = d["precipitation_sum"][:7]
    incompleto = any(x is None for x in et0 + lluvia)
    et0_t = None if any(x is None for x in et0) else round(sum(et0), 1)
    lluvia_t = None if any(x is None for x in lluvia) else round(sum(lluvia), 1)
    balance = None if incompleto else round(lluvia_t - et0_t, 1)
    riesgo = (cur["temperature_2m"] >= 28 and cur["relative_humidity_2m"] <= 25
              and cur["wind_speed_10m"] >= 20)
    uv_actual = None
    uv_hora_max = None
    hourly = om.get("hourly") or {}
    htimes = hourly.get("time") or []
    huv = hourly.get("uv_index") or []
    if htimes and huv:
        ahora_local = datetime.now(ZoneInfo("America/Santiago")).strftime("%Y-%m-%dT%H:00")
        try:
            idx = htimes.index(ahora_local)
        except ValueError:
            idx = next((i for i, tm in enumerate(htimes) if tm >= ahora_local), 0)
        if idx < len(huv):
            uv_actual = huv[idx]
        hoy = ahora_local[:10]
        today_pairs = [(tm, v) for tm, v in zip(htimes, huv) if tm.startswith(hoy) and v is not None]
        if today_pairs:
            tmax, _ = max(today_pairs, key=lambda x: x[1])
            uv_hora_max = tmax[11:16]

    return {
        "uv_actual": uv_actual,
        "uv_hora_max": uv_hora_max,
        "noches_con_helada_3d": heladas,
        "evapotranspiracion_7d_mm": et0_t,
        "lluvia_pronostico_7d_mm": lluvia_t,
        "balance_hidrico_7d_mm": balance,
        "dato_incompleto": incompleto,
        "uv_maximo_hoy": d["uv_index_max"][0],
        "riesgo_incendio_simple": riesgo,
    }

def guardar(nombre, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / (nombre + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DATA / nombre)

def leer_previo(nombre):
    p = DATA / nombre
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None

def obtener(clave, fn, previo, estado, etiqueta, avisos):
    try:
        valor = fn()
        estado["fuentes"][etiqueta] = "ok"
        return valor
    except Exception as e:
        estado["fuentes"][etiqueta] = "error: " + describir_error(e)
        if previo and previo.get(clave) is not None:
            avisos.append(clave)
            return previo[clave]
        return None

def construir_alertas(ahora, estado):
    fuentes = {}
    for fid in FUENTES_ALERTA:
        lector = LECTORES_ALERTA.get(fid)
        if lector is None:
            fuentes[fid] = {"estado": "sin_datos", "alertas": [], "info": "Sin lector"}
            continue
        try:
            res = lector()
            est = res.get("estado", "sin_datos")
            if est not in ("sin_datos", "sin_alerta", "con_alerta"):
                raise ValueError(f"estado desconocido: {est}")
            fuentes[fid] = {"estado": est, "alertas": res.get("alertas", []), "info": res.get("info", "")}
            estado["fuentes"][f"alerta/{fid}"] = "ok"
        except Exception as e:
            err = describir_error(e)
            fuentes[fid] = {"estado": "sin_datos", "alertas": [], "info": "Lectura automática falló: " + err[:140]}
            estado["fuentes"][f"alerta/{fid}"] = "error: " + err
    return {"actualizado": ahora, "fuentes": fuentes}

def fetch_conaf():
    base = "https://esri.ciren.cl/server/rest/services/IDEMINAGRI/INCENDIOS/MapServer"
    eventos = []
    vistos = set()
    for layer in ("0", "1"):
        try:
            url = f"{base}/{layer}/query"
            r = _get(url, params={"where": "1=1", "outFields": "*", "returnGeometry": "false", "f": "json"}, timeout=15)
            d = r.json()
            for ft in d.get("features", []):
                a = ft.get("attributes") or {}
                nombre = a.get("NOMBRE") or a.get("nombre") or a.get("NOM_INC") or "Incendio"
                comuna = a.get("COMUNA") or a.get("comuna") or ""
                region = a.get("REGION") or a.get("region") or ""
                sup = a.get("SUPERFICIE") or a.get("superficie") or a.get("SUP_HA") or a.get("sup_ha")
                lat = a.get("LATITUD") or a.get("latitud") or a.get("LAT") or a.get("lat")
                lon = a.get("LONGITUD") or a.get("longitud") or a.get("LON") or a.get("lon")
                clave = (str(nombre), str(comuna), str(region), str(sup))
                if clave in vistos:
                    continue
                vistos.add(clave)
                eventos.append({
                    "nombre": str(nombre),
                    "comuna": str(comuna),
                    "region": str(region),
                    "superficie_ha": parse_float(sup),
                    "lat": parse_float(lat),
                    "lon": parse_float(lon),
                    "capa": layer,
                })
        except Exception:
            continue
    return eventos[:200]


MAR_FOCOS = [
    {"id": "maule", "nombre": "Maule / Constitución", "lat": -35.33, "lon": -72.42, "ww3_lat": -35.0, "ww3_lon": -72.5},
    {"id": "biobio", "nombre": "Biobío / Concepción", "lat": -36.80, "lon": -73.10, "ww3_lat": -36.5, "ww3_lon": -73.5},
    {"id": "rapa", "nombre": "Rapa Nui", "lat": -27.15, "lon": -109.43, "ww3_lat": -27.0, "ww3_lon": -109.5},
]


def _fetch_marine_openmeteo(lat, lon):
    sets = [
        "wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_direction,swell_wave_period,wind_wave_height,wind_wave_direction,wind_wave_period,sea_surface_temperature,ocean_current_velocity,ocean_current_direction,sea_level_height_msl",
        "wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_direction,swell_wave_period,wind_wave_height,sea_surface_temperature",
        "wave_height,wave_direction,wave_period,swell_wave_height,sea_surface_temperature",
    ]
    last_err = None
    for vars_ in sets:
        try:
            return get_json("https://marine-api.open-meteo.com/v1/marine", {
                "latitude": lat, "longitude": lon,
                "timezone": "America/Santiago", "forecast_days": 3,
                "hourly": vars_, "current": vars_,
            }, timeout=25)
        except Exception as e:
            last_err = e
    raise RuntimeError(describir_error(last_err))


def _fetch_ww3(lat, lon):
    base = "https://pae-paha.pacioos.hawaii.edu/erddap/griddap/ww3_global.json"
    lon360 = lon % 360.0
    now = datetime.now(timezone.utc)
    start = (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = (now + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    vars_ = "Thgt,Tper,Tdir,shgt,sper,sdir,whgt,wper,wdir"
    queries = [
        f"{vars_}[({start}):1:({end})][(0.0)][({lat:.1f})][({lon360:.1f})]",
        f"{vars_}[({start}):1:({end})][({lat:.1f})][({lon360:.1f})]",
    ]
    last_err = None
    for q in queries:
        try:
            d = get_json(f"{base}?{q}", timeout=30)
            table = d.get("table") or {}
            rows = table.get("rows") or []
            cols = [c.lower() for c in (table.get("columnNames") or [])]
            if not rows:
                raise ValueError("WW3 sin filas")
            data = dict(zip(cols, rows[-1]))
            return {
                "ok": True,
                "h_sig": data.get("thgt"),
                "periodo_pico": data.get("tper"),
                "direccion_pico": data.get("tdir"),
                "swell_h": data.get("shgt"),
                "swell_periodo": data.get("sper"),
                "swell_direccion": data.get("sdir"),
                "wind_h": data.get("whgt"),
                "wind_periodo": data.get("wper"),
                "wind_direccion": data.get("wdir"),
                "tiempo": data.get("time"),
                "punto": {"lat": lat, "lon": lon},
            }
        except Exception as e:
            last_err = e
    return {"ok": False, "error": describir_error(last_err)}


def fetch_mar():
    out = []
    for f in MAR_FOCOS:
        item = {**f}
        try:
            item["openmeteo"] = _fetch_marine_openmeteo(f["lat"], f["lon"])
            item["openmeteo_ok"] = True
        except Exception as e:
            item["openmeteo"] = None
            item["openmeteo_ok"] = False
            item["openmeteo_error"] = describir_error(e)
        item["ww3"] = _fetch_ww3(f["ww3_lat"], f["ww3_lon"])
        out.append(item)
    return out


def _enso_categoria(anom):
    if anom is None:
        return "desconocido"
    if anom >= 2.0:
        return "El Niño muy fuerte"
    if anom >= 1.5:
        return "El Niño fuerte"
    if anom >= 1.0:
        return "El Niño moderado"
    if anom >= 0.5:
        return "El Niño débil"
    if anom <= -2.0:
        return "La Niña muy fuerte"
    if anom <= -1.5:
        return "La Niña fuerte"
    if anom <= -1.0:
        return "La Niña moderada"
    if anom <= -0.5:
        return "La Niña débil"
    return "Neutral"


def fetch_enso():
    out = {"actualizado": datetime.now().astimezone().isoformat(timespec="seconds")}
    # ONI histórico
    oni_rows = []
    try:
        r = _get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt", timeout=20)
        toks = r.text.split()
        for i in range(0, len(toks) - 3, 4):
            seas, yr, total, anom = toks[i], toks[i + 1], toks[i + 2], toks[i + 3]
            if seas in ("DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"):
                try:
                    oni_rows.append({"season": seas, "year": int(yr), "anom": float(anom)})
                except Exception:
                    pass
    except Exception as e:
        out["error_oni"] = describir_error(e)
    if oni_rows:
        out["oni_actual"] = oni_rows[-1]["anom"]
        out["oni_trimestre"] = f'{oni_rows[-1]["season"]} {oni_rows[-1]["year"]}'
        out["oni_categoria"] = _enso_categoria(out["oni_actual"])
        out["historial_oni"] = oni_rows[-36:]
    # CPC diagnóstico
    try:
        r = _get("https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc_Sp.shtml", timeout=20)
        txt = limpiar_html(r.text)
        m = re.search(r"(\d{1,2}\s+de\s+\w+\s+de\s+\d{4})", txt)
        out["cpc_fecha"] = m.group(1) if m else None
        low = txt.lower()
        if "advertencia de el niño" in low or "el niño advisory" in low:
            out["cpc_status"] = "El Niño Advisory (Advertencia de El Niño)"
        elif "advertencia de la niña" in low or "la niña advisory" in low:
            out["cpc_status"] = "La Niña Advisory (Advertencia de La Niña)"
        elif "vigilancia de el niño" in low:
            out["cpc_status"] = "El Niño Watch (Vigilancia de El Niño)"
        elif "vigilancia de la niña" in low:
            out["cpc_status"] = "La Niña Watch (Vigilancia de La Niña)"
        else:
            out["cpc_status"] = "Neutral / sin advertencia"
        m3 = re.search(r"Niño-3\s+y\s+Niño-1\+2[^+\-]*([+-]?\d+[.,]\d+)\s*°C\s*y\s*([+-]?\d+[.,]\d+)\s*°C", txt, re.I)
        if m3:
            out["nino3"] = parse_float(m3.group(1))
            out["nino12"] = parse_float(m3.group(2))
        m34 = re.search(r"Niño-3\.4[^+\-]*([+-]?\d+[.,]\d+)\s*°C", txt, re.I)
        if m34:
            out["nino34"] = parse_float(m34.group(1))
        m4 = re.search(r"Niño-4[^+\-]*([+-]?\d+[.,]\d+)\s*°C", txt, re.I)
        if m4:
            out["nino4"] = parse_float(m4.group(1))
        mp = re.search(r"(?:probabilidad[^.]{0,80}?|mayor al)\s*(\d+)\s*%", txt, re.I)
        if mp:
            out["probabilidad_el_nino"] = int(mp.group(1))
        ms = re.search(r"Sinopsis:\s*(.*?)(?:Durante|Los índices|El índice|$)", txt, re.S)
        if ms:
            out["synopsis"] = re.sub(r"\s+", " ", ms.group(1)).strip()[:600]
    except Exception as e:
        out["error_cpc"] = describir_error(e)
    # DMC
    dmc_url = "https://climatologia.meteochile.gob.cl/publicaciones/boletinTendenciasClimaticas/boletinTendenciasClimaticas-202611.pdf"
    try:
        r = _get("https://climatologia.meteochile.gob.cl/", timeout=15)
        m = re.search(r"boletinTendenciasClimaticas-(\d{6})\.pdf", r.text)
        if m:
            dmc_url = f"https://climatologia.meteochile.gob.cl/publicaciones/boletinTendenciasClimaticas/boletinTendenciasClimaticas-{m.group(1)}.pdf"
    except Exception:
        pass
    out["dmc_link"] = dmc_url
    if out.get("nino34") is None:
        out["nino34"] = out.get("oni_actual")
    if out.get("cpc_status") is None:
        out["cpc_status"] = out.get("oni_categoria", "—")
    return out



def fetch_ecmwf(lat, lon):
    d = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 3,
        "models": "ecmwf_ifs04",
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
    })
    cur = d.get("current") or {}
    return {
        "temperatura": cur.get("temperature_2m"),
        "humedad": cur.get("relative_humidity_2m"),
        "viento_kmh": cur.get("wind_speed_10m"),
        "viento_dir": cur.get("wind_direction_10m"),
        "hora_modelo": d.get("current_units", {}).get("time") or None,
    }


def fetch_mareas():
    import json as _json
    r = _get("https://raw.githubusercontent.com/dbarrientosbarria-cmyk/mareas-pwa/main/data.js", timeout=25)
    txt = r.text.strip()
    if txt.startswith("const TIDE_DB="):
        txt = txt[len("const TIDE_DB="):]
    txt = txt.rstrip(";").strip()
    db = _json.loads(txt)
    tides = db.get("tides") or {}
    puertos = [
        ("CONSTITUCION", "Constitución"),
        ("TALCAHUANO", "Talcahuano"),
        ("HANGA PIKO", "Rapa Nui / Hanga Piko"),
    ]
    hoy = datetime.now(ZoneInfo("America/Santiago"))
    fechas = [(hoy + timedelta(days=i)).strftime("%m-%d") for i in range(3)]
    salida = []
    for pid, nombre in puertos:
        bloque = tides.get(pid) or {}
        mareas = []
        for f in fechas:
            lista = bloque.get(f) or []
            for idx, par in enumerate(lista):
                if not isinstance(par, (list, tuple)) or len(par) < 2:
                    continue
                minutos, altura = par[0], par[1]
                hh = int(minutos) // 60
                mm = int(minutos) % 60
                # P/B: comparar con el siguiente punto (si baja => pleamar; si sube => bajamar)
                if idx < len(lista) - 1:
                    sig = lista[idx + 1][1]
                    tipo = "P" if altura >= sig else "B"
                else:
                    ant = lista[idx - 1][1] if idx > 0 else altura
                    tipo = "P" if altura >= ant else "B"
                mareas.append({
                    "fecha": f"2026-{f}",
                    "hora": f"{hh:02d}:{mm:02d}",
                    "altura": round(float(altura), 2),
                    "tipo": tipo,
                })
        salida.append({"id": pid, "nombre": nombre, "mareas": mareas})
    return salida


def fetch_armada():
    url = "https://meteoarmada.directemar.cl/meteo/site/edic/base/port/inicio_liviana.html"
    r = _get(url, timeout=20)
    txt = limpiar_html(r.text)
    avisos = []
    for m in re.finditer(r'(Aviso[^.]{0,120}marejadas[^.]{0,200})', txt, re.I):
        avisos.append({"centro": "Armada de Chile", "texto": m.group(1).strip()[:300], "url": url})
    if not avisos:
        avisos.append({"centro": "Armada de Chile", "texto": "Sin aviso de marejadas destacado en la versión liviana.", "url": url})
    return avisos[:6]


def fetch_montana():
    puntos = [
        {"nombre": "Nevados de Chillán", "lat": -36.86, "lon": -71.38, "elev": 2500},
        {"nombre": "Descabezado Grande", "lat": -35.58, "lon": -70.75, "elev": 3000},
        {"nombre": "Cerro Azul", "lat": -35.65, "lon": -70.76, "elev": 3000},
        {"nombre": "Copahue", "lat": -37.85, "lon": -71.17, "elev": 2500},
        {"nombre": "Planchón-Peteroa", "lat": -35.24, "lon": -70.57, "elev": 3000},
    ]
    salida = []
    for p in puntos:
        try:
            d = get_json("https://api.open-meteo.com/v1/forecast", {
                "latitude": p["lat"], "longitude": p["lon"],
                "elevation": p["elev"],
                "timezone": "America/Santiago", "forecast_days": 3,
                "hourly": "temperature_2m,snowfall,snow_depth,freezing_level_height,wind_speed_10m,wind_gusts_10m",
            })
            h = d.get("hourly") or {}
            temps = h.get("temperature_2m") or []
            snow = h.get("snowfall") or []
            sd = h.get("snow_depth") or []
            fz = h.get("freezing_level_height") or []
            wg = h.get("wind_gusts_10m") or []
            ws = h.get("wind_speed_10m") or []
            # últimas 24 horas aprox
            n = len(snow)
            reciente = sum(x for x in snow[-24:] if x is not None)
            vmax = max([x for x in wg[-24:] if x is not None] or [0])
            tmean = sum(x for x in temps[-24:] if x is not None) / max(1, len([x for x in temps[-24:] if x is not None]))
            sd_ult = next((x for x in reversed(sd) if x is not None), None)
            fz_ult = next((x for x in reversed(fz) if x is not None), None)
            if reciente >= 20 and vmax >= 50:
                peligro = "Alto"
            elif reciente >= 10 or vmax >= 40:
                peligro = "Moderado"
            else:
                peligro = "Bajo"
            salida.append({
                "nombre": p["nombre"], "lat": p["lat"], "lon": p["lon"], "elev": p["elev"],
                "nieve_24h": round(reciente, 1),
                "viento_max": round(vmax, 1),
                "temp_media": round(tmean, 1),
                "snow_depth": sd_ult,
                "isoterma": fz_ult,
                "peligro": peligro,
            })
        except Exception as e:
            salida.append({"nombre": p["nombre"], "error": describir_error(e)})
    return salida


def fetch_agro(lat, lon, nombre, archivo_slug):
    hoy = datetime.now(ZoneInfo("America/Santiago")).date()
    hoy_str = hoy.isoformat()
    d_fc = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 1,
        "hourly": "temperature_2m,relative_humidity_2m,soil_temperature_0cm,soil_temperature_6cm,soil_moisture_3_to_9cm,soil_moisture_9_to_27cm",
    })
    h_fc = d_fc.get("hourly") or {}
    times_fc = h_fc.get("time") or []
    ahora_h = datetime.now(ZoneInfo("America/Santiago")).strftime("%Y-%m-%dT%H:00")
    idx = times_fc.index(ahora_h) if ahora_h in times_fc else 0
    def val_h(k):
        arr = h_fc.get(k) or []
        return arr[idx] if idx < len(arr) else None
    temp_act = val_h("temperature_2m")
    hr_act = val_h("relative_humidity_2m")
    vpd = None
    if temp_act is not None and hr_act is not None:
        es = 0.6108 * math.exp(17.27 * temp_act / (temp_act + 237.3))
        vpd = round(es * (1 - hr_act / 100), 2)
    d_rec = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "past_days": 7, "forecast_days": 3,
        "hourly": "temperature_2m",
    })
    temps = (d_rec.get("hourly") or {}).get("temperature_2m") or []
    frio_7d = sum(1 for x in temps if x is not None and x < 7.0)
    bajo_cero_7d = sum(1 for x in temps if x is not None and x < 0.0)
    cache = leer_previo("agro_cache.json") or {}
    if cache.get("fecha") != hoy_str:
        cache = {"fecha": hoy_str, "por_comuna": {}}
    por_comuna = cache.setdefault("por_comuna", {})
    estacional = por_comuna.get(archivo_slug) or {}
    if not estacional:
        start_year = hoy.year if hoy.month >= 5 else hoy.year - 1
        start_date = f"{start_year}-05-01"
        end_date = (hoy - timedelta(days=1)).isoformat()
        estacional = {"horas_frio_temporada": None, "horas_bajo_cero_temporada": None, "gdd_temporada": None, "gdd_7d": None}
        if start_date <= end_date:
            try:
                d_ar = get_json("https://archive-api.open-meteo.com/v1/archive", {
                    "latitude": lat, "longitude": lon, "timezone": "America/Santiago",
                    "start_date": start_date, "end_date": end_date,
                    "hourly": "temperature_2m",
                    "daily": "temperature_2m_max,temperature_2m_min",
                }, timeout=25)
                t_ar = (d_ar.get("hourly") or {}).get("temperature_2m") or []
                if t_ar:
                    estacional["horas_frio_temporada"] = sum(1 for x in t_ar if x is not None and x < 7.0)
                    estacional["horas_bajo_cero_temporada"] = sum(1 for x in t_ar if x is not None and x < 0.0)
                dd = d_ar.get("daily") or {}
                fechas = dd.get("time") or []
                tmax = dd.get("temperature_2m_max") or []
                tmin = dd.get("temperature_2m_min") or []
                gdd_year = hoy.year if hoy.month >= 9 else hoy.year - 1
                gdd_start = f"{gdd_year}-09-01"
                gdd_total = 0.0
                gdd_7 = 0.0
                fecha_7 = (hoy - timedelta(days=7)).isoformat()
                for f, tx, tn in zip(fechas, tmax, tmin):
                    if tx is None or tn is None:
                        continue
                    gdd_dia = max(0.0, (tx + tn) / 2 - 10)
                    if f >= gdd_start:
                        gdd_total += gdd_dia
                    if f >= fecha_7:
                        gdd_7 += gdd_dia
                estacional["gdd_temporada"] = round(gdd_total, 1)
                estacional["gdd_7d"] = round(gdd_7, 1)
            except Exception:
                pass
        por_comuna[archivo_slug] = estacional
        guardar("agro_cache.json", cache)
    return {
        "temp_actual": temp_act, "hr_actual": hr_act, "vpd_kpa": vpd,
        "suelo_temp_0cm": val_h("soil_temperature_0cm"),
        "suelo_temp_6cm": val_h("soil_temperature_6cm"),
        "suelo_humedad_3_9cm": val_h("soil_moisture_3_to_9cm"),
        "suelo_humedad_9_27cm": val_h("soil_moisture_9_to_27cm"),
        "horas_frio_7d": frio_7d, "horas_bajo_cero_7d": bajo_cero_7d,
        "horas_frio_temporada": estacional.get("horas_frio_temporada"),
        "horas_bajo_cero_temporada": estacional.get("horas_bajo_cero_temporada"),
        "gdd_temporada": estacional.get("gdd_temporada"),
        "gdd_7d": estacional.get("gdd_7d"),
    }


def fetch_dmc_rss():
    import xml.etree.ElementTree as ET
    r = _get("https://archivos.meteochile.gob.cl/portaldmc/rss/rss.php", timeout=20)
    root = ET.fromstring(r.text)
    avisos = []
    for item in root.findall(".//item"):
        titulo = (item.findtext("title") or "").strip()
        desc = limpiar_html(item.findtext("description") or "")
        fecha = (item.findtext("pubDate") or "").strip()
        link = (item.findtext("link") or "").strip()
        blob = (titulo + " " + desc).lower()
        if any(k in blob for k in ("maule", "ñuble", "nuble", "biobío", "biobio", "valparaíso", "valparaiso", "rapa nui")):
            avisos.append({"titulo": titulo[:180], "descripcion": desc[:300], "fecha": fecha, "link": link})
    return avisos[:10]


def fetch_csn_xor():
    d = get_json("https://api.xor.cl/sismo/recent", timeout=20)
    out = []
    for ev in d.get("events", []):
        mag = (ev.get("magnitude") or {}).get("value")
        fecha = ev.get("local_date") or ev.get("utc_date")
        ts = ts_desde_iso(fecha.replace(" ", "T")) if fecha else 0
        out.append({
            "mag": mag,
            "place": ev.get("geo_reference") or "Chile",
            "time": fecha,
            "ts": ts,
            "lat": ev.get("latitude"),
            "lon": ev.get("longitude"),
            "depth": ev.get("depth"),
            "source": "CSN",
        })
    return out


def main():
    ahora = datetime.now().astimezone().isoformat(timespec="seconds")
    estado = {"actualizado": ahora, "fuentes": {}}

    # RedMeteo global
    try:
        rm = fetch_redmeteo()
        guardar("redmeteo.json", {"actualizado": ahora, "estaciones": rm})
        estado["fuentes"]["redmeteo"] = "ok"
    except Exception as e:
        estado["fuentes"]["redmeteo"] = "error: " + describir_error(e)
        if not (DATA / "redmeteo.json").exists():
            guardar("redmeteo.json", {"actualizado": None, "estaciones": []})


    # FIRMS
    prev_f = leer_previo("firms.json")
    try:
        res = fetch_firms()
        guardar("firms.json", {"actualizado": ahora, **res})
        estado["fuentes"]["firms"] = "ok"
    except Exception as e:
        err = describir_error(e)
        estado["fuentes"]["firms"] = "error: " + err
        if prev_f and prev_f.get("focos"):
            prev_f["error_ultimo"] = err
            guardar("firms.json", prev_f)
        else:
            guardar("firms.json", {"actualizado": None, "detecciones_24h": 0, "confiables": 0, "focos": [], "error": err})

    # Sismos
    try:
        eventos, errores = fetch_sismos()
        guardar("sismos.json", {"actualizado": ahora, "eventos": eventos, "errores": errores})
        estado["fuentes"]["sismos"] = "ok" if not errores else "parcial: " + "; ".join(errores)
    except Exception as e:
        estado["fuentes"]["sismos"] = "error: " + describir_error(e)
        if not (DATA / "sismos.json").exists():
            guardar("sismos.json", {"actualizado": None, "eventos": []})

    # OSM
    try:
        guardar("osm_estaciones.json", {"actualizado": ahora, "estaciones": fetch_osm()})
        estado["fuentes"]["osm"] = "ok"
    except Exception as e:
        estado["fuentes"]["osm"] = "error: " + describir_error(e)
        if not (DATA / "osm_estaciones.json").exists():
            guardar("osm_estaciones.json", {"actualizado": None, "estaciones": []})

    # INIA
    try:
        guardar("inia.json", {"actualizado": ahora, "estaciones": fetch_inia()})
        estado["fuentes"]["inia"] = "ok"
    except Exception as e:
        estado["fuentes"]["inia"] = "error: " + describir_error(e)

    # Copernicus / GDACS
    try:
        gdacs = fetch_gdacs()
    except Exception as e:
        gdacs = []
        estado["fuentes"]["gdacs"] = "error: " + describir_error(e)
    else:
        estado["fuentes"]["gdacs"] = "ok"
    try:
        ems = fetch_ems()
    except Exception as e:
        ems = []
        estado["fuentes"]["ems"] = "error: " + describir_error(e)
    else:
        estado["fuentes"]["ems"] = "ok"
    guardar("copernicus.json", {
        "actualizado": ahora,
        "cams": {"fuente": "Open-Meteo Air Quality (CAMS/Copernicus)"},
        "gdacs": {"eventos": gdacs},
        "ems": {"activaciones": ems},
    })

    # Viento grilla
    prev_v = leer_previo("viento_grid.json")
    try:
        guardar("viento_grid.json", {"actualizado": ahora, "puntos": fetch_viento_grid()})
        estado["fuentes"]["viento_grid"] = "ok"
    except Exception as e:
        estado["fuentes"]["viento_grid"] = "error: " + describir_error(e)
        if prev_v:
            guardar("viento_grid.json", prev_v)
        else:
            guardar("viento_grid.json", {"actualizado": None, "puntos": []})

    # Por comuna
    for idx, (nombre, c) in enumerate(COMUNAS.items()):
        if idx:
            time.sleep(PAUSA)
        archivo = slug(nombre)
        previo = leer_previo(archivo)
        avisos = []
        om = obtener("openmeteo",
                     lambda: validar_openmeteo(fetch_openmeteo(c["lat"], c["lon"])),
                     previo, estado, f"openmeteo/{nombre}", avisos)
        if om is None:
            print(f"[{nombre}] sin Open-Meteo ni respaldo; omitida")
            continue
        out = {
            "comuna": nombre, "lat": c["lat"], "lon": c["lon"],
            "unidades": {"temperatura": "°C", "humedad": "%", "viento": "km/h", "lluvia": "mm", "pm": "µg/m³"},
            "openmeteo": om, "indicadores": indicadores(om),
            "actualizado": previo.get("actualizado", ahora) if "openmeteo" in avisos and previo else ahora,
        }
        out["ecmwf"] = obtener("ecmwf", lambda: fetch_ecmwf(c["lat"], c["lon"]), previo, estado, f"ecmwf/{nombre}", avisos)
        out["agro"] = obtener("agro", lambda: fetch_agro(c["lat"], c["lon"], nombre, slug(nombre)[:-5]), previo, estado, f"agro/{nombre}", avisos)
        out["met_no"] = obtener("met_no", lambda: fetch_met(c["lat"], c["lon"]),
                                previo, estado, f"met_no/{nombre}", avisos)
        out["hourly"] = obtener("hourly", lambda: fetch_openmeteo_hourly(c["lat"], c["lon"]),
                                previo, estado, f"hourly/{nombre}", avisos)
        out["calidad_aire"] = obtener("calidad_aire", lambda: fetch_calidad_aire(c["lat"], c["lon"]),
                                      previo, estado, f"aire/{nombre}", avisos)
        if c["costera"]:
            out["oleaje"] = obtener("oleaje", lambda: fetch_oleaje(c["lat"], c["lon"]),
                                    previo, estado, f"oleaje/{nombre}", avisos)
        if avisos:
            out["avisos"] = [f"{k}: se usó último dato válido" for k in avisos]
        guardar(archivo, out)
        print(f"[{nombre}] guardado" + (f" (respaldo: {', '.join(avisos)})" if avisos else ""))

    alertas = construir_alertas(ahora, estado)
    guardar("alertas.json", alertas)
    # METAR (Talca, Concepción, Rapa Nui, Curicó, Chillán)
    try:
        guardar("metar.json", {"actualizado": ahora, "estaciones": fetch_metar()})
        estado["fuentes"]["metar"] = "ok"
    except Exception as e:
        estado["fuentes"]["metar"] = "error: " + describir_error(e)
        guardar("metar.json", {"actualizado": None, "estaciones": [], "error": describir_error(e)})

    # CONAF incendios
    try:
        guardar("conaf.json", {"actualizado": ahora, "eventos": fetch_conaf()})
        estado["fuentes"]["conaf"] = "ok"
    except Exception as e:
        estado["fuentes"]["conaf"] = "error: " + describir_error(e)
        if not (DATA / "conaf.json").exists():
            guardar("conaf.json", {"actualizado": None, "eventos": []})

    # MAR, MAREAS, ARMADA, MONTAÑA, DMC RSS
    try:
        guardar("mareas.json", {"actualizado": ahora, "puertos": fetch_mareas()})
        estado["fuentes"]["mareas"] = "ok"
    except Exception as e:
        estado["fuentes"]["mareas"] = "error: " + describir_error(e)
    try:
        guardar("armada.json", {"actualizado": ahora, "avisos": fetch_armada()})
        estado["fuentes"]["armada"] = "ok"
    except Exception as e:
        estado["fuentes"]["armada"] = "error: " + describir_error(e)
    try:
        guardar("montana.json", {"actualizado": ahora, "puntos": fetch_montana()})
        estado["fuentes"]["montana"] = "ok"
    except Exception as e:
        estado["fuentes"]["montana"] = "error: " + describir_error(e)
    try:
        guardar("dmc_rss.json", {"actualizado": ahora, "avisos": fetch_dmc_rss()})
        estado["fuentes"]["dmc_rss"] = "ok"
    except Exception as e:
        estado["fuentes"]["dmc_rss"] = "error: " + describir_error(e)

    # MAR y ENSO
    try:
        guardar("mar.json", {"actualizado": ahora, "focos": fetch_mar()})
        estado["fuentes"]["mar"] = "ok"
    except Exception as e:
        estado["fuentes"]["mar"] = "error: " + describir_error(e)
        if not (DATA / "mar.json").exists():
            guardar("mar.json", {"actualizado": ahora, "focos": []})

    try:
        guardar("enso.json", fetch_enso())
        estado["fuentes"]["enso"] = "ok"
    except Exception as e:
        estado["fuentes"]["enso"] = "error: " + describir_error(e)
        if not (DATA / "enso.json").exists():
            guardar("enso.json", {"actualizado": ahora, "error": describir_error(e)})

    guardar("estado.json", estado)
    errores = sum(1 for v in estado["fuentes"].values() if not str(v).startswith("ok") and not str(v).startswith("parcial"))
    print(f"Listo. Fuentes con error/aviso: {errores}")

if __name__ == "__main__":
    main()
