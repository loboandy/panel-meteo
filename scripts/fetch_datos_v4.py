#!/usr/bin/env python3
"""
Panel Meteorológico — Maule · Biobío · Rapa Nui.
Recolector unificado: clima, Sol, Meteograma (hourly), Agro, Mar/NOAA WW3,
Mareas, Armada, Montaña, SINCA, SERNAGEOMIN, DMC RSS, CSN/USGS/EMSC,
CONAF, FIRMS, METAR, RedMeteo, OSM, INIA, ENSO, CONAF WMS y alertas.
"""
import csv, html, io, json, math, os, re, subprocess, time, unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "public" / "data" / "panel"
ENV_FILE = BASE / ".env"
TZ = ZoneInfo("America/Santiago")
TIMEOUT = 20
HEADERS = {"User-Agent": "PanelMeteoCL/4.0 (contacto@localhost)"}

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
FIRMS_KEY = ENV.get("FIRMS_KEY", "").strip()
if ENV.get("CONTACT_EMAIL"):
    HEADERS["User-Agent"] = f"PanelMeteoCL/4.0 ({ENV['CONTACT_EMAIL']})"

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
BBOXS_FIRMS = [(-74.0, -38.0, -70.5, -34.5), (-110.0, -28.0, -108.5, -26.0)]
METAR_IDS = [
    {"icao": "SCTL", "nombre": "Talca / Panguilemo", "zona": "Maule", "lat": -35.42, "lon": -71.62},
    {"icao": "SCIC", "nombre": "Curicó / General Freire", "zona": "Maule", "lat": -34.97, "lon": -71.22},
    {"icao": "SCIE", "nombre": "Concepción / Carriel Sur", "zona": "Biobío", "lat": -36.77, "lon": -73.06},
    {"icao": "SCCH", "nombre": "Chillán", "zona": "Ñuble", "lat": -36.58, "lon": -72.03},
    {"icao": "SCIP", "nombre": "Rapa Nui / Mataveri", "zona": "Valparaíso (insular)", "lat": -27.16, "lon": -109.42},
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
    {"nombre": "Descabezado Grande", "lat": -35.58, "lon": -70.75, "elev": 3000},
    {"nombre": "Cerro Azul", "lat": -35.65, "lon": -70.76, "elev": 3000},
    {"nombre": "Nevados de Chillán", "lat": -36.86, "lon": -71.38, "elev": 2500},
    {"nombre": "Copahue", "lat": -37.85, "lon": -71.17, "elev": 2500},
    {"nombre": "Planchón-Peteroa", "lat": -35.24, "lon": -70.57, "elev": 3000},
]
MAR_FOCOS = [
    {"id": "maule", "nombre": "Maule / Constitución", "lat": -35.33, "lon": -72.42, "ww3_lat": -35.0, "ww3_lon": -72.5},
    {"id": "biobio", "nombre": "Biobío / Concepción", "lat": -36.80, "lon": -73.10, "ww3_lat": -36.5, "ww3_lon": -73.5},
    {"id": "rapa", "nombre": "Rapa Nui", "lat": -27.15, "lon": -109.43, "ww3_lat": -27.0, "ww3_lon": -109.5},
]
FUENTES_ALERTA = ["meteochile", "onemi", "redmeteo", "shoa", "noaa_tsunami", "emsc", "sernageomin"]
REGIONES = ["Maule", "Biobío", "Biobio", "Ñuble", "Valparaíso", "Valparaiso", "Rapa Nui"]

def limpiar(txt):
    return txt.replace(FIRMS_KEY, "***") if FIRMS_KEY else txt

def describir_error(e):
    s = limpiar(f"{type(e).__name__}: {e}")
    if "Timeout" in s or "timed out" in s.lower() or "Max retries" in s:
        return "Timeout de conexión"
    if "500 Server Error" in s:
        return "Error 500 del servidor remoto"
    if "403" in s or "405" in s:
        return "Bloqueo HTTP 403/405"
    return s[:180]

def slug_id(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()

def slug(nombre):
    return slug_id(nombre) + ".json"

def limpiar_html(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()

def parse_float(s):
    if s is None: return None
    try: return float(str(s).replace(",", ".").strip())
    except Exception: return None

def _get(url, params=None, timeout=TIMEOUT):
    for intento in range(3):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
        except requests.RequestException:
            if intento == 2: raise
            time.sleep(2 ** intento); continue
        if r.status_code >= 500 and intento < 2:
            time.sleep(2 ** intento); continue
        r.raise_for_status()
        return r
    raise RuntimeError("agotados los reintentos")

def get_json(url, params=None, timeout=TIMEOUT):
    return _get(url, params, timeout).json()

def guardar(nombre, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / (nombre + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DATA / nombre)

def leer_previo(nombre):
    p = DATA / nombre
    if not p.exists(): return None
    try: return json.loads(p.read_text(encoding="utf-8"))
    except Exception: return None

def indice_hora(tiempos):
    if not tiempos: raise ValueError("serie horaria vacía")
    ahora = datetime.now(TZ).replace(tzinfo=None)
    difs = []
    for i, tm in enumerate(tiempos):
        try: difs.append((abs((datetime.fromisoformat(str(tm)) - ahora).total_seconds()), i))
        except ValueError: continue
    if not difs or min(difs)[0] > 7200:
        raise ValueError("la serie no cubre la hora actual")
    return min(difs)[1]

def fetch_openmeteo(lat, lon):
    return get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 10,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,uv_index,cloud_cover,snowfall,snow_depth",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,et0_fao_evapotranspiration,uv_index_max,sunrise,sunset,daylight_duration,sunshine_duration,wind_speed_10m_max,wind_gusts_10m_max",
    })

def validar_openmeteo(om):
    cur, d = om.get("current"), om.get("daily")
    if not isinstance(cur, dict) or not isinstance(d, dict):
        raise ValueError("respuesta sin current/daily")
    n = len(d.get("time", []))
    if n < 7: raise ValueError(f"pronóstico con solo {n} días")
    for k in ("temperature_2m_max","temperature_2m_min","precipitation_sum","et0_fao_evapotranspiration","uv_index_max","weather_code"):
        if k not in d or len(d[k]) != n: raise ValueError(f"campo {k} ausente")
    t = cur.get("temperature_2m")
    if t is None or not (-50 <= t <= 50): raise ValueError(f"temperatura fuera de rango: {t}")
    if not (om.get("hourly") or {}).get("time"): raise ValueError("openmeteo sin hourly")
    return om

def fetch_openmeteo_hourly(lat, lon):
    d = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 4,
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,uv_index,cloud_cover",
    }, timeout=25)
    return d.get("hourly") or {}

def fetch_modelo_openmeteo(lat, lon, modelo):
    d = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "timezone": "America/Santiago",
        "forecast_days": 3, "models": modelo,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
    })
    cur = d.get("current") or {}
    if cur.get("temperature_2m") is None: raise ValueError(f"{modelo} sin datos")
    return {"modelo": modelo, "temperatura": cur.get("temperature_2m"), "humedad": cur.get("relative_humidity_2m"),
            "viento_kmh": cur.get("wind_speed_10m"), "viento_dir": cur.get("wind_direction_10m")}

MODELOS_EXTRA = ("ecmwf_ifs025", "gfs_seamless")

def fetch_met(lat, lon):
    from datetime import datetime as _d, timezone as _tz
    out = {}
    for m in MODELOS_EXTRA:
        try: out[m] = fetch_modelo_openmeteo(lat, lon, m)
        except Exception: pass
    if not out: raise ValueError("ningún modelo respondió")
    return {"modelos": out, "hora_modelo": _d.now(_tz.utc).isoformat()}

def fetch_calidad_aire(lat, lon):
    base = {"latitude": lat, "longitude": lon, "timezone": "America/Santiago"}
    try:
        return get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
            **base, "current": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone,aerosol_optical_depth,dust,uv_index,us_aqi,european_aqi"})
    except Exception:
        return get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {**base, "current": "pm10,pm2_5,uv_index,us_aqi,european_aqi"})

