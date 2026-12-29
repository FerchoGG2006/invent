import { createClient } from "npm:@supabase/supabase-js@^2";
import { corsHeaders } from "npm:@supabase/supabase-js@^2/cors";

const ALLOWED_ROLES = new Set(["Creador", "Administrador", "Cajero", "Mesero"]);
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...corsHeaders,
      "Content-Type": "application/json",
    },
  });
}

function getAdminKey(): string {
  const secretKeysJson = Deno.env.get("SUPABASE_SECRET_KEYS");
  if (secretKeysJson) {
    try {
      const parsed = JSON.parse(secretKeysJson) as Record<string, unknown>;
      if (typeof parsed.default === "string" && parsed.default.length > 0) {
        return parsed.default;
      }
      const fallback = Object.values(parsed).find(
        (v): v is string => typeof v === "string" && v.length > 0
      );
      if (fallback) return fallback;
    } catch {
      // Fallback a clave legada si SUPABASE_SECRET_KEYS no es JSON válido
    }
  }
  const legacyKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";
  if (!legacyKey) {
    throw new Error("El entorno no expone SUPABASE_SECRET_KEYS ni SUPABASE_SERVICE_ROLE_KEY.");
  }
  return legacyKey;
}

function slugifyNegocio(value: string): string {
  const cleaned = value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 36);
  return cleaned || `negocio-${Date.now()}`;
}

function sanitizeUsuario(raw: string, email: string): string {
  const source = raw.trim() || email.split("@")[0] || "usuario";
  return source
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "")
    .slice(0, 40) || "usuario";
}

function extractBearerToken(req: Request): string {
  const header = req.headers.get("Authorization") ?? req.headers.get("authorization") ?? "";
  if (!header.toLowerCase().startsWith("bearer ")) return "";
  return header.slice(7).trim();
}

