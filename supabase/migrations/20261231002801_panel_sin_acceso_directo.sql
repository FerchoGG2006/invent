create policy bloquear_acceso_directo on private.ronda_panel
as restrictive for all to anon, authenticated using (false) with check (false);
