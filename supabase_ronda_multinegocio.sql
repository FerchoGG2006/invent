-- =========================================================================
-- RONDA — ESQUEMA MULTI-NEGOCIO SEGURO PARA SUPABASE (Postgres 15+)
-- Proyecto: invent (https://msfiyykybzxpurdwvlwv.supabase.co)
--
-- Cómo aplicar:
--   1. Opción automática: otorga permisos "Database: Read and write" al token
--      de Supabase en tu entorno y ejecuta desde el asistente.
--   2. Opción manual: copia y pega este archivo completo en Supabase Dashboard
--      -> SQL Editor -> New query -> Run.
--
-- Seguridad aplicada:
--   - RLS habilitado en TODAS las tablas expuestas en `public`.
--   - Sin acceso para `anon` / `PUBLIC` (solo `authenticated` con RLS).
--   - GRANTs explícitos (requerido por Supabase Data API desde 2026-04-28).
--   - Sin uso de `user_metadata` para autorización (solo `app_metadata` y
--     tabla `public.perfiles_usuario`).
--   - Funciones helper `SECURITY DEFINER` aisladas en esquema NO expuesto
--     `private` con `SET search_path = ''` y `(select auth.uid())`.
--   - Claves primarias compuestas `(negocio_id, id)` para aislar negocios
--     que tengan IDs locales SQLite repetidos (ej. producto id = 1).
-- =========================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -------------------------------------------------------------------------
-- 1. Esquema privado para funciones helper de RLS (NO expuesto por Data API)
-- -------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA private TO authenticated;

CREATE OR REPLACE FUNCTION private.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
  NEW.updated_at := timezone('utc', now());
  RETURN NEW;
END;
$$;

REVOKE EXECUTE ON FUNCTION private.set_updated_at() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.set_updated_at() TO authenticated;

-- -------------------------------------------------------------------------
-- 2. Tabla maestra de negocios (multi-tenant)
-- -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.negocios (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug TEXT NOT NULL UNIQUE,
  nombre TEXT NOT NULL,
  tipo_negocio TEXT NOT NULL DEFAULT 'Estanco / Resto-bar',
  whatsapp_dueno TEXT,
  lic_estado TEXT NOT NULL DEFAULT 'Activa'
    CHECK (lic_estado IN ('Activa', 'Prueba', 'Vencida', 'Suspendida')),
  lic_plan TEXT NOT NULL DEFAULT 'Anual',
  lic_vence DATE,
  codigo_activacion TEXT,
  activo BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

DROP TRIGGER IF EXISTS trg_negocios_updated_at ON public.negocios;
CREATE TRIGGER trg_negocios_updated_at
  BEFORE UPDATE ON public.negocios
  FOR EACH ROW EXECUTE FUNCTION private.set_updated_at();

-- -------------------------------------------------------------------------
-- 3. Perfiles de usuario vinculados a Auth (`auth.users`) y a un negocio
-- -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.perfiles_usuario (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
  usuario TEXT NOT NULL,
  nombre TEXT NOT NULL,
  rol TEXT NOT NULL
    CHECK (rol IN ('Creador', 'Administrador', 'Cajero', 'Mesero')),
  activo BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT perfiles_usuario_negocio_usuario_key UNIQUE (negocio_id, usuario)
);

CREATE INDEX IF NOT EXISTS idx_perfiles_usuario_negocio_id
  ON public.perfiles_usuario (negocio_id);

DROP TRIGGER IF EXISTS trg_perfiles_usuario_updated_at ON public.perfiles_usuario;
CREATE TRIGGER trg_perfiles_usuario_updated_at
  BEFORE UPDATE ON public.perfiles_usuario
  FOR EACH ROW EXECUTE FUNCTION private.set_updated_at();

-- -------------------------------------------------------------------------
-- 4. Funciones helper RLS en `private` (evitan recursión en políticas)
-- -------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION private.es_creador()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT COALESCE(
    lower((SELECT auth.jwt()) -> 'app_metadata' ->> 'is_creator') = 'true',
    false
  )
  OR EXISTS (
    SELECT 1
    FROM public.perfiles_usuario p
    WHERE p.user_id = (SELECT auth.uid())
      AND p.rol = 'Creador'
      AND p.activo = true
  );
$$;

CREATE OR REPLACE FUNCTION private.mi_negocio_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT p.negocio_id
  FROM public.perfiles_usuario p
  WHERE p.user_id = (SELECT auth.uid())
    AND p.activo = true
  LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION private.es_admin_negocio(target_negocio_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT private.es_creador()
  OR EXISTS (
    SELECT 1
    FROM public.perfiles_usuario p
    WHERE p.user_id = (SELECT auth.uid())
      AND p.negocio_id = target_negocio_id
      AND p.rol IN ('Creador', 'Administrador')
      AND p.activo = true
  );
$$;

REVOKE EXECUTE ON FUNCTION private.es_creador() FROM PUBLIC, anon;
REVOKE EXECUTE ON FUNCTION private.mi_negocio_id() FROM PUBLIC, anon;
REVOKE EXECUTE ON FUNCTION private.es_admin_negocio(UUID) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION private.es_creador() TO authenticated;
GRANT EXECUTE ON FUNCTION private.mi_negocio_id() TO authenticated;
GRANT EXECUTE ON FUNCTION private.es_admin_negocio(UUID) TO authenticated;

-- -------------------------------------------------------------------------
-- 5. Tablas operativas (preserva tablas existentes de supabase_setup.sql)
-- -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.productos (
  negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
  id BIGINT NOT NULL,
  codigo TEXT,
  nombre TEXT NOT NULL,
  categoria TEXT,
  precio_venta NUMERIC,
  stock INTEGER NOT NULL DEFAULT 0,
  stock_minimo INTEGER DEFAULT 3,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  PRIMARY KEY (negocio_id, id)
);

CREATE TABLE IF NOT EXISTS public.ventas (
  negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
  id BIGINT NOT NULL,
  codigo TEXT,
  nombre TEXT NOT NULL,
  cantidad INTEGER NOT NULL,
  precio_unitario NUMERIC NOT NULL,
  total NUMERIC NOT NULL,
  fecha TIMESTAMPTZ,
  metodo_pago TEXT,
  descuento NUMERIC DEFAULT 0.0,
  cliente_nombre TEXT,
  impuestos NUMERIC DEFAULT 0.0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  PRIMARY KEY (negocio_id, id)
);

CREATE TABLE IF NOT EXISTS public.clientes (
  negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
  id BIGINT NOT NULL,
  nombre TEXT NOT NULL,
  telefono TEXT,
  email TEXT,
  puntos INTEGER DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  PRIMARY KEY (negocio_id, id)
);

CREATE TABLE IF NOT EXISTS public.turnos_caja (
  negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
  id BIGINT NOT NULL,
  caja_id BIGINT,
  usuario_id BIGINT,
  fecha_apertura TIMESTAMPTZ DEFAULT timezone('utc', now()),
  fecha_cierre TIMESTAMPTZ,
  monto_apertura NUMERIC DEFAULT 0.0,
  monto_cierre_esperado NUMERIC DEFAULT 0.0,
  monto_cierre_real NUMERIC DEFAULT 0.0,
  diferencia NUMERIC DEFAULT 0.0,
  estado TEXT DEFAULT 'Abierto',
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  PRIMARY KEY (negocio_id, id)
);

-- Migrar tablas creadas por el script legado (sin negocio_id y con PK simple `id`)
ALTER TABLE public.productos
  ADD COLUMN IF NOT EXISTS negocio_id UUID REFERENCES public.negocios(id) ON DELETE CASCADE;
ALTER TABLE public.productos
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now());

ALTER TABLE public.ventas
  ADD COLUMN IF NOT EXISTS negocio_id UUID REFERENCES public.negocios(id) ON DELETE CASCADE;

ALTER TABLE public.clientes
  ADD COLUMN IF NOT EXISTS negocio_id UUID REFERENCES public.negocios(id) ON DELETE CASCADE;
ALTER TABLE public.clientes
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now());

ALTER TABLE public.turnos_caja
  ADD COLUMN IF NOT EXISTS negocio_id UUID REFERENCES public.negocios(id) ON DELETE CASCADE;

-- Convertir PK (id) -> PK (negocio_id, id) de forma segura cuando no hay filas NULL
DO $$
DECLARE
  tbl TEXT;
  pk_name TEXT;
  pk_cols TEXT;
  null_count BIGINT;
BEGIN
  FOREACH tbl IN ARRAY ARRAY['productos', 'ventas', 'clientes', 'turnos_caja'] LOOP
    EXECUTE format('SELECT COUNT(*) FROM public.%I WHERE negocio_id IS NULL', tbl) INTO null_count;

    IF null_count > 0 THEN
      RAISE NOTICE 'Tabla public.% tiene % filas con negocio_id NULL; asigna un negocio_id y vuelve a ejecutar para convertir PK.', tbl, null_count;
      CONTINUE;
    END IF;

    EXECUTE format('ALTER TABLE public.%I ALTER COLUMN negocio_id SET NOT NULL', tbl);

    SELECT c.conname,
           string_agg(a.attname, ',' ORDER BY u.ord)
    INTO pk_name, pk_cols
    FROM pg_constraint c
    JOIN pg_class t ON t.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = t.relnamespace
    CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS u(attnum, ord)
    JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = u.attnum
    WHERE n.nspname = 'public'
      AND t.relname = tbl
      AND c.contype = 'p'
    GROUP BY c.conname;

    IF pk_name IS NOT NULL AND pk_cols = 'id' THEN
      EXECUTE format('ALTER TABLE public.%I DROP CONSTRAINT %I', tbl, pk_name);
      EXECUTE format('ALTER TABLE public.%I ADD CONSTRAINT %I PRIMARY KEY (negocio_id, id)', tbl, tbl || '_pkey');
    ELSIF pk_name IS NULL THEN
      EXECUTE format('ALTER TABLE public.%I ADD CONSTRAINT %I PRIMARY KEY (negocio_id, id)', tbl, tbl || '_pkey');
    END IF;
  END LOOP;
END;
$$;

-- Triggers updated_at para tablas que lo tienen
DROP TRIGGER IF EXISTS trg_productos_updated_at ON public.productos;
CREATE TRIGGER trg_productos_updated_at
  BEFORE UPDATE ON public.productos
  FOR EACH ROW EXECUTE FUNCTION private.set_updated_at();

DROP TRIGGER IF EXISTS trg_clientes_updated_at ON public.clientes;
CREATE TRIGGER trg_clientes_updated_at
  BEFORE UPDATE ON public.clientes
  FOR EACH ROW EXECUTE FUNCTION private.set_updated_at();

-- Índices compuestos para consultas por negocio y rendimiento RLS
CREATE INDEX IF NOT EXISTS idx_productos_negocio_updated
  ON public.productos (negocio_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ventas_negocio_fecha
  ON public.ventas (negocio_id, fecha DESC);
CREATE INDEX IF NOT EXISTS idx_clientes_negocio_updated
  ON public.clientes (negocio_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_turnos_caja_negocio_apertura
  ON public.turnos_caja (negocio_id, fecha_apertura DESC);

-- -------------------------------------------------------------------------
-- 6. Privilegios explícitos Data API (2026-04-28: sin GRANT automático)
-- -------------------------------------------------------------------------
REVOKE ALL ON TABLE
  public.negocios,
  public.perfiles_usuario,
  public.productos,
  public.ventas,
  public.clientes,
  public.turnos_caja
FROM PUBLIC, anon;

GRANT USAGE ON SCHEMA public TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
  public.negocios,
  public.perfiles_usuario,
  public.productos,
  public.ventas,
  public.clientes,
  public.turnos_caja
TO authenticated;

GRANT ALL ON TABLE
  public.negocios,
  public.perfiles_usuario,
  public.productos,
  public.ventas,
  public.clientes,
  public.turnos_caja
TO service_role;

-- -------------------------------------------------------------------------
-- 7. Habilitar Row Level Security (RLS) en TODAS las tablas
-- -------------------------------------------------------------------------
ALTER TABLE public.negocios ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.perfiles_usuario ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.productos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ventas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clientes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.turnos_caja ENABLE ROW LEVEL SECURITY;

-- 7.1 negocios
DROP POLICY IF EXISTS negocios_select ON public.negocios;
CREATE POLICY negocios_select ON public.negocios
  FOR SELECT TO authenticated
  USING (
    (SELECT private.es_creador())
    OR id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS negocios_insert ON public.negocios;
CREATE POLICY negocios_insert ON public.negocios
  FOR INSERT TO authenticated
  WITH CHECK ((SELECT private.es_creador()));

DROP POLICY IF EXISTS negocios_update ON public.negocios;
CREATE POLICY negocios_update ON public.negocios
  FOR UPDATE TO authenticated
  USING ((SELECT private.es_creador()))
  WITH CHECK ((SELECT private.es_creador()));

DROP POLICY IF EXISTS negocios_delete ON public.negocios;
CREATE POLICY negocios_delete ON public.negocios
  FOR DELETE TO authenticated
  USING ((SELECT private.es_creador()));

-- 7.2 perfiles_usuario
DROP POLICY IF EXISTS perfiles_select ON public.perfiles_usuario;
CREATE POLICY perfiles_select ON public.perfiles_usuario
  FOR SELECT TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    OR (SELECT private.es_creador())
    OR (SELECT private.es_admin_negocio(negocio_id))
  );

DROP POLICY IF EXISTS perfiles_insert ON public.perfiles_usuario;
CREATE POLICY perfiles_insert ON public.perfiles_usuario
  FOR INSERT TO authenticated
  WITH CHECK ((SELECT private.es_creador()));

DROP POLICY IF EXISTS perfiles_update ON public.perfiles_usuario;
CREATE POLICY perfiles_update ON public.perfiles_usuario
  FOR UPDATE TO authenticated
  USING ((SELECT private.es_creador()))
  WITH CHECK ((SELECT private.es_creador()));

DROP POLICY IF EXISTS perfiles_delete ON public.perfiles_usuario;
CREATE POLICY perfiles_delete ON public.perfiles_usuario
  FOR DELETE TO authenticated
  USING ((SELECT private.es_creador()));

-- 7.3 productos
DROP POLICY IF EXISTS "Permitir todo a Anon" ON public.productos;
DROP POLICY IF EXISTS productos_select ON public.productos;
CREATE POLICY productos_select ON public.productos
  FOR SELECT TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS productos_insert ON public.productos;
CREATE POLICY productos_insert ON public.productos
  FOR INSERT TO authenticated
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS productos_update ON public.productos;
CREATE POLICY productos_update ON public.productos
  FOR UPDATE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  )
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS productos_delete ON public.productos;
CREATE POLICY productos_delete ON public.productos
  FOR DELETE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR (SELECT private.es_admin_negocio(negocio_id))
  );

-- 7.4 ventas
DROP POLICY IF EXISTS "Permitir todo a Anon" ON public.ventas;
DROP POLICY IF EXISTS ventas_select ON public.ventas;
CREATE POLICY ventas_select ON public.ventas
  FOR SELECT TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS ventas_insert ON public.ventas;
CREATE POLICY ventas_insert ON public.ventas
  FOR INSERT TO authenticated
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS ventas_update ON public.ventas;
CREATE POLICY ventas_update ON public.ventas
  FOR UPDATE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  )
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS ventas_delete ON public.ventas;
CREATE POLICY ventas_delete ON public.ventas
  FOR DELETE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR (SELECT private.es_admin_negocio(negocio_id))
  );

