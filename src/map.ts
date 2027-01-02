import { S, VOLCANES, esc, fmt } from "./app.js";

export function initMap(): void {
  const mapEl = document.getElementById("mapa");
  if (!mapEl) return;
  if (typeof L === "undefined") { mapEl.innerHTML = "<div class='err' style='padding:12px'>Leaflet no cargado.</div>"; return; }
  const darkMode = document.documentElement.getAttribute("data-theme")==="dark";
  S.map = L.map("mapa").setView([-35.6,-72.3], 6);
  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,attribution:"© OpenStreetMap"});
  const sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",{maxZoom:19,attribution:"Esri"});
  const claro = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",{maxZoom:20,attribution:"Esri, HERE, Garmin, © OpenStreetMap contributors"});
  const oscuro = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",{maxZoom:20,attribution:"Esri, HERE, Garmin, © OpenStreetMap contributors"});
  (darkMode ? oscuro : osm).addTo(S.map);
  const d = new Date(Date.now()-86400000).toISOString().slice(0,10);
  const gibs = L.tileLayer(`https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Terra_CorrectedReflectance_TrueColor/default/${d}/GoogleMapsCompatible_Level9/{z}/{y}/{x}.jpg`,{maxNativeZoom:9,maxZoom:19,attribution:"NASA GIBS",opacity:.85});
  const conafWms = L.tileLayer.wms("https://esri.ciren.cl/server/services/IDEMINAGRI/INCENDIOS/MapServer/WMSServer",{layers:"0,1,2,3",format:"image/png",transparent:true,version:"1.3.0",attribution:"CONAF / IDE Minagri"});
  S.grupos = {
    sismos:L.layerGroup().addTo(S.map), firms:L.layerGroup().addTo(S.map), metar:L.layerGroup().addTo(S.map),
    redmeteo:L.layerGroup().addTo(S.map), osm:L.layerGroup(), viento:L.layerGroup().addTo(S.map),
    volcanes:L.layerGroup().addTo(S.map), zonas:L.layerGroup().addTo(S.map), conaf:L.layerGroup().addTo(S.map)
  };
  L.control.layers(
    {"OpenStreetMap":osm,"Satélite Esri":sat,"Gris claro":claro,"Gris oscuro":oscuro},
    {"Satélite NASA GIBS":gibs,"Sismos":S.grupos.sismos,"Focos FIRMS":S.grupos.firms,"Incendios CONAF (WMS)":conafWms,
     "Estaciones METAR":S.grupos.metar,"RedMeteo":S.grupos.redmeteo,"OSM":S.grupos.osm,"Viento":S.grupos.viento,
     "Volcanes":S.grupos.volcanes,"Zonas":S.grupos.zonas},
    {collapsed:false}
  ).addTo(S.map);
  fetch("https://api.rainviewer.com/public/weather-maps.json").then(r => r.json()).then((dv:any) => {
    const frames = dv.radar && dv.radar.past;
    if (frames && frames.length) {
      const path = frames[frames.length-1].path;
      L.tileLayer(`https://tilecache.rainviewer.com${path}/256/{z}/{x}/{y}/2/1_1.png`,{opacity:.6,attribution:"RainViewer"}).addTo(S.map);
    }
  }).catch(() => {});
  renderMapaZonas();
}

export function irAZona(z: string): void {
  if (!S.map) return;
  if (z === "rapa") S.map.setView([-27.15,-109.43],11);
  else if (z === "concepcion") S.map.setView([-36.8,-73.1],11);
  else if (z === "maule") S.map.setView([-35.35,-71.3],9);
  else S.map.fitBounds([[-38.0,-74.0],[-34.0,-70.0]]);
}

export function renderMapaZonas(): void {
  if (!S.map || !S.grupos.zonas) return;
  S.grupos.zonas.clearLayers();
  [{nombre:"Talca / Río Claro",lat:-35.35,lon:-71.35},{nombre:"Concepción",lat:-36.82,lon:-73.05},{nombre:"Rapa Nui",lat:-27.15,lon:-109.43}].forEach(p => {
    L.circleMarker([p.lat,p.lon],{radius:7,color:"#2563eb",fillColor:"#2563eb",fillOpacity:.85}).bindPopup(`<b>${esc(p.nombre)}</b>`).addTo(S.grupos.zonas);
  });
}

export function renderMapaSismos(s: any): void {
  if (!S.map || !S.grupos.sismos) return;
  S.grupos.sismos.clearLayers();
  (s?.eventos||[]).forEach((ev:any) => {
    if (ev.lat == null || ev.lon == null) return;
    const color = ev.mag >= 6 ? "#d64545" : ev.mag >= 5 ? "#e67e22" : "#2563eb";
    L.circleMarker([ev.lat,ev.lon],{radius:Math.max(4,(ev.mag||4)*1.8),color,fillColor:color,fillOpacity:.7})
      .bindPopup(`<b>M${esc(ev.mag)}</b> · ${esc(ev.place)}<br>${esc(ev.time||"")}<br><small>${esc(ev.source||"")}</small>`).addTo(S.grupos.sismos);
  });
}

