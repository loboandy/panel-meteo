#!/usr/bin/env python3
"""
Scraping de datos INIA desde agromet.cl
Extrae temperatura, lluvia, humedad, etc.
"""
import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime
from pathlib import Path
import subprocess

BASE_DIR = Path.home() / "Proyectos/sismos"
DATA_DIR = BASE_DIR / "data" / "clima"

def scrape_agromet_rio_claro():
    """Scraping de Río Claro - La Reserva"""
    try:
        url = "https://www.agromet.cl/estacion.html?codigo=RMCL0138"
        headers = {'User-Agent': 'Mozilla/5.0'}
        
        r = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(r.content, 'html.parser')
        
        # Buscar datos meteorológicos
        data = {
            "estacion": "Río Claro - La Reserva",
            "timestamp": datetime.now().isoformat(),
            "datos": {}
        }
        
        # Temperatura
        temp_elem = soup.find('span', string='Temperatura')
        if temp_elem:
            temp_val = temp_elem.find_next().text.strip()
            data["datos"]["temperatura"] = temp_val
        
        # Lluvia
        lluvia_elem = soup.find(string='Lluvia')
        if lluvia_elem:
            lluvia_val = lluvia_elem.find_next().text.strip()
            data["datos"]["lluvia"] = lluvia_val
        
        # Humedad
        hum_elem = soup.find(string='Humedad')
        if hum_elem:
            hum_val = hum_elem.find_next().text.strip()
            data["datos"]["humedad"] = hum_val
        
        return data
        
    except Exception as e:
        return {
            "estacion": "Río Claro - La Reserva",
            "timestamp": datetime.now().isoformat(),
            "error": str(e),
            "nota": "Scraping fallido - usar URL directo"
        }

def fetch_inia_data():
    """Descarga datos INIA con scraping"""
    
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Actualizando INIA con scraping...")
    
    # Intentar scraping
    rio_claro_data = scrape_agromet_rio_claro()
    
    # Guardar datos
    record = {
        "timestamp": datetime.now().isoformat(),
        "rio_claro": rio_claro_data,
        "urls": {
            "rio_claro": "https://www.agromet.cl/?region=Maule&comuna=Molina&estacion=Rio+Claro+-+La+Reserva",
            "santa_rita": "https://www.agromet.cl/?region=Maule&comuna=Molina&estacion=Santa+Rita+-+Porvenir"
        },
        "estado": "OK"
    }
    
    output_file = DATA_DIR / "inia_data.json"
    
    with open(output_file, "w") as f:
        json.dump(record, f, indent=2)
    
    print(f"✓ INIA actualizado: {output_file}")
    
    # Notificación
    try:
        subprocess.run(["notify-send", "✓ Panel Geofísico: INIA actualizado"], timeout=5)
    except:
        pass

if __name__ == "__main__":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fetch_inia_data()
