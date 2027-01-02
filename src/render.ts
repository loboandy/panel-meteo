import type { Fuente } from "./app.js";
import {
  $, esc, chip, distanciaKm, horasDesde, fmt, uvNivel, dirTxt, douglasTxt, faseLunar,
  S, REDMETEO_FALLBACK, VOLCANES, FUENTES_ALERTA, FUENTES_GEO, CLIMA, ICONO, UMBRAL_HORAS
} from "./app.js";

// ---------- CLIMA ----------
export async function fetchOpenMeteoDirecto(c: any): Promise<any> {
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${c.lat}&longitude=${c.lon}`+
    `&timezone=America/Santiago&forecast_days=10`+
    `&current=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code`+
    `&hourly=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,uv_index,cloud_cover`+
    `&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,et0_fao_evapotranspiration,uv_index_max,sunrise,sunset,daylight_duration,sunshine_duration,wind_speed_10m_max,wind_gusts_10m_max`;
  const r = await fetch(url);
  if (!r.ok) throw new Error("Open-Meteo " + r.status);
  return r.json();
}
export async function fetchAireDirecto(c: any): Promise<any> {
  const url = `https://air-quality-api.open-meteo.com/v1/air-quality?latitude=${c.lat}&longitude=${c.lon}&current=pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone,aerosol_optical_depth,dust,uv_index,us_aqi,european_aqi&timezone=America/Santiago`;
  const r = await fetch(url);
  if (!r.ok) throw new Error("Aire " + r.status);
  return r.json();
}
export async function fetchOleajeDirecto(c: any): Promise<any> {
  const url = `https://marine-api.open-meteo.com/v1/marine?latitude=${c.lat}&longitude=${c.lon}&current=wave_height,wave_period,wave_direction,swell_wave_height,swell_wave_period,swell_wave_direction,wind_wave_height,sea_surface_temperature,ocean_current_velocity,ocean_current_direction,sea_level_height_msl&timezone=America/Santiago`;
  const r = await fetch(url);
  if (!r.ok) throw new Error("Oleaje " + r.status);
  return r.json();
}
export function indicadoresDesde(om: any): any {
  const d = om.daily, cur = om.current;
  const heladas = d.temperature_2m_min.slice(0,3).filter((t:number|null) => t !== null && t < 2).length;
  const et0Arr = d.et0_fao_evapotranspiration.slice(0,7);
  const lluviaArr = d.precipitation_sum.slice(0,7);
  const incompleto = et0Arr.some((x:any) => x === null) || lluviaArr.some((x:any) => x === null);
  const et0 = et0Arr.reduce((a:number,x:any) => a+(x||0),0);
  const lluvia = lluviaArr.reduce((a:number,x:any) => a+(x||0),0);
  return {
    noches_con_helada_3d: heladas,
    evapotranspiracion_7d_mm: Math.round(et0*10)/10,
    lluvia_pronostico_7d_mm: Math.round(lluvia*10)/10,
    balance_hidrico_7d_mm: incompleto ? null : Math.round((lluvia-et0)*10)/10,
    dato_incompleto: incompleto,
    uv_maximo_hoy: d.uv_index_max[0],
    uv_actual: cur.uv_index ?? null,
    uv_hora_max: null,
    riesgo_incendio_simple: cur.temperature_2m>=28 && cur.relative_humidity_2m<=25 && cur.wind_speed_10m>=20
  };
}

export function renderClima(om: any, actualizado: string|null): void {
  const cur = om.current;
  const t = $("titNow"); if (t) t.textContent = `Clima ahora — ${($("comuna") as HTMLSelectElement).value}`;
  const hora = actualizado ? new Date(actualizado) : new Date();
  const code = cur.weather_code;
  const nw = $("nowBox");
  if (nw) nw.innerHTML = `
    <div class="tile"><div class="k">${esc(CLIMA[code]||"Variable")}</div><div class="hero-row"><span class="hero-ico">${ICONO[code]||"🌡️"}</span><span class="big">${fmt(cur.temperature_2m)}°C</span></div></div>
    <div class="tile"><div class="k">Humedad</div><div class="v">${fmt(cur.relative_humidity_2m)}%</div><div class="s">Relativa</div></div>
    <div class="tile"><div class="k">Viento</div><div class="v">${fmt(cur.wind_speed_10m)} km/h</div><div class="s">Dir. ${fmt(cur.wind_direction_10m)}°</div></div>
    <div class="tile"><div class="k">Actualizado</div><div class="v" style="font-size:15px">${hora.toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",hour12:false})}</div><div class="s">${hora.toLocaleDateString("es-CL")}</div></div>`;
  const d = om.daily;
  const fb = $("forecastBox");
  if (fb) fb.innerHTML = d.time.map((tt:string,i:number) => {
    const dia = new Date(tt+"T12:00:00").toLocaleDateString("es-CL",{weekday:"short",day:"numeric"});
    return `<div class="day"><div class="d">${esc(dia)}</div><div class="i">${ICONO[d.weather_code[i]]||"❓"}</div><div class="t">${fmt(d.temperature_2m_max[i])}° / ${fmt(d.temperature_2m_min[i])}°</div><div class="p">💧 ${d.precipitation_probability_max[i]??0}%</div></div>`;
  }).join("");
}

