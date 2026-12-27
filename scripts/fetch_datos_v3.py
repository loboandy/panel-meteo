#!/usr/bin/env python3
"""
Recolector del Panel Meteorológico y Geofísico — versión 3.

Cambios respecto de v2 (ver revisión técnica):
  - Los JSON se escriben en public/data/panel/. El servidor web sirve SOLO public/,
    así .env y el resto del proyecto no quedan accesibles desde la red.
  - La clave FIRMS se oculta en cualquier mensaje de error guardado.
  - La respuesta de FIRMS se valida antes de contar detecciones.
  - Si una fuente falla, se conserva el último dato válido y se marca como aviso.
  - Los días sin dato no se cuentan como cero: el balance queda vacío y se marca.
  - Hora con zona horaria local.
  - Reintentos con espera creciente y pausa entre comunas.

Uso manual:  python3 scripts/fetch_datos_v3.py
"""
import csv
import io
import json
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests

BASE = Path.home() / "Proyectos/sismos"
PUBLIC = BASE / "public"            # única carpeta que sirve el servidor web
DATA = PUBLIC / "data" / "panel"    # el dashboard lee desde aquí
ENV_FILE = BASE / ".env"            # fuera de public/: nunca se sirve
TIMEOUT = 20
REINTENTOS = 2
PAUSA_ENTRE_COMUNAS = 1.0

UNIDADES = {
    "temperatura": "°C", "humedad": "%", "viento": "km/h", "lluvia": "mm",
    "evapotranspiracion": "mm", "pm": "µg/m³", "oleaje": "m", "periodo": "s",
    "viento_met": "m/s",
}
ESTADOS_ALERTA = {"sin_datos", "sin_alerta", "con_alerta"}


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
FIRMS_KEY = ENV.get("FIRMS_KEY", "")
CONTACT = ENV.get("CONTACT_EMAIL", "otweed@localhost")
HEADERS = {"User-Agent": f"PanelGeofisico/1.0 ({CONTACT})"}

COMUNAS = {
    "Talca":        {"lat": -35.4264, "lon": -71.6554},
    "Cumpeo":       {"lat": -35.26,   "lon": -71.27},
    "Río Claro":    {"lat": -35.31,   "lon": -71.28},
    "Molina":       {"lat": -35.12,   "lon": -71.28},
    "Curicó":       {"lat": -34.98,   "lon": -71.24},
    "Constitución": {"lat": -35.33,   "lon": -72.42},
    "Chillán":      {"lat": -36.61,   "lon": -72.10},
    "Talcahuano":   {"lat": -36.72,   "lon": -73.12},
    "Hualpén":      {"lat": -36.80,   "lon": -73.15},
    "Concepción":   {"lat": -36.83,   "lon": -73.05},
    "Rapa Nui":     {"lat": -27.15,   "lon": -109.43},
}
COSTERAS = {"Constitución", "Talcahuano", "Hualpén", "Concepción", "Rapa Nui"}
BBOXS_FIRMS = [
    (-74.0, -38.0, -70.5, -34.5),
    (-110.0, -28.0, -108.5, -26.0),
]

# Fuentes de alerta que el dashboard muestra. Sin lector verificado quedan en "sin_datos".
FUENTES_ALERTA = [
    "meteochile", "onemi", "redmeteo",
    "shoa", "noaa_tsunami", "emsc", "sernageomin",
]


# ---------- SEGURIDAD Y ERRORES ----------

def limpiar(texto):
    """Quita la clave FIRMS de cualquier texto antes de guardarlo."""
    if FIRMS_KEY:
        texto = texto.replace(FIRMS_KEY, "***")
    return texto


def describir_error(e):
    return limpiar(f"{type(e).__name__}: {e}")


def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return s.lower().replace(" ", "-") + ".json"


# ---------- RED CON REINTENTOS ----------

def _get(url, params=None):
    """GET con reintentos solo para fallas de red o errores 5xx. Los 4xx no se reintentan."""
    for intento in range(REINTENTOS + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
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


def get_json(url, params=None):
    return _get(url, params).json()


# ---------- FUENTES DE CLIMA ----------

def fetch_openmeteo(lat, lon):
    return get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "timezone": "America/Santiago", "forecast_days": 10,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "daily": ",".join([
            "weather_code", "temperature_2m_max", "temperature_2m_min",
            "precipitation_sum", "precipitation_probability_max",
            "et0_fao_evapotranspiration", "uv_index_max",
        ]),
    })