-- 7.5 clientes
DROP POLICY IF EXISTS clientes_select ON public.clientes;
CREATE POLICY clientes_select ON public.clientes
  FOR SELECT TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS clientes_insert ON public.clientes;
CREATE POLICY clientes_insert ON public.clientes
  FOR INSERT TO authenticated
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS clientes_update ON public.clientes;
CREATE POLICY clientes_update ON public.clientes
  FOR UPDATE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  )
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS clientes_delete ON public.clientes;
CREATE POLICY clientes_delete ON public.clientes
  FOR DELETE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR (SELECT private.es_admin_negocio(negocio_id))
  );

-- 7.6 turnos_caja
DROP POLICY IF EXISTS turnos_caja_select ON public.turnos_caja;
CREATE POLICY turnos_caja_select ON public.turnos_caja
  FOR SELECT TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS turnos_caja_insert ON public.turnos_caja;
CREATE POLICY turnos_caja_insert ON public.turnos_caja
  FOR INSERT TO authenticated
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS turnos_caja_update ON public.turnos_caja;
CREATE POLICY turnos_caja_update ON public.turnos_caja
  FOR UPDATE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  )
  WITH CHECK (
    (SELECT private.es_creador())
    OR negocio_id = (SELECT private.mi_negocio_id())
  );