def fetch_oleaje(lat, lon):
    base = {"latitude": lat, "longitude": lon, "timezone": "America/Santiago"}
    try:
        return get_json("https://marine-api.open-meteo.com/v1/marine", {
            **base, "current": "wave_height,wave_period,wave_direction,swell_wave_height,swell_wave_period,swell_wave_direction,wind_wave_height,sea_surface_temperature,ocean_current_velocity,ocean_current_direction,sea_level_height_msl"})
    except Exception:
        return get_json("https://marine-api.open-meteo.com/v1/marine", {**base, "current": "wave_height,wave_period,swell_wave_height,sea_surface_temperature"})

def fetch_agro(lat, lon, nombre, archivo_slug):
    hoy = datetime.now(TZ).date(); hoy_str = hoy.isoformat()
    d_fc = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "timezone": "America/Santiago", "past_days": 7, "forecast_days": 2,
        "hourly": "temperature_2m,relative_humidity_2m,soil_temperature_0cm,soil_temperature_6cm,soil_moisture_3_to_9cm,soil_moisture_9_to_27cm"}, timeout=25)
    h_fc = d_fc.get("hourly") or {}
    idx = indice_hora(h_fc.get("time") or [])
    def val_h(k):
        arr = h_fc.get(k) or []
        return arr[idx] if idx < len(arr) else None
    temp_act, hr_act = val_h("temperature_2m"), val_h("relative_humidity_2m")
    vpd = None
    if temp_act is not None and hr_act is not None:
        es = 0.6108 * math.exp(17.27 * temp_act / (temp_act + 237.3))
        vpd = round(es * (1.0 - hr_act / 100.0), 2)
    temps = (h_fc.get("temperature_2m") or [])[max(0, idx - 167):idx + 1]
    frio_7d = sum(1 for x in temps if x is not None and x < 7.0)
    bajo_cero_7d = sum(1 for x in temps if x is not None and x < 0.0)
    cache = leer_previo("agro_cache.json") or {}
    if cache.get("fecha") != hoy_str:
        cache = {"fecha": hoy_str, "por_comuna": {}}
    por_comuna = cache.setdefault("por_comuna", {})
    estacional = por_comuna.get(archivo_slug) or {
        "horas_frio_temporada": None, "horas_bajo_cero_temporada": None,
        "gdd_temporada": None, "gdd_7d": None, "inicio_frio": None}
    if estacional.get("horas_frio_temporada") is None:
        start_year = hoy.year if hoy.month >= 5 else hoy.year - 1
        start_date = f"{start_year}-05-01"
        end_date = (hoy - timedelta(days=1)).isoformat()
        estacional["inicio_frio"] = start_date
        if start_date <= end_date:
            try:
                d_ar = get_json("https://archive-api.open-meteo.com/v1/archive", {
                    "latitude": lat, "longitude": lon, "timezone": "America/Santiago",
                    "start_date": start_date, "end_date": end_date,
                    "hourly": "temperature_2m", "daily": "temperature_2m_max,temperature_2m_min"}, timeout=30)
                t_ar = (d_ar.get("hourly") or {}).get("temperature_2m") or []
                if any(x is not None for x in t_ar):
                    estacional["horas_frio_temporada"] = sum(1 for x in t_ar if x is not None and x < 7.0)
                    estacional["horas_bajo_cero_temporada"] = sum(1 for x in t_ar if x is not None and x < 0.0)
                dd = d_ar.get("daily") or {}
                fechas, tmax, tmin = dd.get("time") or [], dd.get("temperature_2m_max") or [], dd.get("temperature_2m_min") or []
                gdd_year = hoy.year if hoy.month >= 9 else hoy.year - 1
                gdd_start = f"{gdd_year}-09-01"
                gdd_total = gdd_7 = 0.0
                fecha_7 = (hoy - timedelta(days=7)).isoformat()
                for f, tx, tn in zip(fechas, tmax, tmin):
                    if tx is None or tn is None: continue
                    gdd_dia = max(0.0, ((tx + tn) / 2.0) - 10.0)
                    if f >= gdd_start: gdd_total += gdd_dia
                    if f >= fecha_7: gdd_7 += gdd_dia
                estacional["gdd_temporada"] = round(gdd_total, 1)
                estacional["gdd_7d"] = round(gdd_7, 1)
            except Exception:
                pass
        if estacional.get("horas_frio_temporada") is not None:
            por_comuna[archivo_slug] = estacional
            guardar("agro_cache.json", cache)
    return {
        "temp_actual": temp_act, "hr_actual": hr_act, "vpd_kpa": vpd,
        "suelo_temp_0cm": val_h("soil_temperature_0cm"), "suelo_temp_6cm": val_h("soil_temperature_6cm"),
        "suelo_humedad_3_9cm": val_h("soil_moisture_3_to_9cm"), "suelo_humedad_9_27cm": val_h("soil_moisture_9_to_27cm"),
        "horas_frio_7d": frio_7d, "horas_bajo_cero_7d": bajo_cero_7d,
        "horas_frio_temporada": estacional.get("horas_frio_temporada"),
        "horas_bajo_cero_temporada": estacional.get("horas_bajo_cero_temporada"),
        "gdd_temporada": estacional.get("gdd_temporada"), "gdd_7d": estacional.get("gdd_7d"),
        "inicio_frio": estacional.get("inicio_frio"),
    }

def confiable(c):
    c = str(c).strip().lower()
    return c in ("h", "n") or (c.isdigit() and int(c) >= 50)

def fetch_firms():
    if not FIRMS_KEY: raise RuntimeError("falta FIRMS_KEY en .env / Secrets")
    filas, vistos, fallidos = [], set(), []
    for i, (w, s, e, n) in enumerate(BBOXS_FIRMS):
        sector = "continente" if i == 0 else "Rapa Nui"
        try:
            url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{FIRMS_KEY}/VIIRS_SNPP_NRT/{w},{s},{e},{n}/1"
            texto = _get(url).text.strip()
            lineas = texto.splitlines()
            cab = [c.strip().lower() for c in lineas[0].split(",")] if lineas else []
            if "latitude" not in cab or "confidence" not in cab:
                raise ValueError("respuesta sin CSV válido (revisar FIRMS_KEY)")
        except Exception as err:
            if i == 0: raise
            fallidos.append(f"{sector}: {describir_error(err)}"); continue
        for f in csv.DictReader(io.StringIO(texto)):
            clave = (f.get("latitude"), f.get("longitude"), f.get("acq_date"), f.get("acq_time"))
            lat, lon = parse_float(f.get("latitude")), parse_float(f.get("longitude"))
            if clave in vistos or lat is None or lon is None: continue
            vistos.add(clave)
            filas.append({"lat": lat, "lon": lon, "brightness": parse_float(f.get("bright_ti4") or f.get("brightness")),
                          "frp": parse_float(f.get("frp")), "confidence": f.get("confidence"), "confiable": confiable(f.get("confidence")),
                          "acq_date": f.get("acq_date"), "acq_time": f.get("acq_time"), "satellite": f.get("satellite")})
    filas.sort(key=lambda x: (x.get("acq_date") or "", x.get("acq_time") or ""), reverse=True)
    return {"detecciones_24h": len(filas), "confiables": sum(1 for f in filas if f["confiable"]), "focos": filas[:250], "sectores_fallidos": fallidos}

def ts_desde_iso(s):
    if not s: return 0
    try: return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception: return 0

def parse_fecha_local(s):
    if not s: return 0, s
    s = str(s).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=TZ)
            return dt.timestamp(), dt.isoformat()
        except Exception: continue
    return 0, s

def en_zona_chile(lat, lon):
    try: lat, lon = float(lat), float(lon)
    except Exception: return False
    return (-56.0 <= lat <= -17.0 and -80.0 <= lon <= -66.0) or (-28.5 <= lat <= -25.5 and -110.5 <= lon <= -108.0)

