// ============================================================
// Panel Meteorológico — Maule · Biobío · Rapa Nui
// Migración a TypeScript: config + utils + orquestación
// ============================================================
declare const Chart: any;
declare const L: any;

// ---------- CONFIGURACIÓN ----------
export interface Comuna { lat: number; lon: number; slug: string; costera: boolean; }
export interface Fuente { id: string; nombre: string; url: string; detalle: string; }

const COMUNAS: Record<string, Comuna> = {
  "Talca":        { lat:-35.4264, lon:-71.6554, slug:"talca",       costera:false },
  "Cumpeo":       { lat:-35.26,   lon:-71.27,   slug:"cumpeo",      costera:false },
  "Río Claro":    { lat:-35.31,   lon:-71.28,   slug:"rio-claro",   costera:false },
  "Molina":       { lat:-35.12,   lon:-71.28,   slug:"molina",      costera:false },
  "Curicó":       { lat:-34.98,   lon:-71.24,   slug:"curico",      costera:false },
  "Constitución": { lat:-35.33,   lon:-72.42,   slug:"constitucion",costera:true  },
  "Chillán":      { lat:-36.61,   lon:-72.10,   slug:"chillan",     costera:false },
  "Talcahuano":   { lat:-36.72,   lon:-73.12,   slug:"talcahuano",  costera:true  },
  "Hualpén":      { lat:-36.80,   lon:-73.15,   slug:"hualpen",     costera:true  },
  "Concepción":   { lat:-36.83,   lon:-73.05,   slug:"concepcion",  costera:true  },
  "Rapa Nui":     { lat:-27.15,   lon:-109.43,  slug:"rapa-nui",    costera:true  }
};

const REDMETEO_FALLBACK = [
  {nombre:"Hualpén — Faro Punta Hualpén",codigo:"RMCL0139",lat:-36.80,lon:-73.15},
  {nombre:"Talcahuano — Capitanía de Puerto",codigo:"RMCL0137",lat:-36.72,lon:-73.12},
  {nombre:"Lirquén — Capitanía de Puerto",codigo:"RMCL0136",lat:-36.73,lon:-72.98},
  {nombre:"Talcahuano — Faro Isla Quiriquina",codigo:"RMCL0138",lat:-36.62,lon:-73.07}
];

const VOLCANES = [
  {nombre:"Descabezado Grande",lat:-35.58,lon:-70.75},
  {nombre:"Cerro Azul",lat:-35.65,lon:-70.76},
  {nombre:"Nevados de Chillán",lat:-36.86,lon:-71.38},
  {nombre:"Copahue",lat:-37.85,lon:-71.17},
  {nombre:"Planchón-Peteroa",lat:-35.24,lon:-70.57}
];

const FUENTES_ALERTA: Fuente[] = [
  {id:"meteochile",nombre:"MeteoChile",url:"https://www.meteochile.gob.cl",detalle:"Alertas y pronósticos"},
  {id:"onemi",nombre:"ONEMI / SENAPRED",url:"https://www.senapred.cl",detalle:"Emergencias por región"},
  {id:"redmeteo",nombre:"RedMeteo",url:"https://redmeteo.cl",detalle:"Estaciones costeras"}
];

const FUENTES_GEO: Fuente[] = [
  {id:"shoa",nombre:"SHOA / SNAM (Chile)",url:"https://www.shoa.cl",detalle:"Alertas de tsunami en Chile"},
  {id:"noaa_tsunami",nombre:"NOAA · Tsunami",url:"https://www.tsunami.gov",detalle:"PTWC/NTWC"},
  {id:"emsc",nombre:"EMSC",url:"https://www.emsc-csem.org",detalle:"Sismos globales"},
  {id:"sernageomin",nombre:"SERNAGEOMIN · OVDAS",url:"https://www.sernageomin.cl",detalle:"Volcanes Maule y Biobío"}
];

