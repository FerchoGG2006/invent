"use client";

import { useEffect, useState, useCallback, FormEvent } from "react";
import Image from "next/image";
import type { User } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabase";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import {
  Package, DollarSign, TrendingUp, Building2,
  ShoppingCart, RefreshCw, Home, Activity, Settings,
  CreditCard, LogOut, Plus, ShieldCheck
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import styles from "../page.module.css";

type Venta = {
  id: number;
  negocio_id: string;
  codigo?: string;
  nombre?: string;
  cantidad: number;
  total: number;
  fecha: string | null;
  metodo_pago: string;
};

type Producto = {
  id: number;
  negocio_id: string;
  nombre: string;
  categoria?: string;
  stock: number;
  stock_minimo: number;
  precio_venta?: number;
};

type Negocio = {
  id: string;
  slug: string;
  nombre: string;
  tipo_negocio: string;
  whatsapp_dueno?: string | null;
  lic_estado: string;
  lic_plan: string;
  lic_vence?: string | null;
  activo: boolean;
};

type PerfilUsuario = {
  user_id: string;
  negocio_id: string;
  usuario: string;
  nombre: string;
  rol: "Creador" | "Administrador" | "Cajero" | "Mesero";
  activo: boolean;
};

function slugifyNegocio(value: string): string {
  return (
    value
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || `negocio-${Date.now()}`
  );
}

function formatFecha(fecha: string | null): string {
  if (!fecha) return "Sin fecha";
  const d = new Date(fecha);
  if (Number.isNaN(d.getTime())) return fecha;
  return format(d, "dd/MM/yyyy HH:mm");
}

