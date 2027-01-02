import { $, fmt, _descargar, S } from "./app.js";

export function renderMeteograma(hourly: any, om: any, c: any): void {
  const canvas = $("meteoChart") as HTMLCanvasElement | null;
  const msg = $("meteoMsg"), info = $("meteoInfo");
  if (!canvas || !msg) return;
  const h = hourly || (om && om.hourly);
  if (!h || !h.time || !h.time.length) {
    msg.innerHTML = `<span class="muted">Sin datos horarios disponibles todavía (se regeneran con la próxima actualización).</span>`;
    if (S.meteoChart) { S.meteoChart.destroy(); S.meteoChart = null; }
    return;
  }
  if (typeof Chart === "undefined") { msg.innerHTML = `<span class="err">Chart.js no cargado: revisa public/vendor/chart.umd.min.js</span>`; return; }
  msg.textContent = "";
  const n = Math.min(72, h.time.length);
  const labels: string[] = [], temp: any[] = [], app: any[] = [], prob: any[] = [], rain: any[] = [], wind: any[] = [], gust: any[] = [], uv: any[] = [];
  for (let i = 0; i < n; i++) {
    const dt = new Date(h.time[i]);
    const hh = String(dt.getHours()).padStart(2,"0");
    const dd = dt.toLocaleDateString("es-CL",{day:"2-digit",month:"2-digit"});
    labels.push(i%6===0 ? (hh==="00" ? dd : `${hh}h`) : "");
    temp.push(h.temperature_2m?.[i] ?? null);
    app.push(h.apparent_temperature?.[i] ?? null);
    prob.push(h.precipitation_probability?.[i] ?? null);
    rain.push(h.precipitation?.[i] ?? null);
    wind.push(h.wind_speed_10m?.[i] ?? null);
    gust.push(h.wind_gusts_10m?.[i] ?? null);
    uv.push(h.uv_index?.[i] ?? null);
  }
  S.cacheGlobal.hourlyActual = { slug: c?c.slug:"chile", time: h.time.slice(0,n), temp: temp.slice(), app: app.slice(), prob: prob.slice(), rain: rain.slice(), wind: wind.slice(), gust: gust.slice(), uv: uv.slice(), hum: h.relative_humidity_2m?h.relative_humidity_2m.slice(0,n):[], cloud: h.cloud_cover?h.cloud_cover.slice(0,n):[] };
  S.cacheGlobal.meteoArgs = { hourly, om, c };
  if (info) info.textContent = `${n} h · ${h.time[0].slice(0,16).replace("T"," ")} → ${h.time[n-1].slice(11,16)}`;
  if (S.meteoChart) { S.meteoChart.destroy(); S.meteoChart = null; }
  const oscuro = document.documentElement.getAttribute("data-theme")==="dark";
  const gridColor = oscuro?"rgba(255,255,255,.08)":"rgba(15,23,42,.08)";
  const tickColor = oscuro?"#a9b8cf":"#5b6b82";
  const tempColor = oscuro?"#7cb3ff":"#2563eb";
  const appColor = oscuro?"#fbbf24":"#d97706";
  const rainColor = oscuro?"rgba(96,165,250,.55)":"rgba(37,99,235,.35)";
  const bgPlugin = { id:"bgColor", beforeDraw:(chart:any) => { const ctx = chart.ctx; const color = document.documentElement.getAttribute("data-theme")==="dark"?"#141e30":"#ffffff"; ctx.save(); ctx.globalCompositeOperation="destination-over"; ctx.fillStyle=color; ctx.fillRect(0,0,chart.width,chart.height); ctx.restore(); } };
  S.meteoChart = new Chart(canvas, {
    type:"bar",
    data:{ labels, datasets:[
      {type:"line",label:"Temp °C",data:temp,yAxisID:"y",borderColor:tempColor,backgroundColor:tempColor,tension:.35,pointRadius:0,borderWidth:2.5,spanGaps:true,order:1},
      {type:"line",label:"Sensación °C",data:app,yAxisID:"y",borderColor:appColor,borderDash:[5,4],pointRadius:0,borderWidth:1.5,tension:.35,spanGaps:true,order:2},
      {type:"bar",label:"Lluvia mm",data:rain,yAxisID:"y1",backgroundColor:rainColor,borderRadius:3,barPercentage:.7,categoryPercentage:.8,order:3}
    ]},
    options:{ responsive:true, maintainAspectRatio:false, animation:false, interaction:{mode:"index",intersect:false},
      plugins:{ legend:{labels:{color:tickColor,boxWidth:12,font:{size:11}}}, tooltip:{callbacks:{title:(items:any[])=>items[0]?.label||"", label:(ctx:any)=>{const i=ctx.dataIndex;return[`Temp: ${fmt(temp[i],1)} °C (sens. ${fmt(app[i],1)} °C)`,`Lluvia: ${fmt(rain[i],1)} mm (${fmt(prob[i],0)}%)`,`Viento: ${fmt(wind[i],0)} km/h · rachas ${fmt(gust[i],0)} km/h`,`UV: ${fmt(uv[i],1)}`];}}} },
      scales:{ x:{ticks:{color:tickColor,autoSkip:false,maxRotation:0,font:{size:10}},grid:{display:false}}, y:{position:"left",ticks:{color:tickColor,font:{size:10},callback:(v:number)=>v+"°"},grid:{color:gridColor}}, y1:{position:"right",beginAtZero:true,ticks:{color:tickColor,font:{size:10},callback:(v:number)=>v+" mm"},grid:{display:false}} }
    },
    plugins:[bgPlugin]
  });
}

