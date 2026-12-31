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
    tmp = path.with_suffix('.tmp')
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