export function renderIndicadores(ind: any, zona: string, aire: any): void {
  const helada = ind.noches_con_helada_3d > 0, balance = ind.balance_hidrico_7d_mm;
  const uvMax = ind.uv_maximo_hoy;
  let uvAct = ind.uv_actual;
  if ((uvAct===null||uvAct===undefined) && aire && aire.current && aire.current.uv_index!=null) uvAct = aire.current.uv_index;
  const uvMostrar = (uvAct!==null&&uvAct!==undefined) ? uvAct : uvMax;
  const etiquetaUV = (uvAct!==null&&uvAct!==undefined) ? "Índice UV actual" : "Índice UV máximo";
  const subUV = (ind.uv_hora_max ? "Pico hoy "+ind.uv_hora_max+" · " : "") + "Máx. hoy "+fmt(uvMax,1)+" ("+uvNivel(uvMax)+")";
  const b = $("indBox");
  if (b) b.innerHTML = `
    <div class="tile"><div class="k">Riesgo de helada (3d)</div><div class="v">${helada?"⚠️ "+ind.noches_con_helada_3d+" noche(s)":"Sin riesgo"}</div><div class="s">Mínima bajo 2 °C</div></div>
    <div class="tile"><div class="k">Balance hídrico (7d)</div><div class="v" style="color:${balance!==null&&balance<0?"var(--alert)":"var(--ok)"}">${balance===null?"—":(balance>0?"+":"")+fmt(balance,1)+" mm"}</div><div class="s">Lluvia − evapotranspiración</div></div>
    <div class="tile"><div class="k">${etiquetaUV}</div><div class="v">${fmt(uvMostrar,1)} · ${uvNivel(uvMostrar)}</div><div class="s">${esc(subUV)}</div></div>
    <div class="tile"><div class="k">Incendio (simple)</div><div class="v">${ind.riesgo_incendio_simple?"🔥 Elevado":"Normal"}</div><div class="s">Calor + baja humedad + viento</div></div>`;
  const nt = $("indNote");
  if (nt) nt.textContent = (ind.dato_incompleto?"⚠️ Pronóstico incompleto; balance puede faltar. ":"")+"Indicadores calculados desde el pronóstico y CAMS.";
}

export function renderSol(om: any, c: any, actualizado: string|null): void {
  const box = $("solBox"), chipEl = $("solChip");
  if (!box || !chipEl) return;
  const d = om && om.daily;
  if (!d || !d.sunrise || !d.sunrise.length) {
    chip(chipEl, "neutral", "Sin datos solares");
    box.innerHTML = `<div class="tile"><div class="k">Sol</div><div class="v">No disponible</div></div>`;
    return;
  }
  const sunrise = new Date(d.sunrise[0]);
  const sunset = new Date(d.sunset[0]);
  const ahora = new Date();
  const esDia = ahora >= sunrise && ahora <= sunset;
  const fmtHora = (dt:Date) => dt.toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",hour12:false});
  const durSeg = d.daylight_duration ? d.daylight_duration[0] : null;
  const durH = durSeg!=null ? Math.floor(durSeg/3600) : null;
  const durM = durSeg!=null ? Math.round((durSeg%3600)/60) : null;
  const mediodia = new Date((sunrise.getTime()+sunset.getTime())/2);
  const luna = faseLunar(ahora);
  chip(chipEl, esDia?"warn":"neutral", esDia?"☀️ Es de día":"🌙 Es de noche");
  box.innerHTML = `
    <div class="tile"><div class="k">Salida del sol</div><div class="v">${fmtHora(sunrise)}</div><div class="s">${esDia?"Ya salió":"Próxima salida"}</div></div>
    <div class="tile"><div class="k">Puesta del sol</div><div class="v">${fmtHora(sunset)}</div><div class="s">${esDia?"Hoy":"Ya se puso"}</div></div>
    <div class="tile"><div class="k">Duración del día</div><div class="v">${durH!=null?durH+" h "+durM+" min":"—"}</div><div class="s">Mediodía solar ${fmtHora(mediodia)}</div></div>
    <div class="tile"><div class="k">Fase lunar</div><div class="v">${luna.fase}</div><div class="s">Edad ${fmt(luna.edad,1)} d · ${luna.iluminacion}% iluminada</div></div>`;
}

