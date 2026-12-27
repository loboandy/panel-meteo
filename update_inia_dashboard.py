#!/usr/bin/env python3
"""
Lee inia_data.json y actualiza el HTML del dashboard con datos en tiempo real
"""
import json
from pathlib import Path

BASE_DIR = Path.home() / "Proyectos/sismos"

def update_dashboard_with_inia():
    """Actualiza dashboard.html con datos INIA"""
    
    # Leer datos INIA
    inia_file = BASE_DIR / "data" / "clima" / "inia_data.json"
    
    try:
        with open(inia_file, "r") as f:
            inia_data = json.load(f)
        
        # Extraer datos
        rio_claro = inia_data.get("rio_claro", {}).get("datos", {})
        timestamp = inia_data.get("timestamp", "")
        
        # Crear HTML con datos
        inia_html = f"""
        <div class="panel">
            <h2>🌾 Río Claro - La Reserva (INIA)</h2>
            <div class="panel-content">
                <p><strong>Estación agrícola — TU ZONA</strong></p>
                <div class="metric">
                    <span class="label">Ubicación</span>
                    <span class="value">~10 km Cumpeo</span>
                </div>
                <div class="metric">
                    <span class="label">Temperatura</span>
                    <span class="value">{rio_claro.get('temperatura', '--')} °C</span>
                </div>
                <div class="metric">
                    <span class="label">Lluvia</span>
                    <span class="value">{rio_claro.get('lluvia', '--')} mm</span>
                </div>
                <div class="metric">
                    <span class="label">Humedad</span>
                    <span class="value">{rio_claro.get('humedad', '--')} %</span>
                </div>
            </div>
            <a href="https://agromet.cl" target="_blank" class="btn-agromet">📊 Abrir agromet.cl</a>
            <div class="status-badge status-ok">✓ Última actualización: {timestamp}</div>
        </div>
        """
        
        print(inia_html)
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    update_dashboard_with_inia()
