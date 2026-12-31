"use client";

import { useEffect, useState } from "react";
import { ChartNoAxesCombined, Boxes, ReceiptText, Warehouse, RefreshCw, LogOut, ScanLine } from "lucide-react";
import { url, key } from "@/lib/project";
import s from "./mobile.module.css";

type Day = { dia:string; ventas:number; utilidad:number; gastos:number; tickets:number };
type Product = { id:number; nombre:string; codigo:string; stock:number; minimo:number; disponible:number; precio:number; combo:number };
type Panel = {
  empresa:string; hoy:string; bodega:string; serie:Day[]; productos:Product[];
  cobrar:number; pagar:number; turnos:number; ordenes:number;
  ubicaciones:{id:number; bodega:string; lote:string; vence:string; cantidad:number}[];
  recientes:{fecha:string; nombre:string; total:number; cantidad:number; metodo:string}[];
};
type ResponseData = {datos:Panel; actualizado:string; hasta:string};
const tabs = ["Resumen","Ventas","Inventario","Bodegas"];
const icons = [ChartNoAxesCombined, ReceiptText, Boxes, Warehouse];
const peso = new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0});
const money = (n:number)=>peso.format(n);
const formatDate = (iso:string)=>iso.split("-").reverse().join("/");
const session = "invent.ronda.visor";