export function renderAire(comuna: any, aire: any, oleaje: any): void {
  const a = aire && aire.current;
  const tiles: string[] = [];
  if (!a) {
    tiles.push(`<div class="tile"><div class="k">Calidad del aire</div><div class="v">No disponible</div><div class="s bad">Sin respuesta de CAMS/Open-Meteo</div></div>`);
  } else {
    const defs: [string,string,string][] = [["PM2.5","pm2_5","µg/m³"],["PM10","pm10","µg/m³"],["NO₂","nitrogen_dioxide","µg/m³"],["O₃","ozone","µg/m³"],["SO₂","sulphur_dioxide","µg/m³"],["CO","carbon_monoxide","µg/m³"],["UV CAMS","uv_index",""],["AQI EE.UU.","us_aqi",""],["AQI Europa","european_aqi",""]];
    defs.forEach(([label,key,unit]) => {
      if (a[key] != null) tiles.push(`<div class="tile"><div class="k">${label}</div><div class="v">${fmt(a[key], key.includes("aqi")?0:1)} ${unit}</div><div class="s">CAMS/Copernicus</div></div>`);
    });
  }
  if (comuna.costera) {
    const o = oleaje && oleaje.current;
    if (o) {
      tiles.push(`<div class="tile"><div class="k">Oleaje</div><div class="v">${fmt(o.wave_height,1)} m</div><div class="s">Período ${fmt(o.wave_period,1)} s · dir ${fmt(o.wave_direction)}°</div></div>`);
      if (o.swell_wave_height != null) tiles.push(`<div class="tile"><div class="k">Mar de fondo</div><div class="v">${fmt(o.swell_wave_height,1)} m</div><div class="s">Swell</div></div>`);
      if (o.sea_surface_temperature != null) tiles.push(`<div class="tile"><div class="k">Temp. del mar</div><div class="v">${fmt(o.sea_surface_temperature,1)} °C</div><div class="s">Open-Meteo Marine</div></div>`);
    } else {
      tiles.push(`<div class="tile"><div class="k">Oleaje</div><div class="v">No disponible</div><div class="s bad">Sin respuesta marina</div></div>`);
    }
  }
  const box = $("airBox"); if (box) box.innerHTML = tiles.join("");
}

export function renderModelos(met: any): void {
  const box = $("modeloBox"); if (!box) return;
  const ms = met && met.modelos;
  if (!ms) { box.textContent = ""; return; }
  const nombres: Record<string,string> = { ecmwf_ifs025: "ECMWF IFS", gfs_seamless: "GFS (NOAA)" };
  box.textContent = "Otros modelos: " + Object.entries(ms).map(([k, v]: [string, any]) =>
    `${nombres[k] || k} ${fmt(v.temperatura,1)}°C · HR ${fmt(v.humedad)}% · ${fmt(v.viento_kmh)} km/h`).join("  |  ");
}

// ---------- ALERTAS / FUENTES ----------
export function renderFuentes(lista: Fuente[], boxId: string, chipId: string, datos: any): void {
  const fuentes = datos && datos.fuentes ? datos.fuentes : {};
  const horas = datos ? horasDesde(datos.actualizado) : Infinity;
  const box = $(boxId);
  if (box) box.innerHTML = lista.map(f => {
    const info = fuentes[f.id];
    let estadoHtml: string;
    if (!info || info.estado === "sin_datos") {
      estadoHtml = `<div class="estado neutral">Sin datos automáticos</div>`;
    } else if (info.estado === "con_alerta") {
      const txt = (info.alertas && info.alertas.length) ? info.alertas.join(" · ") : "Alerta vigente";
      estadoHtml = `<div class="estado alert">⚠️ ${esc(txt)}</div>`;
    } else {
      estadoHtml = `<div class="estado ok">✓ Sin alerta</div>`;
    }
    const detalle = info && info.info ? `<div class="detalle">${esc(info.info)}</div>` : `<div class="detalle">${esc(f.detalle)}</div>`;
    return `<a class="alert-card" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer"><div class="nombre">${esc(f.nombre)}</div>${estadoHtml}${detalle}</a>`;
  }).join("");
  const ch = $(chipId);
  if (!datos) chip(ch,"neutral","Sin conexión");
  else if (horas > UMBRAL_HORAS) chip(ch,"warn","Datos antiguos");
  else chip(ch,"ok","Actualizado");
}

export function renderAlertasData(datos: any): void {
  renderFuentes(FUENTES_ALERTA, "alertasBox", "alertasChip", datos);
  renderFuentes(FUENTES_GEO, "geoBox", "geoChip", datos);
}

