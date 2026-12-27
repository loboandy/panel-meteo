from pathlib import Path
import re

p = Path.home() / "Proyectos/sismos/scripts/fetch_datos_v4.py"
t = p.read_text(encoding="utf-8")

# 1) Reemplazar parse_redmeteo_html y fetch_redmeteo
start = t.index("def parse_redmeteo_html(")
end = t.index("def fetch_inia(")

nuevo_redmeteo = '''def parse_redmeteo_html(raw):
    # Quitamos tags SIN meter espacios para no romper números como 20.6
    txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = re.sub(r"\\s+", " ", html.unescape(txt)).strip()

    res = {}
    m = re.search(r"(-?\\d+(?:[.,]\\d+)?)\\s*(?:°C|ºC)", txt, re.I)
    if not m:
        m = re.search(r"Temperatura[^0-9-]*(-?\\d+(?:[.,]\\d+)?)", txt, re.I)
    res["temperatura"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Humedad[^0-9]*([0-9]+(?:[.,][0-9]+)?)\\s*%", txt, re.I) or re.search(r"([0-9]+(?:[.,][0-9]+)?)\\s*%", txt)
    res["humedad"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Viento[^0-9]*([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["viento"] = parse_float(m.group(1)) if m else None

    m = re.search(r"Radiaci[oó]n[^0-9]*([0-9]+(?:[.,][0-9]+)?)", txt, re.I)
    res["radiacion"] = parse_float(m.group(1)) if m else None

    m = re.search(r"hace\\s*(\\d+)\\s*minutos?", txt, re.I)
    res["hace_min"] = int(m.group(1)) if m else None

    m = re.search(r"\\((\\d{1,2}:\\d{2}\\s*CLT[^)]*)\\)", txt, re.I)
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


'''
t = t[:start] + nuevo_redmeteo + t[end:]

# 2) Reemplazar leer_shoa
start = t.index("def leer_shoa():")
end = t.index("def leer_noaa_tsunami():")

nuevo_shoa = '''def leer_shoa():
    import subprocess
    urls = [
        "https://www.shoa.cl/php/tsunami.php",
        "https://snamchile.cl/",
        "https://www.shoa.cl/alerta-de-tsunami",
        "https://www.shoa.cl/",
    ]
    headers_nav = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
        "Referer": "https://www.google.com/",
    }
    err = None
    for url in urls:
        try:
            r = requests.get(url, headers=headers_nav, timeout=15)
            if r.status_code in (403, 429):
                out = subprocess.run(
                    ["curl", "-sL", "--max-time", "15", "-A", headers_nav["User-Agent"], url],
                    capture_output=True, text=True
                )
                if out.returncode != 0 or not out.stdout.strip():
                    raise RuntimeError(f"HTTP {r.status_code} y curl vacío")
                txt = limpiar_html(out.stdout)
            else:
                r.raise_for_status()
                txt = limpiar_html(r.text)
            low = txt.lower()
            if "no hay alerta" in low or "sin alerta" in low or "normalidad" in low:
                return {"estado": "sin_alerta", "alertas": [], "info": "SHOA/SNAM: sin alerta de tsunami detectada"}
            if "alerta de tsunami" in low or "amenaza de tsunami" in low or "evacuación" in low or "evacuacion" in low:
                return {"estado": "con_alerta", "alertas": ["Posible alerta de tsunami: revisar boletín SHOA/SNAM"], "info": "SHOA/SNAM consultado"}
            return {"estado": "sin_alerta", "alertas": [], "info": "SHOA/SNAM consultado; sin alerta vigente detectada"}
        except Exception as e:
            err = e
    raise RuntimeError(describir_error(err))


'''
t = t[:start] + nuevo_shoa + t[end:]

p.write_text(t, encoding="utf-8")
print("Parche aplicado a fetch_datos_v4.py")
