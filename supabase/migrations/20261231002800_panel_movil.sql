create table private.ronda_panel (
  escritor text primary key check(length(escritor)=64),
  titular uuid unique,
  lector text unique,
  hasta timestamptz,
  revision bigint not null default 0,
  actualizado timestamptz,
  datos jsonb
);
alter table private.ronda_panel enable row level security;
revoke all on private.ronda_panel from public, anon, authenticated;

-- A device may write only its own snapshot. Never return the writer or reader key.
create function private.ronda_enviar(clave text, version_local bigint, panel jsonb,
  visor text, expira timestamptz) returns bigint
language plpgsql security definer set search_path='' as $$
declare
  huella text := encode(sha256(convert_to(clave,'UTF8')),'hex');
  previa bigint;
begin
  if clave is null or length(clave)<>64 or version_local is null or version_local<1
     or panel is null or jsonb_typeof(panel)<>'object' or octet_length(panel::text)>5000000
     or (visor is not null and (length(visor)<>64 or expira is null or expira>now()+interval '8 days')) then
    raise exception 'Solicitud inválida';
  end if;
  if auth.uid() is not null and exists (
    select 1 from public.perfiles_usuario where user_id=auth.uid() and activo and rol in ('Administrador','Creador')
  ) then
    insert into private.ronda_panel(escritor,titular) values(huella,auth.uid()) on conflict do nothing;
  end if;
  select revision into previa from private.ronda_panel where escritor=huella for update;
  if not found then raise exception 'Equipo sin vincular' using errcode='42501'; end if;
  if version_local>previa then
    update private.ronda_panel set revision=version_local,datos=panel,actualizado=clock_timestamp(),
      lector=visor,hasta=expira where escritor=huella;
  end if;
  return greatest(previa,version_local);
end $$;

create function private.ronda_leer(clave text) returns jsonb
language sql stable security definer set search_path='' as $$
  select jsonb_build_object('actualizado',actualizado,'datos',datos,'hasta',hasta)
    from private.ronda_panel
   where length(clave)=64 and lector=encode(sha256(convert_to(clave,'UTF8')),'hex') and hasta>now()
$$;
create function public.ronda_leer(clave text) returns jsonb
language sql stable security invoker set search_path='' as $$ select private.ronda_leer(clave) $$;
create function public.ronda_enviar(clave text,version_local bigint,panel jsonb,visor text,expira timestamptz)
returns bigint language sql security invoker set search_path='' as $$
  select private.ronda_enviar(clave,version_local,panel,visor,expira)
$$;
revoke all on function public.ronda_leer(text), private.ronda_leer(text),
  public.ronda_enviar(text,bigint,jsonb,text,timestamptz),private.ronda_enviar(text,bigint,jsonb,text,timestamptz) from public;
grant usage on schema private to anon,authenticated;
grant execute on function public.ronda_leer(text), private.ronda_leer(text),
  public.ronda_enviar(text,bigint,jsonb,text,timestamptz),private.ronda_enviar(text,bigint,jsonb,text,timestamptz) to anon,authenticated;