export function renderDmcCard(dmc: any): void {
  const box = $("dmcBox"), chipEl = $("dmcChip");
  if (!box || !chipEl) return;
  const avisos = dmc?.avisos || dmc?.dmc_rss || [];
  if (!dmc || (!dmc.actualizado && !avisos.length)) { chip(chipEl,"neutral","Sin datos DMC"); box.innerHTML = `<span class="muted">Sin avisos DMC disponibles.</span>`; return; }
  if (avisos.length) chip(chipEl,"alert",`${avisos.length} aviso(s)`); else chip(chipEl,"ok","Sin avisos");
  if (!avisos.length) { box.innerHTML = `<span class="muted">DMC no publica avisos en este momento.</span>`; return; }
  box.innerHTML = avisos.slice(0,10).map((a:any) => `<div class="quake"><span><b>${esc(a.titulo||"Aviso DMC")}</b><br><span class="muted">${esc(a.descripcion||"")}</span></span><span class="muted">${esc(a.fecha||"")}</span></div>`).join("");
}

export function renderCopernicusCard(co: any): void {
  const box = $("copernicusBox"); if (!box) return;
  if (!co) { box.innerHTML = `<span class="muted">Sin copernicus.json</span>`; return; }
  const gdacs = co.gdacs?.eventos || [];
  const ems = co.ems?.activaciones || [];
  const eonet = co.eonet?.eventos || [];
  const rw = co.reliefweb?.desastres || [];
  let html = `<p class="muted">CAMS: ${esc(co.cams?.fuente||"Open-Meteo / Copernicus")} · ${esc(co.actualizado||"—")}</p>`;
  html += `<div class="subtitulo">GDACS — eventos en Chile</div>`;
  html += gdacs.length ? gdacs.map((e:any) => `<div class="quake"><span><b>${esc(e.titulo)}</b><br><span class="muted">${esc(e.descripcion||"")}</span></span><span class="muted">${esc(e.fecha||"")}</span></div>`).join("") : `<div class="muted">Sin eventos GDACS recientes para Chile.</div>`;
  html += `<div class="subtitulo">Copernicus EMS — activaciones Chile</div>`;
  html += ems.length ? ems.map((e:any) => `<div class="quake"><span><b>${esc(e.titulo)}</b></span><span class="muted">${esc(e.fecha||"")}</span></div>`).join("") : `<div class="muted">Sin activaciones EMS recientes para Chile.</div>`;
  html += `<div class="subtitulo">NASA EONET — eventos naturales (Plan B)</div>`;
  html += eonet.length ? eonet.map((e:any) => `<div class="quake"><span><b>${esc(e.titulo)}</b> <span class="chip neutral">${esc(e.categoria||"")}</span></span><span class="muted">${esc(e.fecha||"")}</span></div>`).join("") : `<div class="muted">Sin eventos EONET recientes en la zona.</div>`;
  html += `<div class="subtitulo">ReliefWeb (UN OCHA) — desastres en Chile</div>`;
  html += rw.length ? rw.map((e:any) => `<div class="quake"><span><b>${esc(e.titulo)}</b></span><span class="muted">${esc(e.estado||"")} ${esc(e.fecha||"")}</span></div>`).join("") : `<div class="muted">Sin desastres recientes en ReliefWeb para Chile.</div>`;
  box.innerHTML = html;
}

export function renderSinca(s: any): void {
  const box = $("sincaBox"), chipEl = $("sincaChip"); if (!box || !chipEl) return;
  const ests = s?.estaciones || s?.sinca || [];
  if (!ests.length) { chip(chipEl,"neutral","Sin datos SINCA"); box.innerHTML = `<span class="muted">SINCA no devolvió estaciones.</span>`; return; }
  chip(chipEl,"ok",`${ests.length} estaciones`);
  box.innerHTML = ests.slice(0,12).map((e:any) => `<div class="station"><div class="head"><span>${esc(e.nombre||"Estación")}</span><small>${esc(e.comuna||e.region||"")}</small></div><div class="vals">PM2.5: ${fmt(e.pm25,1)} · PM10: ${fmt(e.pm10,1)} · Estado: ${esc(e.estado||"—")}</div></div>`).join("");
}

