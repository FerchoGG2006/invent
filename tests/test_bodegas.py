import sqlite3
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import database as db
from api_bridge import RondaAPI


class Bodegas(unittest.TestCase):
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

    def op(self, accion, **kw):
        datos = dict(producto_id=1, bodega_id=1, cantidad=3)
        db.operar_bodega(accion, {**datos, **kw}, 1)

    def saldos(self):
        stock = db.resumen_bodegas()['stock']
        self.assertEqual(sum(r['cantidad'] for r in stock), db.obtener_producto_por_id(1)[6])
        return {(r['bodega_id'],r['lote']): r['cantidad'] for r in stock if r['cantidad']}

    def venta(self, n, pid=1):
        return db.procesar_venta_carrito([dict(id=pid, cantidad=n, precio=200, nombre='Agua')], 'Efectivo')

    def test_traslado(self):
        self.op('crear', nombre='Barra')
        self.op('trasladar', destino=2)
        self.assertEqual(self.saldos(), {(1,''):7,(2,''):3})
        for destino in (1,2,4):
            with self.assertRaises(ValueError):
                self.op('trasladar', destino=destino, cantidad=8)
        self.assertFalse(self.venta(8)[0])
        self.op('activar', bodega_id=2)
        self.assertEqual(self.api.get_pos_catalog()['productos'][0]['stock'],3)
        self.assertTrue(self.venta(2)[0])
        self.op('activar', bodega_id=1)
        self.assertTrue(db.anular_venta(1)[0])
        self.assertEqual(self.saldos(), {(1,''):7,(2,''):3})
        self.op('trasladar', bodega_id=2, destino=1)
        self.assertEqual(self.saldos(), {(1,''):10})

    def test_fefo(self):
        self.op('asignar', nuevo_lote='B', nueva_fecha=(date.today()+timedelta(days=1)).isoformat())
        self.op('asignar', nuevo_lote='A', nueva_fecha=self.hoy)
        self.op('asignar', nuevo_lote='X', nueva_fecha='2000-01-01')
        self.assertEqual(db.obtener_stock_disponible_producto(1),7)
        self.assertFalse(self.venta(8)[0])
        self.assertTrue(self.venta(5)[0])
        self.assertEqual(self.saldos(), {(1,''):1,(1,'B'):1,(1,'X'):3})
        self.assertTrue(db.devolucion_parcial(1, 2)[0])
        self.assertEqual(self.saldos(), {(1,''):1,(1,'B'):3,(1,'X'):3})
        self.assertTrue(db.anular_venta(1)[0])
        self.assertEqual(self.saldos()[(1,'A')],3)
        self.op('merma', lote='X', vence='2000-01-01', motivo='Vencido')
        self.assertEqual(db.resumen_financiero()['mermas'], 150)
        self.assertEqual(db.obtener_stock_disponible_producto(1),7)

    def test_conteo(self):
        self.op('asignar', nuevo_lote='B')
        self.op('conteo', lote='B', esperado=3, cantidad=8, motivo='Revisión')
        with self.assertRaises(ValueError):
            self.op('conteo', lote='B', esperado=3, cantidad=1, motivo='Saldo viejo')
        self.assertFalse(db.modificar_stock(1,-8)[0])
        self.assertEqual(self.saldos(), {(1,''):7,(1,'B'):8})
        self.op('conteo', lote='B', esperado=8, cantidad=0, motivo='Corrección')
        self.assertEqual(self.saldos(), {(1,''):7})

    def test_combo(self):
        self.op('asignar', nuevo_lote='A', cantidad=6)
        db.crear_combo('Doble',350,[dict(producto_id=1,cantidad=2)])
        self.assertEqual(db.obtener_stock_disponible_producto(2),5)
        ok,msg,_ = self.venta(2,2)
        self.assertTrue(ok,msg)
        self.assertEqual(self.saldos(),{(1,''):4,(1,'A'):2})
        self.assertTrue(db.devolucion_parcial(1,1)[0])
        self.assertTrue(db.anular_venta(1)[0])
        self.assertEqual(self.saldos(),{(1,''):4,(1,'A'):6})

    def test_compra_y_orden(self):
        self.op('crear', nombre='Barra')
        compra = dict(self.datos, bodega_id=2, lotes=[dict(lote='A', vence=self.hoy)])
        self.assertTrue(self.api.register_compra(compra)['ok'])
        oc = db.crear_documento(dict(self.datos,tipo='OC'),1)
        compra.update(orden_id=oc, forma='Crédito')
        self.assertFalse(self.api.register_compra(dict(compra,lotes=[dict(lote='A',vence='2000-01-01')]))['ok'])
        self.assertEqual(db.resumen_financiero()['pagar'],0)
        self.assertTrue(self.api.register_compra(compra)['ok'])
        self.assertEqual(db.resumen_financiero()['pagar'],300)
        db.init_db()
        self.op('trasladar', bodega_id=2, destino=1, lote='A', vence=self.hoy)
        self.assertEqual(self.saldos(),{(1,''):10,(1,'A'):3,(2,'A'):3})
        self.assertEqual(len(db.resumen_bodegas()['historial']),3)

    def test_permisos(self):
        self.api._current_user = (2,'Juan','j','Cajero')
        self.assertFalse(self.api.bodegas('listar')['ok'])
        self.assertFalse(self.api.bodegas('crear',dict(nombre='No'))['ok'])
        self.assertEqual(db.catalogo_bodegas()[0]['nombre'],'Principal')
