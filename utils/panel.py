"""Panel móvil. El escritor queda fuera de SQLite y se protege con DPAPI del usuario."""
import base64
import ctypes
import datetime as dt
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.error
from contextlib import closing
from pathlib import Path

import database
from utils import sync

URL = "https://ferchogg2006.github.io/invent/"
_LOCK = threading.Lock()
_STATUS = {}


class _Blob(ctypes.Structure):
    _fields_ = [('length', ctypes.c_uint32), ('data', ctypes.c_void_p)]


def _dpapi(data, protect):
    buf = ctypes.create_string_buffer(data)
    src, dst = _Blob(len(data), ctypes.addressof(buf)), _Blob()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise OSError("No se pudo abrir el vínculo de Windows.")
    try:
        return ctypes.string_at(dst.data, dst.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _path(ruta):
    with closing(sqlite3.connect(ruta)) as db:
        row = db.execute("SELECT valor FROM sistema_meta WHERE clave='local.id'").fetchone()
    identity = os.path.normcase(str(Path(ruta).resolve())) + ':' + (row[0] if row else '')
    return Path(os.environ['LOCALAPPDATA']) / 'RondaPanel' / (_hash(identity) + '.bin')


def _save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(_dpapi(json.dumps(state).encode(), True))
    tmp.replace(path)


def _load(path):
    if path.exists():
        return json.loads(_dpapi(path.read_bytes(), False))
    return dict(writer=secrets.token_hex(32), reader='', expires=0, revision=0, sent=0, digest='')


def snapshot(ruta):
    """Una única lectura coherente. No incluir personas, notas, sesiones ni credenciales."""
    with closing(sqlite3.connect(ruta)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        def rows(sql, args=()):
            return [dict(r) for r in db.execute(sql, args)]
        def one(sql):
            row = db.execute(sql).fetchone()
            return (row[0] or 0) if row else 0
        hoy = dt.date.today()
        desde = hoy - dt.timedelta(days=29)
        dias = {str(desde+dt.timedelta(days=i)): dict(ventas=0, costo=0, gastos=0, tickets=0) for i in range(30)}
        for r in rows("""SELECT date(fecha) dia, SUM(CASE WHEN es_cortesia=1 THEN 0 ELSE total-
                coalesce(propina,0)-coalesce(valor_domicilio,0)-coalesce(impuestos,0) END) ventas,
                SUM(cantidad*precio_costo_unitario) costo,
                COUNT(DISTINCT COALESCE(NULLIF(ticket_grupo,''),CAST(id AS TEXT))) tickets
                FROM ventas WHERE date(fecha) BETWEEN ? AND ? GROUP BY 1""",(str(desde),str(hoy))):
            dias[r['dia']].update(r)
        for r in rows("""SELECT date(fecha) dia,SUM(monto) monto FROM finanzas WHERE tipo='Gasto'
                 GROUP BY 1 UNION ALL SELECT date(m.fecha),SUM(m.cantidad*coalesce(m.costo_unitario,p.precio_costo,0))
                 FROM mermas m LEFT JOIN productos p ON p.id=m.producto_id GROUP BY 1"""):
            if r['dia'] in dias:
                dias[r['dia']]['gastos'] += r['monto']
        serie = [dict(dia=k, ventas=round(v['ventas'],2), tickets=v['tickets'], gastos=round(v['gastos'],2),
                      utilidad=round(v['ventas']-v['costo']-v['gastos'],2)) for k,v in dias.items()]
        bodega, stocks = database.stock_venta(db)
        productos = rows("""SELECT id,nombre,codigo,stock,stock_minimo minimo,precio_venta precio,
                            coalesce(es_combo,0) combo FROM productos ORDER BY nombre""")
        for p in productos:
            p['disponible'] = stocks.get(p['id'],0)
            if p['combo']:
                p['stock'] = p['disponible']
        ubicaciones = rows("""SELECT s.producto_id id,b.nombre bodega,s.lote,s.vence,s.cantidad
            FROM stock_ubicado s JOIN bodegas b ON b.id=s.bodega_id WHERE s.cantidad>0
            ORDER BY s.vence='',s.vence,s.producto_id,b.id""")
        return dict(empresa=one('SELECT nombre_empresa FROM configuracion WHERE id=1') or 'Ronda',
                    hoy=str(hoy), bodega=bodega, serie=serie, productos=productos, ubicaciones=ubicaciones,
                    cobrar=one('SELECT SUM(saldo_pendiente) FROM cuentas_cobrar WHERE saldo_pendiente>0'),
                    pagar=round(sum(r['saldo'] for r in rows(database._SALDOS_FIN)),2),
                    turnos=one("SELECT COUNT(*) FROM turnos_caja WHERE estado='Abierto'"),
                    ordenes=one("SELECT COUNT(*) FROM documentos WHERE tipo='OC' AND estado='Pendiente'"),
                    recientes=rows("""SELECT v.fecha, p.nombre,v.cantidad,v.total,v.metodo_pago metodo
                        FROM ventas v LEFT JOIN productos p ON p.id=v.producto_id
                        ORDER BY v.fecha DESC,v.id DESC LIMIT 60"""))


def _post(payload, token=''):
    headers = {'Content-Type':'application/json', 'apikey':sync.DEFAULT_SUPABASE_PUBLISHABLE_KEY}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return sync._http_json(sync.DEFAULT_SUPABASE_URL+'/rest/v1/rpc/ronda_enviar',
                           'POST', headers, payload, timeout=14)[1]


def _qr(link):
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderSVG
    image = Drawing(260,260)
    image.add(QrCodeWidget(link,barWidth=260,barHeight=260))
    return 'data:image/svg+xml;base64,' + base64.b64encode(renderSVG.drawToString(image).encode("utf8")).decode()


def update(action='auto'):
    with _LOCK:
        ruta = database.DB_NAME
        path = _path(ruta)
        if action=='auto' and not path.exists():
            return {}
        st = _load(path)
        if action=='estado':
            return dict(ok=True, sent=st['sent'], active=st['expires']>time.time(),
                        error=_STATUS.get(path,''), pending=bool(st.get('pending')))
        if action not in ('auto','enviar','vincular','revocar'):
            return dict(ok=False,error='Acción inválida.')
        if action=='vincular':
            st.update(reader=secrets.token_hex(32),expires=int(time.time())+7*86400)
        if action=='revocar':
            st.update(reader='',expires=0)
        data = snapshot(ruta)
        digest = _hash(json.dumps(data,sort_keys=True,ensure_ascii=False))
        if action=='auto' and not st.get('pending') and st['digest']==digest and time.time()-st['sent']<120:
            return dict(ok=True)
        st.update(revision=max(st['revision']+1,time.time_ns()//1000),pending=True)
        _save(path,st)
        payload = dict(clave=st['writer'],version_local=st['revision'],panel=data,
                       visor=_hash(st['reader']) if st['reader'] else None,
                       expira=dt.datetime.fromtimestamp(st['expires'],dt.timezone.utc).isoformat() if st['expires'] else None)
        try:
            try:
                ack = _post(payload)
            except urllib.error.HTTPError as exc:
                if exc.code not in (401,403) or database.DB_NAME!=ruta:
                    raise
                url,key = sync.obtener_credenciales_supabase()
                if url!=sync.DEFAULT_SUPABASE_URL or not database.obtener_meta(sync.META_USER_ID,''):
                    raise PermissionError
                token,_ = sync._obtener_token_valido(url,key)
                if not token or database.DB_NAME!=ruta:
                    raise PermissionError
                ack = _post(payload,token)
            if ack!=st['revision']:
                if type(ack) is int and ack>st['revision']:
                    st.update(revision=ack)
                    _save(path,st)
                raise ValueError('Sin confirmación')
        except Exception as exc:
            msg = 'Pendiente de envío. Se reintentará automáticamente. Los enlaces anteriores siguen activos hasta confirmar.'
            if isinstance(exc,PermissionError) or getattr(exc,'code',0) in (401,403):
                msg = 'Equipo sin vincular. Inicia sesión en Supabase con un perfil administrador de Ronda.'
            _STATUS[path]=msg
            return dict(ok=False,error=msg)
        st.update(sent=int(time.time()),digest=digest,pending=False)
        _save(path,st)
        _STATUS[path]=''
        result = dict(ok=True,sent=st['sent'])
        if action=='vincular' and database.DB_NAME==ruta:
            link = URL+'#v='+st['reader']
            result.update(link=link,qr=_qr(link))
        return result


def loop():
    delay=30
    while True:
        try:
            result=update()
            delay=30 if result.get('ok',True) else min(delay*2,300)
        except Exception:
            delay=min(delay*2,300)
        time.sleep(delay)


# Consulta entre cajas: claves distintas para publicar y leer, fuera del archivo SQLite.
_SALES_LOCK = threading.Lock()


def _sales_path(ruta, usuario=None):
    suffix = '.caja' if usuario is None else f'.visor-{int(usuario)}'
    return _path(ruta).with_suffix(suffix)


def _sales_rpc(action, key, **data):
    _, result = sync._http_json(sync.DEFAULT_SUPABASE_URL + '/rest/v1/rpc/caja_ventas',
        'POST', {'apikey': sync.DEFAULT_SUPABASE_PUBLISHABLE_KEY, 'Content-Type': 'application/json'},
        dict(accion=action, clave=key, datos=data), timeout=15)
    if not isinstance(result, dict):
        raise ValueError('Respuesta inesperada')
    return result


def _company(ruta):
    with closing(sqlite3.connect(Path(ruta).resolve().as_uri() + '?mode=ro', uri=True)) as db:
        row = db.execute('SELECT nombre_empresa FROM configuracion WHERE id=1').fetchone()
        return row[0].strip() if row else ''


def _sales_days(ruta):
    # Una sola lectura, sin datos de clientes ni cambios a ventas.sincronizado.
    days = {}
    with closing(sqlite3.connect(Path(ruta).resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("""SELECT v.id,v.fecha,v.turno_id turno,v.producto_id producto,
                coalesce(p.nombre,'Producto #'||v.producto_id) nombre,coalesce(p.codigo,'') codigo,
                v.cantidad,v.precio_unitario precio,v.metodo_pago metodo,
                coalesce(v.es_cortesia,0) cortesia,coalesce(v.descuento,0) descuento,
                CASE WHEN v.es_cortesia=1 THEN 0 ELSE v.total END total
                FROM ventas v LEFT JOIN productos p ON p.id=v.producto_id ORDER BY v.fecha,v.id"""):
            day = dt.date.fromisoformat(row['fecha'][:10]).isoformat()
            days.setdefault(day, []).append(dict(row))
    return days


def _send_days(ruta, path, state):
    days = _sales_days(ruta)
    hashes = state.setdefault('dias', {})
    # Reenviar el día completo ante devoluciones, anulaciones o cambios de nombre.
    for date in sorted(set(days) | set(hashes), reverse=True):
        lines = days.get(date, [])
        digest = _hash(json.dumps(lines, sort_keys=True))
        if hashes.get(date) == digest:
            continue
        if database.DB_NAME != ruta or _company(ruta) != state['empresa']:
            return
        revision = max(state.get('revision', 0) + 1, time.time_ns() // 1000)
        state.update(revision=revision, pendiente=True)
        _save(path, state)
        ack = _sales_rpc('enviar', state['writer'], dia=date, lineas=lines, revision=revision)
        if ack.get('revision') != revision:
            raise ValueError('Falta confirmación')
        hashes[date] = digest
        state.update(sent=int(time.time()))
        _save(path, state)
    if state.get('pendiente'):
        state.update(pendiente=False)
        _save(path, state)


def _send_shared(ruta, path, state):
    _send_days(ruta, path, state)
    if not state.get('compartir_panel') or database.DB_NAME != ruta:
        return
    data = snapshot(ruta)
    if data['empresa'].strip() != state['empresa'] or database.DB_NAME != ruta:
        raise ValueError('Cambió la caja')
    digest = _hash(json.dumps(data, sort_keys=True))
    if state.get('resumen_hash') == digest and time.time()-state.get('resumen_fecha', 0)<120:
        return
    revision = max(state.get('resumen_revision', 0)+1, time.time_ns()//1000)
    state.update(resumen_revision=revision)
    _save(path, state)
    _, ack = sync._http_json(sync.DEFAULT_SUPABASE_URL+'/rest/v1/rpc/caja_resumen',
        'POST', {'apikey':sync.DEFAULT_SUPABASE_PUBLISHABLE_KEY, 'Content-Type':'application/json'},
        dict(clave=state['writer'], revision=revision, resumen=data), timeout=15)
    if ack != revision:
        raise ValueError('Falta confirmación del resumen')
    state.update(resumen_hash=digest, resumen_fecha=int(time.time()))
    _save(path, state)


def _source(ruta, action):
    path = _sales_path(ruta)
    with _SALES_LOCK:
        include_panel = action == 'solicitar_panel'
        if include_panel:
            action = 'solicitar'
        if not path.exists() and action != 'solicitar':
            return dict(ok=True)
        state = _load(path)
        company = _company(ruta)
        if not company or state.get('empresa', company) != company:
            return dict(ok=False, error='Cambió el negocio de esta caja. Se pausó el envío.')
        if action == 'auto' and not state.get('vinculada') and not state.get('frase'):
            return dict(ok=True)
        key = state['writer']
        if action == 'revocar':
            result = _sales_rpc('cancelar', key)
            if result.get('vinculada'):
                result = _sales_rpc('revocar', key)
            if result.get('ok'):
                path.unlink(missing_ok=True)
            return result
        if action == 'auto' and state.get('vinculada'):
            _send_shared(ruta, path, state)
            _STATUS.pop(path, None)
        elif action in ('auto', 'solicitar', 'enviar'):
            state.update(empresa=company)
            _save(path, state)
            answer = _sales_rpc('solicitar' if action == 'solicitar' else 'estado', key, empresa=company)
            if answer.get('vinculada') and answer.get('empresa','').casefold() != company.casefold():
                return dict(ok=False, error='La empresa vinculada no coincide con la caja.')
            if include_panel and (answer.get('frase') or answer.get('vinculada')):
                state['compartir_panel'] = True
            state.update(frase=answer.get('frase'), vinculada=bool(answer.get('vinculada')))
            _save(path, state)
            if state['vinculada']:
                _send_shared(ruta, path, state)
            elif action == 'solicitar' and not state['frase']:
                return dict(ok=False,error='No hay una invitación disponible para este negocio.')
            _STATUS.pop(path, None)
        return dict(ok=True, frase=state.get('frase'), vinculada=state.get('vinculada'),
                    resumen=state.get('compartir_panel',False), ultimo_resumen=state.get('resumen_fecha'),
                    enviado=state.get('sent'), aviso=_STATUS.get(path,''))


def sales(ruta, usuario, action, data):
    if action in ('estado', 'consultar', 'aceptar'):
        viewer = _sales_path(ruta, usuario)
        if viewer.exists():
            info = _load(viewer)
            if action == 'estado':
                return dict(ok=True, visor=info['empresa'])
            if action == 'aceptar':
                return _sales_rpc(action, info['reader'], id=data['id'])
            if data.get('turno'):
                args = dict(turno=int(data['turno']))
            else:
                args = dict(dia=dt.date.fromisoformat(data['dia']).isoformat())
            result = _sales_rpc(action, info['reader'], **args)
            from utils import tickets
            groups = {}
            for row in result['lineas']:
                group = groups.setdefault(row['producto'], [row['nombre'], row['codigo'], 0, 0, 0])
                group[3 if row['cortesia'] else 2] += row['cantidad']
                group[4] += row['total']
            label = args.get('dia') or f"Turno #{args['turno']}"
            lines = [tickets._centrar(result['empresa']), tickets._centrar(label)]
            lines.extend(tickets.desglose_productos(sorted(groups.values(), key=lambda x: -x[2])))
            return dict(ok=True, texto="\n".join(lines), **result)
    if action not in ('estado', 'solicitar', 'solicitar_panel', 'enviar', 'revocar'):
        return dict(ok=False, error='Esta cuenta no tiene acceso a la consulta.')
    return _source(ruta, action)


def sales_loop():
    while True:
        ruta = database.DB_NAME
        try:
            _source(ruta, 'auto')
        except Exception:
            try:
                _STATUS[_sales_path(ruta)] = 'Envío pendiente. Se reintentará automáticamente.'
            except Exception:
                pass
        time.sleep(30)