export function renderFirmsCard(f: any): void {
  const ch = $("firmsChip"), box = $("firmsList");
  if (!f) { chip(ch,"neutral","Sin firms.json"); if (box) box.innerHTML = `<span class="muted">Sin datos</span>`; return; }
  const focos = (f.focos || []).filter((x:any) => x.lat < -34.5 && x.lat > -38.5 && x.lon > -75 && x.lon < -70);
  const conf = focos.filter((x:any) => x.confiable).length;
  if (horasDesde(f.actualizado) > UMBRAL_HORAS) chip(ch,"warn",`Desactualizado · ${conf} confiables`);
  else chip(ch, conf > 0 ? "alert" : "ok", `${conf} confiables · ${focos.length} totales`);
  if (box) box.innerHTML = focos.length
    ? focos.slice(0,40).map((x:any) => `<div class="firms-item"><span>${esc(x.acq_date||"")} ${esc(x.acq_time||"")} · ${fmt(x.lat,2)}, ${fmt(x.lon,2)} · conf ${esc(x.confidence||"")} · FRP ${fmt(x.frp,1)} MW</span><span class="muted">${esc(x.satellite||"")}</span></div>`).join("")
    : `<span class="muted">Sin detecciones en Maule, Ñuble y Biobío.</span>`;
}

export function renderConafCard(c: any): void {
  const eventos = c?.eventos || [];
  const box = $("conafList"), chipEl = $("conafChip"); if (!box || !chipEl) return;
  if (!c || (!c.actualizado && !eventos.length)) { chip(chipEl,"neutral","Sin datos"); box.innerHTML = `<span class="muted">Sin lectura reciente de CONAF.</span>`; return; }
  const horas = horasDesde(c.actualizado);
  if (eventos.length) chip(chipEl,"alert",`${eventos.length} incendio(s) reportado(s)`);
  else if (horas > UMBRAL_HORAS) chip(chipEl,"warn","Desactualizado");
  else chip(chipEl,"ok","Sin incendios activos");
  if (!eventos.length) { box.innerHTML = `<span class="muted">CONAF no reporta incendios activos en este momento.</span>`; return; }
  box.innerHTML = eventos.slice(0,12).map((e:any) => {
    const lugar = [e.comuna, e.region].filter(Boolean).join(" · ");
    const sup = e.superficie_ha != null ? `${fmt(e.superficie_ha,1)} ha` : "";
    return `<div class="quake"><span><b>🔥 ${esc(e.nombre||"Incendio")}</b> ${esc(lugar)}</span><span class="muted">${esc(sup)}</span></div>`;
  }).join("");
}

export function renderSismosList(s: any): void {
  const box = $("sismosBox"); if (!box) return;
  if (!s || !s.eventos || !s.eventos.length) { box.innerHTML = `<span class="chip ok">Sin sismos M4+ recientes</span>`; return; }
  box.innerHTML = s.eventos.slice(0,12).map((ev:any) => {
    const hora = ev.time ? new Date(ev.time).toLocaleString("es-CL",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hour12:false}) : "";
    return `<div class="quake"><span><b>M${esc(ev.mag)}</b> ${esc(ev.place)} <span class="chip neutral">${esc(ev.source||"")}</span></span><span class="muted">${esc(hora||ev.time||"")}</span></div>`;
  }).join("");
}

// ---------- MAR ----------
export function renderMar(mar: any): void {
  const box = $("marBox"), chipEl = $("marChip"); if (!box || !chipEl) return;
  const focos = mar?.focos || [];
  if (!focos.length) { chip(chipEl,"neutral","Sin datos marinos"); box.innerHTML = `<div class="tile"><div class="k">Mar</div><div class="v">Pendiente</div></div>`; return; }
  chip(chipEl,"ok",`Actualizado ${mar.actualizado?new Date(mar.actualizado).toLocaleTimeString("es-CL",{hour:"2-digit",minute:"2-digit",hour12:false}):""}`);
  box.innerHTML = focos.map((f:any) => {
    const o = f.openmeteo || {}; const cur = o.current || {};
    const w = f.ww3 || {}; const ww3Ok = w.ok;
    return `<div class="station">
      <div class="head"><span>${esc(f.nombre)}</span><small>${esc(f.id)}</small></div>
      <div class="vals">
        <b>Oleaje:</b> ${fmt(cur.wave_height,2)} m · período ${fmt(cur.wave_period,1)} s · ${esc(dirTxt(cur.wave_direction))}<br>
        <b>Swell:</b> ${fmt(cur.swell_wave_height,2)} m · ${fmt(cur.swell_wave_period,1)} s · ${esc(dirTxt(cur.swell_wave_direction))}<br>
        <b>Mar de viento:</b> ${fmt(cur.wind_wave_height,2)} m · <b>SST:</b> ${fmt(cur.sea_surface_temperature,1)} °C<br>
        <b>Corriente:</b> ${fmt(cur.ocean_current_velocity,2)} m/s ${esc(dirTxt(cur.ocean_current_direction))} · <b>Marea aprox.:</b> ${fmt(cur.sea_level_height_msl,2)} m
      </div>
      <div class="muted" style="margin-top:6px;">
        <b>NOAA WW3 (aguas profundas):</b> ${ww3Ok?`${fmt(w.h_sig,2)} m · Tp ${fmt(w.periodo_pico,1)} s · ${esc(dirTxt(w.direccion_pico))}<br>Swell ${fmt(w.swell_h,2)} m · Viento ${fmt(w.wind_h,2)} m`:`<span class="muted">NOAA WW3 no disponible; ver Open-Meteo Marine.</span>`}
      </div>
    </div>`;
  }).join("");
  S.cacheGlobal.mar = mar;
  document.querySelectorAll<HTMLButtonElement>(".mar-foco-btn").forEach(b => {
    b.onclick = () => { S.marFocoActivo = b.dataset.foco!; import("./charts.js").then(m => m.renderMarChart(S.marFocoActivo)); };
  });
}