def validar_openmeteo(om):
    """Rechaza respuestas incompletas o con valores imposibles."""
    cur = om.get("current")
    d = om.get("daily")
    if not isinstance(cur, dict) or not isinstance(d, dict):
        raise ValueError("respuesta sin bloques current/daily")
    n = len(d.get("time", []))
    if n < 7:
        raise ValueError(f"pronóstico con solo {n} días")
    for k in ("temperature_2m_max", "temperature_2m_min", "precipitation_sum",
              "et0_fao_evapotranspiration", "uv_index_max", "weather_code"):
        if k not in d or len(d[k]) != n:
            raise ValueError(f"campo {k} ausente o de largo distinto")
    t = cur.get("temperature_2m")
    if t is None or not (-50 <= t <= 50):
        raise ValueError(f"temperatura actual fuera de rango: {t}")
    h = cur.get("relative_humidity_2m")
    if h is None or not (0 <= h <= 100):
        raise ValueError(f"humedad fuera de rango: {h}")
    w = cur.get("wind_speed_10m")
    if w is None or w < 0:
        raise ValueError(f"viento inválido: {w}")
    return om


def fetch_met(lat, lon):
    d = get_json("https://api.met.no/weatherapi/locationforecast/2.0/compact",
                 {"lat": round(lat, 4), "lon": round(lon, 4)})
    s = d["properties"]["timeseries"][0]
    det = s["data"]["instant"]["details"]
    return {
        "temperatura": det.get("air_temperature"),
        "viento_ms": det.get("wind_speed"),
        "humedad": det.get("relative_humidity"),
        "hora_modelo": s["time"],
    }


def fetch_oleaje(lat, lon):
    return get_json("https://marine-api.open-meteo.com/v1/marine", {
        "latitude": lat, "longitude": lon,
        "current": "wave_height,wave_period",
        "timezone": "America/Santiago",
    })


def fetch_calidad_aire(lat, lon):
    return get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
        "latitude": lat, "longitude": lon,
        "current": "pm2_5,pm10",
        "timezone": "America/Santiago",
    })


def fetch_firms():
    if not FIRMS_KEY:
        raise RuntimeError("falta FIRMS_KEY en .env")

    filas = []
    vistos = set()
    cabecera_valida = False

    for w, s, e, n in BBOXS_FIRMS:
        url = (f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
               f"{FIRMS_KEY}/VIIRS_SNPP_NRT/{w},{s},{e},{n}/1")
        texto = _get(url).text.strip()
        if not texto:
            continue
        cabecera = [c.strip().lower() for c in next(csv.reader([texto.splitlines()[0]]))]
        if "latitude" not in cabecera or "confidence" not in cabecera:
            raise ValueError("FIRMS no devolvió detecciones (revisar FIRMS_KEY)")
        cabecera_valida = True
        for f in csv.DictReader(io.StringIO(texto)):
            clave = (f.get("latitude"), f.get("longitude"), f.get("acq_date"), f.get("acq_time"))
            if clave not in vistos:
                vistos.add(clave)
                filas.append(f)

    if not cabecera_valida:
        raise ValueError("FIRMS respondió vacío en todos los sectores")

    def confiable(c):
        c = str(c).strip().lower()
        return c in ("h", "n") or (c.isdigit() and int(c) >= 50)

    return {
        "detecciones_24h": len(filas),
        "confiables": sum(1 for f in filas if confiable(f.get("confidence", ""))),
    }


# ---------- INDICADORES ----------

def indicadores(om):
    d = om["daily"]
    cur = om["current"]

    heladas = sum(1 for t in d["temperature_2m_min"][:3] if t is not None and t < 2)
    et0 = d["et0_fao_evapotranspiration"][:7]
    lluvia = d["precipitation_sum"][:7]

    # Si falta un día, no se asume cero: el total queda vacío y se marca.
    incompleto = any(x is None for x in et0 + lluvia)
    et0_total = None if any(x is None for x in et0) else round(sum(et0), 1)
    lluvia_total = None if any(x is None for x in lluvia) else round(sum(lluvia), 1)
    balance = None if incompleto else round(lluvia_total - et0_total, 1)

    # Indicador simple de incendio. NO es el FWI oficial.
    riesgo_incendio = (
        cur["temperature_2m"] >= 28
        and cur["relative_humidity_2m"] <= 25
        and cur["wind_speed_10m"] >= 20
    )

    return {
        "noches_con_helada_3d": heladas,
        "evapotranspiracion_7d_mm": et0_total,
        "lluvia_pronostico_7d_mm": lluvia_total,
        "balance_hidrico_7d_mm": balance,
        "dato_incompleto": incompleto,
        "uv_maximo_hoy": d["uv_index_max"][0],
        "riesgo_incendio_simple": riesgo_incendio,
    }