def fetch_usgs():
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    d = get_json("https://earthquake.usgs.gov/fdsnws/event/1/query", {
        "format": "geojson", "starttime": start, "minmagnitude": 4.0,
        "minlatitude": -56, "maxlatitude": -17, "minlongitude": -112, "maxlongitude": -60, "orderby": "time", "limit": 200})
    out = []
    for f in d.get("features", []):
        p, c = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [])
        if len(c) < 2: continue
        t = p.get("time")
        iso = datetime.fromtimestamp(t/1000, tz=timezone.utc).isoformat() if t else None
        out.append({"mag": p.get("mag"), "place": p.get("place"), "time": iso, "ts": (t/1000 if t else 0),
                    "lat": c[1], "lon": c[0], "depth": c[2] if len(c) > 2 else None, "source": "USGS", "url": p.get("url")})
    return out

def fetch_emsc():
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
    d = get_json("https://www.seismicportal.eu/fdsnws/event/1/query", {
        "format": "json", "starttime": start, "minmag": 4.0,
        "minlat": -56, "maxlat": -17, "minlon": -112, "maxlon": -60, "limit": 100})
    if not isinstance(d, dict) or "features" not in d: raise ValueError("EMSC formato")
    out = []
    for f in d["features"]:
        p, g = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [])
        if len(g) < 2: continue
        tm = p.get("time") or p.get("lastupdate")
        out.append({"mag": p.get("mag"), "place": p.get("place") or p.get("flynn_region"),
                    "time": tm, "ts": ts_desde_iso(tm) if isinstance(tm, str) else 0,
                    "lat": g[1], "lon": g[0], "depth": p.get("depth"), "source": "EMSC"})
    return out

def fetch_gael():
    d = get_json("https://api.gael.cloud/general/public/sismos")
    if not isinstance(d, list): raise ValueError("Gael formato")
    out = []
    for it in d:
        mag = it.get("Magnitud") or it.get("magnitud")
        place = it.get("RefGeografica") or it.get("ref") or it.get("Lugar") or ""
        fecha = it.get("Fecha") or it.get("fecha") or ""
        lat, lon = it.get("Latitud") or it.get("lat"), it.get("Longitud") or it.get("lon")
        if lat is None or lon is None:
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)", str(it.get("Coordenadas") or ""))
            if m: lat, lon = m.group(1), m.group(2)
        ts, iso = parse_fecha_local(fecha)
        out.append({"mag": parse_float(mag), "place": place, "time": iso or fecha, "ts": ts,
                    "lat": parse_float(lat), "lon": parse_float(lon), "depth": parse_float(it.get("Profundidad")), "source": "CSN"})
    return out

def fetch_csn_xor():
    d = get_json("https://api.xor.cl/sismo/recent", timeout=20)
    if not isinstance(d, dict) or "events" not in d: raise ValueError("XOR formato")
    out = []
    for ev in d["events"]:
        if ev.get("local_date"): ts, iso = parse_fecha_local(ev["local_date"])
        else:
            iso = str(ev.get("utc_date") or "").replace(" ", "T")
            ts = ts_desde_iso(iso + "+00:00") if iso else 0
        out.append({"mag": (ev.get("magnitude") or {}).get("value"), "place": ev.get("geo_reference") or "Chile",
                    "time": iso, "ts": ts, "lat": parse_float(ev.get("latitude")), "lon": parse_float(ev.get("longitude")),
                    "depth": ev.get("depth"), "source": "CSN"})
    return out

def mismo_sismo(a, b):
    if not a.get("ts") or not b.get("ts"): return False
    return (abs(a["ts"]-b["ts"]) <= 90 and abs(a["mag"]-b["mag"]) <= 0.8
            and abs(float(a["lat"])-float(b["lat"])) <= 1.5 and abs(float(a["lon"])-float(b["lon"])) <= 1.5)

def fetch_sismos():
    eventos, errores, sin_coords = [], [], []
    for nombre, fn in (("csn_xor", fetch_csn_xor), ("csn", fetch_gael), ("usgs", fetch_usgs), ("emsc", fetch_emsc)):
        try: eventos.extend(fn())
        except Exception as e: errores.append(f"{nombre}: {describir_error(e)}")
    if len(errores) == 4: raise RuntimeError("ninguna fuente de sismos respondió")
    salida = []
    for e in eventos:
        mag = parse_float(e.get("mag"))
        if mag is None: continue
        e["mag"] = round(mag, 1)
        if e.get("lat") is None or e.get("lon") is None:
            sin_coords.append(e); continue
        if not en_zona_chile(e["lat"], e["lon"]): continue
        if any(mismo_sismo(e, x) for x in salida): continue
        salida.append(e)
    salida.sort(key=lambda e: e.get("ts") or 0, reverse=True)
    return salida[:150], errores, sin_coords[:30]

def fetch_metar():
    ids = ",".join(x["icao"] for x in METAR_IDS)
    d = get_json("https://aviationweather.gov/api/data/metar", {"ids": ids, "format": "json"})
    if isinstance(d, dict): d = d.get("data") or d.get("features") or []
    by_icao = {}
    for x in (d if isinstance(d, list) else []):
        icao = str(x.get("icaoId") or x.get("icao") or x.get("station_id") or "").upper().strip()
        if icao: by_icao[icao] = x
    if not by_icao: raise ValueError("METAR sin estaciones")
    return [{**est, "ok": bool(by_icao.get(est["icao"])),
             "temp": by_icao.get(est["icao"], {}).get("temp"), "dewp": by_icao.get(est["icao"], {}).get("dewp"),
             "wdir": by_icao.get(est["icao"], {}).get("wdir"), "wspd": by_icao.get(est["icao"], {}).get("wspd"),
             "altim": by_icao.get(est["icao"], {}).get("altim"), "raw": by_icao.get(est["icao"], {}).get("rawOb"),
             "reportTime": by_icao.get(est["icao"], {}).get("reportTime")} for est in METAR_IDS]