export function renderMareas(m: any): void {
  const box = $("mareasBox"); if (!box) return;
  const puertos = m?.puertos || m?.mareas || [];
  if (!puertos.length) { box.innerHTML = `<div class="muted">Sin datos de mareas.</div>`; return; }
  box.innerHTML = puertos.map((p:any) => {
    const filas = (p.mareas||[]).map((x:any) => `<div class="quake"><span>${esc(x.fecha||"")} ${esc(x.hora||"")} · ${x.tipo==="P"?"Pleamar":"Bajamar"}</span><span class="muted">${fmt(x.altura,2)} m</span></div>`).join("");
    return `<div class="station"><div class="head"><span>${esc(p.nombre)}</span><small>${esc(p.id)}</small></div>${filas||"<div class='muted'>Sin mareas</div>"}</div>`;
  }).join("");
}

export function renderRecoMar(mar: any, armada: any): void {
  const box = $("recoMarBox"); if (!box) return;
  const focos = mar?.focos || [];
  const recos: string[] = [];
  focos.forEach((f:any) => {
    const c = f.openmeteo?.current || {};
    const h = c.wave_height, tp = c.wave_period, sh = c.swell_wave_height, ww = c.wind_wave_height, sst = c.sea_surface_temperature;
    if (h != null) {
      const nivel = douglasTxt(h);
      if (h >= 2.5) recos.push(`${f.nombre}: oleaje ${fmt(h,1)} m (${nivel}) — precaución para embarcaciones menores.`);
      else if (h >= 1.25) recos.push(`${f.nombre}: oleaje ${fmt(h,1)} m (${nivel}) — navegación costera con vigilancia.`);
      else recos.push(`${f.nombre}: oleaje ${fmt(h,1)} m (${nivel}) — condiciones aptas para navegación ligera.`);
    }
    if (tp != null && tp >= 12) recos.push(`${f.nombre}: período ${fmt(tp,1)} s — mar de fondo largo, posible resaca en rocas y rompeolas.`);
    if (sh != null && sh >= 1.8) recos.push(`${f.nombre}: swell ${fmt(sh,1)} m — oleaje de fondo dominante.`);
    if (ww != null && ww >= 1.5) recos.push(`${f.nombre}: mar de viento ${fmt(ww,1)} m — viento local generando olas cortas.`);
    if (sst != null && sst <= 13) recos.push(`${f.nombre}: agua fría (${fmt(sst,1)} °C) — riesgo de hipotermia en caídas al mar.`);
  });
  (armada?.avisos || armada?.armada || []).forEach((a:any) => {
    const t = String(a.texto||"").trim();
    if (t && !/cartas sinópticas|fotografías satelitales|frecuencias de emisión/i.test(t)) recos.push(`Armada de Chile: ${t}`);
  });
  if (!recos.length) recos.push("Condiciones marinas dentro de rangos normales; mantener vigilancia de avisos oficiales SHOA/SNAM y Armada.");
  box.innerHTML = recos.map(r => `<div class="quake"><span>${esc(r)}</span></div>`).join("");
}

// ---------- MONTAÑA / AGRO / ENSO ----------
export function renderMontana(m: any): void {
  const box = $("montanaBox"), chipEl = $("montanaChip"); if (!box || !chipEl) return;
  const puntos = m?.puntos || m?.montana || [];
  if (!puntos.length) { chip(chipEl,"neutral","Sin datos"); box.innerHTML = `<div class="muted">Sin lectura de montaña.</div>`; return; }
  chip(chipEl,"ok","Actualizado");
  box.innerHTML = puntos.map((p:any) => {
    if (p.error) return `<div class="station"><div class="head"><span>${esc(p.nombre)}</span><small>${fmt(p.elev,0)} m</small></div><div class="muted">Sin datos disponibles (timeout).</div></div>`;
    const color = p.peligro==="Alto"?"#d64545":p.peligro==="Moderado"?"#f59e0b":p.peligro==="Sin nieve"?"#64748b":"#1f9d55";
    return `<div class="station">
      <div class="head"><span>${esc(p.nombre)}</span><small>${fmt(p.elev,0)} m</small></div>
      <div class="vals"><b>Nieve 24h:</b> ${fmt(p.nieve_24h,1)} cm · <b>Viento máx:</b> ${fmt(p.viento_max,0)} km/h<br>
      <b>Temp. media:</b> ${fmt(p.temp_media,1)} °C · <b>Isoterma 0°C:</b> ${fmt(p.isoterma,0)} m<br>
      <b>Altura de nieve:</b> ${p.snow_depth!=null?fmt(p.snow_depth,2)+" m":"—"}</div>
      <div class="chip" style="background:${color};color:#fff;margin-top:6px;">${p.peligro==="Sin nieve"?"Sin nieve: sin riesgo de avalancha":"Peligro de avalancha: "+esc(p.peligro)}</div>
    </div>`;
  }).join("");
}

