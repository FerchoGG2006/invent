# Edge Function `ronda-provision`

Permite que tu cuenta con rol **`Creador`** cree **negocios + usuarios Auth listos para entrar al instante** (con correo confirmado y perfil vinculado en `public.perfiles_usuario`) directamente desde **Ronda escritorio** o **`web-dashboard`**, sin exponer la clave privilegiada `service_role` / `sb_secret_...` en ningún cliente.

## Despliegue único (sin tokens ni CLI)

1. Abre **Supabase Dashboard → Edge Functions → Deploy a new function → Via Editor**.
2. Nombre de la función: **`ronda-provision`** (exactamente ese nombre).
3. Copia y pega el contenido completo de [`index.ts`](./index.ts) y pulsa **Deploy function**.
4. Mantén activado **Verify JWT** (`verify_jwt = true`).

Supabase inyecta automáticamente `SUPABASE_URL` y `SUPABASE_SECRET_KEYS` (o `SUPABASE_SERVICE_ROLE_KEY` en proyectos legados): **no necesitas configurar ningún secreto manual**.

## Despliegue opcional con Supabase CLI

```bash
supabase functions deploy ronda-provision --project-ref msfiyykybzxpurdwvlwv
```

## Seguridad incluida

- Verifica el JWT del llamante contra `auth.getUser(jwt)` en el servidor.
- Exige rol **`Creador`** en `app_metadata.is_creator` o `public.perfiles_usuario` (nunca `user_metadata`).
- Rechaza `sb_publishable_...` / `sb_secret_...` usados como Bearer token.
- Hace rollback automático (borra usuario Auth y negocio nuevo) si falla el alta en `perfiles_usuario`.
