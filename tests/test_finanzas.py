import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import database as db
from api_bridge import RondaAPI


class Finanzas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ruta = patch.object(db, 'DB_NAME', str(Path(tmp.name) / 'test.db'))
        # Mantener las conexiones heredadas hasta cerrarlas antes de borrar el archivo en Windows.
        conectar = sqlite3.connect
        def temporal(*args, **kwargs):
            conn = conectar(*args, **kwargs)
            self.addCleanup(conn.close)
            return conn
        self.enterContext(patch.object(sqlite3, 'connect', temporal))
        ruta.start()
        self.addCleanup(ruta.stop)
        db.init_db()
        self.hoy = date.today().isoformat()

    def guardar(self, **kwargs):
        datos = dict(tipo='Gasto', fecha=self.hoy, concepto='Luz', monto=100,
                     origen='Externo', categoria='Servicios')
        db.registrar_finanza({**datos, **kwargs}, 1)

    def test_rentabilidad(self):
        db.insertar_producto('X', 'Agua', 'Bebidas', 50, 200, 20, 1, '')
        carrito = [dict(id=1, precio=200, cantidad=2)]
        ok, msg, _ = db.procesar_venta_carrito(carrito, 'Fiado', descuento=20,
                     propina=15, impuestos_total=30, valor_domicilio=10, cliente_nombre='Ana')
        self.assertTrue(ok, msg)
        self.assertTrue(db.procesar_venta_carrito(carrito,'Efectivo',es_cortesia=1)[0])
        self.assertTrue(db.registrar_merma(1, 1, 'Rotura')[0])
        with sqlite3.connect(db.DB_NAME) as conn:
            conn.execute('UPDATE productos SET precio_costo=999')
        self.guardar(monto=30)
        r = db.resumen_financiero()
        self.assertEqual((r['ventas'],r['costo'],r['mermas'],r['utilidad']), (350,200,50,70))
        self.assertEqual(r['margen'], 20)
        self.assertEqual(r['cobrar'], 405)

    def test_credito(self):
        self.guardar(origen='Crédito', vencimiento=self.hoy)
        self.guardar(tipo='Deuda', origen='Crédito', vencimiento=self.hoy, monto=500)
        self.guardar(tipo='Pago', deuda_id=1, monto=40)
        with self.assertRaises(ValueError):
            self.guardar(tipo='Pago', deuda_id=1, monto=61)
        self.assertEqual(db.resumen_financiero()['pagar'], 560)
        self.guardar(tipo='Pago', deuda_id=1, monto=60)
        r = db.resumen_financiero()
        self.assertEqual((r['pagar'],r['gastos'],r['utilidad']), (500,100,-100))
        anterior = db.resumen_financiero('2000-01-01','2000-01-01')
        self.assertEqual((anterior['gastos'], anterior['pagar']), (0,500))

    def test_turno(self):
        with self.assertRaises(ValueError):
            self.guardar(origen='Caja')
        db.abrir_turno_caja(1,1000)
        self.guardar(origen='Caja')
        db.registrar_movimiento_caja(1,'Egreso',20,'Taxi')
        e = db.resumen_financiero()['egresos'][0]
        self.guardar(origen='Egreso',movimiento_id=e['id'])
        with self.assertRaises(ValueError):
            self.guardar(origen='Egreso',movimiento_id=e['id'])
        self.assertEqual(db.obtener_resumen_turno(1)['esperado_efectivo'],880)
        self.assertEqual(db.resumen_financiero()['gastos'],120)

    def test_validacion(self):
        db.init_db()
        for n in (-1, 0, 'nan', 'inf', 0.001):
            with self.assertRaises(ValueError):
                self.guardar(monto=n)
        with self.assertRaises(ValueError):
            db.resumen_financiero('2025-01-02','2025-01-01')
        self.assertIsNone(db.resumen_financiero()['margen'])

    def test_permisos(self):
        api = RondaAPI.__new__(RondaAPI)
        api._current_user = (1,'A','a','Cajero')
        self.assertFalse(api.get_finanzas()['ok'])
        self.assertFalse(api.registrar_finanza({})['ok'])
        api._current_user = (1,'A','a','Administrador')
        self.assertTrue(api.get_finanzas()['ok'])


    def test_devoluciones_fiado(self):
        db.insertar_producto('X', 'Agua', 'Bebidas', 50, 200, 20, 1, '')
        carrito = [dict(id=1, precio=200, cantidad=2), dict(id=1, precio=200, cantidad=1)]
        ok, msg, info = db.procesar_venta_carrito(carrito, 'Fiado', descuento=60,
                        propina=30, impuestos_total=30, cliente_nombre='Ana')
        self.assertTrue(ok, msg)
        a,b = info['venta_ids']
        self.assertTrue(db.devolucion_parcial(a, 1)[0])
        r = db.resumen_financiero()
        self.assertEqual((r['cobrar'],r['ventas'],r['utilidad']), (380,340,240))
        self.assertTrue(db.anular_venta(a)[0])
        self.assertEqual(db.resumen_financiero()['cobrar'],190)
        self.assertTrue(db.anular_venta(b)[0])
        self.assertEqual(db.resumen_financiero()['cobrar'],0)

    def test_fiado_con_abonos(self):
        db.insertar_producto('X', 'Agua', 'Bebidas', 50, 200, 20, 1, '')
        ok, msg, info = db.procesar_venta_carrito([dict(id=1,precio=200,cantidad=1)],
                                                 'Fiado', cliente_nombre='Ana')
        self.assertTrue(ok, msg)
        db.registrar_abono_cuenta(1, 70)
        self.assertFalse(db.anular_venta(info['venta_ids'][0])[0])
        r = db.resumen_financiero()
        self.assertEqual((r['cobrar'],r['ventas']), (130,200))

    def test_migracion_mermas(self):
        db.insertar_producto('A', 'Agua', 'Bebidas', 20, 100, 10, 1, '')
        with sqlite3.connect(db.DB_NAME) as conn:
            conn.execute("DROP TABLE finanzas")
            conn.execute("ALTER TABLE mermas DROP COLUMN costo_unitario")
            conn.execute("INSERT INTO mermas(producto_id,cantidad,motivo) VALUES (1,2,'Rotura')")
        db.init_db()
        self.guardar()
        db.init_db()
        r = db.resumen_financiero()
        self.assertEqual((r['mermas'], r['estimadas'], r['utilidad']), (40, 1, -140))