export function renderAgro(agro: any, comuna: any): void {
  const box = $("agroBox"), chipEl = $("agroChip"); if (!box || !chipEl) return;
  if (!agro) { chip(chipEl,"neutral","Sin datos agro"); box.innerHTML = `<div class="tile"><div class="k">Agro</div><div class="v">Sin datos</div><div class="s">Se regenera en la próxima corrida.</div></div>`; return; }
  chip(chipEl,"ok","Datos agro");
  box.innerHTML = `
    <div class="tile"><div class="k">Horas de frío (temporada)</div><div class="v">${agro.horas_frio_temporada!=null?fmt(agro.horas_frio_temporada,0)+" h":"—"}</div><div class="s">&lt;0 °C: ${fmt(agro.horas_bajo_cero_temporada,0)} h · 7d: ${fmt(agro.horas_frio_7d,0)} h</div></div>
    <div class="tile"><div class="k">GDD base 10 °C</div><div class="v">${agro.gdd_temporada!=null?"+"+fmt(agro.gdd_temporada,1):"—"}</div><div class="s">Últimos 7d: +${fmt(agro.gdd_7d,1)}</div></div>
    <div class="tile"><div class="k">Humedad suelo (3–9 cm)</div><div class="v">${fmt(agro.suelo_humedad_3_9cm,1)}%</div><div class="s">9–27 cm: ${fmt(agro.suelo_humedad_9_27cm,1)}%</div></div>
    <div class="tile"><div class="k">VPD actual</div><div class="v">${fmt(agro.vpd_kpa,2)} kPa</div><div class="s">Temp. suelo 0 cm: ${fmt(agro.suelo_temp_0cm,1)} °C</div></div>`;
}

export function renderEnso(en: any): void {
  const box = $("ensoBox"), chipEl = $("ensoChip"), note = $("ensoNote"), imp = $("ensoImpacto");
  if (!box || !chipEl) return;
  if (!en) { chip(chipEl,"neutral","Sin datos ENSO"); box.innerHTML = `<div class="tile"><div class="k">ENSO</div><div class="v">Pendiente</div></div>`; return; }
  const status = en.cpc_status || en.oni_categoria || "—";
  const oni = en.oni_actual;
  const n34 = en.nino34 != null ? en.nino34 : oni;
  chip(chipEl, oni!=null?(oni>=0.5?"alert":oni<=-0.5?"warn":"ok"):"neutral", status);
  const fecha = en.cpc_fecha || (en.actualizado ? new Date(en.actualizado).toLocaleDateString("es-CL") : "");
  box.innerHTML = `
    <div class="tile"><div class="k">Estado NOAA CPC</div><div class="v" style="font-size:16px;">${esc(status)}</div><div class="s">${esc(fecha)}</div></div>
    <div class="tile"><div class="k">ONI (Niño-3.4, 3 meses)</div><div class="v">${oni!=null?(oni>0?"+":"")+fmt(oni,2)+" °C":"—"}</div><div class="s">${esc(en.oni_trimestre||"")} · ${esc(en.oni_categoria||"")}</div></div>
    <div class="tile"><div class="k">Niño-3.4 mensual</div><div class="v">${n34!=null?(n34>0?"+":"")+fmt(n34,1)+" °C":"—"}</div><div class="s">Niño-3: ${fmt(en.nino3,1)} · Niño-1+2: ${fmt(en.nino12,1)}</div></div>
    <div class="tile"><div class="k">Probabilidad El Niño</div><div class="v">${en.probabilidad_el_nino!=null?en.probabilidad_el_nino+"%":"—"}</div><div class="s">${esc(en.probabilidad_texto||"")}</div></div>`;
  if (note) note.textContent = en.synopsis || "Fuente: NOAA CPC y DMC.";
  if (imp) imp.innerHTML = `
    <p>${esc(en.synopsis||"")}</p>
    <p style="margin-top:8px;"><b>Contexto Chile:</b> El Niño suele asociarse a inviernos más lluviosos en Chile central, lo que aumenta el combustible fino (pastos) y puede elevar el riesgo de incendios en el verano siguiente; también favorece temperaturas sobre lo normal en el norte y centro.</p>
    ${en.dmc_link?`<p style="margin-top:8px;"><a href="${esc(en.dmc_link)}" target="_blank" rel="noopener noreferrer" style="font-weight:700;color:var(--accent);">Abrir Boletín de Tendencias Climáticas DMC ↗</a></p>`:""}`;
  S.cacheGlobal.enso = en;
  import("./charts.js").then(m => m.renderEnsoChart(en));
}