export default function FuturisticDashboard() {
  const [authReady, setAuthReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [perfil, setPerfil] = useState<PerfilUsuario | null>(null);
  const [negocios, setNegocios] = useState<Negocio[]>([]);
  const [selectedNegocioId, setSelectedNegocioId] = useState<string>("");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");

  const [ventas, setVentas] = useState<Venta[]>([]);
  const [productos, setProductos] = useState<Producto[]>([]);
  const [loadingData, setLoadingData] = useState(false);
  const [dataError, setDataError] = useState("");

  const [activeTab, setActiveTab] = useState("home");
  const [mousePosition, setMousePosition] = useState({ x: 0, y: 0 });

  // Form state para crear negocio y/o usuario válido al instante (solo Creador)
  const [targetNegocioId, setTargetNegocioId] = useState("");
  const [newNegNombre, setNewNegNombre] = useState("");
  const [newNegTipo, setNewNegTipo] = useState("Estanco / Resto-bar");
  const [newNegPlan, setNewNegPlan] = useState("Anual");
  const [newNegWa, setNewNegWa] = useState("");
  const [newNegVence, setNewNegVence] = useState("");
  const [newUserEmail, setNewUserEmail] = useState("");
  const [newUserPassword, setNewUserPassword] = useState("");
  const [newUserNombre, setNewUserNombre] = useState("");
  const [newUserRol, setNewUserRol] = useState<"Administrador" | "Cajero" | "Mesero" | "Creador">("Administrador");
  const [lastProvisioned, setLastProvisioned] = useState<{ negocio: string; email: string; password: string } | null>(null);
  const [cloudUsers, setCloudUsers] = useState<Array<{ user_id: string; email: string; usuario: string; rol: string; negocio_nombre: string }>>([]);
  const [loadingCloudUsers, setLoadingCloudUsers] = useState(false);
  const [newNegMsg, setNewNegMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [creatingNeg, setCreatingNeg] = useState(false);

  const isCreator =
    perfil?.rol === "Creador" ||
    String(user?.app_metadata?.is_creator || "").toLowerCase() === "true";

  // 1. Verificar sesión inicial y escuchar cambios de Auth
  useEffect(() => {
    let active = true;

    supabase.auth.getUser().then(({ data }) => {
      if (!active) return;
      setUser(data.user ?? null);
      setAuthReady(true);
    });

    const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!active) return;
      setUser(session?.user ?? null);
      if (!session?.user) {
        setPerfil(null);
        setNegocios([]);
        setSelectedNegocioId("");
        setVentas([]);
        setProductos([]);
      }
      setAuthReady(true);
    });

    const handleMouseMove = (e: MouseEvent) => {
      setMousePosition({ x: e.clientX, y: e.clientY });
    };
    window.addEventListener("mousemove", handleMouseMove);

    return () => {
      active = false;
      sub.subscription.unsubscribe();
      window.removeEventListener("mousemove", handleMouseMove);
    };
  }, []);

  // 2. Cargar perfil y negocios permitidos por RLS
  const loadAccountContext = useCallback(async (currentUser: User) => {
    setDataError("");
    const {data:access}=await supabase.rpc("mis_paneles",{seleccion:null});
    if(access?.negocios?.length){
      window.location.replace(`${process.env.NEXT_PUBLIC_BASE_PATH ?? "/invent"}/`);
      return;
    }
    const [perfilRes, negRes] = await Promise.all([
      supabase
        .from("perfiles_usuario")
        .select("user_id,negocio_id,usuario,nombre,rol,activo")
        .eq("user_id", currentUser.id)
        .maybeSingle(),
      supabase
        .from("negocios")
        .select("id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo")
        .order("created_at", { ascending: false }),
    ]);

    if (perfilRes.error) {
      setDataError(`No se pudo consultar tu perfil: ${perfilRes.error.message}`);
    }
    const p = (perfilRes.data as PerfilUsuario | null) ?? null;
    setPerfil(p);

    const list = (negRes.data as Negocio[] | null) ?? [];
    setNegocios(list);

    setSelectedNegocioId((prev) => {
      if (prev && list.some((n) => n.id === prev)) return prev;
      if (p?.negocio_id && list.some((n) => n.id === p.negocio_id)) return p.negocio_id;
      return list[0]?.id ?? "";
    });
  }, []);

  useEffect(() => {
    if (!user) return;
    const timer = window.setTimeout(()=>void loadAccountContext(user),0);
    return ()=>window.clearTimeout(timer);
  }, [user, loadAccountContext]);

  // 3. Cargar ventas y productos del negocio seleccionado
  const fetchBusinessData = useCallback(async (negocioId: string) => {
    if (!negocioId) {
      setVentas([]);
      setProductos([]);
      return;
    }
    setLoadingData(true);
    setDataError("");
    try {
      const [ventasRes, productosRes] = await Promise.all([
        supabase
          .from("ventas")
          .select("*")
          .eq("negocio_id", negocioId)
          .order("fecha", { ascending: false }),
        supabase
          .from("productos")
          .select("*")
          .eq("negocio_id", negocioId)
          .order("nombre", { ascending: true }),
      ]);
      if (ventasRes.error) throw ventasRes.error;
      if (productosRes.error) throw productosRes.error;
      setVentas((ventasRes.data as Venta[]) || []);
      setProductos((productosRes.data as Producto[]) || []);
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Error cargando datos.";
      setDataError(msg);
    } finally {
      setLoadingData(false);
    }
  }, []);

  useEffect(() => {
    if (!user || !selectedNegocioId) return;
    const update = () => { if (!document.hidden) void fetchBusinessData(selectedNegocioId); };
    const timer = window.setTimeout(update,0);
    const interval = window.setInterval(update,60000);
    return ()=>{window.clearTimeout(timer);window.clearInterval(interval);};
  }, [user, selectedNegocioId, fetchBusinessData]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError("");
    const { error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    setAuthBusy(false);
    if (error) {
      setAuthError("Revisa el correo y la contraseña de tu cuenta de nube.");
      return;
    }
    setPassword("");
  };

  const handleLogout = async () => {
    await supabase.auth.signOut();
    setActiveTab("home");
    setAuthError("");
    setNewNegMsg(null);
  };

  const handleLoadCloudUsers = async () => {
    setLoadingCloudUsers(true);
    setNewNegMsg(null);
    const { data, error } = await supabase.functions.invoke("ronda-provision", {
      body: { action: "list_usuarios", negocio_id: targetNegocioId || "" },
    });
    setLoadingCloudUsers(false);
    if (error || !data?.ok) {
      const errText = data?.error || error?.message || "Error consultando usuarios nube.";
      setNewNegMsg({
        kind: "err",
        text: errText.includes("404") || errText.toLowerCase().includes("not found")
          ? "Primero despliega la Edge Function 'ronda-provision' (supabase/functions/ronda-provision/index.ts)."
          : errText,
      });
      return;
    }
    setCloudUsers(Array.isArray(data.usuarios) ? data.usuarios : []);
  };

  const handleCreateNegocio = async (e: FormEvent) => {
    e.preventDefault();
    const nombre = newNegNombre.trim();
    const uEmail = newUserEmail.trim().toLowerCase();
    const uPass = newUserPassword;

    setCreatingNeg(true);
    setNewNegMsg(null);
    setLastProvisioned(null);

    // Si hay correo o clave, o se eligió un negocio existente -> usar Edge Function ronda-provision
    if (targetNegocioId || uEmail || uPass) {
      if (!targetNegocioId && !nombre) {
        setCreatingNeg(false);
        setNewNegMsg({ kind: "err", text: "Escribe el nombre del negocio o elige uno existente." });
        return;
      }
      if (!uEmail || uPass.length < 6) {
        setCreatingNeg(false);
        setNewNegMsg({ kind: "err", text: "Ingresa correo válido y contraseña (mínimo 6 caracteres)." });
        return;
      }

      const { data, error } = await supabase.functions.invoke("ronda-provision", {
        body: {
          action: targetNegocioId ? "create_usuario" : "create_negocio_y_usuario",
          negocio_id: targetNegocioId || "",
          negocio_nombre: nombre,
          tipo_negocio: newNegTipo,
          lic_plan: newNegPlan,
          lic_vence: newNegVence.trim(),
          whatsapp_dueno: newNegWa.trim(),
          email: uEmail,
          password: uPass,
          nombre: newUserNombre.trim(),
          rol: newUserRol,
        },
      });
      setCreatingNeg(false);

      if (error || !data?.ok) {
        let errText = data?.error || error?.message || "No se pudo aprovisionar el acceso.";
        if (error && "context" in error && error.context && typeof (error.context as Response).json === "function") {
          try {
            const payload = await (error.context as Response).json();
            if (payload?.error) errText = String(payload.error);
          } catch {
            // Mantener mensaje original
          }
        }
        if (errText.includes("404") || errText.toLowerCase().includes("not found")) {
          errText = "Falta desplegar la Edge Function 'ronda-provision' en Supabase Dashboard → Edge Functions (supabase/functions/ronda-provision/index.ts).";
        }
        setNewNegMsg({ kind: "err", text: errText });
        return;
      }

      const neg = data.negocio as Negocio | undefined;
      if (neg) {
        setNegocios((prev) => (prev.some((n) => n.id === neg.id) ? prev : [neg, ...prev]));
        setSelectedNegocioId(neg.id);
      }
      setLastProvisioned({ negocio: neg?.nombre || nombre, email: uEmail, password: uPass });
      setNewNegNombre("");
      setNewNegWa("");
      setNewNegVence("");
      setNewUserEmail("");
      setNewUserPassword("");
      setNewUserNombre("");
      setNewNegMsg({
        kind: "ok",
        text: data.mensaje || `Acceso listo al instante para ${uEmail}.`,
      });
      return;
    }

    // Solo crear negocio vacío en public.negocios (sin usuario)
    if (!nombre) {
      setCreatingNeg(false);
      setNewNegMsg({ kind: "err", text: "Escribe el nombre del negocio." });
      return;
    }
    const { data, error } = await supabase
      .from("negocios")
      .insert({
        slug: slugifyNegocio(nombre),
        nombre,
        tipo_negocio: newNegTipo,
        lic_plan: newNegPlan,
        lic_estado: "Activa",
        whatsapp_dueno: newNegWa.trim() || null,
        lic_vence: newNegVence.trim() || null,
      })
      .select("id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo")
      .single();
    setCreatingNeg(false);

    if (error) {
      setNewNegMsg({ kind: "err", text: error.message });
      return;
    }
    const created = data as Negocio;
    setNegocios((prev) => [created, ...prev]);
    setSelectedNegocioId(created.id);
    setNewNegNombre("");
    setNewNegWa("");
    setNewNegVence("");
    setNewNegMsg({ kind: "ok", text: `Negocio "${created.nombre}" creado en Supabase.` });
  };

  const activeNegocio = negocios.find((n) => n.id === selectedNegocioId) ?? null;

  // KPIs
  const totalIngresos = ventas.reduce((sum, v) => sum + Number(v.total || 0), 0);
  const totalTransacciones = ventas.length;
  const ticketPromedio = totalTransacciones > 0 ? totalIngresos / totalTransacciones : 0;
  const productosBajoStock = productos.filter((p) => p.stock <= p.stock_minimo);

  const ventasPorProducto = ventas.reduce((acc: Record<string, number>, v) => {
    const nombre = v.nombre || "Producto";
    acc[nombre] = (acc[nombre] || 0) + Number(v.cantidad || 0);
    return acc;
  }, {});

  const topProductos = Object.entries(ventasPorProducto)
    .map(([nombre, cantidad]) => ({ nombre, cantidad }))
    .sort((a, b) => b.cantidad - a.cantidad)
    .slice(0, 4);

  const chartData = topProductos.map((p) => ({
    name: p.nombre.length > 15 ? `${p.nombre.substring(0, 15)}...` : p.nombre,
    ventas: p.cantidad,
  }));

  const efectivoTotal = ventas
    .filter((v) => v.metodo_pago === "Efectivo")
    .reduce((acc, v) => acc + Number(v.total || 0), 0);
  const efectivoPct = totalIngresos > 0 ? (efectivoTotal / totalIngresos) * 100 : 0;

  const generatePath = () => {
    if (ventas.length === 0) return "M 0,50 L 100,50";
    const values = ventas.slice(0, 10).reverse().map((v) => Number(v.total || 0));
    if (values.length === 1) return "M 0,50 L 100,50";
    const max = Math.max(...values, 1);
    const min = Math.min(...values, 0);
    const range = max - min;
    if (range === 0) return "M 0,30 L 100,30";
    const points = values.map((val, i) => {
      const x = (i / (values.length - 1)) * 100;
      const y = 90 - ((val - min) / range) * 80;
      return `${x},${y}`;
    });
    return `M ${points[0]} L ${points.slice(1).join(" L ")}`;
  };

  const getPageTitle = () => {
    switch (activeTab) {
      case "home": return activeNegocio?.nombre || "Visión General";
      case "inventory": return "Gestión de Inventario";
      case "sales": return "Historial de Ventas";
      case "stats": return "Analíticas";
      case "settings": return isCreator ? "Negocios y Cuenta" : "Cuenta y Ajustes";
      default: return "";
    }
  };

  if (!authReady) {
    return (
      <div className={styles.dashboardLayout} style={{ alignItems: "center", justifyContent: "center" }}>
        <div className={styles.spinner} />
      </div>
    );
  }

  // Pantalla de inicio de sesión (RLS activo en Supabase)
  if (!user) {
    return (
      <div className={styles.authShell}>
        <div className={styles.ambientMesh} />
        <motion.div
          initial={{ opacity: 0, y: 18, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.35 }}
          className={styles.authCard}
        >
          <div className={styles.authBrand}>
            <Image width={88} height={88} src={`${process.env.NEXT_PUBLIC_BASE_PATH ?? "/invent"}/logo.png`} alt="Ronda" className={styles.authLogo} />
            <div>
              <h1 className={styles.authTitle}>Ronda Nube</h1>
              <p className={styles.authSubtitle}>Acceso a tus negocios</p>
            </div>
          </div>

          <form className={styles.formStack} onSubmit={handleLogin}>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel} htmlFor="login-email">Correo</label>
              <input
                id="login-email"
                type="email"
                required
                autoComplete="email"
                className={styles.textInput}
                placeholder="tu@correo.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel} htmlFor="login-pass">Contraseña</label>
              <input
                id="login-pass"
                type="password"
                required
                autoComplete="current-password"
                className={styles.textInput}
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {authError && (
              <div className={`${styles.alertBox} ${styles.alertError}`}>{authError}</div>
            )}

            <button type="submit" className={styles.primaryBtn} disabled={authBusy}>
              <ShieldCheck size={18} />
              {authBusy ? "Verificando..." : "Entrar al panel"}
            </button>
          </form>

          <p className={styles.authSubtitle} style={{ textAlign: "center", lineHeight: 1.45 }}>
            ¿Quieres activar tu negocio en Ronda? Escríbenos por WhatsApp para recibir tus credenciales.
          </p>
        </motion.div>
      </div>
    );
  }

  // Usuario autenticado pero sin negocio aún asignado (no es Creador)
  if (!loadingData && negocios.length === 0 && !isCreator) {
    return (
      <div className={styles.authShell}>
        <div className={styles.ambientMesh} />
        <div className={styles.authCard} style={{ maxWidth: 540 }}>
          <div className={styles.authBrand}>
            <Image width={88} height={88} src={`${process.env.NEXT_PUBLIC_BASE_PATH ?? "/invent"}/logo.png`} alt="Ronda" className={styles.authLogo} />
            <div>
              <h1 className={styles.authTitle}>Cuenta sin negocio</h1>
              <p className={styles.authSubtitle}>{user.email}</p>
            </div>
          </div>

          <p className={styles.authSubtitle} style={{ lineHeight: 1.5 }}>
            Tu sesión en Supabase Auth es válida, pero tu usuario todavía no está vinculado en{" "}
            <code>public.perfiles_usuario</code>. Ejecuta esto en el SQL Editor para darte acceso:
          </p>

          <pre className={styles.codeBlock}>{`INSERT INTO public.negocios (slug, nombre, tipo_negocio)
VALUES ('mi-negocio', 'Mi Negocio', 'Estanco / Resto-bar')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO public.perfiles_usuario (user_id, negocio_id, usuario, nombre, rol)
SELECT '${user.id}', n.id, 'creador', 'Dueño Ronda', 'Creador'
FROM public.negocios n
WHERE n.slug = 'mi-negocio'
ON CONFLICT (user_id) DO NOTHING;`}</pre>

          {dataError && (
            <div className={`${styles.alertBox} ${styles.alertError}`}>{dataError}</div>
          )}

          <div style={{ display: "flex", gap: 10 }}>
            <button
              type="button"
              className={styles.primaryBtn}
              onClick={() => loadAccountContext(user)}
            >
              <RefreshCw size={16} /> Reintentar
            </button>
            <button type="button" className={styles.secondaryBtn} onClick={handleLogout}>
              <LogOut size={16} /> Salir
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.dashboardLayout}>
      <div className={styles.ambientMesh} />

      <motion.div
        style={{
          position: "fixed", top: 0, left: 0, width: 600, height: 600,
          borderRadius: "50%",
          background: "radial-gradient(circle, rgba(99, 102, 241, 0.04), transparent 50%)",
          pointerEvents: "none", zIndex: 0,
          x: mousePosition.x - 300, y: mousePosition.y - 300,
        }}
        transition={{ type: "tween", ease: "backOut", duration: 0.1 }}
      />

      <main className={styles.mainContainer}>
        <header className={styles.header}>
          <div className={styles.greeting}>
            <div className={styles.datePill}>
              {format(new Date(), "EEEE, d 'de' MMMM", { locale: es })}
              {perfil?.rol ? ` · ${perfil.rol}` : isCreator ? " · Creador" : ""}
            </div>
            <motion.h1
              key={`${activeTab}-${selectedNegocioId}`}
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
            >
              {getPageTitle()}
            </motion.h1>
          </div>

          <div className={styles.controls}>
            {negocios.length > 1 && (
              <select
                aria-label="Seleccionar negocio"
                className={styles.negocioSelect}
                value={selectedNegocioId}
                onChange={(e) => setSelectedNegocioId(e.target.value)}
              >
                {negocios.map((n) => (
                  <option key={n.id} value={n.id}>{n.nombre}</option>
                ))}
              </select>
            )}
            <button
              type="button"
              className={styles.controlBtn}
              title="Actualizar datos"
              onClick={() => selectedNegocioId && fetchBusinessData(selectedNegocioId)}
            >
              <RefreshCw size={18} />
            </button>
            <button
              type="button"
              className={styles.controlBtn}
              title="Cerrar sesión"
              onClick={handleLogout}
            >
              <LogOut size={18} />
            </button>
          </div>
        </header>

        {dataError && (
          <div className={`${styles.alertBox} ${styles.alertError}`}>{dataError}</div>
        )}

        <AnimatePresence mode="wait">
          {activeTab === "home" && (
            <motion.div
              key="home"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.25 }}
              className={styles.bentoGrid}
            >
              <BentoCard className={styles.span2x2} delay={0.05}>
                <div className={`${styles.cardGlow} ${styles.successGlow}`} />
                <div className={styles.cardIcon} style={{ color: "#34d399", background: "rgba(52, 211, 153, 0.1)" }}>
                  <DollarSign size={24} />
                </div>
                <h3 className={styles.kpiLabel}>INGRESOS TOTALES</h3>
                <div className={styles.kpiValue}>${totalIngresos.toLocaleString("es-CO")}</div>
                <div className={styles.miniChart}>
                  <svg viewBox="0 0 100 100" preserveAspectRatio="none" style={{ width: "100%", height: "100%", overflow: "visible" }}>
                    <defs>
                      <linearGradient id="glowLine" x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0%" stopColor="rgba(52, 211, 153, 0.2)" />
                        <stop offset="50%" stopColor="rgba(52, 211, 153, 1)" />
                        <stop offset="100%" stopColor="rgba(52, 211, 153, 0.2)" />
                      </linearGradient>
                      <filter id="blurGlow"><feGaussianBlur stdDeviation="3" result="coloredBlur" /><feMerge><feMergeNode in="coloredBlur" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
                    </defs>
                    <motion.path initial={{ pathLength: 0, opacity: 0 }} animate={{ pathLength: 1, opacity: 1 }} transition={{ duration: 1.1, ease: "easeInOut" }} d={generatePath()} fill="none" stroke="url(#glowLine)" strokeWidth="3" vectorEffect="non-scaling-stroke" filter="url(#blurGlow)" />
                  </svg>
                </div>
              </BentoCard>

              <BentoCard delay={0.1}>
                <div className={styles.cardIcon} style={{ color: "#818cf8", background: "rgba(99, 102, 241, 0.1)" }}><ShoppingCart size={24} /></div>
                <h3 className={styles.kpiLabel}>TRANSACCIONES</h3>
                <div className={styles.kpiValue}>{loadingData ? "…" : totalTransacciones}</div>
              </BentoCard>

              <BentoCard delay={0.15}>
                <div className={styles.cardIcon} style={{ color: "#ec4899", background: "rgba(244, 114, 182, 0.12)" }}><TrendingUp size={24} /></div>
                <h3 className={styles.kpiLabel}>TICKET PROMEDIO</h3>
                <div className={styles.kpiValue} style={{ fontSize: "36px" }}>${ticketPromedio.toLocaleString("es-CO", { maximumFractionDigits: 0 })}</div>
              </BentoCard>

              <BentoCard className={styles.span2x2} delay={0.2}>
                <h3 className={styles.kpiLabel} style={{ marginBottom: "10px" }}>TOP PRODUCTOS (UNIDADES)</h3>
                <div className={styles.dynamicList}>
                  {topProductos.map((p, i) => (
                    <div key={p.nombre} className={styles.listItem}>
                      <div className={styles.itemLeft}>
                        <div className={styles.itemIcon}>#{i + 1}</div>
                        <span className={styles.itemName}>{p.nombre}</span>
                      </div>
                      <div className={styles.itemRight}>{p.cantidad} uds</div>
                    </div>
                  ))}
                  {topProductos.length === 0 && <div className={styles.emptyState}>Sin ventas registradas</div>}
                </div>
              </BentoCard>

              <BentoCard className={styles.span1x2} delay={0.25}>
                <h3 className={styles.kpiLabel}>DISTRIBUCIÓN PAGOS</h3>
                <div className={styles.ringContainer}>
                  <svg viewBox="0 0 100 100" className={styles.ringSvg}>
                    <circle cx="50" cy="50" r="40" fill="none" stroke="rgba(0,0,0,0.05)" strokeWidth="12" />
                    <motion.circle initial={{ strokeDasharray: "0 251" }} animate={{ strokeDasharray: `${(efectivoPct / 100) * 251} 251` }} transition={{ duration: 1, ease: "easeOut" }} cx="50" cy="50" r="40" fill="none" stroke="#6366f1" strokeWidth="12" strokeLinecap="round" />
                  </svg>
                  <div className={styles.ringValue}>
                    <span className={styles.ringNumber}>{Math.round(efectivoPct)}%</span>
                    <span className={styles.ringText}>EFECTIVO</span>
                  </div>
                </div>
              </BentoCard>

              <BentoCard className={styles.span1x2} delay={0.3}>
                <div className={`${styles.cardGlow} ${styles.dangerGlow}`} />
                <h3 className={styles.kpiLabel}>ALERTAS CRÍTICAS</h3>
                <div className={styles.dynamicList}>
                  {productosBajoStock.length > 0 ? (
                    productosBajoStock.map((p) => (
                      <div key={p.id} className={styles.listItem} style={{ borderColor: "rgba(248, 113, 113, 0.2)", background: "rgba(248, 113, 113, 0.05)" }}>
                        <div className={styles.itemLeft} style={{ flexDirection: "column", alignItems: "flex-start", gap: "4px" }}>
                          <span className={styles.itemName} style={{ color: "#ef4444" }}>{p.nombre}</span>
                          <span className={styles.itemSub}>Stock: {p.stock} / Mín: {p.stock_minimo}</span>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className={styles.emptyState}><Package size={32} style={{ opacity: 0.5, marginBottom: 10 }} />Inventario Saludable</div>
                  )}
                </div>
              </BentoCard>
            </motion.div>
          )}

          {activeTab === "inventory" && (
            <motion.div
              key="inventory"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -16 }}
              transition={{ duration: 0.25 }}
              className={styles.tabContainer}
            >
              <div className={styles.tableWrapper}>
                <table className={styles.modernTable}>
                  <thead>
                    <tr>
                      <th>Producto</th>
                      <th>Categoría</th>
                      <th>Precio</th>
                      <th>Stock Actual</th>
                      <th>Estado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {productos.map((p) => (
                      <tr key={p.id}>
                        <td style={{ fontWeight: 700 }}>{p.nombre}</td>
                        <td style={{ color: "#64748b" }}>{p.categoria || "General"}</td>
                        <td>${Number(p.precio_venta ?? 0).toLocaleString("es-CO")}</td>
                        <td>{p.stock}</td>
                        <td>
                          {p.stock <= p.stock_minimo ? (
                            <span className={`${styles.badge} ${styles.badgeDanger}`}>Bajo Stock</span>
                          ) : (
                            <span className={`${styles.badge} ${styles.badgeSuccess}`}>Óptimo</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {productos.length === 0 && (
                  <div className={styles.emptyState} style={{ padding: "40px 0" }}>
                    Aún no hay productos sincronizados para este negocio.
                  </div>
                )}
              </div>
            </motion.div>
          )}

          {activeTab === "sales" && (
            <motion.div
              key="sales"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -16 }}
              transition={{ duration: 0.25 }}
              className={styles.tabContainer}
            >
              <div className={styles.tableWrapper}>
                <table className={styles.modernTable}>
                  <thead>
                    <tr>
                      <th>Fecha</th>
                      <th>Producto</th>
                      <th>Cantidad</th>
                      <th>Método de Pago</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ventas.map((v) => (
                      <tr key={v.id}>
                        <td style={{ color: "#64748b" }}>{formatFecha(v.fecha)}</td>
                        <td style={{ fontWeight: 700 }}>{v.nombre || "Producto"}</td>
                        <td>{v.cantidad}</td>
                        <td>
                          <span className={`${styles.badge} ${v.metodo_pago === "Efectivo" ? styles.badgeSuccess : styles.badgeInfo}`}>
                            {v.metodo_pago}
                          </span>
                        </td>
                        <td style={{ fontWeight: 800 }}>${Number(v.total || 0).toLocaleString("es-CO")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {ventas.length === 0 && (
                  <div className={styles.emptyState} style={{ padding: "40px 0" }}>
                    Aún no hay ventas sincronizadas para este negocio.
                  </div>
                )}
              </div>
            </motion.div>
          )}

          {activeTab === "stats" && (
            <motion.div
              key="stats"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              className={styles.tabContainer}
            >
              <div className={styles.panelCard}>
                <h2 style={{ fontSize: "20px", color: "#0f172a", fontWeight: 800 }}>Productos Más Vendidos</h2>
                <div style={{ width: "100%", height: "380px" }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 20, right: 20, left: 10, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(0,0,0,0.05)" />
                      <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: "#64748b", fontSize: 12 }} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "#64748b", fontSize: 12 }} />
                      <Tooltip
                        cursor={{ fill: "rgba(99, 102, 241, 0.05)" }}
                        contentStyle={{ borderRadius: "12px", border: "none", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }}
                      />
                      <Bar dataKey="ventas" fill="#6366f1" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </motion.div>
          )}

          {activeTab === "settings" && (
            <motion.div
              key="settings"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              className={styles.tabContainer}
            >
              <div className={styles.settingsGrid}>
                <div className={styles.panelCard}>
                  <h2 style={{ fontSize: "18px", fontWeight: 800 }}>Sesión activa</h2>
                  <div className={styles.listItem}>
                    <div className={styles.itemLeft} style={{ flexDirection: "column", alignItems: "flex-start", gap: 2 }}>
                      <span className={styles.itemName}>{perfil?.nombre || user.email}</span>
                      <span className={styles.itemSub}>{user.email}</span>
                    </div>
                    <span className={`${styles.badge} ${styles.badgeInfo}`}>{perfil?.rol || (isCreator ? "Creador" : "Usuario")}</span>
                  </div>
                  {activeNegocio && (
                    <div className={styles.listItem}>
                      <div className={styles.itemLeft} style={{ flexDirection: "column", alignItems: "flex-start", gap: 2 }}>
                        <span className={styles.itemName}>{activeNegocio.nombre}</span>
                        <span className={styles.itemSub}>
                          {activeNegocio.tipo_negocio} · Plan {activeNegocio.lic_plan}
                        </span>
                      </div>
                      <span className={`${styles.badge} ${activeNegocio.lic_estado === "Activa" ? styles.badgeSuccess : styles.badgeWarning}`}>
                        {activeNegocio.lic_estado}
                      </span>
                    </div>
                  )}
                  <button type="button" className={styles.secondaryBtn} onClick={handleLogout}>
                    <LogOut size={16} /> Cerrar sesión
                  </button>
                </div>

                {isCreator && (
                  <div className={styles.panelCard}>
                    <h2 style={{ fontSize: "18px", fontWeight: 800, display: "flex", alignItems: "center", gap: 8 }}>
                      <Building2 size={20} /> Negocios y credenciales inmediatas
                    </h2>
                    <form className={styles.formStack} onSubmit={handleCreateNegocio}>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel} htmlFor="neg-target">Destino</label>
                        <select
                          id="neg-target"
                          className={styles.textInput}
                          value={targetNegocioId}
                          onChange={(e) => setTargetNegocioId(e.target.value)}
                        >
                          <option value="">+ Crear nuevo negocio en Supabase</option>
                          {negocios.map((n) => (
                            <option key={n.id} value={n.id}>Agregar usuario a: {n.nombre}</option>
                          ))}
                        </select>
                      </div>
                      {!targetNegocioId && (
                        <>
                          <div className={styles.fieldGroup}>
                            <label className={styles.fieldLabel} htmlFor="neg-nombre">Nombre del negocio</label>
                            <input
                              id="neg-nombre"
                              className={styles.textInput}
                              placeholder="Ej. Zona Alta"
                              value={newNegNombre}
                              onChange={(e) => setNewNegNombre(e.target.value)}
                              required
                            />
                          </div>
                          <div className={styles.formRow2}>
                            <div className={styles.fieldGroup}>
                              <label className={styles.fieldLabel} htmlFor="neg-tipo">Tipo</label>
                              <select id="neg-tipo" className={styles.textInput} value={newNegTipo} onChange={(e) => setNewNegTipo(e.target.value)}>
                                <option>Estanco / Resto-bar</option>
                                <option>Licorera</option>
                                <option>Bar / Discoteca</option>
                              </select>
                            </div>
                            <div className={styles.fieldGroup}>
                              <label className={styles.fieldLabel} htmlFor="neg-plan">Plan</label>
                              <select id="neg-plan" className={styles.textInput} value={newNegPlan} onChange={(e) => setNewNegPlan(e.target.value)}>
                                <option>Prueba</option>
                                <option>Mensual</option>
                                <option>Trimestral</option>
                                <option>Anual</option>
                                <option>Vitalicia</option>
                              </select>
                            </div>
                          </div>
                          <div className={styles.formRow2}>
                            <div className={styles.fieldGroup}>
                              <label className={styles.fieldLabel} htmlFor="neg-wa">WhatsApp dueño</label>
                              <input id="neg-wa" className={styles.textInput} placeholder="+57 300..." value={newNegWa} onChange={(e) => setNewNegWa(e.target.value)} />
                            </div>
                            <div className={styles.fieldGroup}>
                              <label className={styles.fieldLabel} htmlFor="neg-vence">Vence (opcional)</label>
                              <input id="neg-vence" type="date" className={styles.textInput} value={newNegVence} onChange={(e) => setNewNegVence(e.target.value)} />
                            </div>
                          </div>
                        </>
                      )}
                      <div className={styles.formRow2}>
                        <div className={styles.fieldGroup}>
                          <label className={styles.fieldLabel} htmlFor="usr-email">
                            Correo Auth {targetNegocioId ? "" : "(opcional)"}
                          </label>
                          <input
                            id="usr-email"
                            type="email"
                            className={styles.textInput}
                            placeholder="cliente@negocio.com"
                            value={newUserEmail}
                            onChange={(e) => setNewUserEmail(e.target.value)}
                            required={Boolean(targetNegocioId)}
                          />
                        </div>
                        <div className={styles.fieldGroup}>
                          <label className={styles.fieldLabel} htmlFor="usr-pass">
                            Contraseña {targetNegocioId ? "(mín. 6)" : "(opcional)"}
                          </label>
                          <input
                            id="usr-pass"
                            type="password"
                            className={styles.textInput}
                            placeholder="Mín. 6 caracteres"
                            value={newUserPassword}
                            onChange={(e) => setNewUserPassword(e.target.value)}
                            required={Boolean(targetNegocioId || newUserEmail)}
                          />
                        </div>
                      </div>
                      <div className={styles.formRow2}>
                        <div className={styles.fieldGroup}>
                          <label className={styles.fieldLabel} htmlFor="usr-nombre">Nombre visible</label>
                          <input
                            id="usr-nombre"
                            className={styles.textInput}
                            placeholder="Ej. Carlos (Admin)"
                            value={newUserNombre}
                            onChange={(e) => setNewUserNombre(e.target.value)}
                          />
                        </div>
                        <div className={styles.fieldGroup}>
                          <label className={styles.fieldLabel} htmlFor="usr-rol">Rol</label>
                          <select
                            id="usr-rol"
                            className={styles.textInput}
                            value={newUserRol}
                            onChange={(e) => setNewUserRol(e.target.value as "Administrador" | "Cajero" | "Mesero" | "Creador")}
                          >
                            <option value="Administrador">Administrador</option>
                            <option value="Cajero">Cajero</option>
                            <option value="Mesero">Mesero</option>
                            <option value="Creador">Creador</option>
                          </select>
                        </div>
                      </div>
                      {newNegMsg && (
                        <div className={`${styles.alertBox} ${newNegMsg.kind === "ok" ? styles.alertSuccess : styles.alertError}`}>
                          {newNegMsg.text}
                        </div>
                      )}
                      {lastProvisioned && (
                        <div className={`${styles.alertBox} ${styles.alertSuccess}`} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                          <span>Listo: <strong>{lastProvisioned.email}</strong></span>
                          <button
                            type="button"
                            className={styles.secondaryBtn}
                            onClick={() => {
                              const txt = `Acceso Ronda\nNegocio: ${lastProvisioned.negocio}\nCorreo: ${lastProvisioned.email}\nClave: ${lastProvisioned.password}`;
                              navigator.clipboard?.writeText(txt).catch(() => {});
                            }}
                          >
                            Copiar acceso
                          </button>
                        </div>
                      )}
                      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                        <button type="submit" className={styles.primaryBtn} style={{ flex: 1 }} disabled={creatingNeg}>
                          <Plus size={16} />{" "}
                          {creatingNeg
                            ? "Creando..."
                            : targetNegocioId
                            ? "Crear usuario válido"
                            : newUserEmail
                            ? "Crear negocio + acceso"
                            : "Crear negocio"}
                        </button>
                        <button type="button" className={styles.secondaryBtn} onClick={handleLoadCloudUsers} disabled={loadingCloudUsers}>
                          {loadingCloudUsers ? "Cargando..." : "Ver usuarios nube"}
                        </button>
                      </div>
                    </form>
                  </div>
                )}
              </div>

              {isCreator && cloudUsers.length > 0 && (
                <div className={styles.tableWrapper}>
                  <table className={styles.modernTable}>
                    <thead>
                      <tr>
                        <th>Correo</th>
                        <th>Usuario</th>
                        <th>Rol</th>
                        <th>Negocio</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cloudUsers.map((u) => (
                        <tr key={u.user_id}>
                          <td style={{ fontWeight: 700 }}>{u.email || "—"}</td>
                          <td style={{ color: "#64748b" }}>{u.usuario}</td>
                          <td><span className={`${styles.badge} ${styles.badgeInfo}`}>{u.rol}</span></td>
                          <td>{u.negocio_nombre || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {isCreator && negocios.length > 0 && (
                <div className={styles.tableWrapper}>
                  <table className={styles.modernTable}>
                    <thead>
                      <tr>
                        <th>Negocio</th>
                        <th>Slug</th>
                        <th>Plan</th>
                        <th>Estado</th>
                        <th>Acción</th>
                      </tr>
                    </thead>
                    <tbody>
                      {negocios.map((n) => (
                        <tr key={n.id}>
                          <td style={{ fontWeight: 700 }}>{n.nombre}</td>
                          <td style={{ color: "#64748b" }}>{n.slug}</td>
                          <td>{n.lic_plan}</td>
                          <td>
                            <span className={`${styles.badge} ${n.lic_estado === "Activa" ? styles.badgeSuccess : styles.badgeWarning}`}>
                              {n.lic_estado}
                            </span>
                          </td>
                          <td>
                            <button
                              type="button"
                              className={styles.secondaryBtn}
                              onClick={() => {
                                setSelectedNegocioId(n.id);
                                setActiveTab("home");
                              }}
                            >
                              {n.id === selectedNegocioId ? "Activo" : "Ver panel"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </main>

      <div className={styles.dockWrapper}>
        <motion.div
          className={styles.dock}
          initial={{ y: 100, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ type: "spring", stiffness: 300, damping: 20, delay: 0.3 }}
        >
          <DockIcon active={activeTab === "home"} onClick={() => setActiveTab("home")} icon={<Home />} />
          <DockIcon active={activeTab === "inventory"} onClick={() => setActiveTab("inventory")} icon={<Package />} />
          <DockIcon active={activeTab === "sales"} onClick={() => setActiveTab("sales")} icon={<CreditCard />} />
          <DockIcon active={activeTab === "stats"} onClick={() => setActiveTab("stats")} icon={<Activity />} />
          <div style={{ width: 1, height: 32, background: "rgba(0,0,0,0.1)", margin: "8px 4px" }} />
          <DockIcon active={activeTab === "settings"} onClick={() => setActiveTab("settings")} icon={<Settings />} />
        </motion.div>
      </div>
    </div>
  );
}

function BentoCard({ children, className = "", delay = 0 }: { children: React.ReactNode; className?: string; delay?: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 220, damping: 22, delay }}
      whileHover={{ scale: 1.015, transition: { duration: 0.2 } }}
      className={`${styles.bentoCard} ${className}`}
    >
      {children}
    </motion.div>
  );
}

function DockIcon({ icon, active, onClick }: { icon: React.ReactNode; active: boolean; onClick: () => void }) {
  return (
    <motion.button
      className={`${styles.dockIcon} ${active ? styles.dockIconActive : ""}`}
      onClick={onClick}
      whileHover={{ y: -4, scale: 1.15 }}
      whileTap={{ scale: 0.92 }}
      transition={{ type: "spring", stiffness: 400, damping: 16 }}
    >
      {icon}
      {active && (
        <motion.div
          layoutId="dockIndicator"
          className={styles.dockIndicator}
          initial={false}
          transition={{ type: "spring", stiffness: 300, damping: 20 }}
        />
      )}
    </motion.button>
  );
}