export default function Home(){
  const [data,setData]=useState<ResponseData|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [tab,setTab]=useState(0);
  const [period,setPeriod]=useState(1);
  const [query,setQuery]=useState("");
  const [filter,setFilter]=useState("");
  const [last,setLast]=useState(0);
  const [refresh,setRefresh]=useState(0);
  const [ready,setReady]=useState(false);

  useEffect(()=>{
    const fragment=new URLSearchParams(location.hash.slice(1));
    if(fragment.has("v")){
      sessionStorage.removeItem(session);
      const v=fragment.get("v")||"";
      if(/^[a-f0-9]{64}$/.test(v)) sessionStorage.setItem(session,v);
      history.replaceState(null,"",location.pathname);
    }
    const clave=sessionStorage.getItem(session);
    let alive=true, loading=false;
    const controller=new AbortController();
    async function read(){
      if(!clave){setReady(true);return;}
      if(loading || document.hidden)return;
      loading=true;
      setBusy(true);
      try{
        const r=await fetch(url+"/rest/v1/rpc/ronda_leer",{
          method:"POST",cache:"no-store",headers:{apikey:key,"Content-Type":"application/json"},
          body:JSON.stringify({clave}),signal:AbortSignal.any([controller.signal,AbortSignal.timeout(14000)])
        });
        if(!r.ok)throw new Error();
        const result:ResponseData|null=await r.json();
        if(!alive)return;
        if(!result?.datos?.serie){
          setData(null);sessionStorage.removeItem(session);
          setError("El acceso venció o fue revocado. Escanea un QR nuevo.");return;
        }
        setData(result);setError("");setLast(Date.now());
      }catch{
        if(alive){setError("Sin conexión. Reintento automático en 30 segundos.");setLast(Date.now());}
      }finally{loading=false;if(alive){setReady(true);setBusy(false);}}
    }
    void read();
    const timer=setInterval(read,30000);
    document.addEventListener("visibilitychange",read);
    return ()=>{alive=false;controller.abort();clearInterval(timer);document.removeEventListener("visibilitychange",read);};
  },[refresh]);

  useEffect(()=>{
    if(!data)return;
    const t=setTimeout(()=>{sessionStorage.removeItem(session);location.reload();},Math.max(0,Date.parse(data.hasta)-Date.now()));
    return ()=>clearTimeout(t);
  },[data]);
  const p=data?.datos;
  if(!p||!data)return <main className={s.entry}><section>
    <ScanLine size={46}/><h1>Ronda</h1><h2>{!ready?"Conectando…":"Tu negocio en el celular"}</h2>
    <p>{error||"En Ronda para Windows, abre Panel móvil como administrador y escanea el QR con la cámara de tu celular."}</p>
    {error&&<button onClick={()=>setRefresh(v=>v+1)}>Reintentar</button>}
    <a href="/invent/cuenta/">Ingresar con cuenta de Supabase</a></section></main>;
  const days=p.serie.slice(-period);
  const sum=(k:keyof Omit<Day,"dia">)=>days.reduce((a,b)=>a+b[k],0);
  const chart=p.serie.slice(-7);
  const max=Math.max(1,...chart.map(d=>d.ventas));
  const stale=last-Date.parse(data.actualizado)>240000;
  const names=new Map(p.productos.map(r=>[r.id,r.nombre]));
  const search=(str:string)=>str.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase());
  const exp=(v:string)=>v?(Date.parse(v)-Date.parse(p.hoy))/86400000:Infinity;
  const metric=(title:string,value:string|number)=><article><small>{title}</small><strong>{value}</strong></article>;
  return <main className={s.app}>
    <header><div><small>RONDA · CONSULTA</small><h1>{p.empresa}</h1></div>
      <button aria-label="Actualizar" disabled={busy} onClick={()=>setRefresh(v=>v+1)}><RefreshCw size={19}/></button>
      <button aria-label="Salir del panel" onClick={()=>{sessionStorage.removeItem(session);location.reload();}}><LogOut size={19}/></button>
    </header>
    <p role="status" className={error||stale?s.warn:s.status}>{error|| (stale?"Sin actualización reciente · ":"Último envío · ")}
      {new Date(data.actualizado).toLocaleString("es-CO",{dateStyle:"short",timeStyle:"short"})}</p>
    <nav>{tabs.map((name,i)=>{const Icon=icons[i];return <button key={name} aria-pressed={tab===i} onClick={()=>{setTab(i);setFilter("");setQuery("");}}><Icon size={20}/>{name}</button>;})}</nav>
    {tab===0&&<>
      <div className={s.period}>{[1,7,30].map(n=><button key={n} aria-pressed={period===n} onClick={()=>setPeriod(n)}>{n===1?"Hoy":n+" días"}</button>)}</div>
      <div className={s.hero}><small>Ventas netas · hasta {formatDate(p.hoy)}</small><strong>{money(sum("ventas"))}</strong><span>{sum("tickets")} tickets · {p.turnos} turnos abiertos</span></div>
      <div className={s.grid}>{metric("Utilidad estimada",money(sum("utilidad")))}{metric("Gastos y mermas",money(sum("gastos")))}{metric("Por cobrar",money(p.cobrar))}{metric("Por pagar",money(p.pagar))}</div>
      <section><h2>Ventas netas · últimos 7 días</h2>{chart.map(d=><div className={s.row} key={d.dia}><small>{formatDate(d.dia).slice(0,5)}</small><div className={s.bar}><div style={{width:100*d.ventas/max+"%"}}/></div><b>{money(d.ventas)}</b></div>)}</section>
      <div className={s.grid}>{metric("Órdenes pendientes",p.ordenes)}{metric("Stock bajo en "+p.bodega,p.productos.filter(x=>!x.combo&&x.disponible<=x.minimo).length)}</div>
    </>}
    {tab>0&&<section><h2>{tab===1?"Últimas 60 líneas de venta":tab===2?"Venta desde "+p.bodega:"Existencias por lote"}</h2>
      <input type="search" placeholder="Buscar en esta sección" aria-label="Buscar" value={query} onChange={e=>setQuery(e.target.value)}/>
      {tab===2&&<select aria-label="Filtro de inventario" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">Todos los productos</option><option>Stock bajo</option><option>Agotados</option></select>}
      {tab===3&&<select aria-label="Filtro de lotes" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">Todas las bodegas</option><option>Vencidos</option><option>Vencen en 30 días</option>{Array.from(new Set(p.ubicaciones.map(x=>x.bodega))).map(n=><option key={n} value={"b:"+n}>{n}</option>)}</select>}
      <div className={s.results}>
      {tab===1&&p.recientes.filter(r=>search(r.nombre||"")).map((r,i)=><div key={i} className={s.row}><div>{r.cantidad} × {r.nombre}<small>{r.fecha.slice(0,16)} · {r.metodo}</small></div><b>{money(r.total)}</b></div>)}
      {tab===2&&p.productos.filter(r=>search(r.nombre+" "+r.codigo)&&(!filter||r.disponible<=(filter==="Agotados"?0:r.minimo))).map(r=><div className={s.row} key={r.id}><div>{r.nombre}<small>{money(r.precio)} · {r.combo?"Combo":"Total físico "+r.stock}</small></div><b className={r.disponible<=r.minimo?s.danger:""}>{r.disponible} disp.</b></div>)}
      {tab===3&&p.ubicaciones.filter(x=>search(names.get(x.id)+" "+x.lote)&&(!filter||filter==="b:"+x.bodega||(filter==="Vencidos"&&exp(x.vence)<0)||(filter==="Vencen en 30 días"&&exp(x.vence)>=0&&exp(x.vence)<=30))).map((x,i)=><div className={s.row} key={i}><div>{names.get(x.id)}<small>{x.bodega} · {x.lote||"Sin lote"}</small>{x.vence&&<small className={exp(x.vence)<0?s.danger:""}>{exp(x.vence)<0?"Vencido":"Vence"} {formatDate(x.vence)}</small>}</div><b>{x.cantidad} und.</b></div>)}
      </div></section>}
    <footer>Solo lectura · Acceso hasta {new Date(data.hasta).toLocaleString("es-CO")}</footer>
  </main>;
}
