import sqlite3
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import database as db
from api_bridge import RondaAPI


class Documentos(unittest.TestCase):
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

    def doc(self, tipo):
        res = self.api.documentos('crear', dict(self.datos, tipo=tipo))
        self.assertTrue(res['ok'], res)
        return res['id']

    def test_orden(self):
        oc = self.doc('OC')
        self.assertEqual(db.obtener_stock_disponible_producto(1), 10)
        datos = dict(orden_id=oc, forma='Crédito', anticipo=70, vencimiento=self.hoy)
        self.assertFalse(self.api.register_compra(dict(datos, anticipo=300))['ok'])
        self.assertEqual(db.obtener_historial_compras(), [])
        self.assertTrue(self.api.register_compra(datos)['ok'])
        self.assertFalse(self.api.register_compra(datos)['ok'])
        self.assertEqual(db.obtener_stock_disponible_producto(1), 13)
        self.assertEqual(db.resumen_financiero()['pagar'], 230)
        self.assertFalse(db.eliminar_proveedor(1)[0])
        self.assertEqual(db.resumen_financiero()['gastos'], 0)
        db.registrar_finanza(dict(tipo='Pago', deuda_id=1, fecha=self.hoy, monto=50, origen='Externo'), 1)
        self.assertEqual(self.api.get_proveedores()['compras'][0]['saldo'], 180)
        self.assertEqual(db.documentos_comerciales()[0]['estado'], 'Recibida')
        self.assertFalse(self.api.documentos('cancelar', dict(id=oc))['ok'])

    def test_directa(self):
        self.assertTrue(self.api.register_compra(self.datos)['ok'])
        self.assertEqual(db.resumen_financiero()['pagar'], 0)
        self.datos['items'][0]['precio_unitario'] = 1000 / 3
        self.assertTrue(self.api.register_compra(dict(self.datos, forma='Crédito'))['ok'])
        self.assertEqual(db.resumen_financiero()['pagar'], 1000)
        self.assertEqual(db.obtener_stock_disponible_producto(1), 16)
        db.init_db()
        self.assertEqual(db.resumen_financiero()['pagar'], 1000)

    def test_cotizacion(self):
        cot = self.doc('COT')
        self.assertEqual(db.resumen_financiero()['ventas'], 0)
        self.assertEqual(db.obtener_stock_disponible_producto(1), 10)
        datos = dict(cotizacion_id=cot, cliente_nombre='Sol & Mar', imprimir=False,
                     items=[dict(id=1, cantidad=3, precio=100, nombre='Agua')])
        self.assertFalse(self.api.checkout(dict(datos, descuento=30))['ok'])
        r = self.api.checkout(datos)
        self.assertTrue(r['ok'], r)
        self.assertFalse(self.api.checkout(datos)['ok'])
        self.assertEqual(db.resumen_financiero()['ventas'], 300)
        self.assertEqual(db.obtener_stock_disponible_producto(1), 7)
        self.assertEqual(db.documentos_comerciales()[0]['ticket_grupo'], r['ticket_grupo'])

    def test_vencida_y_sin_stock(self):
        self.datos['items'][0]['cantidad'] = 20
        cot = self.doc('COT')
        items = [dict(id=1, cantidad=20, precio=100)]
        self.assertFalse(db.procesar_venta_carrito(items,'Efectivo',cliente_nombre='Sol & Mar',cotizacion_id=cot)[0])
        self.assertEqual(db.documentos_comerciales()[0]['estado'], 'Pendiente')
        with sqlite3.connect(db.DB_NAME) as conn:
            conn.execute("UPDATE documentos SET vencimiento='2000-01-01'")
        self.assertEqual(db.documentos_comerciales()[0]['estado'], 'Vencida')
        self.assertIn('venció', db.procesar_venta_carrito(items,'Efectivo',cliente_nombre='Sol & Mar',cotizacion_id=cot)[1])

    def test_cancelacion_permisos(self):
        oc = self.doc('OC')
        self.assertTrue(self.api.documentos('cancelar', dict(id=oc))['ok'])
        self.assertFalse(self.api.register_compra(dict(orden_id=oc))['ok'])
        self.api._current_user = (2, 'Juan', 'j', 'Cajero')
        self.assertFalse(self.api.documentos('listar')['ok'])
        self.assertFalse(self.api.register_compra(self.datos)['ok'])

    def test_pdf(self):
        for tipo in ['COT', 'OC']:
            doc = self.doc(tipo)
            ruta = self.dir / (tipo + '.pdf')
            with patch.object(self.api, '_save_dialog', return_value=str(ruta)):
                self.assertTrue(self.api.documentos('pdf', dict(id=doc))['ok'])
            self.assertTrue(ruta.read_bytes().startswith(b'%PDF'))
