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