export function renderMapaFirms(f: any): void {
  if (!S.map || !S.grupos.firms) return;
  S.grupos.firms.clearLayers();
  (f?.focos||[]).forEach((x:any) => {
    if (x.lat == null || x.lon == null) return;
    L.circleMarker([x.lat,x.lon],{radius:4,color:x.confiable?"#d64545":"#e67e22",fillColor:"#ff6b35",fillOpacity:.85})
      .bindPopup(`FIRMS ${esc(x.acq_date||"")} ${esc(x.acq_time||"")}`).addTo(S.grupos.firms);
  });
}

export function renderMapaMetar(m: any): void {
  if (!S.map || !S.grupos.metar) return;
  S.grupos.metar.clearLayers();
  (m?.estaciones||[]).forEach((e:any) => {
    if (e.lat == null || e.lon == null) return;
    const color = e.ok ? "#0ea5e9" : "#8b95a7";
    L.circleMarker([e.lat,e.lon],{radius:6,color,fillColor:color,fillOpacity:.9})
      .bindPopup(`<b>${esc(e.nombre)} (${esc(e.icao)})</b><br>${e.ok?`T: ${fmt(e.temp,1)} °C`:"Sin dato"}`).addTo(S.grupos.metar);
  });
}

export function renderMapaRedMeteo(rm: any): void {
  if (!S.map || !S.grupos.redmeteo) return;
  S.grupos.redmeteo.clearLayers();
  (rm?.estaciones||[]).forEach((e:any) => {
    if (e.lat == null || e.lon == null) return;
    L.circleMarker([e.lat,e.lon],{radius:6,color:e.ok?"#1f9d55":"#999",fillColor:e.ok?"#1f9d55":"#999",fillOpacity:.85})
      .bindPopup(`<b>${esc(e.nombre)}</b><br>T: ${fmt(e.temperatura,1)} °C`).addTo(S.grupos.redmeteo);
  });
}

export function renderMapaOSM(os: any): void {
  if (!S.map || !S.grupos.osm) return;
  S.grupos.osm.clearLayers();
  (os?.estaciones||[]).forEach((e:any) => {
    if (e.lat == null || e.lon == null) return;
    L.circleMarker([e.lat,e.lon],{radius:4,color:"#7c3aed",fillColor:"#b79cf0",fillOpacity:.8})
      .bindPopup(`<b>${esc(e.nombre)}</b>`).addTo(S.grupos.osm);
  });
}

export function renderMapaViento(v: any): void {
  if (!S.map || !S.grupos.viento) return;
  S.grupos.viento.clearLayers();
  (v?.puntos||[]).forEach((p:any) => {
    if (p.lat == null || p.lon == null) return;
    const vel = p.velocidad ?? 0;
    const color = vel<15?"#4f6bed":vel<30?"#1f9d55":vel<45?"#c98a00":"#d64545";
    const rot = ((p.direccion??0)+180)%360;
    const icon = L.divIcon({className:"wind-arrow",html:`<div style="transform:rotate(${rot}deg);color:${color};font-size:16px;font-weight:700;line-height:1;">↑</div>`,iconSize:[16,16],iconAnchor:[8,8]});
    L.marker([p.lat,p.lon],{icon}).bindPopup(`Viento ${fmt(vel)} km/h`).addTo(S.grupos.viento);
  });
}

export function renderMapaVolcanes(al: any): void {
  if (!S.map || !S.grupos.volcanes) return;
  S.grupos.volcanes.clearLayers();
  const info = al?.fuentes?.sernageomin?.info || "";
  const conAlerta = al?.fuentes?.sernageomin?.estado === "con_alerta";
  VOLCANES.forEach(v => {
    const color = conAlerta ? "#d64545" : "#1f9d55";
    L.circleMarker([v.lat,v.lon],{radius:6,color,fillColor:color,fillOpacity:.8})
      .bindPopup(`<b>${esc(v.nombre)}</b><br>${esc(info)}`).addTo(S.grupos.volcanes);
  });
}

export function renderMapaConaf(c: any): void {
  if (!S.map || !S.grupos.conaf) return;
  S.grupos.conaf.clearLayers();
  (c?.eventos||[]).forEach((e:any) => {
    if (e.lat == null || e.lon == null) return;
    L.circleMarker([e.lat,e.lon],{radius:6,color:"#d64545",fillColor:"#ff6b35",fillOpacity:.9})
      .bindPopup(`<b>🔥 ${esc(e.nombre||"Incendio CONAF")}</b><br>${esc(e.comuna||"")} ${esc(e.region||"")}<br>${e.superficie_ha!=null?fmt(e.superficie_ha,1)+" ha":""}`).addTo(S.grupos.conaf);
  });
}
