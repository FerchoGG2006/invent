import sqlite3
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import database as db
from api_bridge import RondaAPI


from utils import panel, sync


class Panel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.enterContext(patch.object(db, 'DB_NAME', str(self.dir / 'test.db')))
        conectar = sqlite3.connect

        def temporal(*args, **kwargs):
            conn = conectar(*args, **kwargs)
            self.addCleanup(conn.close)
            return conn

        self.enterContext(patch.object(sqlite3, 'connect', temporal))
        db.init_db()
        db.insertar_proveedor('Luna', '', '', '', '', '')
        db.insertar_producto('X', 'Agua', 'Bebidas', 50, 200, 10, 1, '')
        self.api = RondaAPI.__new__(RondaAPI)
        self.api._checkout_lock = threading.Lock()
        self.api._current_user = (1, 'Ana', 'ana', 'Administrador')
        self.hoy = date.today().isoformat()
        self.datos = dict(proveedor_id=1, vencimiento=self.hoy, cliente='Sol & Mar',
                          items=[dict(id=1, cantidad=3, precio_unitario=100)])

    def test_combo_desde_interfaz(self):
        db.insertar_producto('Y','Lata','Bebidas',20,80,36,1,'')
        payload = dict(nombre='Cubeta', precio_venta=320000,
                       componentes=[dict(id=1,cantidad=1),dict(id=2,cantidad=6)])
        res = self.api.create_combo(payload)
        self.assertTrue(res['ok'],res)
        self.assertEqual(db.obtener_producto_por_id(3)[4],170)
        self.assertEqual(db.obtener_stock_disponible_producto(3),6)
        self.assertTrue(self.api.checkout(dict(items=[dict(id=3,nombre='Cubeta',cantidad=1,precio=320000)],imprimir=False))['ok'])
        self.assertEqual(db.obtener_producto_por_id(2)[6],30)
        self.assertTrue(db.anular_venta(1)[0])
        self.assertEqual(db.obtener_producto_por_id(2)[6],36)
        self.assertFalse(self.api.create_combo(dict(payload,componentes=[dict(id=3,cantidad=1)]))['ok'])
        self.assertFalse(self.api.create_combo(dict(payload,componentes=[dict(id=1,cantidad=-2)]))['ok'])

    def test_combo_repetido(self):
        self.assertTrue(self.api.create_combo(dict(nombre='Doble',precio_venta=100,
                        componentes=[dict(id=1,cantidad=2),dict(id=1,cantidad=3)]))['ok'])
        self.assertEqual(db.obtener_stock_disponible_producto(2),2)

    def test_snapshot(self):
        self.assertTrue(db.procesar_venta_carrito([dict(id=1,precio=200,cantidad=2)],
                         'Fiado',cliente_nombre='Privado',cliente_telefono='3123123123')[0])
        self.assertTrue(db.registrar_merma(1,1,'Dañado')[0])
        db.registrar_finanza(dict(tipo='Gasto',origen='Externo',categoria='Otros',
                                  concepto='Confidencial',monto=10,fecha=self.hoy),1)
        result=panel.snapshot(db.DB_NAME)
        self.assertNotIn('Privado',str(result))
        self.assertNotIn('Confidencial',str(result))
        self.assertNotIn('3123123123',str(result))
        self.assertEqual(result['serie'][-1]['utilidad'],db.resumen_financiero()['utilidad'])
        self.assertEqual(result['cobrar'],400)
        self.assertEqual(result['productos'][0]['stock'],7)
        db.anular_venta(1)
        self.assertEqual(panel.snapshot(db.DB_NAME)['serie'][-1]['ventas'],0)

    def test_reintento(self):
        with patch.object(panel,'_path',return_value=self.dir/'state'),patch.object(panel,'_dpapi',side_effect=lambda x,_:x):
            with patch.object(panel,'_post',side_effect=TimeoutError):
                self.assertFalse(panel.update('enviar')['ok'])
                self.assertTrue(panel.update('estado')['pending'])
            with patch.object(panel,'_post',side_effect=lambda x:x['version_local']) as post:
                self.assertTrue(panel.update()['ok'])
                self.assertFalse(panel.update('estado')['pending'])
                panel.update()
                self.assertEqual(post.call_count,1)
                self.assertIn('data:image/svg+xml',panel.update('vincular')['qr'])
                self.assertTrue(panel.update('revocar')['ok'])
                self.assertFalse(panel.update('estado')['active'])

    def test_confirmacion_lote(self):
        db.procesar_venta_carrito([dict(id=1,precio=200,cantidad=2)],'Efectivo')
        def enviar():
            return sync.sincronizar_ventas('https://example.com','key','token','negocio')[0]
        with patch.object(sync,'_http_json',return_value=(200,[])):
            self.assertFalse(enviar())
        self.assertEqual(len(db.obtener_ventas_no_sincronizadas()),1)
        def devolver(*args,**kwargs):
            db.devolucion_parcial(1,1)
            return 200,[dict(id=1)]
        with patch.object(sync,'_http_json',side_effect=devolver):
            enviar()
        self.assertEqual(len(db.obtener_ventas_no_sincronizadas()),1)
        with patch.object(sync,'_http_json',return_value=(200,[dict(id=1)])):
            self.assertTrue(enviar())
        self.assertEqual(len(db.obtener_ventas_no_sincronizadas()),0)

    def test_no_admin(self):
        self.api._current_user=(2,'Juan','juan','Cajero')
        self.assertFalse(self.api.panel_movil('vincular')['ok'])

    def test_consulta_cajas(self):
        with sqlite3.connect(db.DB_NAME) as c:
            c.execute("INSERT INTO configuracion(id,nombre_empresa) VALUES (1,'Caja de prueba')")
        self.assertTrue(db.procesar_venta_carrito([dict(id=1,precio=200,cantidad=2)],
                         'Efectivo',cliente_nombre='Privado')[0])
        def rpc(action, key, **args):
            if action=='solicitar':
                return dict(frase='Lago azul')
            if action=='estado':
                return dict(vinculada=True,empresa='Caja de prueba')
            if action=='enviar':
                return dict(revision=args['revision'])
            return dict(ok=True)
        with patch.object(panel,'_path',return_value=self.dir/'panel.bin'), \
             patch.object(panel,'_dpapi',side_effect=lambda x,_:x), \
             patch.object(panel,'_sales_rpc',side_effect=rpc) as remote:
            self.assertEqual(self.api.ventas_remotas('solicitar')['frase'],'Lago azul')
            self.assertEqual(remote.call_count,1)
            panel._source(db.DB_NAME,'auto')
            lines=remote.call_args.kwargs['lineas']
            self.assertEqual(lines[0]['total'],400)
            self.assertNotIn('Privado',str(lines))
            remote.reset_mock()
            panel._source(db.DB_NAME,'auto')
            remote.assert_not_called()
            self.assertTrue(db.obtener_ventas_no_sincronizadas())
            db.anular_venta(1)
            with patch.object(panel,'_sales_rpc',return_value={'revision':0}):
                with self.assertRaises(ValueError):
                    panel._source(db.DB_NAME,'auto')
            panel._source(db.DB_NAME,'auto')
            self.assertEqual(remote.call_args.kwargs['lineas'],[])
            self.assertTrue(self.api.ventas_remotas('revocar')['ok'])
            self.assertFalse(panel._sales_path(db.DB_NAME).exists())

    def test_visor_separado(self):
        with patch.object(panel,'_path',return_value=self.dir/'panel.bin'), \
             patch.object(panel,'_dpapi',side_effect=lambda x,_:x), \
             patch.object(panel,'_sales_rpc',return_value=dict(empresa='Prueba',lineas=[])) as remote:
            panel._save(panel._sales_path(db.DB_NAME,1),dict(empresa='Prueba',reader='lector'))
            self.assertFalse(panel.sales(db.DB_NAME,2,'consultar',dict(turno=1))['ok'])
            remote.assert_not_called()
            self.assertTrue(self.api.ventas_remotas('consultar',dict(turno=1))['ok'])
            remote.assert_called_once_with('consultar','lector',turno=1)
            self.api._current_user=(1,'Ana','ana','Cajero')
            self.assertFalse(self.api.ventas_remotas('consultar',dict(turno=1))['ok'])

    def test_resumen_solo_con_consentimiento_y_confirmacion(self):
        with sqlite3.connect(db.DB_NAME) as c:
            c.execute("INSERT INTO configuracion(id,nombre_empresa) VALUES (1,'Caja de prueba')")
        state_path = self.dir / 'panel.bin'
        def rpc(action,key,**kwargs):
            if action=='solicitar':
                return dict(frase='Pino verde')
            return dict(vinculada=True,empresa='Caja de prueba')
        with patch.object(panel,'_path',return_value=state_path), \
             patch.object(panel,'_dpapi',side_effect=lambda x,_:x), \
             patch.object(panel,'_sales_rpc',side_effect=rpc), \
             patch.object(sync,'_http_json',return_value=(200,0)) as send:
            self.assertTrue(self.api.ventas_remotas('solicitar')['ok'])
            panel._source(db.DB_NAME,'auto')
            send.assert_not_called()
            self.assertTrue(self.api.ventas_remotas('solicitar_panel')['ok'])
            send.assert_not_called()
            with self.assertRaises(ValueError):
                panel._source(db.DB_NAME,'auto')
            self.assertFalse(panel._source(db.DB_NAME,'estado')['ultimo_resumen'])
            send.side_effect=lambda url,method,headers,payload,timeout:(200,payload['revision'])
            panel._source(db.DB_NAME,'auto')
            self.assertTrue(panel._source(db.DB_NAME,'estado')['ultimo_resumen'])
            self.assertEqual(send.call_args.args[3]['resumen']['empresa'],'Caja de prueba')
            self.assertNotIn('writer',send.call_args.args[3]['resumen'])