export default {
  fetch: async (req: Request): Promise<Response> => {
    if (req.method === "OPTIONS") {
      return new Response("ok", { headers: corsHeaders });
    }

    if (req.method !== "POST") {
      return jsonResponse({ ok: false, error: "Método no permitido. Usa POST." }, 405);
    }

    const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
    if (!supabaseUrl) {
      return jsonResponse({ ok: false, error: "Falta SUPABASE_URL en la función." }, 500);
    }

    let adminKey: string;
    try {
      adminKey = getAdminKey();
    } catch (err) {
      return jsonResponse({ ok: false, error: err instanceof Error ? err.message : String(err) }, 500);
    }

    const jwt = extractBearerToken(req);
    if (!jwt || jwt.startsWith("sb_publishable_") || jwt.startsWith("sb_secret_")) {
      return jsonResponse(
        { ok: false, error: "Se requiere sesión activa de un usuario Creador (Bearer JWT)." },
        401
      );
    }

    const admin = createClient(supabaseUrl, adminKey, {
      auth: { autoRefreshToken: false, persistSession: false },
    });

    // 1. Verificar JWT del solicitante directamente contra Supabase Auth
    const { data: userData, error: userErr } = await admin.auth.getUser(jwt);
    if (userErr || !userData?.user) {
      return jsonResponse({ ok: false, error: "Sesión inválida o expirada." }, 401);
    }
    const caller = userData.user;

    // 2. Verificar autorización de Creador (SOLO app_metadata o perfiles_usuario, nunca user_metadata)
    let isCreator =
      String(caller.app_metadata?.is_creator ?? "").toLowerCase() === "true";

    if (!isCreator) {
      const { data: callerProfile } = await admin
        .from("perfiles_usuario")
        .select("rol,activo")
        .eq("user_id", caller.id)
        .maybeSingle();
      if (callerProfile && callerProfile.rol === "Creador" && callerProfile.activo !== false) {
        isCreator = true;
      }
    }

    if (!isCreator) {
      return jsonResponse(
        { ok: false, error: "Permiso denegado: solo el rol Creador puede aprovisionar negocios y usuarios." },
        403
      );
    }

    // 3. Parsear solicitud
    let body: Record<string, unknown>;
    try {
      body = (await req.json()) as Record<string, unknown>;
    } catch {
      return jsonResponse({ ok: false, error: "JSON inválido en el cuerpo de la petición." }, 400);
    }

    const action = String(body.action ?? "create_negocio_y_usuario").trim();

    // ------------------------------------------------------------------
    // Acción A: Listar usuarios nube vinculados (opcionalmente por negocio)
    // ------------------------------------------------------------------
    if (action === "list_usuarios") {
      const negocioIdFilter = String(body.negocio_id ?? "").trim();
      let q = admin
        .from("perfiles_usuario")
        .select("user_id,negocio_id,usuario,nombre,rol,activo,created_at,negocios(nombre,slug)")
        .order("created_at", { ascending: false });
      if (negocioIdFilter) {
        q = q.eq("negocio_id", negocioIdFilter);
      }
      const { data: perfiles, error: perfErr } = await q;
      if (perfErr) {
        return jsonResponse({ ok: false, error: perfErr.message }, 500);
      }

      const emailById = new Map<string, string>();
      const { data: usersPage } = await admin.auth.admin.listUsers({ perPage: 200 });
      for (const u of usersPage?.users ?? []) {
        if (u.id && u.email) emailById.set(u.id, u.email);
      }

      const usuarios = (perfiles ?? []).map((p) => {
        const neg = Array.isArray(p.negocios) ? p.negocios[0] : p.negocios;
        return {
          user_id: p.user_id,
          negocio_id: p.negocio_id,
          negocio_nombre: neg?.nombre ?? "",
          negocio_slug: neg?.slug ?? "",
          usuario: p.usuario,
          nombre: p.nombre,
          rol: p.rol,
          activo: p.activo,
          email: emailById.get(p.user_id) ?? "",
          created_at: p.created_at,
        };
      });

      return jsonResponse({ ok: true, usuarios });
    }

    // ------------------------------------------------------------------
    // Acción B: Crear negocio (si no existe) + usuario Auth + perfiles_usuario
    // ------------------------------------------------------------------
    if (action !== "create_negocio_y_usuario" && action !== "create_usuario") {
      return jsonResponse({ ok: false, error: `Acción no soportada: ${action}` }, 400);
    }

    const email = String(body.email ?? "").trim().toLowerCase();
    const password = String(body.password ?? "");
    const rol = String(body.rol ?? "Administrador").trim();
    const negocioIdInput = String(body.negocio_id ?? "").trim();
    const negocioNombre = String(body.negocio_nombre ?? "").trim();
    const tipoNegocio = String(body.tipo_negocio ?? "Estanco / Resto-bar").trim();
    const licPlan = String(body.lic_plan ?? "Anual").trim();
    const licVenceRaw = String(body.lic_vence ?? "").trim();
    const whatsappDueno = String(body.whatsapp_dueno ?? "").trim();

    if (!EMAIL_RE.test(email)) {
      return jsonResponse({ ok: false, error: "Ingresa un correo válido para el usuario." }, 400);
    }
    if (password.length < 6) {
      return jsonResponse(
        { ok: false, error: "La contraseña debe tener al menos 6 caracteres." },
        400
      );
    }
    if (!ALLOWED_ROLES.has(rol)) {
      return jsonResponse({ ok: false, error: `Rol inválido: ${rol}` }, 400);
    }
    if (!negocioIdInput && !negocioNombre) {
      return jsonResponse(
        { ok: false, error: "Debes elegir un negocio existente o escribir el nombre de uno nuevo." },
        400
      );
    }

    const usuario = sanitizeUsuario(String(body.usuario ?? ""), email);
    const nombre = String(body.nombre ?? "").trim() || usuario;

    let negocioRecord: Record<string, unknown> | null = null;
    let createdNegocioId: string | null = null;
    let createdUserId: string | null = null;

    try {
      // Paso 1: Obtener negocio existente o crear uno nuevo
      if (negocioIdInput) {
        const { data: existingNeg, error: negErr } = await admin
          .from("negocios")
          .select("id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo")
          .eq("id", negocioIdInput)
          .maybeSingle();
        if (negErr) return jsonResponse({ ok: false, error: negErr.message }, 500);
        if (!existingNeg) {
          return jsonResponse({ ok: false, error: "El negocio seleccionado no existe en Supabase." }, 404);
        }
        negocioRecord = existingNeg;
      } else {
        const baseSlug = slugifyNegocio(negocioNombre);
        let slug = baseSlug;
        const { data: slugTaken } = await admin
          .from("negocios")
          .select("id")
          .eq("slug", slug)
          .maybeSingle();
        if (slugTaken) {
          slug = `${baseSlug}-${crypto.randomUUID().slice(0, 4)}`;
        }

        const { data: newNeg, error: newNegErr } = await admin
          .from("negocios")
          .insert({
            slug,
            nombre: negocioNombre,
            tipo_negocio: tipoNegocio || "Estanco / Resto-bar",
            whatsapp_dueno: whatsappDueno || null,
            lic_estado: "Activa",
            lic_plan: licPlan || "Anual",
            lic_vence: licVenceRaw || null,
          })
          .select("id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo")
          .single();

        if (newNegErr || !newNeg) {
          return jsonResponse(
            { ok: false, error: newNegErr?.message ?? "No se pudo crear el negocio." },
            400
          );
        }
        negocioRecord = newNeg;
        createdNegocioId = String(newNeg.id);
      }

      const targetNegocioId = String(negocioRecord.id);

      // Paso 2: Crear usuario en auth.users ya confirmado (listo para entrar de inmediato)
      const { data: createdAuth, error: createAuthErr } = await admin.auth.admin.createUser({
        email,
        password,
        email_confirm: true,
        app_metadata: rol === "Creador" ? { is_creator: true } : {},
      });

      if (createAuthErr || !createdAuth?.user) {
        if (createdNegocioId) {
          await admin.from("negocios").delete().eq("id", createdNegocioId);
        }
        const rawMsg = createAuthErr?.message ?? "No se pudo crear el usuario en Auth.";
        const friendly = rawMsg.toLowerCase().includes("already")
          ? "Ese correo ya está registrado en Supabase Auth."
          : rawMsg;
        return jsonResponse({ ok: false, error: friendly }, 400);
      }

      createdUserId = createdAuth.user.id;

      // Paso 3: Vincular en public.perfiles_usuario
      const { data: perfil, error: perfilErr } = await admin
        .from("perfiles_usuario")
        .insert({
          user_id: createdUserId,
          negocio_id: targetNegocioId,
          usuario,
          nombre,
          rol,
          activo: true,
        })
        .select("user_id,negocio_id,usuario,nombre,rol,activo")
        .single();

      if (perfilErr || !perfil) {
        // Rollback para no dejar usuarios/negocios huérfanos
        await admin.auth.admin.deleteUser(createdUserId);
        if (createdNegocioId) {
          await admin.from("negocios").delete().eq("id", createdNegocioId);
        }
        const pMsg = perfilErr?.message ?? "No se pudo vincular el perfil del usuario.";
        const friendly = pMsg.includes("perfiles_usuario_negocio_usuario_key")
          ? `El usuario "${usuario}" ya existe en este negocio.`
          : pMsg;
        return jsonResponse({ ok: false, error: friendly }, 400);
      }

      return jsonResponse(
        {
          ok: true,
          negocio: negocioRecord,
          perfil,
          user: { id: createdUserId, email },
          mensaje: `Acceso creado y listo para usar: ${email} (${rol}) en ${String(negocioRecord.nombre)}.`,
        },
        201
      );
    } catch (err) {
      if (createdUserId) {
        await admin.auth.admin.deleteUser(createdUserId).catch(() => {});
      }
      if (createdNegocioId) {
        await admin.from("negocios").delete().eq("id", createdNegocioId).catch(() => {});
      }
      return jsonResponse(
        { ok: false, error: err instanceof Error ? err.message : String(err) },
        500
      );
    }
  },
};