DROP POLICY IF EXISTS turnos_caja_delete ON public.turnos_caja;
CREATE POLICY turnos_caja_delete ON public.turnos_caja
  FOR DELETE TO authenticated
  USING (
    (SELECT private.es_creador())
    OR (SELECT private.es_admin_negocio(negocio_id))
  );

COMMIT;

-- =========================================================================
-- PRIMER ALTA MANUAL (ejecutar después de crear tu usuario en Auth -> Users)
-- =========================================================================
-- Reemplaza <TU_EMAIL> por el correo de tu cuenta administradora en Supabase Auth:
--
-- INSERT INTO public.negocios (slug, nombre, tipo_negocio)
-- VALUES ('zona-alta', 'Zona Alta', 'Estanco / Resto-bar')
-- ON CONFLICT (slug) DO NOTHING;
--
-- INSERT INTO public.perfiles_usuario (user_id, negocio_id, usuario, nombre, rol)
-- SELECT u.id, n.id, 'creador', 'Dueño Ronda', 'Creador'
-- FROM auth.users u
-- CROSS JOIN public.negocios n
-- WHERE u.email = '<TU_EMAIL>' AND n.slug = 'zona-alta'
-- ON CONFLICT (user_id) DO NOTHING;
--
-- Opcional (si quieres que tu cuenta sea Creador global vía app_metadata):
-- UPDATE auth.users
-- SET raw_app_meta_data = COALESCE(raw_app_meta_data, '{}'::jsonb) || '{"is_creator": true}'::jsonb
-- WHERE email = '<TU_EMAIL>';