# ---------- ALERTAS ----------
# Cada lector debe devolver ("con_alerta", [textos]) o ("sin_alerta", []).
# Sin lector verificado, la fuente queda en "sin_datos".
LECTORES_ALERTA = {
    # "shoa": leer_shoa,              # pendiente: verificar formato del SHOA
    # "noaa_tsunami": leer_noaa,      # pendiente: verificar feed de tsunami.gov
    # "meteochile": leer_meteochile,  # pendiente: verificar formato de alertas
}


def construir_alertas(ahora, estado):
    fuentes = {}
    for fid in FUENTES_ALERTA:
        lector = LECTORES_ALERTA.get(fid)
        if lector is None:
            fuentes[fid] = {"estado": "sin_datos", "alertas": []}
            continue
        try:
            estado_fuente, textos = lector()
            if estado_fuente not in ESTADOS_ALERTA:
                raise ValueError(f"estado desconocido: {estado_fuente}")
            fuentes[fid] = {"estado": estado_fuente, "alertas": textos}
            estado["fuentes"][f"alerta/{fid}"] = "ok"
        except Exception as e:
            fuentes[fid] = {"estado": "sin_datos", "alertas": []}
            estado["fuentes"][f"alerta/{fid}"] = "error: " + describir_error(e)
    return {"actualizado": ahora, "fuentes": fuentes}


# ---------- GUARDADO ----------

def guardar(nombre, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / (nombre + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DATA / nombre)  # reemplazo atómico


def leer_previo(nombre):
    p = DATA / nombre
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def obtener(clave, fn, previo, estado, etiqueta, avisos):
    """Ejecuta una fuente. Si falla, usa el último valor válido guardado y lo anota."""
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


def main():
    ahora = datetime.now().astimezone().isoformat(timespec="seconds")
    estado = {"actualizado": ahora, "fuentes": {}}

    for idx, (nombre, c) in enumerate(COMUNAS.items()):
        if idx:
            time.sleep(PAUSA_ENTRE_COMUNAS)

        archivo = slug(nombre)
        previo = leer_previo(archivo)
        avisos = []

        om = obtener("openmeteo",
                     lambda: validar_openmeteo(fetch_openmeteo(c["lat"], c["lon"])),
                     previo, estado, f"openmeteo/{nombre}", avisos)
        if om is None:
            print(f"[{nombre}] sin datos de Open-Meteo y sin respaldo: archivo no actualizado")
            estado["fuentes"][f"comuna/{nombre}"] = "omitida"
            continue

        out = {
            "comuna": nombre, "lat": c["lat"], "lon": c["lon"],
            "unidades": UNIDADES,
            "openmeteo": om,
            "indicadores": indicadores(om),
        }
        # Si se usó respaldo, la hora es la del dato real, no la de esta ejecución
        if "openmeteo" in avisos and previo:
            out["actualizado"] = previo.get("actualizado", ahora)
        else:
            out["actualizado"] = ahora

        out["met_no"] = obtener("met_no", lambda: fetch_met(c["lat"], c["lon"]),
                                previo, estado, f"met_no/{nombre}", avisos)
        out["calidad_aire"] = obtener("calidad_aire", lambda: fetch_calidad_aire(c["lat"], c["lon"]),
                                      previo, estado, f"aire/{nombre}", avisos)
        if nombre in COSTERAS:
            out["oleaje"] = obtener("oleaje", lambda: fetch_oleaje(c["lat"], c["lon"]),
                                    previo, estado, f"oleaje/{nombre}", avisos)

        if avisos:
            out["avisos"] = [f"{k}: se usó el último dato válido" for k in avisos]

        guardar(archivo, out)
        print(f"[{nombre}] guardado" + (f" (respaldo: {', '.join(avisos)})" if avisos else ""))

    try:
        guardar("firms.json", {"actualizado": ahora, **fetch_firms()})
        estado["fuentes"]["firms"] = "ok"
    except Exception as e:
        estado["fuentes"]["firms"] = "error: " + describir_error(e)
    print("[FIRMS]", estado["fuentes"]["firms"])

    alertas = construir_alertas(ahora, estado)
    guardar("alertas.json", alertas)
    pendientes = [k for k, v in alertas["fuentes"].items() if v["estado"] == "sin_datos"]
    print(f"[ALERTAS] sin lector verificado: {', '.join(pendientes)}")

    guardar("estado.json", estado)
    errores = sum(1 for v in estado["fuentes"].values() if v != "ok")
    print(f"Listo. Fuentes con error: {errores}")


if __name__ == "__main__":
    main()