// ---------- ESTACIONES ----------
export function renderMetarCards(m: any, comuna: any): void {
  const box = $("metarBox"); if (!box) return;
  const ests = (m && m.estaciones) ? m.estaciones.filter((e:any) => e.ok) : [];
  if (!ests.length) { box.innerHTML = `<span class="muted">Sin datos METAR.</span>`; return; }
  ests.forEach((e:any) => e.km = distanciaKm(comuna, e));
  ests.sort((a:any,b:any) => a.km-b.km);
  box.innerHTML = ests.map((e:any) => {
    const viento = e.wspd != null ? fmt(e.wspd*1.852,0)+" km/h" : "—";
    const hora = e.reportTime ? new Date(e.reportTime).toLocaleString("es-CL",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hour12:false}) : "";
    return `<div class="station">
      <div class="head"><span>${esc(e.nombre)} · ${esc(e.icao)}</span><small>${Math.round(e.km)} km</small></div>
      <div class="vals">${e.ok?`🌡️ ${fmt(e.temp,1)} °C · 💧 ${fmt(e.dewp,1)} °C · 💨 ${viento}`:`<span class="err">Sin observación METAR reciente</span>`}</div>
      <div class="muted">${hora?`Observado: ${esc(hora)}`:""}</div>
      ${e.raw?`<details><summary>METAR crudo</summary><div class="raw">${esc(e.raw)}</div></details>`:""}
    </div>`;
  }).join("");
}

export function renderRedMeteoCards(rm: any, comuna: any): void {
  const box = $("stationsBox"); if (!box) return;
  const ests = (rm && rm.estaciones && rm.estaciones.length) ? rm.estaciones : REDMETEO_FALLBACK;
  const ord = ests.map((e:any) => ({...e, km: distanciaKm(comuna, e)})).sort((a:any,b:any) => a.km-b.km);
  const cerca = ord.filter((e:any) => e.km <= 500);
  if (!cerca.length) { box.innerHTML = `<div class="muted">No hay estaciones RedMeteo cerca.</div>`; return; }
  box.innerHTML = cerca.map((e:any) => `
    <div class="station">
      <div class="head"><span>${esc(e.nombre)}</span><small>${Math.round(e.km)} km · ${esc(e.codigo)}</small></div>
      <div class="vals">${e.ok?`🌡️ ${fmt(e.temperatura,1)} °C · 💧 ${fmt(e.humedad)}% · 💨 ${fmt(e.viento)} km/h`:`<span class="err">${esc(e.error||"Sin datos")}</span>`}</div>
      <details><summary>Ver widget original RedMeteo</summary><iframe src="${esc(e.url)}" loading="lazy" title="${esc(e.nombre)}"></iframe></details>
    </div>`).join("");
}

export function renderOSMCard(os: any): void {
  const box = $("osmBox"); if (!box) return;
  const ests = os?.estaciones || [];
  if (!ests.length) { box.innerHTML = `<span class="muted">Sin estaciones OSM.</span>`; return; }
  box.innerHTML = ests.slice(0,12).map((e:any) => `<div class="quake"><span><b>${esc(e.nombre)}</b> ${esc(e.operador||"")}</span><span class="muted">${fmt(e.lat,2)}, ${fmt(e.lon,2)}</span></div>`).join("");
}

export function renderINIACards(inia: any, comuna: any): void {
  const box = $("iniaBox"); if (!box) return;
  if (comuna && comuna.lat > -30) { box.innerHTML = `<div class="muted">INIA es continental; no tiene estaciones en Rapa Nui.</div>`; return; }
  const ests = inia?.estaciones || [];
  if (!ests.length) { box.innerHTML = `<div class="muted">Sin datos INIA.</div>`; return; }
  box.innerHTML = ests.map((s:any) => `<div class="inia-item"><div><b>${esc(s.nombre)}</b><br><span class="muted">${esc(s.zona)}</span></div><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">Abrir INIA</a></div>`).join("");
}

