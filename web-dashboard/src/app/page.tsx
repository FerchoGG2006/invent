"use client";

import { useEffect, useState } from "react";
import { ChartNoAxesCombined, Boxes, ReceiptText, Warehouse, RefreshCw, LogOut, Store, Eye, EyeOff } from "lucide-react";
import { supabase } from "@/lib/supabase";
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

function example():ResponseData {
  const now = new Date();
  const date = (offset:number) => {
    const d = new Date(now);
    d.setDate(d.getDate()+offset);
    return [d.getFullYear(), String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
  };
  const serie = Array.from({length:30},(_,i)=>{
    const ventas = [502000,685000,364000,416000,592000,890000,752000][i%7];
    const gastos = 24000 + (i%4)*9000;
    return {dia:date(i-29),ventas,gastos,utilidad:ventas*.4-gastos,tickets:15+i%12};
  });
  const productos = ["Cerveza rubia","Agua mineral","Limonada","Gaseosa","Café frío"].map((nombre,i)=>{
    const disponible=[32,5,16,0,10][i];
    return {id:i+1,codigo:"BAR-00"+(i+1),nombre,stock:disponible+(i===0?24:0),minimo:8,
      disponible,precio:[7000,3000,8000,4000,9500][i],combo:0};
  });
  const ubicaciones = productos.filter(p=>p.disponible).map(p=>({
    id:p.id,cantidad:p.disponible,bodega:"Barra",lote:"L-20"+p.id,vence:date(p.id*14)
  }));
  ubicaciones.push({id:1,cantidad:24,bodega:"Reserva",lote:"L-301",vence:date(90)});
  const recientes = [0,1,2,4,0,2].map((idx,i)=>{
    const item=productos[idx], cantidad=1+i%3;
    return {fecha:date(0)+" "+(19-i)+":15",nombre:item.nombre,total:item.precio*cantidad,
      cantidad,metodo:["Efectivo","Nequi","Tarjeta"][i%3]};
  });
  return {actualizado:now.toISOString(),hasta:"",datos:{empresa:"Bar La Terraza",hoy:date(0),bodega:"Barra",
    serie,productos,ubicaciones,recientes,cobrar:125000,pagar:290000,turnos:1,ordenes:2}};
}

type Business = {id:string;nombre:string;estado:"listo"|"pendiente"|"sin_resumen";actualizado:string|null};
type Access = {negocios:Business[];datos:Panel|null};

function AccountPanel({logout}:{logout:()=>void}){
  const [selected,select]=useState("");
  const [access,setAccess]=useState<Access|null>(null);
  const [error,setError]=useState("");
  const [revision,reload]=useState(0);
  const [last,setLast]=useState(0);
  const refresh=()=>reload(n=>n+1);

  useEffect(()=>{
    let live=true,loading=false;
    const abort=new AbortController();
    async function read(){
      if(loading||document.hidden)return;
      loading=true;
      try {
        const {data,error}=await supabase.rpc("mis_paneles",{seleccion:selected||null})
          .abortSignal(AbortSignal.any([abort.signal,AbortSignal.timeout(15000)]));
        if(!live)return;
        if(error||!data?.negocios)throw Error();
        const result:Access=data;
        const business=result.negocios.find(n=>n.id===selected);
        if(!business&&result.negocios.length){
          select(result.negocios[0].id);
          setAccess({...result,datos:null});
        }else setAccess(result);
        setLast(Date.now());setError("");
      }catch{
        if(live){setAccess(null);setError("No se pudo consultar tu cuenta. Comprueba la conexión y vuelve a intentar.");}
      }finally{loading=false;}
    }
    void read();
    const timer=setInterval(read,30000);
    document.addEventListener("visibilitychange",read);
    return ()=>{live=false;abort.abort();clearInterval(timer);document.removeEventListener("visibilitychange",read);};
  },[selected,revision]);

  const business=access?.negocios.find(n=>n.id===selected);
  const controls=<div className={s.chooser}>
    {access?.negocios.length?<label>Negocio
      <select value={selected} onChange={e=>{
        setAccess({...access,datos:null});select(e.target.value);
      }}>{access.negocios.map(n=><option key={n.id} value={n.id}>{n.nombre}</option>)}</select>
    </label>:<strong>Ronda</strong>}
    <button aria-label="Actualizar" onClick={refresh}><RefreshCw size={19}/></button>
    <button onClick={logout}>Salir</button>
  </div>;
  if(business?.actualizado && business.estado==="listo" && access?.datos)
    return <Dashboard key={business.id} controls={controls} last={last}
      data={{datos:access.datos,actualizado:business.actualizado,hasta:""}}/>;
  return <main className={s.app}>{controls}<section role="status">
    {error?<><p>{error}</p><button onClick={refresh}>Reintentar</button></>:
      !access?<p>Consultando negocios…</p>:
      !access.negocios.length?<><h2>Sin negocios asignados</h2><p>Solicita al administrador que vincule tu correo a la caja.</p>
      <a href={`${process.env.NEXT_PUBLIC_BASE_PATH ?? "/invent"}/cuenta/`}>Administrar cuenta de nube</a></>:
      business?.estado==="pendiente"?<><h2>Pendiente de vinculación</h2>
      <p>En la caja de {business.nombre}, abre Panel móvil y pulsa Compartir ventas. Acepta la solicitud desde el PC autorizado después de comparar la frase.</p></>:
      business?.estado==="sin_resumen"?<><h2>Esperando el primer envío</h2><p>En la caja, abre Panel móvil y autoriza compartir el resumen. Mantén Ronda abierta con internet.</p></>:
      <p>Cargando el resumen…</p>}
  </section></main>;
}

export default function Home(){
  const [uid,setUid]=useState<string|null|undefined>();
  const [demo,setDemo]=useState(false);
  const [data,setData]=useState<ResponseData|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [last,setLast]=useState(0);
  const [refresh,setRefresh]=useState(0);
  const [ready,setReady]=useState(false);
  const [visible,setVisible]=useState(false);

  useEffect(()=>{
    const {data:{subscription}}=supabase.auth.onAuthStateChange((_event,current)=>{
      setUid(current?.user.id??null);
    });
    return ()=>subscription.unsubscribe();
  },[]);

  async function login(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=e.currentTarget;
    const fields=new FormData(form);
    setBusy(true);setError("");
    try{
      const result=await supabase.auth.signInWithPassword({
        email:String(fields.get("email")).trim(),password:String(fields.get("password"))
      });
      if(result.error) setError(result.error.status===429?"Espera unos minutos antes de intentarlo de nuevo.":"No se pudo iniciar sesión. Revisa el correo y la contraseña de tu cuenta de nube.");
      else form.reset();
    }catch{setError("Comprueba tu conexión e inténtalo de nuevo.");}
    finally{setBusy(false);}
  }

  async function logout(){
    const {error}=await supabase.auth.signOut({scope:"local"});
    if(error)window.alert("No se pudo cerrar la sesión. Revisa tu conexión e inténtalo de nuevo.");
  }

  useEffect(()=>{
    const fragment=new URLSearchParams(location.hash.slice(1));
    if(fragment.has("v")){
      sessionStorage.removeItem(session);
      const v=fragment.get("v")||"";
      if(/^[a-f0-9]{64}$/.test(v)) sessionStorage.setItem(session,v);
      else setTimeout(()=>{if(alive)setError("El enlace está incompleto. Solicita otro al administrador.");},0);
      history.replaceState(null,"",location.pathname);
    }
    const clave=sessionStorage.getItem(session);
    let alive=true, loading=false;
    const controller=new AbortController();
    async function read(){
      if(!clave){
        setReady(true);return;
      }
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
          setError("El enlace ya no está activo. Inicia sesión para continuar.");return;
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
    if(!data || demo)return;
    const t=setTimeout(()=>{sessionStorage.removeItem(session);location.reload();},Math.max(0,Date.parse(data.hasta)-Date.now()));
    return ()=>clearTimeout(t);
  },[data,demo]);
  if(data)return <Dashboard data={data} last={last} demo={demo} error={error} busy={busy} refresh={()=>setRefresh(n=>n+1)}/>;
  if(uid&&ready)return <AccountPanel key={uid} logout={logout}/>;
  const loading=!ready||uid===undefined;
  return <main className={s.entry}><section>
    <div className={s.brand}><Store size={30}/><h1>RONDA</h1></div>
    <h2>{loading?"Conectando…":"Iniciar sesión"}</h2>
    {!loading&&<>
      <p>Consulta tus negocios con tu cuenta de nube de Ronda.</p>
      <form method="post" onSubmit={login}>
        <label htmlFor="email">Correo electrónico</label>
        <input type="email" name="email" id="email" autoComplete="username" placeholder="tu@correo.com" required/>
        <label htmlFor="password">Contraseña</label>
        <div className={s.password}>
          <input type={visible?"text":"password"} name="password" id="password" autoComplete="current-password" required/>
          <button type="button" aria-label={visible?"Ocultar contraseña":"Mostrar contraseña"} onClick={()=>setVisible(!visible)}>
            {visible?<EyeOff size={20}/>:<Eye size={20}/>}
          </button>
        </div>
        {error&&<p role="alert">{error}</p>}
        <button type="submit" disabled={busy}>{busy?"Conectando…":"Entrar a Ronda"}</button>
      </form>
      <button className={s.back} onClick={()=>{setDemo(true);setData(example());}}>Ver demostración</button>
    </>}
  </section></main>;
}

function Dashboard({data,demo=false,last,error="",busy=false,refresh,controls}:{
  data:ResponseData;demo?:boolean;last:number;error?:string;busy?:boolean;refresh?:()=>void;controls?:React.ReactNode;
}){
  const [tab,setTab]=useState(0);
  const [period,setPeriod]=useState(1);
  const [query,setQuery]=useState("");
  const [filter,setFilter]=useState("");
  const p=data.datos;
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
    {controls}
    {demo&&<div className={s.sample}><span>Demostración · Datos ficticios</span>
      <button onClick={()=>location.reload()}>Ver mi negocio</button></div>}
    <header><div><small>RONDA · CONSULTA</small><h1>{p.empresa}</h1></div>
      {!demo&&!controls&&<><button aria-label="Actualizar" disabled={busy} onClick={refresh}><RefreshCw size={19}/></button>
      <button aria-label="Salir del panel" onClick={()=>{sessionStorage.removeItem(session);location.reload();}}><LogOut size={19}/></button></>}
    </header>
    {!demo&&<p role="status" className={error||stale?s.warn:s.status}>{error|| (stale?"Sin actualización reciente · ":"Último envío · ")}
      {new Date(data.actualizado).toLocaleString("es-CO",{dateStyle:"short",timeStyle:"short"})}</p>}
    <nav>{tabs.map((name,i)=>{const Icon=icons[i];return <button key={name} aria-pressed={tab===i} onClick={()=>{setTab(i);setFilter("");setQuery("");}}><Icon size={20}/>{name}</button>;})}</nav>
    {tab===0&&<>
      <div className={s.period}>{[1,7,30].map(n=><button key={n} aria-pressed={period===n} onClick={()=>setPeriod(n)}>{n===1?"Hoy":n+" días"}</button>)}</div>
      <div className={s.hero}><small>Ventas netas · hasta {formatDate(p.hoy)}</small><strong>{money(sum("ventas"))}</strong><span>{sum("tickets")} tickets · {p.turnos} {p.turnos===1?"turno abierto":"turnos abiertos"}</span></div>
      <div className={s.grid}>{metric("Utilidad estimada",money(sum("utilidad")))}{metric("Gastos y mermas",money(sum("gastos")))}{metric("Por cobrar",money(p.cobrar))}{metric("Por pagar",money(p.pagar))}</div>
      <section><h2>Ventas netas · últimos 7 días</h2>{chart.map(d=><div className={s.row} key={d.dia}><small>{formatDate(d.dia).slice(0,5)}</small><div className={s.bar}><div style={{width:100*d.ventas/max+"%"}}/></div><b>{money(d.ventas)}</b></div>)}</section>
      <div className={s.grid}>{metric("Órdenes pendientes",p.ordenes)}{metric("Stock bajo en "+p.bodega,p.productos.filter(x=>!x.combo&&x.disponible<=x.minimo).length)}</div>
    </>}
    {tab>0&&<section><h2>{tab===1?(demo?"Ventas de ejemplo":"Últimas 60 líneas de venta"):tab===2?"Venta desde "+p.bodega:"Existencias por lote"}</h2>
      <input type="search" placeholder="Buscar en esta sección" aria-label="Buscar" value={query} onChange={e=>setQuery(e.target.value)}/>
      {tab===2&&<select aria-label="Filtro de inventario" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">Todos los productos</option><option>Stock bajo</option><option>Agotados</option></select>}
      {tab===3&&<select aria-label="Filtro de lotes" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">Todas las bodegas</option><option>Vencidos</option><option>Vencen en 30 días</option>{Array.from(new Set(p.ubicaciones.map(x=>x.bodega))).map(n=><option key={n} value={"b:"+n}>{n}</option>)}</select>}
      <div className={s.results}>
      {tab===1&&p.recientes.filter(r=>search(r.nombre||"")).map((r,i)=><div key={i} className={s.row}><div>{r.cantidad} × {r.nombre}<small>{r.fecha.slice(0,16)} · {r.metodo}</small></div><b>{money(r.total)}</b></div>)}
      {tab===2&&p.productos.filter(r=>search(r.nombre+" "+r.codigo)&&(!filter||r.disponible<=(filter==="Agotados"?0:r.minimo))).map(r=><div className={s.row} key={r.id}><div>{r.nombre}<small>{money(r.precio)} · {r.combo?"Combo":"Total físico "+r.stock}</small></div><b className={r.disponible<=r.minimo?s.danger:""}>{r.disponible} disp.</b></div>)}
      {tab===3&&p.ubicaciones.filter(x=>search(names.get(x.id)+" "+x.lote)&&(!filter||filter==="b:"+x.bodega||(filter==="Vencidos"&&exp(x.vence)<0)||(filter==="Vencen en 30 días"&&exp(x.vence)>=0&&exp(x.vence)<=30))).map((x,i)=><div className={s.row} key={i}><div>{names.get(x.id)}<small>{x.bodega} · {x.lote||"Sin lote"}</small>{x.vence&&<small className={exp(x.vence)<0?s.danger:""}>{exp(x.vence)<0?"Vencido":"Vence"} {formatDate(x.vence)}</small>}</div><b>{x.cantidad} und.</b></div>)}
      </div></section>}
    <footer>{demo?"Demostración de Ronda con datos ficticios":controls?"Solo lectura · Actualización automática":`Solo lectura · Acceso hasta ${new Date(data.hasta).toLocaleString("es-CO")}`}</footer>
  </main>;
}