export function descargarCSVHorario(): void {
  const d = S.cacheGlobal.hourlyActual;
  if (!d) { alert("Aún no hay datos horarios cargados."); return; }
  const rows: any[][] = [["fecha_hora_local","temp_c","sensacion_c","humedad_pct","prob_lluvia_pct","lluvia_mm","viento_kmh","rachas_kmh","uv","nubosidad_pct"]];
  for (let i = 0; i < d.time.length; i++) rows.push([d.time[i],fmt(d.temp[i],1),fmt(d.app[i],1),d.hum[i]!=null?fmt(d.hum[i],0):"",fmt(d.prob[i],0),fmt(d.rain[i],1),fmt(d.wind[i],1),fmt(d.gust[i],1),fmt(d.uv[i],1),d.cloud[i]!=null?fmt(d.cloud[i],0):""]);
  const csv = "\uFEFF" + rows.map(r => r.map(v => `"${String(v??"").replace(/"/g,'""')}"`).join(",")).join("\n");
  _descargar(`meteo_${d.slug}_72h.csv`, csv);
}

export function descargarCSVDiario(): void {
  const d = S.cacheGlobal.diarioActual;
  if (!d) { alert("Aún no hay pronóstico diario cargado."); return; }
  const rows: any[][] = [["fecha","tmax_c","tmin_c","lluvia_mm","prob_lluvia_pct","uv_max","et0_mm","viento_max_kmh","rachas_max_kmh","weather_code"]];
  for (let i = 0; i < d.time.length; i++) rows.push([d.time[i],fmt(d.tmax[i],1),fmt(d.tmin[i],1),fmt(d.rain[i],1),fmt(d.prob[i],0),fmt(d.uv[i],1),fmt(d.et0[i],2),d.wmax[i]!=null?fmt(d.wmax[i],0):"",d.gust[i]!=null?fmt(d.gust[i],0):"",d.code[i]!=null?d.code[i]:""]);
  const csv = "\uFEFF" + rows.map(r => r.map(v => `"${String(v??"").replace(/"/g,'""')}"`).join(",")).join("\n");
  _descargar(`meteo_${d.slug}_10d.csv`, csv);
}