def parse_redmeteo_html(raw):
    txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", "", txt); txt = re.sub(r"\s+", " ", html.unescape(txt)).strip()
    res = {}
    for pat in (r"(-?\d+(?:[.,]\d+)?)\s*(?:°C|ºC)\s*Temperatura", r"Temperatura[^0-9-]{0,40}(-?\d+(?:[.,]\d+)?)\s*(?:°C|ºC)?"):
        m = re.search(pat, txt, re.I)
        if m: res["temperatura"] = parse_float(m.group(1)); break
    for pat in (r"([0-9]+(?:[.,][0-9]+)?)\s*%\s*Humedad", r"Humedad[^0-9]{0,30}([0-9]+(?:[.,][0-9]+)?)\s*%"):
        m = re.search(pat, txt, re.I)
        if m: res["humedad"] = parse_float(m.group(1)); break
    m = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:km/h|m/s|kt)\s*Viento", txt, re.I) or re.search(r"Viento[^0-9]{0,30}([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["viento"] = parse_float(m.group(1)) if m else None
    m = re.search(r"Radiaci[oó]n(?:\s+Solar)?[^0-9]{0,30}([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["radiacion"] = parse_float(m.group(1)) if m else None
    m = re.search(r"hace\s*(\d+)\s*minutos?", txt, re.I); res["hace_min"] = int(m.group(1)) if m else None
    m = re.search(r"\((\d{1,2}:\d{2}\s*CLT[^)]*)\)", txt, re.I); res["recibido"] = m.group(1) if m else None
    res["ok"] = any(res.get(k) is not None for k in ("temperatura","humedad","viento","radiacion"))
    return res

def fetch_redmeteo():
    import time as _t
    prev = leer_previo("redmeteo.json") or {}
    prev_por_cod = {e["codigo"]: e for e in prev.get("estaciones", []) if e.get("codigo")}
    estaciones = []
    for est in REDMETEO:
        item = {**est, "url": f"https://redmeteo.cl/compartir.php?codigo={est['codigo']}"}
        try:
            d = get_json(f"https://redmeteo.cl/jsonemas/{est['codigo']}.json", timeout=15)
            fila = d[0] if isinstance(d, list) else d
            def ult(k):
                for v in (fila.get(k) or [])[:3]:
                    if v is not None: return v
                return None
            vv = ult("vv")
            fh = (fila.get("fh") or [None])[0]
            item.update({"temperatura": ult("t"), "humedad": ult("rh"),
                         "viento": round(vv * 3.6, 1) if vv is not None else None,
                         "viento_dir": ult("vd"), "presion": ult("slp"), "lluvia": ult("ppd"), "radiacion": ult("sw"),
                         "hace_min": int((_t.time() - fh) / 60) if fh else None,
                         "recibido": (fila.get("metadatos") or {}).get("ultima_actualizacion")})
            item["ok"] = item["temperatura"] is not None
            if not item["ok"]: item["error"] = "sin observaciones recientes"
        except Exception as e:
            item["ok"] = False; item["error"] = describir_error(e)
            if est["codigo"] in prev_por_cod: item = {**prev_por_cod[est["codigo"]], "ok": False, "error": describir_error(e)}
        estaciones.append(item)
    return estaciones

def fetch_inia():
    return [{**est, "ok": False, "nota": "Sin API pública; revisar agromet.cl"} for est in INIA]

def fetch_osm():
    query = """[out:json][timeout:25];
    (node["man_made"="monitoring_station"]["monitoring:weather"="yes"](-38.0,-74.0,-34.5,-70.5);
     node["man_made"="weather_station"](-38.0,-74.0,-34.5,-70.5);
     node["man_made"="monitoring_station"]["monitoring:weather"="yes"](-28.0,-110.0,-26.0,-108.5);
     node["man_made"="weather_station"](-28.0,-110.0,-26.0,-108.5););
    out body;"""
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": query}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    out = []
    for el in r.json().get("elements", []):
        if el.get("type") == "node" and el.get("lat") is not None:
            tags = el.get("tags", {})
            out.append({"id": el.get("id"), "lat": el["lat"], "lon": el["lon"],
                        "nombre": tags.get("name") or "Estación OSM", "operador": tags.get("operator") or tags.get("network") or ""})
    return out[:100]

def fetch_conaf():
    base = "https://esri.ciren.cl/server/rest/services/IDEMINAGRI/INCENDIOS/MapServer"
    eventos, vistos, respondieron = [], set(), 0
    for layer in ("0", "1", "2", "3"):
        try:
            d = get_json(f"{base}/{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": "4326", "f": "json"}, timeout=15)
            if "features" not in d: continue
            respondieron += 1
            for ft in d["features"]:
                a = ft.get("attributes") or {}
                nombre = a.get("NOMBRE") or a.get("nombre") or a.get("NOM_INC") or "Incendio"
                comuna = a.get("COMUNA") or a.get("comuna") or ""; region = a.get("REGION") or a.get("region") or ""
                sup = a.get("SUPERFICIE") or a.get("superficie") or a.get("SUP_HA") or a.get("sup_ha")
                lat, lon = a.get("LATITUD") or a.get("latitud"), a.get("LONGITUD") or a.get("longitud")
                geom = ft.get("geometry") or {}
                if lat is None and geom.get("y") is not None: lat = geom.get("y")
                if lon is None and geom.get("x") is not None: lon = geom.get("x")
                if lat is None and geom.get("rings"):
                    try: lon, lat = geom["rings"][0][0][0], geom["rings"][0][0][1]
                    except Exception: pass
                clave = (str(nombre), str(comuna), str(region), str(sup))
                if clave in vistos: continue
                vistos.add(clave)
                eventos.append({"nombre": str(nombre), "comuna": str(comuna), "region": str(region),
                                "superficie_ha": parse_float(sup), "lat": parse_float(lat), "lon": parse_float(lon), "capa": layer})
        except Exception: continue
    if not respondieron: raise RuntimeError("ninguna capa de incendios respondió")
    return eventos[:200]

def fetch_gdacs():
    root = ET.fromstring(_get("https://www.gdacs.org/xml/rss.xml", timeout=20).content)
    out = []
    for it in root.findall(".//item"):
        title = (it.findtext("title") or "").strip(); desc = limpiar_html(it.findtext("description") or "")
        if any(k in (title + " " + desc).lower() for k in ("chile", "rapa nui", "easter island")):
            out.append({"titulo": title[:180], "descripcion": desc[:260],
                        "fecha": (it.findtext("pubDate") or "").strip(), "link": (it.findtext("link") or "").strip()})
    return out[:20]

def fetch_ems():
    out = []
    api_urls = [
        "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?limit=50",
        "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/",
    ]
    for url in api_urls:
        try:
            d = get_json(url, timeout=20)
            items = d if isinstance(d, list) else (d.get("results") if isinstance(d, dict) else [])
            for it in items or []:
                blob = " ".join(str(v) for v in it.values() if isinstance(v, (str, int, float))).lower()
                if "chile" in blob or "rapa nui" in blob:
                    titulo = it.get("name") or it.get("title") or it.get("code") or "Activación EMS"
                    fecha = it.get("activation_time") or it.get("created") or it.get("date") or ""
                    out.append({"titulo": str(titulo)[:200], "fecha": str(fecha)[:30], "link": it.get("url") or ""})
            if out or items is not None:
                return out[:10]
        except Exception:
            continue
    for url in ("https://emergency.copernicus.eu/", "https://rapidmapping.emergency.copernicus.eu/"):
        try:
            txt = limpiar_html(_get(url, timeout=20).text)
            for m in re.finditer(r"Chile", txt, re.I):
                frag = txt[max(0, m.start() - 160): m.end() + 160].strip()
                if len(frag) > 40:
                    out.append({"titulo": frag[:220], "fecha": "", "link": url})
                if len(out) >= 10: break
            if out: return out[:10]
        except Exception: continue
    return []

def fetch_eonet():
    d = get_json("https://eonet.gsfc.nasa.gov/api/v3/events?status=open", timeout=20)
    out = []
    for ev in d.get("events", []):
        titulo = ev.get("title") or "Evento EONET"
        categorias = ", ".join(c.get("title", "") for c in (ev.get("categories") or []))
        geom = (ev.get("geometry") or [{}])[-1]
        coords = geom.get("coordinates") or []
        blob = (titulo + " " + categorias).lower()
        in_chile = any(k in blob for k in ("chile", "rapa nui", "pacific", "south america"))
        near_chile = False
        if isinstance(coords, list) and len(coords) >= 2 and all(isinstance(x, (int, float)) for x in coords[:2]):
            lon, lat = coords[0], coords[1]
            near_chile = (-90 <= lon <= -60 and -56 <= lat <= -15) or (-115 <= lon <= -105 and -30 <= lat <= -24)
        if in_chile or near_chile:
            out.append({"titulo": str(titulo)[:180], "categoria": categorias[:120],
                        "fecha": str(geom.get("date") or "")[:30],
                        "link": (ev.get("sources") or [{}])[0].get("url") or "", "fuente": "NASA EONET"})
    return out[:12]

def fetch_reliefweb():
    """ReliefWeb v2 (POST); si falla o cambia, devuelve [] sin romper."""
    try:
        url = "https://api.reliefweb.int/v2/disasters"
        payload = {"limit": 10, "sort": ["date:desc"], "filter": {"field": "country", "value": "Chile"}}
        r = requests.post(url, params={"appname": "panel-meteo-cl"}, json=payload, headers=HEADERS, timeout=20)
        if r.status_code == 200:
            out = []
            for item in r.json().get("data", []):
                f = item.get("fields") or {}
                out.append({"titulo": str(f.get("name") or "Desastre Chile")[:180],
                            "estado": str(f.get("status") or "")[:40],
                            "fecha": str((f.get("date") or {}).get("created") or "")[:30],
                            "link": f.get("url") or ""})
            return out[:10]
    except Exception:
        pass
    return []

def fetch_viento_grid():
    coords = [(round(-38.0+i*0.5,2), round(-74.0+j*0.5,2)) for i in range(8) for j in range(8)]
    coords += [(round(-28.0+i*0.5,2), round(-110.0+j*0.5,2)) for i in range(5) for j in range(4)]
    puntos = []
    for start in range(0, len(coords), 25):
        chunk = coords[start:start+25]
        try:
            d = get_json("https://api.open-meteo.com/v1/forecast", {
                "latitude": ",".join(str(c[0]) for c in chunk), "longitude": ",".join(str(c[1]) for c in chunk),
                "current": "wind_speed_10m,wind_direction_10m", "timezone": "America/Santiago"})
            items = d if isinstance(d, list) else [d]
            for c, it in zip(chunk, items):
                cur = it.get("current") or {}
                if cur.get("wind_speed_10m") is not None:
                    puntos.append({"lat": c[0], "lon": c[1], "velocidad": cur.get("wind_speed_10m"), "direccion": cur.get("wind_direction_10m")})
        except Exception: continue
    if not puntos: raise RuntimeError("sin puntos de viento")
    return puntos

def _fetch_marine_openmeteo(lat, lon):
    sets = [
        "wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_direction,swell_wave_period,wind_wave_height,sea_surface_temperature,ocean_current_velocity,ocean_current_direction,sea_level_height_msl",
        "wave_height,wave_direction,wave_period,swell_wave_height,sea_surface_temperature",
    ]
    last_err = None
    for vars_ in sets:
        try:
            return get_json("https://marine-api.open-meteo.com/v1/marine", {
                "latitude": lat, "longitude": lon, "timezone": "America/Santiago", "forecast_days": 3,
                "hourly": vars_, "current": vars_}, timeout=25)
        except Exception as e: last_err = e
    raise RuntimeError(describir_error(last_err))

def _fetch_ww3(lat, lon):
    now = datetime.now(timezone.utc)
    start = (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = (now + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    variables = ["Thgt","Tper","Tdir","shgt","sper","sdir","whgt","wper","wdir"]
    candidatos = [
        ("https://upwell.pfeg.noaa.gov/erddap/griddap/ww3_global_lon180.json", lon),
        ("https://pae-paha.pacioos.hawaii.edu/erddap/griddap/ww3_global.json", lon % 360.0),
    ]
    last_err = None
    for base, lon_q in candidatos:
        dims = f"[({start}):1:({end})][(0.0)][({lat:.1f})][({lon_q:.1f})]"
        q = ",".join(v + dims for v in variables)
        try:
            d = get_json(f"{base}?{q}", timeout=12)
            table = d.get("table") or {}
            rows = table.get("rows") or []
            cols = [c.lower() for c in (table.get("columnNames") or [])]
            if not rows: raise ValueError("sin filas")
            i_t = cols.index("time")
            fila = min(rows, key=lambda r: abs(ts_desde_iso(r[i_t]) - now.timestamp()))
            data = dict(zip(cols, fila))
            return {"ok": True, "h_sig": data.get("thgt"), "periodo_pico": data.get("tper"), "direccion_pico": data.get("tdir"),
                    "swell_h": data.get("shgt"), "swell_periodo": data.get("sper"), "swell_direccion": data.get("sdir"),
                    "wind_h": data.get("whgt"), "wind_periodo": data.get("wper"), "wind_direccion": data.get("wdir"),
                    "tiempo": data.get("time"), "punto": {"lat": lat, "lon": lon}}
        except Exception as e: last_err = e
    return {"ok": False, "error": "NOAA WW3 no respondió (" + describir_error(last_err) + ")"}

def fetch_mar():
    out = []
    for f in MAR_FOCOS:
        item = {**f}
        try:
            item["openmeteo"] = _fetch_marine_openmeteo(f["lat"], f["lon"]); item["openmeteo_ok"] = True
        except Exception as e:
            item["openmeteo"] = None; item["openmeteo_ok"] = False; item["openmeteo_error"] = describir_error(e)
        item["ww3"] = _fetch_ww3(f["ww3_lat"], f["ww3_lon"])
        out.append(item)
    if not any(i["openmeteo_ok"] or i["ww3"].get("ok") for i in out):
        raise RuntimeError("sin datos de oleaje")
    return out

def fetch_mareas():
    puertos = [("CONSTITUCION","Constitución"), ("TALCAHUANO","Talcahuano"), ("HANGA PIKO","Rapa Nui / Hanga Piko")]
    hoy = datetime.now(TZ)
    try:
        txt = _get("https://raw.githubusercontent.com/dbarrientosbarria-cmyk/mareas-pwa/main/data.js", timeout=20).text.strip()
        if txt.startswith("const TIDE_DB="): txt = txt[len("const TIDE_DB="):]
        tides = (json.loads(txt.rstrip(";").strip()).get("tides") or {})
        dias = [hoy + timedelta(days=i) for i in range(3)]
        salida = []
        for pid, nombre in puertos:
            bloque = tides.get(pid) or {}
            mareas = []
            for dia in dias:
                lista = bloque.get(dia.strftime("%m-%d")) or []
                for idx, par in enumerate(lista):
                    if not isinstance(par, (list, tuple)) or len(par) < 2: continue
                    minutos, altura = par[0], par[1]
                    tipo = "P" if (idx < len(lista)-1 and altura >= lista[idx+1][1]) or (idx == len(lista)-1 and (idx == 0 or altura >= lista[idx-1][1])) else "B"
                    mareas.append({"fecha": dia.strftime("%Y-%m-%d"), "hora": f"{int(minutos)//60:02d}:{int(minutos)%60:02d}",
                                   "altura": round(float(altura),2), "tipo": tipo})
            salida.append({"id": pid, "nombre": nombre, "mareas": mareas[:12]})
        if all(p["mareas"] for p in salida): return salida
    except Exception:
        pass
    salida = []
    for foco in MAR_FOCOS:
        try:
            h = get_json("https://marine-api.open-meteo.com/v1/marine", {
                "latitude": foco["lat"], "longitude": foco["lon"], "timezone": "America/Santiago",
                "forecast_days": 2, "hourly": "sea_level_height_msl"}, timeout=20).get("hourly") or {}
            tiempos, niv = h.get("time") or [], h.get("sea_level_height_msl") or []
            mareas = []
            for i in range(1, len(niv)-1):
                if None in (niv[i], niv[i-1], niv[i+1]): continue
                if niv[i] >= niv[i-1] and niv[i] > niv[i+1]: tipo = "P"
                elif niv[i] <= niv[i-1] and niv[i] < niv[i+1]: tipo = "B"
                else: continue
                mareas.append({"fecha": tiempos[i][:10], "hora": tiempos[i][11:16], "altura": round(niv[i],2), "tipo": tipo})
            salida.append({"id": foco["id"].upper(), "nombre": foco["nombre"], "mareas": mareas[:12], "modelo": True})
        except Exception as e:
            salida.append({"id": foco["id"].upper(), "nombre": foco["nombre"], "mareas": [], "error": describir_error(e)})
    if not any(p["mareas"] for p in salida): raise RuntimeError("sin datos de mareas")
    return salida

def fetch_armada():
    urls = [
        "https://meteoarmada.directemar.cl/meteo/site/edic/base/port/inicio_liviana.html",
        "https://meteoarmada.directemar.cl",
    ]
    for url in urls:
        try:
            txt = limpiar_html(_get(url, timeout=15).text)
            avisos = []
            for m in re.finditer(r"((?:Aviso|Alerta)[^.]{0,180}(?:marejadas|temporal|viento|resaca)[^.]{0,220})", txt, re.I):
                frag = m.group(1).strip()
                if any(bad in frag.lower() for bad in ("cartas sinópticas", "fotografías satelitales", "frecuencias de emisión", "pronósticos meteorológicos")):
                    continue
                avisos.append({"centro": "Armada de Chile", "texto": frag[:280], "url": url})
            if avisos:
                return avisos[:4]
            return [{"centro": "Armada de Chile",
                     "texto": "Sin aviso de marejadas destacado en portada; revisar meteoarmada.directemar.cl.",
                     "url": "https://meteoarmada.directemar.cl"}]
        except Exception:
            continue
    return [{"centro": "Armada de Chile",
             "texto": "Servicio de la Armada no respondió; usar recomendaciones automáticas por estado del mar.",
             "url": "https://meteoarmada.directemar.cl"}]

def fetch_montana():
    salida = []
    for p in VOLCANES:
        try:
            d = get_json("https://api.open-meteo.com/v1/forecast", {
                "latitude": p["lat"], "longitude": p["lon"], "elevation": min(p["elev"], 3000),
                "timezone": "America/Santiago", "past_days": 1, "forecast_days": 2,
                "hourly": "temperature_2m,snowfall,snow_depth,freezing_level_height,wind_gusts_10m"}, timeout=35)
            h = d.get("hourly") or {}; idx = indice_hora(h.get("time") or [])
            def ultimas(k): return [x for x in (h.get(k) or [])[max(0,idx-23):idx+1] if x is not None]
            def actual(k):
                arr = h.get(k) or []
                return arr[idx] if idx < len(arr) else None
            nieve, viento, tvals = ultimas("snowfall"), ultimas("wind_gusts_10m"), ultimas("temperature_2m")
            if not (nieve and viento and tvals): raise ValueError("series vacías")
            reciente, vmax = sum(nieve), max(viento)
            prof = actual("snow_depth") or 0
            if reciente >= 25 or (reciente >= 15 and vmax >= 45): peligro = "Alto"
            elif reciente >= 5 or (vmax >= 40 and (reciente >= 1 or prof >= 0.3)): peligro = "Moderado"
            elif reciente > 0 or prof >= 0.1: peligro = "Bajo"
            else: peligro = "Sin nieve"
            salida.append({"nombre": p["nombre"], "lat": p["lat"], "lon": p["lon"], "elev": p["elev"],
                           "nieve_24h": round(reciente,1), "viento_max": round(vmax,1),
                           "temp_media": round(sum(tvals)/len(tvals),1), "snow_depth": actual("snow_depth"),
                           "isoterma": actual("freezing_level_height"), "peligro": peligro})
        except Exception as e:
            salida.append({"nombre": p["nombre"], "lat": p["lat"], "lon": p["lon"], "elev": p["elev"], "error": describir_error(e)})
    if all("error" in s for s in salida): raise RuntimeError("sin datos de montaña")
    return salida

def _enso_categoria(anom):
    if anom is None: return "desconocido"
    if abs(anom) < 0.5: return "Neutral"
    nino, a = anom > 0, abs(anom)
    nivel = "muy fuerte" if a >= 2.0 else "fuerte" if a >= 1.5 else ("moderado" if nino else "moderada") if a >= 1.0 else "débil"
    return f"{'El Niño' if nino else 'La Niña'} {nivel}"

def fetch_enso():
    out = {"actualizado": datetime.now().astimezone().isoformat(timespec="seconds")}
    oni_rows = []
    try:
        toks = _get("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt", timeout=20).text.split()
        for i in range(0, len(toks)-3, 4):
            if toks[i] in ("DJF","JFM","FMA","MAM","AMJ","MJJ","JJA","JAS","ASO","SON","OND","NDJ"):
                try: oni_rows.append({"season": toks[i], "year": int(toks[i+1]), "anom": float(toks[i+3])})
                except Exception: pass
    except Exception as e: out["error_oni"] = describir_error(e)
    if oni_rows:
        out["oni_actual"] = oni_rows[-1]["anom"]
        out["oni_trimestre"] = f'{oni_rows[-1]["season"]} {oni_rows[-1]["year"]}'
        out["oni_categoria"] = _enso_categoria(out["oni_actual"])
        out["historial_oni"] = oni_rows[-36:]
    try:
        txt = limpiar_html(_get("https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc_Sp.shtml", timeout=20).text)
        m = re.search(r"(\d{1,2}\s+de\s+\w+\s+de\s+\d{4})", txt); out["cpc_fecha"] = m.group(1) if m else None
        low = txt.lower()
        for cond, label in (("advertencia de el niño","El Niño Advisory"), ("advertencia de la niña","La Niña Advisory"),
                            ("vigilancia de el niño","El Niño Watch"), ("vigilancia de la niña","La Niña Watch")):
            if cond in low: out["cpc_status"] = label; break
        for clave, region in (("nino34", r"3\.4"), ("nino3", r"3(?![.\d])"), ("nino12", r"1\+2"), ("nino4", r"4")):
            mm = re.search(rf"Niño-{region}[^+\-]*([+-]?\d+[.,]\d+)\s*°C", txt, re.I)
            if mm: out[clave] = parse_float(mm.group(1))
        mp = re.search(r"(?:probabilidad[^.]{0,80}?|mayor al)\s*(\d+)\s*%", txt, re.I)
        if mp: out["probabilidad_el_nino"] = int(mp.group(1))
        ms = re.search(r"Sinopsis:\s*(.*?)(?:Durante|Los índices|El índice|$)", txt, re.S)
        if ms: out["synopsis"] = re.sub(r"\s+", " ", ms.group(1)).strip()[:600]
    except Exception as e: out["error_cpc"] = describir_error(e)
    if not oni_rows and "error_cpc" in out: raise RuntimeError("sin datos ENSO")
    out["dmc_link"] = "https://climatologia.meteochile.gob.cl/"
    out["nino34"] = out.get("nino34") if out.get("nino34") is not None else out.get("oni_actual")
    out["cpc_status"] = out.get("cpc_status") or out.get("oni_categoria", "—")
    return out

def fetch_dmc_rss():
    import unicodedata
    root = ET.fromstring(_get("https://archivos.meteochile.gob.cl/portaldmc/rss/rss.php", timeout=20).content)
    if root.tag != "rss": raise ValueError("DMC formato inesperado")
    norm = lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    regs = [norm(r) for r in REGIONES]
    salida = []
    for it in root.findall(".//item"):
        titulo = (it.findtext("title") or "").strip()
        desc = limpiar_html(it.findtext("description") or "")
        if not any(r in norm(titulo + " " + desc) for r in regs): continue
        salida.append({"titulo": titulo[:180], "descripcion": desc[:600],
                       "fecha": (it.findtext("pubDate") or "").strip(), "link": (it.findtext("link") or "").strip()})
    return salida[:12]

def fetch_sinca():
    d = get_json("https://sinca.mma.gob.cl/index.php/json/listadomapa2k19/", timeout=25)
    estaciones = []
    if isinstance(d, list):
        for est in d:
            if not isinstance(est, dict): continue
            lat = parse_float(est.get("latitud") or est.get("lat"))
            lon = parse_float(est.get("longitud") or est.get("lon"))
            if lat is None or not ((-38.0 <= lat <= -34.0) or (-28.5 <= lat <= -25.5)): continue
            estaciones.append({"nombre": est.get("nombre"), "region": est.get("region"), "comuna": est.get("comuna"),
                               "pm25": parse_float(est.get("pm25")), "pm10": parse_float(est.get("pm10")),
                               "estado": est.get("estado"), "lat": lat, "lon": lon})
    elif isinstance(d, dict):
        for reg in d.get("region", []):
            for est in reg.get("estaciones", []):
                lat = parse_float(est.get("latitud") or est.get("lat"))
                lon = parse_float(est.get("longitud") or est.get("lon"))
                if lat is None or not ((-38.0 <= lat <= -34.0) or (-28.5 <= lat <= -25.5)): continue
                estaciones.append({"nombre": est.get("nombre"), "region": reg.get("nombre"), "comuna": est.get("comuna"),
                                   "pm25": parse_float(est.get("pm25")), "pm10": parse_float(est.get("pm10")),
                                   "estado": est.get("estado"), "lat": lat, "lon": lon})
    else:
        raise ValueError("SINCA formato inesperado")
    return estaciones[:120]

def fetch_sernageomin():
    for url in ("https://www.sernageomin.cl/alertas-volcanicas/", "https://rnvv.sernageomin.cl/"):
        try:
            txt = limpiar_html(_get(url, timeout=15).text)
            low = txt.lower()
            alertas = []
            for v in VOLCANES:
                m = re.search(re.escape(v["nombre"].lower()), low)
                if m:
                    ventana = low[max(0, m.start()-350):m.end()+350]
                    if any(k in ventana for k in ("alerta técnica amarilla","alerta amarilla","alerta naranja","alerta roja","eav 2","eav 3","eav 4","eav 5")):
                        alertas.append(f"{v['nombre']}: alerta técnica vigente")
            return alertas[:10]
        except Exception: continue
    raise RuntimeError("SERNAGEOMIN no respondió")

def respuesta(estado, info, alertas=None):
    return {"estado": estado, "alertas": alertas or [], "info": info}

def ventanas_region(txt, regiones):
    low = txt.lower(); out = []
    for reg in regiones:
        for m in re.finditer(re.escape(reg.lower()), low):
            a, b = max(0, m.start()-220), min(len(low), m.end()+220); win = low[a:b]
            if any(k in win for k in ("alerta","emergencia","evacuaci")) and "sin alerta" not in win and "no hay alerta" not in win:
                out.append(txt[a:b][:240])
    return list(dict.fromkeys(out))[:5]

def leer_meteochile():
    try:
        avisos = fetch_dmc_rss()
        if not avisos: return respuesta("sin_alerta", "DMC CAP: sin avisos publicados")
        propios = [a["titulo"] for a in avisos if any(r.lower() in (a["titulo"]+" "+a["descripcion"]).lower() for r in REGIONES)]
        return respuesta("con_alerta", "Avisos DMC para tus zonas", propios[:5]) if propios else respuesta("sin_alerta", f"{len(avisos)} avisos DMC sin zona explícita")
    except Exception as e: return respuesta("sin_datos", "DMC falló: " + describir_error(e))

def leer_senapred():
    try:
        r = _get("https://www.senapred.cl/alertas/", timeout=15)
        al = ventanas_region(limpiar_html(r.text), REGIONES)
        return respuesta("con_alerta", "Alertas leídas en senapred.cl; verificar", al) if al else respuesta("sin_alerta", "SENAPRED consultado; sin alertas detectadas para tus zonas")
    except Exception as e: return respuesta("sin_datos", "SENAPRED falló: " + describir_error(e))

def leer_shoa():
    for url in ("https://snamchile.cl/", "https://www.shoa.cl/php/tsunami.php", "https://www.shoa.cl/"):
        try:
            out = subprocess.run(["curl","-sL","--max-time","12","-A","Mozilla/5.0",url], capture_output=True, text=True)
            if out.returncode == 0 and out.stdout.strip():
                low = limpiar_html(out.stdout).lower()
                if any(k in low for k in ("no hay alerta","sin alerta","normalidad")):
                    return respuesta("sin_alerta", "SHOA/SNAM: sin alerta de tsunami")
                if any(k in low for k in ("alerta de tsunami","amenaza de tsunami","evacuación","evacuacion")):
                    return respuesta("con_alerta", "Posible alerta de tsunami: revisar boletín SHOA/SNAM", ["Revisar snamchile.cl"])
        except Exception: continue
    return respuesta("sin_datos", "SHOA/SNAM bloqueó lectura automática; revisar snamchile.cl")

def leer_noaa_tsunami():
    ns = {"a": "http://www.w3.org/2005/Atom"}; textos, leidos, ultimo_error = [], 0, None
    for url in ("https://www.tsunami.gov/events/xml/PHEBAtom.xml", "https://www.tsunami.gov/events/xml/PAAQAtom.xml"):
        try:
            root = ET.fromstring(_get(url, timeout=15).content); leidos += 1
            for e in root.findall("a:entry", ns): textos.append(limpiar_html(" ".join(e.itertext())))
        except Exception as e: ultimo_error = e
    if not leidos: return respuesta("sin_datos", "NOAA tsunami no respondió: " + describir_error(ultimo_error))
    claves = ["tsunami warning","tsunami watch","tsunami advisory","tsunami threat"]
    activas = [t[:160] for t in textos if any(k in re.sub(r"(there is no|no) tsunami (warning|watch|advisory|threat)"," ",t.lower()) for k in claves)]
    con_chile = [t for t in activas if "chile" in t.lower()]
    return respuesta("con_alerta", "Boletín PTWC/NTWC menciona Chile; confirmar en snamchile.cl", con_chile[:3]) if con_chile else respuesta("sin_alerta", "Sin mención a Chile en PTWC/NTWC; ver SNAM")

def leer_emsc():
    eventos = [e for e in fetch_emsc() if en_zona_chile(e.get("lat"), e.get("lon"))]
    if not eventos: return respuesta("sin_alerta", "EMSC: sin sismos M4+ en Chile")
    eventos.sort(key=lambda e: e.get("ts") or 0, reverse=True)
    return respuesta("sin_alerta", "Últimos EMSC: " + "; ".join(f"M{e['mag']} {e['place']}" for e in eventos[:3]))

def leer_sernageomin():
    try:
        alertas = fetch_sernageomin()
        return respuesta("con_alerta", "RNVV: alertas detectadas", alertas[:5]) if alertas else respuesta("sin_alerta", "RNVV consultada; sin alertas distintas de verde en la zona")
    except Exception as e: return respuesta("sin_datos", "RNVV falló: " + describir_error(e))

def leer_redmeteo_alert():
    d = leer_previo("redmeteo.json") or {}
    ests = d.get("estaciones", []); ok = [e for e in ests if e.get("ok")]
    if not ok: return respuesta("sin_datos", "RedMeteo sin estaciones con datos")
    info = f"{len(ok)}/{len(ests)} estaciones con datos"
    if ok[0].get("temperatura") is not None: info += f"; {ok[0]['nombre']}: {ok[0]['temperatura']}°C"
    return respuesta("sin_alerta", info)

LECTORES_ALERTA = {"meteochile": leer_meteochile, "onemi": leer_senapred, "redmeteo": leer_redmeteo_alert,
                   "shoa": leer_shoa, "noaa_tsunami": leer_noaa_tsunami, "emsc": leer_emsc, "sernageomin": leer_sernageomin}

def construir_alertas(ahora, estado):
    fuentes = {}
    for fid in FUENTES_ALERTA:
        try:
            fuentes[fid] = LECTORES_ALERTA[fid]()
            estado["fuentes"][f"alerta/{fid}"] = "ok"
        except Exception as e:
            err = describir_error(e)
            fuentes[fid] = respuesta("sin_datos", "Lectura falló: " + err)
            estado["fuentes"][f"alerta/{fid}"] = "error: " + err
    return {"actualizado": ahora, "fuentes": fuentes}

def indicadores(om):
    d, cur = om["daily"], om["current"]
    heladas = sum(1 for t in d["temperature_2m_min"][:3] if t is not None and t < 2)
    et0, lluvia = d["et0_fao_evapotranspiration"][:7], d["precipitation_sum"][:7]
    incompleto = any(x is None for x in et0 + lluvia)
    et0_t = None if any(x is None for x in et0) else round(sum(et0), 1)
    lluvia_t = None if any(x is None for x in lluvia) else round(sum(lluvia), 1)
    balance = None if incompleto else round(lluvia_t - et0_t, 1)
    uv_actual = uv_hora_max = None
    hourly = om.get("hourly") or {}; htimes = hourly.get("time") or []; huv = hourly.get("uv_index") or []
    if htimes and huv:
        ahora_local = datetime.now(TZ).strftime("%Y-%m-%dT%H:00")
        if ahora_local in htimes: uv_actual = huv[htimes.index(ahora_local)]
        hoy = ahora_local[:10]
        pares = [(tm, v) for tm, v in zip(htimes, huv) if tm.startswith(hoy) and v is not None]
        if pares: uv_hora_max = max(pares, key=lambda x: x[1])[0][11:16]
    t, hr, v = cur.get("temperature_2m"), cur.get("relative_humidity_2m"), cur.get("wind_speed_10m")
    riesgo = None if None in (t, hr, v) else (t >= 28 and hr <= 25 and v >= 20)
    return {"noches_con_helada_3d": heladas, "evapotranspiracion_7d_mm": et0_t, "lluvia_pronostico_7d_mm": lluvia_t,
            "balance_hidrico_7d_mm": balance, "dato_incompleto": incompleto,
            "uv_maximo_hoy": d["uv_index_max"][0], "uv_actual": uv_actual, "uv_hora_max": uv_hora_max,
            "riesgo_incendio_simple": riesgo}

def write_sec(archivo, clave_estado, fn, k1, k2, ahora, estado):
    prev = leer_previo(archivo) or {}
    try:
        data = fn()
        guardar(archivo, {"actualizado": ahora, k1: data, k2: data})
        estado["fuentes"][clave_estado] = "ok"
    except Exception as e:
        err = describir_error(e)
        estado["fuentes"][clave_estado] = "error: " + err
        data = prev.get(k1) if isinstance(prev, dict) else []
        if data is None and isinstance(prev, dict): data = prev.get(k2)
        data = data or []
        guardar(archivo, {"actualizado": prev.get("actualizado") if isinstance(prev, dict) else None,
                          k1: data, k2: data, "error_ultimo": err})

def main():
    ahora = datetime.now().astimezone().isoformat(timespec="seconds")
    estado = {"actualizado": ahora, "fuentes": {}}

    write_sec("mareas.json", "mareas", fetch_mareas, "puertos", "mareas", ahora, estado)
    write_sec("armada.json", "armada", fetch_armada, "avisos", "armada", ahora, estado)
    write_sec("montana.json", "montana", fetch_montana, "puntos", "montana", ahora, estado)
    write_sec("dmc_rss.json", "dmc_rss", fetch_dmc_rss, "avisos", "dmc_rss", ahora, estado)
    write_sec("sinca.json", "sinca", fetch_sinca, "estaciones", "sinca", ahora, estado)
    write_sec("sernageomin.json", "sernageomin", fetch_sernageomin, "alertas", "sernageomin", ahora, estado)
    write_sec("redmeteo.json", "redmeteo", fetch_redmeteo, "estaciones", "estaciones", ahora, estado)
    write_sec("metar.json", "metar", fetch_metar, "estaciones", "estaciones", ahora, estado)
    write_sec("osm_estaciones.json", "osm", fetch_osm, "estaciones", "estaciones", ahora, estado)
    write_sec("inia.json", "inia", fetch_inia, "estaciones", "estaciones", ahora, estado)
    write_sec("conaf.json", "conaf", fetch_conaf, "eventos", "eventos", ahora, estado)
    write_sec("viento_grid.json", "viento_grid", fetch_viento_grid, "puntos", "puntos", ahora, estado)
    write_sec("mar.json", "mar", fetch_mar, "focos", "focos", ahora, estado)

    try:
        guardar("enso.json", fetch_enso())
        estado["fuentes"]["enso"] = "ok"
    except Exception as e:
        estado["fuentes"]["enso"] = "error: " + describir_error(e)

    try:
        res = fetch_firms(); guardar("firms.json", {"actualizado": ahora, **res}); estado["fuentes"]["firms"] = "ok"
    except Exception as e:
        estado["fuentes"]["firms"] = "error: " + describir_error(e)
        prev = leer_previo("firms.json") or {"actualizado": None, "detecciones_24h": 0, "confiables": 0, "focos": []}
        prev["error_ultimo"] = describir_error(e); guardar("firms.json", prev)

    try:
        eventos, errores, sin_coords = fetch_sismos()
        guardar("sismos.json", {"actualizado": ahora, "eventos": eventos, "errores": errores, "csn_sin_coords": sin_coords})
        estado["fuentes"]["sismos"] = "ok" if not errores else "parcial: " + "; ".join(errores)
    except Exception as e:
        estado["fuentes"]["sismos"] = "error: " + describir_error(e)
        prev = leer_previo("sismos.json") or {"actualizado": None, "eventos": []}
        prev["errores"] = [describir_error(e)]; guardar("sismos.json", prev)

    partes = {}
    for clave, fn in (("gdacs", fetch_gdacs), ("ems", fetch_ems), ("eonet", fetch_eonet), ("reliefweb", fetch_reliefweb)):
        try:
            partes[clave] = fn(); estado["fuentes"][clave] = "ok"
        except Exception as e:
            partes[clave] = []; estado["fuentes"][clave] = "error: " + describir_error(e)
    guardar("copernicus.json", {
        "actualizado": ahora,
        "cams": {"fuente": "Open-Meteo Air Quality (CAMS/Copernicus)"},
        "gdacs": {"eventos": partes["gdacs"]},
        "ems": {"activaciones": partes["ems"]},
        "eonet": {"eventos": partes["eonet"]},
        "reliefweb": {"desastres": partes["reliefweb"]},
    })

    for idx, (nombre, c) in enumerate(COMUNAS.items()):
        if idx: time.sleep(0.6)
        archivo = slug(nombre); previo = leer_previo(archivo) or {}; avisos = []
        try:
            om = validar_openmeteo(fetch_openmeteo(c["lat"], c["lon"]))
            estado["fuentes"][f"openmeteo/{nombre}"] = "ok"
        except Exception as e:
            estado["fuentes"][f"openmeteo/{nombre}"] = "error: " + describir_error(e)
            om = previo.get("openmeteo")
            if om is None:
                print(f"[{nombre}] sin Open-Meteo ni respaldo; omitida"); continue
            avisos.append("openmeteo")
        hourly = (om.get("hourly") if isinstance(om, dict) else None) or {}
        if not (hourly.get("time")):
            try:
                hourly = fetch_openmeteo_hourly(c["lat"], c["lon"])
                if isinstance(om, dict): om["hourly"] = hourly
                estado["fuentes"][f"hourly/{nombre}"] = "ok"
            except Exception as e:
                estado["fuentes"][f"hourly/{nombre}"] = "error: " + describir_error(e)
        out = {"comuna": nombre, "lat": c["lat"], "lon": c["lon"],
               "unidades": {"temperatura":"°C","humedad":"%","viento":"km/h","lluvia":"mm","pm":"µg/m³"},
               "openmeteo": om, "hourly": hourly, "indicadores": indicadores(om),
               "actualizado": previo.get("actualizado", ahora) if "openmeteo" in avisos and previo else ahora}
        for k, fn in (("ecmwf", lambda: fetch_modelo_openmeteo(c["lat"], c["lon"], "ecmwf_ifs025")),
                      ("gfs", lambda: fetch_modelo_openmeteo(c["lat"], c["lon"], "gfs_seamless")),
                      ("met_no", lambda: fetch_met(c["lat"], c["lon"])),
                      ("calidad_aire", lambda: fetch_calidad_aire(c["lat"], c["lon"])),
                      ("agro", lambda: fetch_agro(c["lat"], c["lon"], nombre, slug_id(nombre)))):
            try:
                out[k] = fn(); estado["fuentes"][f"{k}/{nombre}"] = "ok"
            except Exception as e:
                estado["fuentes"][f"{k}/{nombre}"] = "error: " + describir_error(e)
                if previo.get(k) is not None: out[k] = previo[k]; avisos.append(k)
                else: out[k] = None
        if c["costera"]:
            try:
                out["oleaje"] = fetch_oleaje(c["lat"], c["lon"]); estado["fuentes"][f"oleaje/{nombre}"] = "ok"
            except Exception as e:
                estado["fuentes"][f"oleaje/{nombre}"] = "error: " + describir_error(e)
                if previo.get("oleaje") is not None: out["oleaje"] = previo["oleaje"]; avisos.append("oleaje")
        if avisos: out["avisos"] = [f"{k}: se usó último dato válido" for k in avisos]
        guardar(archivo, out)
        print(f"[{nombre}] guardado" + (f" (respaldo: {', '.join(avisos)})" if avisos else ""))

    guardar("alertas.json", construir_alertas(ahora, estado))
    guardar("estado.json", estado)
    fallas = {k: v for k, v in estado["fuentes"].items() if v != "ok"}
    for k, v in fallas.items(): print(f"  {k}: {v}")
    print(f"Listo. Fuentes con error/aviso: {len(fallas)}")

if __name__ == "__main__":
    main()
