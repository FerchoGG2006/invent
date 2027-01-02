-- Acceso de consulta por identidad de Auth. Los identificadores de caja no salen al cliente.
create table private.panel_accesos (
  id uuid primary key default gen_random_uuid(),
  usuario uuid not null references auth.users(id) on delete cascade,
  panel text references private.ronda_panel(escritor) on delete cascade,
  caja uuid references private.caja_enlaces(id) on delete cascade,
  check (num_nonnulls(panel,caja)=1),
  unique(usuario,panel), unique(usuario,caja)
);
create index panel_accesos_panel on private.panel_accesos(panel);
create index panel_accesos_caja on private.panel_accesos(caja);
alter table private.panel_accesos enable row level security;
create policy bloquear on private.panel_accesos as restrictive for all using(false) with check(false);
revoke all on private.panel_accesos from public, anon, authenticated;

alter table private.caja_enlaces add column resumen_movil jsonb,
  add column fecha_resumen timestamptz, add column version_resumen bigint not null default 0;

create function private.mis_paneles(seleccion uuid)
returns jsonb language sql stable security definer set search_path='' as $$
  with permisos as (
    select a.id,coalesce(c.empresa,p.datos->>'empresa') as nombre,
      coalesce(c.fecha_resumen,p.actualizado) as actualizado,
      case when c.id is not null and c.emisor is null then 'pendiente'
           when c.id is not null and c.resumen_movil is null then 'sin_resumen'
           when p.escritor is not null and p.datos is null then 'sin_resumen'
           else 'listo' end estado,
      case when a.id=seleccion then coalesce(c.resumen_movil,p.datos) end as datos
    from private.panel_accesos a
    left join private.ronda_panel p on p.escritor=a.panel
    left join private.caja_enlaces c on c.id=a.caja
    where a.usuario=(select auth.uid()) and (p.escritor is not null or c.activo)
  )
  select jsonb_build_object('negocios',coalesce(jsonb_agg(jsonb_build_object(
      'id',id,'nombre',nombre,'estado',estado,'actualizado',actualizado)
      order by (estado='listo') desc,nombre,id),'[]'::jsonb),
      'datos',(select datos from permisos where id=seleccion))
  from permisos
$$;
create function public.mis_paneles(seleccion uuid default null)
returns jsonb language sql stable security invoker set search_path='' as $$
  select private.mis_paneles(seleccion)
$$;
revoke all on function private.mis_paneles(uuid),public.mis_paneles(uuid) from public,anon;
grant execute on function private.mis_paneles(uuid),public.mis_paneles(uuid) to authenticated;

-- Solo el emisor aceptado por el visor puede actualizar el resumen de su caja.
create function private.caja_resumen(clave text, revision bigint, resumen jsonb)
returns bigint language plpgsql security definer set search_path='' as $$
declare
  confirmada bigint;
begin
  if length(clave) is distinct from 64 or revision is null or revision<1
     or jsonb_typeof(resumen->'serie') is distinct from 'array'
     or jsonb_typeof(resumen->'productos') is distinct from 'array'
     or jsonb_typeof(resumen->'ubicaciones') is distinct from 'array'
     or jsonb_typeof(resumen->'recientes') is distinct from 'array'
     or octet_length(resumen::text)>5000000 then
    raise exception 'Resumen inválido';
  end if;
  update private.caja_enlaces set resumen_movil=resumen,fecha_resumen=clock_timestamp(),version_resumen=revision
    where activo and emisor=encode(sha256(convert_to(clave,'UTF8')),'hex')
      and upper(btrim(empresa))=upper(btrim(resumen->>'empresa')) and version_resumen<revision
    returning version_resumen into confirmada;
  if not found then raise exception 'Envío no confirmado' using errcode='42501'; end if;
  return confirmada;
end $$;
create function public.caja_resumen(clave text, revision bigint, resumen jsonb)
returns bigint language sql security invoker set search_path='' as $$
  select private.caja_resumen(clave, revision, resumen)
$$;
revoke all on function private.caja_resumen(text,bigint,jsonb),public.caja_resumen(text,bigint,jsonb) from public;
grant execute on function private.caja_resumen(text,bigint,jsonb),public.caja_resumen(text,bigint,jsonb) to anon,authenticated;