export function descargarMeteogramaPNG(): void {
  if (!S.meteoChart) { alert("Meteograma no disponible todavía."); return; }
  S.meteoChart.canvas.toBlob((blob: Blob | null) => {
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `meteograma_${S.cacheGlobal.hourlyActual?.slug||"chile"}.png`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "image/png");
}

export function renderMarChart(focoId: string): void {
  if (typeof Chart === "undefined") return;
  const mar = S.cacheGlobal.mar;
  const f = (mar?.focos||[]).find((x:any) => x.id === focoId) || (mar?.focos||[])[0];
  const canvas = $("marChart") as HTMLCanvasElement | null;
  if (!f || !canvas) return;
  const h = (f.openmeteo||{}).hourly || {};
  const times = h.time || [];
  if (!times.length) return;
  const n = Math.min(72, times.length);
  const labels: string[] = [], wv: any[] = [], sw: any[] = [], ww: any[] = [], per: any[] = [];
  for (let i = 0; i < n; i++) {
    const dt = new Date(times[i]);
    labels.push(i%3===0 ? `${String(dt.getDate()).padStart(2,"0")}/${String(dt.getMonth()+1).padStart(2,"0")} ${String(dt.getHours()).padStart(2,"0")}h` : "");
    wv.push(h.wave_height?.[i] ?? null);
    sw.push(h.swell_wave_height?.[i] ?? null);
    ww.push(h.wind_wave_height?.[i] ?? null);
    per.push(h.wave_period?.[i] ?? null);
  }
  if (S.marChart) { S.marChart.destroy(); S.marChart = null; }
  const dark = document.documentElement.getAttribute("data-theme")==="dark";
  const tick = dark?"#a9b8cf":"#5b6b82";
  const grid = dark?"rgba(255,255,255,.08)":"rgba(15,23,42,.08)";
  const bgPlugin = { id:"bgColorMar", beforeDraw:(chart:any) => { const ctx = chart.ctx; const c = document.documentElement.getAttribute("data-theme")==="dark"?"#141e30":"#ffffff"; ctx.save(); ctx.globalCompositeOperation="destination-over"; ctx.fillStyle=c; ctx.fillRect(0,0,chart.width,chart.height); ctx.restore(); } };
  S.marChart = new Chart(canvas, {
    type:"line",
    data:{ labels, datasets:[
      {label:"Ola total (m)",data:wv,borderColor:"#2563eb",backgroundColor:"#2563eb",yAxisID:"y",tension:.35,pointRadius:0,borderWidth:2.5,spanGaps:true},
      {label:"Swell (m)",data:sw,borderColor:"#0ea5e9",backgroundColor:"#0ea5e9",yAxisID:"y",tension:.35,pointRadius:0,borderWidth:1.5,spanGaps:true},
      {label:"Mar de viento (m)",data:ww,borderColor:"#f59e0b",backgroundColor:"#f59e0b",yAxisID:"y",tension:.35,pointRadius:0,borderWidth:1.5,spanGaps:true},
      {label:"Período (s)",data:per,borderColor:"#64748b",borderDash:[5,4],yAxisID:"y1",tension:.35,pointRadius:0,borderWidth:1.5,spanGaps:true}
    ]},
    options:{ responsive:true, maintainAspectRatio:false, animation:false, interaction:{mode:"index",intersect:false},
      plugins:{ legend:{labels:{color:tick,boxWidth:12,font:{size:11}}} },
      scales:{ x:{ticks:{color:tick,maxRotation:0,font:{size:10}},grid:{display:false}}, y:{position:"left",ticks:{color:tick,callback:(v:number)=>v+" m"},grid:{color:grid}}, y1:{position:"right",beginAtZero:true,ticks:{color:tick,callback:(v:number)=>v+" s"},grid:{display:false}} }
    },
    plugins:[bgPlugin]
  });
}

export function renderEnsoChart(en: any): void {
  if (typeof Chart === "undefined") return;
  const canvas = $("ensoChart") as HTMLCanvasElement | null;
  const hist = en?.historial_oni || [];
  if (!canvas || !hist.length) return;
  const labels = hist.map((x:any) => `${x.season} ${x.year}`);
  const data = hist.map((x:any) => x.anom);
  if (S.ensoChart) { S.ensoChart.destroy(); S.ensoChart = null; }
  const dark = document.documentElement.getAttribute("data-theme")==="dark";
  const tick = dark?"#a9b8cf":"#5b6b82";
  const grid = dark?"rgba(255,255,255,.08)":"rgba(15,23,42,.08)";
  const bgPlugin = { id:"bgColorEnso", beforeDraw:(chart:any) => { const ctx = chart.ctx; const c = document.documentElement.getAttribute("data-theme")==="dark"?"#141e30":"#ffffff"; ctx.save(); ctx.globalCompositeOperation="destination-over"; ctx.fillStyle=c; ctx.fillRect(0,0,chart.width,chart.height); ctx.restore(); } };
  S.ensoChart = new Chart(canvas, {
    type:"line",
    data:{ labels, datasets:[
      {label:"ONI (°C)",data,borderColor:"#2563eb",backgroundColor:"rgba(37,99,235,.15)",fill:true,tension:.35,pointRadius:2,borderWidth:2.5},
      {label:"+0,5 El Niño",data:data.map(()=>0.5),borderColor:"#d64545",borderDash:[4,4],pointRadius:0,borderWidth:1},
      {label:"−0,5 La Niña",data:data.map(()=>-0.5),borderColor:"#2563eb",borderDash:[4,4],pointRadius:0,borderWidth:1}
    ]},
    options:{ responsive:true, maintainAspectRatio:false, animation:false,
      plugins:{ legend:{labels:{color:tick,boxWidth:12,font:{size:10}}} },
      scales:{ x:{ticks:{color:tick,maxRotation:0,font:{size:9},autoSkip:true,maxTicksLimit:12},grid:{display:false}}, y:{ticks:{color:tick,callback:(v:number)=>v+" °C"},grid:{color:grid},suggestedMin:-2.5,suggestedMax:3} }
    },
    plugins:[bgPlugin]
  });
}
