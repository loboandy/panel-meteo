# 🌤️ Panel Meteorológico — Maule · Biobío · Rapa Nui

[![GitHub Pages](https://img.shields.io/badge/Demo-GitHub%20Pages-4f6bed?logo=github)](https://loboandy.github.io/panel-meteo/dashboard.html)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PWA](https://img.shields.io/badge/PWA-Ready-5A0FC8?logo=pwa)](https://web.dev/progressive-web-apps/)
[![License](https://img.shields.io/badge/Uso-Personal%20%2F%20Educativo-lightgrey)](#-licencia)

**Español** | [English](#-english)

Panel meteorológico, atmosférico y geofísico de código abierto orientado a tres zonas específicas de Chile:

- **Región del Maule:** Talca, Río Claro, Cumpeo, Molina, Curicó y Constitución.
- **Región del Biobío:** Provincia de Concepción (Concepción, Talcahuano, Hualpén, Lirquén) y Chillán.
- **Región de Valparaíso (insular):** Rapa Nui (Hanga Roa / Mataveri).

> 🔗 **Acceso público (24/7, sin depender de un PC local):**  
> **https://loboandy.github.io/panel-meteo/dashboard.html**  
> *(También disponible en la raíz si existe `public/index.html`: https://loboandy.github.io/panel-meteo/)*

El proyecto está diseñado para ejecutarse de forma **totalmente autónoma en la nube** mediante **GitHub Actions + GitHub Pages**, actualizando los datos automáticamente y funcionando incluso cuando el computador de desarrollo está apagado.

---

## ✨ Características principales

- **Clima actual y pronóstico a 10 días** con doble modelo de contraste (Open-Meteo + MET Norway).
- **Indicadores agroclimáticos y de riesgo simple:** riesgo de heladas a 3 días, balance hídrico a 7 días, índice UV máximo y riesgo básico de incendio.
- **Estaciones METAR reales (NOAA / AviationWeather):** `SCTL` Talca/Panguilemo, `SCIC` Curicó, `SCIE` Concepción/Carriel Sur, `SCCH` Chillán y `SCIP` Rapa Nui/Mataveri.
- **Calidad del aire y atmósfera (Copernicus CAMS vía Open-Meteo):** PM2.5, PM10, NO₂, O₃, SO₂, CO, AOD, polvo, UV y AQI (EE.UU. y Europa).
- **Oleaje y condiciones marinas (Open-Meteo Marine):** altura y período de ola, dirección, swell y temperatura superficial del mar.
- **Focos de calor e incendios:** NASA FIRMS (VIIRS) para Maule/Biobío y Rapa Nui + capa satelital NASA GIBS.
- **Alertas y eventos oficiales:** MeteoChile, SENAPRED/ONEMI, RedMeteo, SHOA/SNAM, NOAA PTWC/NTWC, SERNAGEOMIN/OVDAS, GDACS y Copernicus EMS.
- **Sismos recientes (M4+):** combinación y deduplicación de USGS, EMSC y CSN/Gael Cloud.
- **Estaciones en terreno:** RedMeteo/SERVIMET (Faro Punta Hualpén `RMCL0139`, Talcahuano `RMCL0137`, Lirquén `RMCL0136`, Faro Isla Quiriquina `RMCL0138`), OpenStreetMap/Overpass e INIA Agromet.
- **Mapa meteorológico interactivo (Leaflet):** mapas base OSM, satélite Esri y Esri Canvas gris claro/oscuro; capas NASA GIBS, radar RainViewer, FIRMS, sismos, METAR, RedMeteo, OSM, viento y volcanes.
- **Interfaz pulida y PWA:** modo claro/oscuro con persistencia, diseño responsivo e instalación como app con Service Worker.

---

## 📡 Fuentes de datos

| Fuente | Datos | Clave |
| :--- | :--- | :--- |
| Open-Meteo / MET Norway | Clima, pronóstico 10d, viento, UV, ET0 | No requiere |
| Open-Meteo Air Quality / Marine | CAMS (calidad del aire), oleaje y mar | No requiere |
| NOAA AviationWeather | Estaciones METAR (`SCTL`, `SCIC`, `SCIE`, `SCCH`, `SCIP`) | No requiere |
| NASA FIRMS / GIBS | Focos de calor y nubes satelitales | `FIRMS_KEY` gratuita |
| RainViewer | Radar de precipitación | No requiere |
| USGS / EMSC / CSN (Gael) | Sismos M4+ | No requiere |
| RedMeteo / SERVIMET / OSM | Estaciones costeras y comunitarias | Lectura pública |
| INIA Agromet | Estaciones agrometeorológicas | Enlace oficial |
| MeteoChile / SENAPRED / SHOA / NOAA / SERNAGEOMIN | Alertas oficiales | Lectura pública |
| GDACS / Copernicus EMS | Eventos de desastre | No requiere |

---

## ⚙️ Despliegue 24/7 en la nube

1. Obtén una clave gratuita de NASA FIRMS en https://firms.modaps.eosdis.nasa.gov/api/map_key/
2. En el repo: **Settings → Secrets and variables → Actions → New repository secret**, crea `FIRMS_KEY` con tu clave (opcional: `CONTACT_EMAIL`).
3. En **Settings → Pages → Build and deployment → Source**, selecciona **GitHub Actions**.
4. El flujo `.github/workflows/panel.yml` corre cada 15 minutos, ejecuta `scripts/fetch_datos_v4.py`, actualiza `public/data/panel/` y publica `public/` en GitHub Pages.

---

## ⚠️ Limitaciones conocidas

- **DMC/MeteoChile tiempo real:** requiere token `RE8011`; sin él se usan Open-Meteo, MET Norway, METAR y resúmenes públicos.
- **Scraping (SHOA, SENAPRED, RedMeteo, SERNAGEOMIN):** si cambian el HTML o bloquean IPs de GitHub Actions, se conserva el último dato válido y se anota en `estado.json`.
- **Rapa Nui:** sin RedMeteo/INIA ni monitoreo volcánico RNVV; se cubre con modelos, METAR `SCIP`, oleaje y alertas de tsunami.
- **NASA FIRMS:** requiere `FIRMS_KEY`.

---

## 📄 Licencia y créditos

Proyecto personal de código abierto para monitoreo meteorológico en Chile. Datos de Open-Meteo, MET Norway, NOAA AviationWeather, NASA FIRMS/GIBS, Copernicus CAMS/EMS, USGS, EMSC, CSN, SHOA/SNAM, SENAPRED, MeteoChile, RedMeteo, SERNAGEOMIN, GDACS, OpenStreetMap y RainViewer.

---
---

# 🌤️ Weather Panel — Maule · Biobío · Rapa Nui (Chile)

[![GitHub Pages](https://img.shields.io/badge/Demo-GitHub%20Pages-4f6bed?logo=github)](https://loboandy.github.io/panel-meteo/dashboard.html)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PWA](https://img.shields.io/badge/PWA-Ready-5A0FC8?logo=pwa)](https://web.dev/progressive-web-apps/)
[![License](https://img.shields.io/badge/Use-Personal%20%2F%20Educational-lightgrey)](#-license)

[Español](#-panel-meteorológico--maule--biobío--rapa-nui) | **English**

Open-source weather, atmospheric, and geophysical monitoring panel focused on three specific areas of Chile:

- **Maule Region:** Talca, Río Claro, Cumpeo, Molina, Curicó, and Constitución.
- **Biobío Region:** Concepción Province (Concepción, Talcahuano, Hualpén, Lirquén) and Chillán.
- **Valparaíso Region (insular):** Rapa Nui (Hanga Roa / Mataveri).

> 🔗 **Public access (24/7, independent of any local PC):**  
> **https://loboandy.github.io/panel-meteo/dashboard.html**  
> *(Also available at root if `public/index.html` is present: https://loboandy.github.io/panel-meteo/)*

The project is designed to run **fully autonomously in the cloud** using **GitHub Actions + GitHub Pages**, automatically refreshing data and remaining available even when the local development computer is turned off.

---

## ✨ Key Features

- **Current weather and 10-day forecast** with dual-model cross-checking (Open-Meteo + MET Norway).
- **Agro-climatic and simple hazard indicators:** 3-day frost risk, 7-day water balance, max UV index, and simple fire-weather risk.
- **Real METAR stations (NOAA / AviationWeather):** `SCTL` Talca/Panguilemo, `SCIC` Curicó, `SCIE` Concepción/Carriel Sur, `SCCH` Chillán, and `SCIP` Rapa Nui/Mataveri.
- **Air quality and atmosphere (Copernicus CAMS via Open-Meteo):** PM2.5, PM10, NO₂, O₃, SO₂, CO, AOD, dust, UV, and AQI.
- **Marine and wave conditions (Open-Meteo Marine):** wave height, period, direction, swell, and sea surface temperature.
- **Heatspots and wildfires:** NASA FIRMS (VIIRS) for Maule/Biobío and Rapa Nui + NASA GIBS satellite layer.
- **Official alerts and events:** MeteoChile, SENAPRED/ONEMI, RedMeteo, SHOA/SNAM, NOAA PTWC/NTWC, SERNAGEOMIN/OVDAS, GDACS, and Copernicus EMS.
- **Recent earthquakes (M4+):** merged and deduplicated feed from USGS, EMSC, and CSN/Gael Cloud.
- **Ground stations:** RedMeteo/SERVIMET (Faro Punta Hualpén `RMCL0139`, Talcahuano `RMCL0137`, Lirquén `RMCL0136`, Faro Isla Quiriquina `RMCL0138`), OpenStreetMap/Overpass, and INIA Agromet.
- **Interactive weather map (Leaflet):** OSM, Esri satellite, and Esri Canvas light/dark gray base layers; NASA GIBS, RainViewer radar, FIRMS, earthquakes, METAR, RedMeteo, OSM, wind arrows, and volcanoes.
- **Polished UI & PWA:** light/dark mode with persistence, responsive layout, and installable PWA with Service Worker.

---

## 📡 Data Sources

| Source | Data | Key |
| :--- | :--- | :--- |
| Open-Meteo / MET Norway | Weather, 10d forecast, wind, UV, ET0 | No key |
| Open-Meteo Air Quality / Marine | CAMS air quality, waves and sea | No key |
| NOAA AviationWeather | METAR stations (`SCTL`, `SCIC`, `SCIE`, `SCCH`, `SCIP`) | No key |
| NASA FIRMS / GIBS | Heatspots and satellite clouds | Free `FIRMS_KEY` |
| RainViewer | Precipitation radar | No key |
| USGS / EMSC / CSN (Gael) | M4+ earthquakes | No key |
| RedMeteo / SERVIMET / OSM | Coastal and community stations | Public read |
| INIA Agromet | Agro-meteorological stations | Official link |
| MeteoChile / SENAPRED / SHOA / NOAA / SERNAGEOMIN | Official alerts | Public read |
| GDACS / Copernicus EMS | Disaster events | No key |

---

## ⚙️ 24/7 Cloud Deployment

1. Get a free NASA FIRMS API key at https://firms.modaps.eosdis.nasa.gov/api/map_key/
2. In repo: **Settings → Secrets and variables → Actions → New repository secret**, add `FIRMS_KEY` (optional: `CONTACT_EMAIL`).
3. In **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**.
4. `.github/workflows/panel.yml` runs every 15 minutes, executes `scripts/fetch_datos_v4.py`, updates `public/data/panel/`, and publishes `public/` to GitHub Pages.

---

## ⚠️ Known Limitations

- **DMC/MeteoChile real-time:** requires `RE8011` token; otherwise Open-Meteo, MET Norway, METAR, and public alert summaries are used.
- **Scraping (SHOA, SENAPRED, RedMeteo, SERNAGEOMIN):** if upstream HTML changes or GitHub Actions IPs are blocked, the last valid snapshot is kept and logged in `estado.json`.
- **Rapa Nui:** no RedMeteo/INIA stations or RNVV volcano monitoring; covered by models, METAR `SCIP`, marine data, and tsunami alerts.
- **NASA FIRMS:** requires `FIRMS_KEY`.

---

## 📄 License & Credits

Personal open-source project for meteorological monitoring in Chile. Data from Open-Meteo, MET Norway, NOAA AviationWeather, NASA FIRMS/GIBS, Copernicus CAMS/EMS, USGS, EMSC, CSN, SHOA/SNAM, SENAPRED, MeteoChile, RedMeteo, SERNAGEOMIN, GDACS, OpenStreetMap, and RainViewer.