const CLIMA: Record<number,string> = {0:"Despejado",1:"Mayormente despejado",2:"Parcialmente nublado",3:"Nublado",45:"Niebla",48:"Niebla con escarcha",51:"Llovizna ligera",53:"Llovizna",55:"Llovizna intensa",61:"Lluvia ligera",63:"Lluvia",65:"Lluvia intensa",71:"Nieve ligera",73:"Nieve",75:"Nieve intensa",80:"Chubascos",81:"Chubascos",82:"Chubascos intensos",95:"Tormenta",96:"Tormenta con granizo",99:"Tormenta fuerte"};
const ICONO: Record<number,string> = {0:"☀️",1:"🌤️",2:"⛅",3:"☁️",45:"🌫️",48:"🌫️",51:"🌦️",53:"🌦️",55:"🌧️",61:"🌧️",63:"🌧️",65:"⛈️",71:"🌨️",73:"🌨️",75:"❄️",80:"🌦️",81:"🌧️",82:"⛈️",95:"⛈️",96:"⛈️",99:"⛈️"};

const BASE_PANEL = "data/panel/";
const UMBRAL_HORAS = 2;

// ---------- ESTADO GLOBAL ----------
export interface AppState {
  map?: any;
  grupos: Record<string, any>;
  cacheGlobal: Record<string, any>;
  meteoChart: any;
  marChart: any;
  ensoChart: any;
  marFocoActivo: string;
}
export const S: AppState = { grupos:{}, cacheGlobal:{}, meteoChart:null, marChart:null, ensoChart:null, marFocoActivo:"maule" };

