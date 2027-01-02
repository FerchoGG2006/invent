-- Consulta independiente de la replicación de inventario. La caja y el visor autorizan el vínculo por separado.
create table private.caja_enlaces (
  id uuid primary key default gen_random_uuid(),
  empresa text not null,
  vence timestamptz not null default now()+interval '90 days',
  emisor text unique,
  lector text unique not null,
  revision bigint not null default 0,
  actualizado timestamptz,
  activo boolean not null default true
);
create table private.caja_solicitudes (
  id uuid primary key default gen_random_uuid(),
  enlace uuid references private.caja_enlaces(id) on delete cascade,
  emisor text unique not null,
  frase text not null,
  vence timestamptz not null default now()+interval '24 hours'
);
create index caja_solicitudes_enlace on private.caja_solicitudes(enlace);
alter table private.caja_solicitudes enable row level security;
create policy sin_acceso on private.caja_solicitudes as restrictive for all using(false) with check(false);
revoke all on private.caja_solicitudes from public, anon, authenticated;
create table private.caja_dias (
  enlace uuid references private.caja_enlaces(id) on delete cascade,
  dia date not null,
  lineas jsonb not null,
  primary key(enlace,dia)
);
alter table private.caja_enlaces enable row level security;
alter table private.caja_dias enable row level security;
revoke all on private.caja_enlaces, private.caja_dias from public, anon, authenticated;
create policy sin_acceso on private.caja_enlaces as restrictive for all using(false) with check(false);
create policy sin_acceso on private.caja_dias as restrictive for all using(false) with check(false);

create function private.caja_ventas(accion text, clave text, datos jsonb)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  huella text := encode(sha256(convert_to(clave,'UTF8')),'hex');
  vinculo private.caja_enlaces%rowtype;
  dia_venta date;
  version_local bigint;
  filas jsonb;
  pedido private.caja_solicitudes%rowtype;
  azar uuid;
begin
  if clave is null or length(clave)<>64 or jsonb_typeof(datos) is distinct from 'object' then
    raise exception 'Solicitud inválida';
  end if;
  if accion in ('solicitar','estado','cancelar') then
    select * into vinculo from private.caja_enlaces where activo and emisor=huella;
    if found then
      return jsonb_build_object('vinculada',true,'empresa',vinculo.empresa);
    end if;
    if accion='cancelar' then
      delete from private.caja_solicitudes where emisor=huella;
      return '{"ok":true}'::jsonb;
    end if;
    if accion='solicitar' then
      select * into vinculo from private.caja_enlaces where activo and emisor is null
        and vence>now() and upper(btrim(empresa))=upper(btrim(datos->>'empresa')) for update;
      if not found then return '{"disponible":false}'::jsonb; end if;
      delete from private.caja_solicitudes where enlace=vinculo.id and vence<=now();
      if (select count(*) from private.caja_solicitudes where enlace=vinculo.id)<10 then
        azar:=gen_random_uuid();
        insert into private.caja_solicitudes(enlace,emisor,frase)
          values(vinculo.id,huella,
          (array['Luna','Río','Sol','Mar','Nube','Pino','Lago','Monte'])[1+get_byte(uuid_send(azar),0)%8]
          ||' '||(array['azul','verde','rojo','dorado','claro','violeta','gris','blanco'])[1+get_byte(uuid_send(azar),1)%8]
          ||' '||upper(left(azar::text,6))) on conflict(emisor) do nothing;
      end if;
    end if;
    select * into pedido from private.caja_solicitudes where emisor=huella and vence>now();
    return jsonb_build_object('frase',pedido.frase);
  elsif accion='aceptar' then
    select * into vinculo from private.caja_enlaces where activo and lector=huella and emisor is null
      and vence>now() for update;
    if not found then raise exception 'Sin invitación vigente'; end if;
    select * into pedido from private.caja_solicitudes where enlace=vinculo.id
      and id=(datos->>'id')::uuid and vence>now() for update;
    if not found then raise exception 'Solicitud vencida'; end if;
    update private.caja_enlaces set emisor=pedido.emisor where id=vinculo.id;
    delete from private.caja_solicitudes where enlace=vinculo.id;
    return '{"ok":true}'::jsonb;
  elsif accion in ('enviar','revocar') then
    select * into vinculo from private.caja_enlaces where activo and emisor=huella for update;
    if not found then raise exception 'Vínculo inactivo' using errcode='42501'; end if;
    if accion='revocar' then
      update private.caja_enlaces set activo=false where id=vinculo.id;
      return '{"ok":true}'::jsonb;
    end if;
    dia_venta := (datos->>'dia')::date;
    version_local := (datos->>'revision')::bigint;
    filas := datos->'lineas';
    if dia_venta is null or version_local is null or version_local<1
      or jsonb_typeof(filas) is distinct from 'array' or octet_length(filas::text)>10000000 then
      raise exception 'Lote inválido';
    end if;
    if version_local>vinculo.revision then
      insert into private.caja_dias(enlace,dia,lineas) values(vinculo.id,dia_venta,filas)
        on conflict(enlace,dia) do update set lineas=excluded.lineas;
      update private.caja_enlaces set revision=version_local,actualizado=clock_timestamp() where id=vinculo.id;
    end if;
    return jsonb_build_object('revision',greatest(version_local,vinculo.revision));
  elsif accion='consultar' then
    select * into vinculo from private.caja_enlaces where activo and lector=huella;
    if not found then raise exception 'Consulta no autorizada' using errcode='42501'; end if;
    if datos->>'turno' is not null then
      select jsonb_agg(x order by x->>'fecha',(x->>'id')::bigint) into filas
        from private.caja_dias d cross join lateral jsonb_array_elements(d.lineas) x
        where d.enlace=vinculo.id and x->>'turno'=datos->>'turno';
    else
      select lineas into filas from private.caja_dias
        where enlace=vinculo.id and dia=(datos->>'dia')::date;
    end if;
    return jsonb_build_object('empresa',vinculo.empresa,'vinculada',vinculo.emisor is not null,
      'solicitudes',(select jsonb_agg(jsonb_build_object('id',id,'frase',frase)) from private.caja_solicitudes where enlace=vinculo.id and vence>now()),'actualizado',vinculo.actualizado,'lineas',coalesce(filas,'[]'::jsonb));
  end if;
  raise exception 'Acción no válida';
end $$;
create function public.caja_ventas(accion text,clave text,datos jsonb)
returns jsonb language sql security invoker set search_path='' as $$
  select private.caja_ventas(accion,clave,datos)
$$;
revoke all on function public.caja_ventas(text,text,jsonb),private.caja_ventas(text,text,jsonb) from public;
grant execute on function public.caja_ventas(text,text,jsonb),private.caja_ventas(text,text,jsonb) to anon,authenticated;
