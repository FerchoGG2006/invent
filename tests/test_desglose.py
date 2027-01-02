import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
from api_bridge import RondaAPI
from utils import pdf, tickets


class Desglose(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_NAME", str(Path(self.tmp) / "test.db")))
        connect = sqlite3.connect

        def temporal(*args, **kwargs):
            conn = connect(*args, **kwargs)
            self.addCleanup(conn.close)
            return conn

        self.enterContext(patch.object(sqlite3, "connect", temporal))
        db.init_db()
        db.abrir_turno_caja(1, 0)
        self.api = RondaAPI.__new__(RondaAPI)
        self.api._current_user = (1, "Admin", "admin", "Administrador")
        self.api._cfg = lambda: {"nombre_empresa": "Prueba"}

    def test_turno_y_dia_son_distintos(self):
        for i in range(1, 10):
            db.insertar_producto(str(i), f"Bebida {i}", "Bar", 10, 100, 10, 1, "")
        with sqlite3.connect(db.DB_NAME) as conn:
            rows = [(i, 1, 100, "2026-12-31", 1, 0) for i in range(1, 9)]
            rows += [(1, 2, 200, "2026-12-30", 1, 0),
                     (2, 3, 300, "2026-12-31", 1, 1),
                     (9, 1, 100, "2026-12-31", 2, 0)]
            conn.executemany("""INSERT INTO ventas
                (producto_id,cantidad,total,fecha,turno_id,es_cortesia,precio_unitario,precio_costo_unitario)
                VALUES(?,?,?,?,?,?,100,10)""", rows)
        db.cerrar_turno_caja_mejorado(1, 1000)
        resumen = db.obtener_resumen_turno(1)
        productos = resumen["productos_turno"]
        self.assertEqual(len(productos), 8)
        self.assertEqual(sum(r[4] for r in productos), resumen["total_ventas"])
        self.assertEqual(sum(r[2] for r in productos), 10)
        texto = self.api.get_turno_report_text(1)["texto"]
        self.assertIn("Bebida 8", texto)
        self.assertNotIn("Bebida 9", texto)
        self.assertIn("Cortesia: 3 uds", texto)
        self.assertIn("$1,000", texto)
        dia = self.api.get_desglose_productos("Fecha específica", "2026-12-31")["texto"]
        self.assertIn("Bebida 9", dia)
        self.assertIn("$900", dia)
        self.assertFalse(self.api.get_desglose_productos("Fecha específica", "")["ok"])

    def test_pdf_extenso(self):
        nombres = [(f"Referencia muy larga con ñ y presentación especial {i}", str(i), 1, 0, 10)
                   for i in range(75)]
        lineas = tickets.desglose_productos(nombres)
        self.assertTrue(all(len(l) <= 32 for l in lineas))
        self.assertIn("74 [74]", " ".join(lineas))
        ruta = Path(self.tmp) / "reporte.pdf"
        pdf.generar_pdf_ticket(lineas, ruta)
        self.assertGreater(ruta.read_bytes().count(b"/Type /Page"), 2)

    def test_sin_ventas(self):
        self.assertIn("Sin ventas", self.api.get_corte_hoy_text()["texto"])