// ---------- UTILIDADES ----------
export function $(id: string): HTMLElement | null { return document.getElementById(id); }
export function esc(s: unknown): string {
  let x = String(s ?? "");
  x = x.replace(/[\u{1F1E6}-\u{1F1FF}]{2}/gu, "");
  return x.replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" } as Record<string,string>)[c]);
}
export function chip(el: HTMLElement | null, cls: string, txt: string): void {
  if (!el) return;
  el.className = "chip " + cls;
  el.textContent = txt;
}
export function distanciaKm(a: {lat:number;lon:number}|null|undefined, b: {lat:number;lon:number}|null|undefined): number {
  if (!a || !b) return 0;
  const R = 6371, t = (x:number) => x*Math.PI/180;
  const dLat = t(b.lat-a.lat), dLon = t(b.lon-a.lon);
  const h = Math.sin(dLat/2)**2 + Math.cos(t(a.lat))*Math.cos(t(b.lat))*Math.sin(dLon/2)**2;
  return 2*R*Math.asin(Math.sqrt(h));
}
export function horasDesde(iso: string|null|undefined): number {
  if (!iso) return Infinity;
  return (Date.now() - new Date(iso).getTime())/3600000;
}
export function fmt(n: number|null|undefined, dec = 0): string {
  return (n === null || n === undefined || isNaN(n)) ? "—" : Number(n).toFixed(dec);
}
export async function leerJSON(archivo: string): Promise<any> {
  const r = await fetch(BASE_PANEL + archivo + "?t=" + Date.now());
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
export function safe<T extends (...a:any[]) => any>(fn: T, ...args: Parameters<T>): void {
  try { fn(...args); } catch(e) { console.warn("render error en", fn.name, e); }
}
export function uvNivel(u: number|null|undefined): string {
  return (u == null || isNaN(u)) ? "—" : u>=11?"Extremo":u>=8?"Muy alto":u>=6?"Alto":u>=3?"Moderado":"Bajo";
}
export function dirTxt(deg: number|null|undefined): string {
  if (deg == null || isNaN(deg)) return "—";
  const d = ((Number(deg)%360)+360)%360;
  const names = ["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSO","SO","OSO","O","ONO","NO","NNO"];
  return `${fmt(d,0)}° (${names[Math.round(d/22.5)%16]})`;
}
export function douglasTxt(h: number|null|undefined): string {
  if (h == null) return "—";
  if (h < 0.1) return "calma";
  if (h < 0.5) return "marejadilla";
  if (h < 1.25) return "marejada";
  if (h < 2.5) return "fuerte marejada";
  if (h < 4) return "gruesa";
  if (h < 6) return "muy gruesa";
  return "tempestad";
}
export function faseLunar(fecha: Date): { edad: number; fase: string; iluminacion: number } {
  const ref = Date.UTC(2000,0,6,18,14,0);
  const synodic = 29.530588853 * 86400000;
  let age = ((fecha.getTime()-ref) % synodic)/86400000;
  if (age < 0) age += 29.530588853;
  const phase = age/29.530588853;
  let nombre: string;
  if (phase<0.03 || phase>=0.97) nombre="Luna nueva";
  else if (phase<0.22) nombre="Creciente";
  else if (phase<0.28) nombre="Cuarto creciente";
  else if (phase<0.47) nombre="Gibosa creciente";
  else if (phase<0.53) nombre="Luna llena";
  else if (phase<0.72) nombre="Gibosa menguante";
  else if (phase<0.78) nombre="Cuarto menguante";
  else nombre="Menguante";
  const iluminacion = Math.round((1-Math.cos(2*Math.PI*phase))/2*100);
  return { edad: age, fase: nombre, iluminacion };
}
export function _descargar(nombre: string, contenido: string|Blob, tipo?: string): void {
  const blob = contenido instanceof Blob ? contenido : new Blob([contenido], { type: tipo || "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = nombre;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---------- TEMA Y PESTAÑAS ----------
function initThemeButton(): void {
  const btn = $("themeBtn");
  if (!btn) return;
  function setLabel(): void {
    btn!.textContent = document.documentElement.getAttribute("data-theme")==="dark" ? "☀️" : "🌙";
  }
  setLabel();
  btn.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme")==="dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("panel-theme", next); } catch(e) {}
    setLabel();
    redibujarGraficos();
  });
}
function redibujarGraficos(): void {
  const a = S.cacheGlobal.meteoArgs;
  if (a && a.om) renderMeteograma(a.hourly, a.om, a.c);
  if (S.cacheGlobal.mar) renderMarChart(S.marFocoActivo);
  if (S.cacheGlobal.enso) renderEnsoChart(S.cacheGlobal.enso);
}
function initTabs(): void {
  const btns = document.querySelectorAll<HTMLButtonElement>(".tab-btn");
  const panes = document.querySelectorAll<HTMLElement>(".tab-pane");
  function activate(name: string): void {
    const domUpdate = (): void => {
      btns.forEach(b => b.classList.toggle("active", b.dataset.tab===name));
      panes.forEach(p => p.classList.toggle("active", p.id==="tab-"+name));
    };
    const anyDoc = document as any;
    if (anyDoc.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      anyDoc.startViewTransition(domUpdate);
    } else {
      domUpdate();
    }
    try { localStorage.setItem("panel-tab", name); } catch(e) {}
    if (name==="mapa") { if (!S.map) initMap(); setTimeout(() => { if (S.map) S.map.invalidateSize(); }, 120); }
    if (name==="mar") { setTimeout(() => { if (S.cacheGlobal.mar) renderMarChart(S.marFocoActivo); }, 120); }
    if (name==="enso") { setTimeout(() => { if (S.cacheGlobal.enso) renderEnsoChart(S.cacheGlobal.enso); }, 120); }
  }
  btns.forEach(b => b.addEventListener("click", () => activate(b.dataset.tab!)));
  let saved = "resumen";
  try { saved = localStorage.getItem("panel-tab") || "resumen"; } catch(e) {}
  activate(saved);
}

// ---------- CARGA GLOBAL ----------
async function cargarTodoGlobal(): Promise<void> {
  const mapaArchivos: Record<string,string> = {
    sismos:"sismos.json", firms:"firms.json", redmeteo:"redmeteo.json", osm:"osm_estaciones.json",
    viento:"viento_grid.json", alertas:"alertas.json", copernicus:"copernicus.json", inia:"inia.json",
    metar:"metar.json", conaf:"conaf.json", mareas:"mareas.json", armada:"armada.json",
    montana:"montana.json", sinca:"sinca.json", dmc:"dmc_rss.json", sernageomin:"sernageomin.json",
    enso:"enso.json", mar:"mar.json"
  };
  const keys = Object.keys(mapaArchivos);
  const res = await Promise.allSettled(keys.map(k => leerJSON(mapaArchivos[k])));
  const data: Record<string,any> = {};
  keys.forEach((k,i) => { data[k] = res[i].status==="fulfilled" ? (res[i] as PromiseFulfilledResult<any>).value : null; });
  Object.assign(S.cacheGlobal, data);
  const c = COMUNAS[($("comuna") as HTMLSelectElement).value];
  safe(renderSismosList, data.sismos);
  safe(renderFirmsCard, data.firms);
  safe(renderConafCard, data.conaf);
  safe(renderAlertasData, data.alertas);
  safe(renderDmcCard, data.dmc);
  safe(renderCopernicusCard, data.copernicus);
  safe(renderSinca, data.sinca);
  safe(renderMar, data.mar);
  safe(renderMareas, data.mareas);
  safe(renderRecoMar, data.mar, data.armada);
  safe(renderMontana, data.montana);
  safe(renderEnso, data.enso);
  safe(renderMetarCards, data.metar, c);
  safe(renderRedMeteoCards, data.redmeteo, c);
  safe(renderOSMCard, data.osm);
  safe(renderINIACards, data.inia, c);
  if (S.map) {
    safe(renderMapaSismos, data.sismos);
    safe(renderMapaFirms, data.firms);
    safe(renderMapaMetar, data.metar);
    safe(renderMapaRedMeteo, data.redmeteo);
    safe(renderMapaOSM, data.osm);
    safe(renderMapaViento, data.viento);
    safe(renderMapaVolcanes, data.alertas);
    safe(renderMapaConaf, data.conaf);
    renderMapaZonas();
  }
}

async function cargarComuna(): Promise<void> {
  const nombre = ($("comuna") as HTMLSelectElement).value;
  const c = COMUNAS[nombre];
  if (!c) return;
  if (S.map) S.map.setView([c.lat, c.lon], c.lat < -20 ? 10 : 8);
  const zona = c.costera ? "Costa" : "Interior";
  const zb = $("zoneBadge"); if (zb) zb.textContent = zona;
  let om:any = null, ind:any = null, met:any = null, aire:any = null, oleaje:any = null,
      actualizado:string|null = null, hourly:any = null, p:any = null;
  try {
    p = await leerJSON(c.slug + ".json");
    om = p.openmeteo; ind = p.indicadores; met = p.met_no || null; aire = p.calidad_aire || null;
    oleaje = p.oleaje || null; actualizado = p.actualizado; hourly = p.hourly || (om && om.hourly) || null;
    const viejo = horasDesde(actualizado) > UMBRAL_HORAS;
    chip($("fuenteChip"), viejo ? "warn" : "ok", viejo ? "Datos antiguos (>2 h)" : "Datos del recolector");
  } catch(e) {
    try { om = await fetchOpenMeteoDirecto(c); ind = indicadoresDesde(om); hourly = om.hourly || null; }
    catch(err:any) { const nw = $("nowBox"); if (nw) nw.innerHTML = `<div class="err">Error clima: ${esc(err.message)}</div>`; const fb = $("forecastBox"); if (fb) fb.innerHTML=""; chip($("fuenteChip"),"alert","Sin conexión"); return; }
    try { aire = await fetchAireDirecto(c); } catch(e) {}
    if (c.costera) { try { oleaje = await fetchOleajeDirecto(c); } catch(e) {} }
    chip($("fuenteChip"), "neutral", "Consulta directa");
  }
  if (!om || !om.current || !om.daily) { const nw = $("nowBox"); if (nw) nw.innerHTML = `<div class="err">Datos climáticos incompletos.</div>`; return; }
  S.cacheGlobal.diarioActual = {
    slug: c.slug, time: om.daily.time,
    tmax: om.daily.temperature_2m_max, tmin: om.daily.temperature_2m_min,
    rain: om.daily.precipitation_sum, prob: om.daily.precipitation_probability_max,
    uv: om.daily.uv_index_max, et0: om.daily.et0_fao_evapotranspiration,
    wmax: om.daily.wind_speed_10m_max || [], gust: om.daily.wind_gusts_10m_max || [],
    code: om.daily.weather_code
  };
  renderClima(om, actualizado);
  renderIndicadores(ind, zona, aire);
  renderSol(om, c, actualizado);
  renderMeteograma(hourly, om, c);
  renderAire(c, aire, oleaje);
  renderModelos(met);
  safe(renderAgro, p ? (p.agro || null) : null, c);
  const ft = $("footer");
  if (ft) ft.textContent = `Última actualización: ${new Date().toLocaleString("es-CL",{hour12:false})} · Open-Meteo · MET Norway · METAR/NOAA · CAMS · NASA FIRMS/GIBS · RedMeteo · OSM · INIA · USGS · EMSC · CSN · SHOA · NOAA · SERNAGEOMIN · CONAF`;
}

// ---------- IMPORTAR MÓDULOS ----------
import {
  renderClima, renderIndicadores, renderSol, renderAire, renderModelos,
  renderFuentes, renderAlertasData, renderDmcCard, renderCopernicusCard, renderSinca,
  renderFirmsCard, renderConafCard, renderSismosList, renderMar, renderMareas,
  renderRecoMar, renderMontana, renderAgro, renderEnso,
  renderMetarCards, renderRedMeteoCards, renderOSMCard, renderINIACards,
  fetchOpenMeteoDirecto, fetchAireDirecto, fetchOleajeDirecto, indicadoresDesde
} from "./render.js";
import { renderMeteograma, renderMarChart, renderEnsoChart } from "./charts.js";
import {
  initMap, irAZona, renderMapaZonas, renderMapaSismos, renderMapaFirms,
  renderMapaMetar, renderMapaRedMeteo, renderMapaOSM, renderMapaViento,
  renderMapaVolcanes, renderMapaConaf
} from "./map.js";

// ---------- ARRANQUE ----------
const sel = $("comuna") as HTMLSelectElement | null;
if (sel) {
  Object.keys(COMUNAS).forEach(n => {
    const o = document.createElement("option");
    o.value = n; o.textContent = n;
    sel.appendChild(o);
  });
  sel.value = "Talca";
  sel.addEventListener("change", () => { cargarComuna(); cargarTodoGlobal(); });
}

function refrescarTodo(): void { cargarComuna(); cargarTodoGlobal(); }

window.addEventListener("load", () => {
  initThemeButton();
  initTabs();
  refrescarTodo();
  setInterval(refrescarTodo, 10*60*1000);
});

if ("serviceWorker" in navigator) navigator.serviceWorker.register("./sw.js").catch(e => console.warn("SW:", e));

// Exponer funciones usadas en atributos onclick del HTML
(window as any).irAZona = irAZona;

let deferredPrompt: any = null;
const installBtn = $("installBtn");
window.addEventListener("beforeinstallprompt", (e:any) => { e.preventDefault(); deferredPrompt = e; if (installBtn) installBtn.style.display = "inline-block"; });
installBtn?.addEventListener("click", async () => {
  if (!deferredPrompt) return;
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null;
  installBtn.style.display = "none";
});

export { COMUNAS, REDMETEO_FALLBACK, VOLCANES, FUENTES_ALERTA, FUENTES_GEO, CLIMA, ICONO, BASE_PANEL, UMBRAL_HORAS };

(window as any).descargarCSVHorario = () => import("./charts.js").then(m => m.descargarCSVHorario());
(window as any).descargarCSVDiario = () => import("./charts.js").then(m => m.descargarCSVDiario());
(window as any).descargarMeteogramaPNG = () => import("./charts.js").then(m => m.descargarMeteogramaPNG());
