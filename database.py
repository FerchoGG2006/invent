import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal, InvalidOperation
import os
import sys
import hashlib
import csv
import uuid
import re
import json
import shutil
import unicodedata

METODOS_PAGO = [
    "Efectivo",
    "Nequi",
    "Daviplata",
    "Transferencia",
    "Datáfono",
    "Mixto",
    "Fiado",
]

METODOS_PAGO_INDIVIDUALES = [
    "Efectivo",
    "Nequi",
    "Daviplata",
    "Transferencia",
    "Datáfono",
]


def obtener_ruta_db():
    if getattr(sys, 'frozen', False):
        # Ejecutable compilado por PyInstaller - Guardar en AppData
        appdata = os.environ.get('APPDATA')
        if appdata:
            legacy_dir = os.path.join(appdata, "InventarioPOS")
            ronda_dir = os.path.join(appdata, "Ronda")
            base_dir = legacy_dir if (os.path.exists(legacy_dir) and not os.path.exists(ronda_dir)) else ronda_dir
        else:
            base_dir = os.path.dirname(sys.executable)
    else:
        # Script de Python estándar
        base_dir = os.path.dirname(os.path.abspath(__file__))

    os.makedirs(base_dir, exist_ok=True)
    nueva_ruta = os.path.join(base_dir, "ronda.db")
    for legacy_name in ("inventario_pos.db", "inventario_barberia.db"):
        legacy_ruta = os.path.join(base_dir, legacy_name)
        if os.path.exists(legacy_ruta) and not os.path.exists(nueva_ruta):
            return legacy_ruta
    return nueva_ruta


DB_NAME = obtener_ruta_db()


def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")

        # --- TABLAS FASE 1 (EXISTENTES) ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS productos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT UNIQUE,
                nombre TEXT NOT NULL,
                categoria TEXT,
                precio_costo REAL NOT NULL,
                precio_venta REAL NOT NULL,
                stock INTEGER NOT NULL DEFAULT 0,
                stock_minimo INTEGER DEFAULT 3,
                imagen_ruta TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                producto_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL,
                precio_unitario REAL NOT NULL,
                precio_costo_unitario REAL NOT NULL,
                total REAL NOT NULL,
                metodo_pago TEXT NOT NULL DEFAULT 'Efectivo',
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                cliente_nombre TEXT,
                cliente_identificacion TEXT,
                impuestos REAL DEFAULT 0.0,
                codigo_fiscal TEXT,
                fiscal_qr_url TEXT,
                FOREIGN KEY (producto_id) REFERENCES productos(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                nombre_empresa TEXT NOT NULL,
                propietario TEXT,
                telefono TEXT,
                direccion TEXT,
                mensaje_ticket TEXT DEFAULT '¡Gracias por su compra!',
                impresora_ticket TEXT,
                pais_operacion TEXT DEFAULT 'Colombia',
                supabase_url TEXT,
                supabase_key TEXT,
                tema TEXT DEFAULT 'System'
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT,
                usuario TEXT UNIQUE NOT NULL,
                clave TEXT NOT NULL,
                rol TEXT NOT NULL DEFAULT 'Administrador'
            )
        """)

        # --- TABLAS FASE 2: VENTAS MEJORADAS ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ventas_pagos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venta_id INTEGER NOT NULL,
                metodo_pago TEXT NOT NULL,
                monto REAL NOT NULL,
                FOREIGN KEY (venta_id) REFERENCES ventas(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notas_producto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venta_id INTEGER NOT NULL,
                nota_texto TEXT NOT NULL,
                FOREIGN KEY (venta_id) REFERENCES ventas(id) ON DELETE CASCADE
            )
        """)

        # --- TABLAS FASE 3: INVENTARIO Y PROVEEDORES ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS categorias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE NOT NULL,
                descripcion TEXT,
                color_hex TEXT DEFAULT '#4F46E5',
                orden INTEGER DEFAULT 0
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS proveedores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                contacto TEXT,
                telefono TEXT,
                email TEXT,
                direccion TEXT,
                notas TEXT,
                fecha_registro TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS compras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                proveedor_id INTEGER,
                usuario_id INTEGER,
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                total REAL NOT NULL DEFAULT 0.0,
                notas TEXT,
                FOREIGN KEY (proveedor_id) REFERENCES proveedores(id),
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS compras_detalle (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                compra_id INTEGER NOT NULL,
                producto_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL,
                precio_unitario REAL NOT NULL,
                total REAL NOT NULL,
                FOREIGN KEY (compra_id) REFERENCES compras(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES productos(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mermas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                producto_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL,
                motivo TEXT NOT NULL,
                usuario_id INTEGER,
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (producto_id) REFERENCES productos(id),
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS movimientos_inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                producto_id INTEGER NOT NULL,
                tipo TEXT NOT NULL, -- 'Entrada', 'Salida'
                cantidad INTEGER NOT NULL,
                motivo TEXT NOT NULL,
                stock_anterior INTEGER NOT NULL,
                stock_nuevo INTEGER NOT NULL,
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                usuario_id INTEGER,
                FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
            )
        """)

        # --- TABLAS FASE 4: CAJA ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cajas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                ubicacion TEXT,
                activa INTEGER DEFAULT 1
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS turnos_caja (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                caja_id INTEGER NOT NULL,
                usuario_id INTEGER NOT NULL,
                fecha_apertura TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                fecha_cierre TIMESTAMP,
                monto_apertura REAL NOT NULL DEFAULT 0.0,
                monto_cierre_esperado REAL,
                monto_cierre_real REAL,
                diferencia REAL,
                estado TEXT DEFAULT 'Abierto',
                FOREIGN KEY (caja_id) REFERENCES cajas(id),
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS movimientos_caja (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turno_id INTEGER NOT NULL,
                tipo TEXT NOT NULL, -- 'Ingreso', 'Egreso'
                monto REAL NOT NULL,
                descripcion TEXT,
                metodo_pago TEXT DEFAULT 'Efectivo',
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (turno_id) REFERENCES turnos_caja(id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS finanzas (
                id INTEGER PRIMARY KEY,
                tipo TEXT NOT NULL CHECK(tipo IN ('Gasto','Deuda','Pago')),
                fecha TEXT NOT NULL,
                concepto TEXT NOT NULL,
                categoria TEXT NOT NULL,
                monto REAL NOT NULL CHECK(monto > 0),
                origen TEXT NOT NULL,
                vencimiento TEXT,
                deuda_id INTEGER REFERENCES finanzas(id),
                movimiento_id INTEGER UNIQUE REFERENCES movimientos_caja(id),
                usuario_id INTEGER NOT NULL
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS fin_fecha ON finanzas(fecha)")
        cursor.execute("CREATE INDEX IF NOT EXISTS fin_deuda ON finanzas(deuda_id)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS documentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL CHECK(tipo IN ('OC','COT')),
                tercero TEXT NOT NULL, proveedor_id INTEGER,
                fecha TEXT NOT NULL, vencimiento TEXT NOT NULL, notas TEXT NOT NULL,
                lineas TEXT NOT NULL, total REAL NOT NULL, usuario_id INTEGER NOT NULL,
                estado TEXT NOT NULL DEFAULT 'Pendiente',
                ticket_grupo TEXT UNIQUE, compra_id INTEGER UNIQUE REFERENCES compras(id)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS condiciones_compra (
                compra_id INTEGER PRIMARY KEY REFERENCES compras(id),
                forma TEXT NOT NULL, anticipo REAL NOT NULL,
                deuda_id INTEGER UNIQUE REFERENCES finanzas(id)
            )
        """)
        if 'costo_unitario' not in {r[1] for r in cursor.execute("PRAGMA table_info(mermas)")}:
            cursor.execute("ALTER TABLE mermas ADD COLUMN costo_unitario REAL")

        # --- TABLAS FASE 5: CLIENTES RECURRENTES ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                identificacion TEXT,
                telefono TEXT,
                email TEXT,
                direccion TEXT,
                notas TEXT,
                fecha_registro TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # --- TABLAS FASE 6: CITAS (LEGACY) ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS citas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_nombre TEXT NOT NULL,
                cliente_telefono TEXT,
                fecha_cita TIMESTAMP NOT NULL,
                barbero TEXT,
                servicio TEXT,
                estado TEXT DEFAULT 'Pendiente',
                fecha_registro TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # --- TABLAS FASE 7: FIADOS Y COMBOS ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cuentas_cobrar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_nombre TEXT NOT NULL,
                venta_id INTEGER,
                monto_total REAL NOT NULL,
                saldo_pendiente REAL NOT NULL,
                estado TEXT DEFAULT 'Pendiente',
                cliente_telefono TEXT DEFAULT '',
                notas TEXT DEFAULT '',
                fecha_registro TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (venta_id) REFERENCES ventas(id) ON DELETE SET NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS abonos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cuenta_id INTEGER NOT NULL,
                monto REAL NOT NULL,
                metodo_pago TEXT NOT NULL,
                fecha TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (cuenta_id) REFERENCES cuentas_cobrar(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS combos_detalle (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                combo_id INTEGER NOT NULL,
                producto_id INTEGER NOT NULL,
                cantidad INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (combo_id) REFERENCES productos(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES productos(id)
            )
        """)

        # --- TABLAS FASE 8: MESAS, BARRA Y DOMICILIOS (ESTANCO / RESTO-BAR) ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mesas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                tipo TEXT NOT NULL DEFAULT 'Mesa', -- 'Mesa', 'Barra', 'Domicilio'
                estado TEXT NOT NULL DEFAULT 'Libre', -- 'Libre', 'Ocupada'
                cliente_nombre TEXT DEFAULT '',
                cliente_telefono TEXT DEFAULT '',
                direccion TEXT DEFAULT '',
                domiciliario TEXT DEFAULT '',
                costo_domicilio REAL DEFAULT 0.0,
                mesero TEXT DEFAULT '',
                fecha_apertura TIMESTAMP,
                notas TEXT DEFAULT ''
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mesa_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mesa_id INTEGER NOT NULL,
                producto_id INTEGER NOT NULL,
                codigo TEXT DEFAULT '',
                nombre TEXT NOT NULL,
                precio REAL NOT NULL,
                cantidad INTEGER NOT NULL DEFAULT 1,
                nota TEXT DEFAULT '',
                impreso_comanda INTEGER DEFAULT 0,
                fecha_agregado TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (mesa_id) REFERENCES mesas(id) ON DELETE CASCADE,
                FOREIGN KEY (producto_id) REFERENCES productos(id)
            )
        """)

        # --- TABLA DE METADATOS DEL SISTEMA (LICENCIAS, ACTIVACIÓN Y PANEL MAESTRO) ---
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sistema_meta (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL DEFAULT ''
            )
        """)

        # --- MIGRACIONES (ALTER TABLE PARA TABLAS EXISTENTES) ---
        columnas_config = [
            ("impresora_ticket", "TEXT"),
            ("pais_operacion", "TEXT DEFAULT 'Colombia'"),
            ("supabase_url", "TEXT"),
            ("supabase_key", "TEXT"),
            ("tema", "TEXT DEFAULT 'System'"),
            ("whatsapp_dueno", "TEXT DEFAULT ''"),
            ("propina_porcentaje", "REAL DEFAULT 10.0"),
            ("tipo_negocio", "TEXT DEFAULT 'Estanco / Resto-bar'"),
        ]
        for col_name, col_type in columnas_config:
            try:
                cursor.execute(f"ALTER TABLE configuracion ADD COLUMN {col_name} {col_type};")
            except sqlite3.OperationalError:
                pass

        columnas_productos = [
            ("imagen_ruta", "TEXT"),
            ("es_combo", "INTEGER DEFAULT 0"),
            ("proveedor_id", "INTEGER"),
            ("unidad_medida", "TEXT DEFAULT 'Unidad'"),
            ("margen_utilidad", "REAL DEFAULT 0.0"),
        ]
        for col_name, col_type in columnas_productos:
            try:
                cursor.execute(f"ALTER TABLE productos ADD COLUMN {col_name} {col_type};")
            except sqlite3.OperationalError:
                pass

        columnas_ventas = [
            ("cliente_nombre", "TEXT"),
            ("cliente_identificacion", "TEXT"),
            ("impuestos", "REAL DEFAULT 0.0"),
            ("codigo_fiscal", "TEXT"),
            ("fiscal_qr_url", "TEXT"),
            ("descuento", "REAL DEFAULT 0.0"),
            ("propina", "REAL DEFAULT 0.0"),
            ("es_cortesia", "INTEGER DEFAULT 0"),
            ("autorizado_por", "TEXT"),
            ("sincronizado", "INTEGER DEFAULT 0"),
            ("turno_id", "INTEGER"),
            ("mesa_nombre", "TEXT DEFAULT ''"),
            ("tipo_servicio", "TEXT DEFAULT 'Mostrador'"),
            ("domiciliario", "TEXT DEFAULT ''"),
            ("valor_domicilio", "REAL DEFAULT 0.0"),
            ("monto_recibido", "REAL DEFAULT 0.0"),
            ("cambio", "REAL DEFAULT 0.0"),
            ("ticket_grupo", "TEXT DEFAULT ''"),
            ("usuario_id", "INTEGER"),
        ]
        for col_name, col_type in columnas_ventas:
            try:
                cursor.execute(f"ALTER TABLE ventas ADD COLUMN {col_name} {col_type};")
            except sqlite3.OperationalError:
                pass

        for col_name, col_type in [("permisos", "TEXT"), ("nombre", "TEXT")]:
            try:
                cursor.execute(f"ALTER TABLE usuarios ADD COLUMN {col_name} {col_type};")
            except sqlite3.OperationalError:
                pass

        try:
            cursor.execute("ALTER TABLE movimientos_caja ADD COLUMN metodo_pago TEXT DEFAULT 'Efectivo';")
        except sqlite3.OperationalError:
            pass

        for col_name, col_type in [("cliente_telefono", "TEXT DEFAULT ''"), ("notas", "TEXT DEFAULT ''")]:
            try:
                cursor.execute(f"ALTER TABLE cuentas_cobrar ADD COLUMN {col_name} {col_type};")
            except sqlite3.OperationalError:
                pass

        # Migraciones de una sola vez
        try:
            cursor.execute("ALTER TABLE configuracion ADD COLUMN resync_ventas_114 INTEGER DEFAULT 0;")
            cursor.execute("UPDATE ventas SET sincronizado = 0;")
            cursor.execute("UPDATE configuracion SET resync_ventas_114 = 1 WHERE id = 1;")
        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute("ALTER TABLE configuracion ADD COLUMN resync_kardex_118 INTEGER DEFAULT 0;")
            cursor.execute("""
                INSERT INTO movimientos_inventario (producto_id, tipo, cantidad, motivo, stock_anterior, stock_nuevo)
                SELECT id, 'Entrada', stock, 'Inventario Inicial (Migración)', 0, stock
                FROM productos;
            """)
            cursor.execute("UPDATE configuracion SET resync_kardex_118 = 1 WHERE id = 1;")
        except sqlite3.OperationalError:
            pass

        # Asegurar caja principal por defecto
        cursor.execute("INSERT OR IGNORE INTO cajas (id, nombre, ubicacion) VALUES (1, 'Caja Principal', 'Mostrador')")

        # Sembrar mesas y puestos de barra por defecto solo si la tabla está vacía
        cursor.execute("SELECT COUNT(*) FROM mesas")
        if cursor.fetchone()[0] == 0:
            mesas_default = [(f"Mesa {i}", "Mesa") for i in range(1, 9)] + [(f"Barra {i}", "Barra") for i in range(1, 4)]
            cursor.executemany("INSERT OR IGNORE INTO mesas (nombre, tipo) VALUES (?, ?)", mesas_default)

        _init_bodegas(cursor)
        conn.commit()


def reiniciar_base_datos():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("DROP VIEW IF EXISTS stock_ubicado")
        tablas_limpiar = [
            "salidas_lote", "trazas_stock", "ubicaciones", "bodegas",
            "documentos",
            "condiciones_compra",
            "finanzas",
            "mesa_items",
            "mesas",
            "ventas_pagos",
            "notas_producto",
            "abonos",
            "cuentas_cobrar",
            "combos_detalle",
            "compras_detalle",
            "compras",
            "mermas",
            "movimientos_inventario",
            "movimientos_caja",
            "turnos_caja",
            "ventas",
            "productos",
            "categorias",
            "proveedores",
            "clientes",
        ]
        for tabla in tablas_limpiar:
            cursor.execute(f"DROP TABLE IF EXISTS {tabla};")
        conn.commit()
    init_db()


# ==========================================
# PRODUCTOS, COMBOS Y CATEGORÍAS
# ==========================================

def obtener_productos(filtro="", categoria=None):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        condiciones = []
        params = []
        if filtro:
            condiciones.append("(codigo LIKE ? OR nombre LIKE ? OR COALESCE(categoria, '') LIKE ?)")
            q = f"%{filtro}%"
            params.extend([q, q, q])
        if categoria and categoria != "Todas":
            condiciones.append("categoria = ?")
            params.append(categoria)

        where_sql = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        cursor.execute(f"""
            SELECT id, codigo, nombre, categoria, precio_costo, precio_venta,
                   stock, stock_minimo, margen_utilidad, unidad_medida, COALESCE(es_combo, 0),
                   COALESCE(imagen_ruta, '')
            FROM productos
            {where_sql}
            ORDER BY nombre
        """, params)
        return cursor.fetchall()


def obtener_productos_rapidos(categoria=None, limite=30):
    """Devuelve productos ordenados por volumen de ventas (ideal para botonera rápida del POS)."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        params = []
        where_sql = ""
        if categoria and categoria not in ("Todas", "⭐ Populares", "Populares"):
            where_sql = "WHERE p.categoria = ?"
            params.append(categoria)

        params.append(limite)
        cursor.execute(f"""
            SELECT p.id, p.codigo, p.nombre, COALESCE(p.categoria, ''), p.precio_venta,
                   p.stock, COALESCE(p.es_combo, 0), COALESCE(SUM(v.cantidad), 0) AS vendidos,
                   COALESCE(p.imagen_ruta, ''), COALESCE(p.unidad_medida, ''), COALESCE(p.stock_minimo, 5)
            FROM productos p
            LEFT JOIN ventas v ON v.producto_id = p.id
            {where_sql}
            GROUP BY p.id
            ORDER BY vendidos DESC, p.nombre ASC
            LIMIT ?
        """, params)
        return cursor.fetchall()


def insertar_producto(codigo, nombre, categoria, costo, venta, stock, min_stock, img_ruta, unidad_medida="Unidad", proveedor_id=None, usuario_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            margen = ((venta - costo) / costo * 100) if costo > 0 else 0
            cursor.execute("""
                INSERT INTO productos (codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, imagen_ruta, unidad_medida, proveedor_id, margen_utilidad, es_combo)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """, (codigo, nombre, categoria, costo, venta, stock, min_stock, img_ruta, unidad_medida, proveedor_id, margen))

            p_id = cursor.lastrowid
            registrar_movimiento_inventario(cursor, p_id, 'Entrada', stock, 'Inventario Inicial', 0, stock, usuario_id)

            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def obtener_producto_por_id(producto_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, codigo, nombre, categoria, precio_costo, precio_venta,
                   stock, stock_minimo, imagen_ruta, unidad_medida, proveedor_id, margen_utilidad, COALESCE(es_combo, 0)
            FROM productos WHERE id = ?
        """, (producto_id,))
        return cursor.fetchone()


def actualizar_producto_completo(p_id, codigo, nombre, categoria, costo, venta, stock, min_stock, img_ruta, unidad_medida="Unidad", proveedor_id=None, usuario_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT stock FROM productos WHERE id = ?", (p_id,))
            res = cursor.fetchone()
            stock_anterior = res[0] if res else 0

            margen = ((venta - costo) / costo * 100) if costo > 0 else 0
            if img_ruta is not None:
                cursor.execute("""
                    UPDATE productos
                    SET codigo=?, nombre=?, categoria=?, precio_costo=?, precio_venta=?,
                        stock=?, stock_minimo=?, imagen_ruta=?, unidad_medida=?, proveedor_id=?, margen_utilidad=?
                    WHERE id=?
                """, (codigo, nombre, categoria, costo, venta, stock, min_stock, img_ruta, unidad_medida, proveedor_id, margen, p_id))
            else:
                cursor.execute("""
                    UPDATE productos
                    SET codigo=?, nombre=?, categoria=?, precio_costo=?, precio_venta=?,
                        stock=?, stock_minimo=?, unidad_medida=?, proveedor_id=?, margen_utilidad=?
                    WHERE id=?
                """, (codigo, nombre, categoria, costo, venta, stock, min_stock, unidad_medida, proveedor_id, margen, p_id))

            if stock != stock_anterior:
                diff = stock - stock_anterior
                tipo_mov = 'Entrada' if diff >= 0 else 'Salida'
                registrar_movimiento_inventario(cursor, p_id, tipo_mov, diff, 'Ajuste Manual', stock_anterior, stock, usuario_id)

            conn.commit()
            return True, "Producto actualizado correctamente."
        except sqlite3.IntegrityError as exc:
            if "Bodegas" in str(exc):
                conn.rollback()
                return False, str(exc)
            return False, "La Referencia/Código ya existe en otro producto."


def modificar_stock(producto_id, cantidad, usuario_id=1, motivo="Ajuste Manual"):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT stock FROM productos WHERE id = ?", (producto_id,))
        res = cursor.fetchone()
        if res:
            stock_anterior = res[0]
            stock_nuevo = max(0, stock_anterior + cantidad)
            asignado = cursor.execute("SELECT COALESCE(SUM(cantidad),0) FROM ubicaciones WHERE producto_id=?", (producto_id,)).fetchone()[0]
            if stock_anterior + cantidad < asignado:
                return False, "Saldo insuficiente en Principal sin lote. Usa Bodegas para ajustar otro origen."
            diff = stock_nuevo - stock_anterior

            cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (stock_nuevo, producto_id))

            tipo_mov = 'Entrada' if diff >= 0 else 'Salida'
            registrar_movimiento_inventario(cursor, producto_id, tipo_mov, diff, motivo, stock_anterior, stock_nuevo, usuario_id)

        conn.commit()


def crear_combo(nombre, precio_venta, componentes, categoria="Combos", codigo=None):
    """
    Crea un combo con cantidades personalizadas por componente y calcula su costo real automáticamente.
    componentes: lista de diccionarios [{"producto_id": int, "cantidad": int}, ...]
    """
    if not nombre or not componentes:
        return False, "Nombre y al menos un componente son obligatorios."

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            costo_total = 0.0
            cantidades = {}
            for comp in componentes:
                pid, cant = comp["producto_id"], comp["cantidad"]
                if type(cant) is not int or not 1 <= cant <= 1000000:
                    return False, "La cantidad del componente debe ser un entero positivo."
                cantidades[pid] = cantidades.get(pid, 0) + cant
                r = cursor.execute("SELECT precio_costo FROM productos WHERE id=? AND COALESCE(es_combo,0)=0", (pid,)).fetchone()
                if not r:
                    return False, "Selecciona productos individuales existentes."
                costo_total += r[0] * cant
            componentes = [dict(producto_id=pid, cantidad=n) for pid,n in cantidades.items()]

            margen = ((precio_venta - costo_total) / costo_total * 100) if costo_total > 0 else 0.0
            cod = (codigo or "").strip() or f"CMB-{uuid.uuid4().hex[:6].upper()}"

            # Asegurar que la categoría Combos exista
            cursor.execute("INSERT OR IGNORE INTO categorias (nombre, descripcion, color_hex) VALUES (?, 'Combos y promociones', '#10B981')", (categoria,))

            cursor.execute("""
                INSERT INTO productos (codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, unidad_medida, margen_utilidad, es_combo)
                VALUES (?, ?, ?, ?, ?, 9999, 0, 'Combo', ?, 1)
            """, (cod, nombre.strip(), categoria, costo_total, precio_venta, margen))
            combo_id = cursor.lastrowid

            for comp in componentes:
                pid = int(comp["producto_id"])
                cant = int(comp["cantidad"])
                if cant > 0:
                    cursor.execute(
                        "INSERT INTO combos_detalle (combo_id, producto_id, cantidad) VALUES (?, ?, ?)",
                        (combo_id, pid, cant)
                    )

            conn.commit()
            return True, f"Combo '{nombre}' creado con costo calculado de ${costo_total:,.0f}."
        except sqlite3.IntegrityError:
            return False, "Ya existe un producto con ese código."
        except Exception as e:
            conn.rollback()
            return False, f"Error al crear combo: {str(e)}"


def obtener_componentes_combo(combo_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT cd.producto_id, p.nombre, cd.cantidad, p.stock, p.precio_costo
            FROM combos_detalle cd
            JOIN productos p ON cd.producto_id = p.id
            WHERE cd.combo_id = ?
        """, (combo_id,))
        return cursor.fetchall()


def obtener_stock_disponible_producto(producto_id, cursor=None):
    """Devuelve el stock real vendible: para combos calcula cuántos combos completos alcanzan con sus componentes."""
    own_conn = None
    if cursor is None:
        own_conn = sqlite3.connect(DB_NAME)
        cursor = own_conn.cursor()
    try:
        return stock_venta(cursor)[1].get(producto_id, 0)
    finally:
        if own_conn is not None:
            own_conn.close()


def obtener_categorias():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, descripcion, color_hex, orden FROM categorias ORDER BY orden, nombre")
        return cursor.fetchall()


def insertar_categoria(nombre, descripcion="", color_hex="#4F46E5", orden=0):
    if isinstance(color_hex, (tuple, list)):
        color_hex = color_hex[0]
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO categorias (nombre, descripcion, color_hex, orden) VALUES (?, ?, ?, ?)",
                (nombre.strip(), descripcion.strip(), color_hex, orden),
            )
            conn.commit()
            return True, "Categoría agregada exitosamente."
        except sqlite3.IntegrityError:
            return False, "Ya existe una categoría con ese nombre."


def eliminar_categoria(categoria_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("DELETE FROM categorias WHERE id = ?", (categoria_id,))
            conn.commit()
            return True, "Categoría eliminada."
        except Exception as e:
            return False, f"Error al eliminar categoría: {str(e)}"


def cargar_plantilla_estanco_bar():
    """Carga categorías y catálogo base realista para Estanco / Licorera / Resto-bar en Colombia."""
    categorias_base = [
        ("Cervezas", "Cervezas nacionales e importadas", "#F59E0B", 1),
        ("Aguardiente y Ron", "Botellas, medias y litros", "#10B981", 2),
        ("Whisky y Licores", "Whisky, tequila, vodka, ginebra", "#8B5CF6", 3),
        ("Cocteles y Tragos", "Coctelería y shots de barra", "#EC4899", 4),
        ("Bebidas y Hielo", "Aguas, gaseosas, sodas, energizantes y hielo", "#0EA5E9", 5),
        ("Mecato y Cigarrillos", "Pasabocas, dulces y cigarrillos", "#6366F1", 6),
        ("Comida y Picadas", "Picadas, alitas, hamburguesas y cocina", "#EF4444", 7),
        ("Combos", "Cubetas y promociones armadas", "#14B8A6", 8),
    ]

    productos_base = [
        # (codigo, nombre, categoria, costo, venta, stock, min_stock, unidad)
        ("CER-AGU-330", "Águila Original 330ml", "Cervezas", 2800, 5000, 60, 12, "Unidad"),
        ("CER-AGL-330", "Águila Light 330ml", "Cervezas", 2800, 5000, 60, 12, "Unidad"),
        ("CER-POK-330", "Poker 330ml", "Cervezas", 2700, 5000, 60, 12, "Unidad"),
        ("CER-CLB-330", "Club Colombia Dorada 330ml", "Cervezas", 3400, 6500, 48, 12, "Unidad"),
        ("CER-COR-355", "Corona Extra 355ml", "Cervezas", 4800, 9500, 36, 10, "Unidad"),
        ("LIC-AGA-375", "Aguardiente Antioqueño Media 375ml", "Aguardiente y Ron", 22000, 42000, 15, 4, "Unidad"),
        ("LIC-AGA-750", "Aguardiente Antioqueño Botella 750ml", "Aguardiente y Ron", 42000, 78000, 12, 3, "Unidad"),
        ("LIC-AMA-750", "Aguardiente Amarillo Manzanares 750ml", "Aguardiente y Ron", 44000, 82000, 12, 3, "Unidad"),
        ("LIC-RVC-375", "Ron Viejo de Caldas Media 375ml", "Aguardiente y Ron", 25000, 48000, 15, 4, "Unidad"),
        ("LIC-RVC-750", "Ron Viejo de Caldas Botella 750ml", "Aguardiente y Ron", 48000, 90000, 10, 3, "Unidad"),
        ("WHK-OP-750", "Old Parr 12 Años 750ml", "Whisky y Licores", 125000, 210000, 6, 2, "Unidad"),
        ("WHK-BP-750", "Buchanan's 12 Años 750ml", "Whisky y Licores", 135000, 225000, 6, 2, "Unidad"),
        ("COC-MIC-01", "Michelada Clásica (Limón y Sal)", "Cocteles y Tragos", 4000, 10000, 50, 5, "Unidad"),
        ("COC-MOJ-01", "Mojito Tradicional", "Cocteles y Tragos", 7500, 22000, 40, 5, "Unidad"),
        ("COC-SHT-01", "Shot Tequila / Aguardiente", "Cocteles y Tragos", 3000, 9000, 80, 10, "Unidad"),
        ("BEB-AGU-600", "Agua Cristal 600ml", "Bebidas y Hielo", 1200, 3500, 48, 12, "Unidad"),
        ("BEB-SOD-300", "Bretaña / Soda 300ml", "Bebidas y Hielo", 1800, 4500, 48, 12, "Unidad"),
        ("BEB-COC-15", "Coca-Cola 1.5L", "Bebidas y Hielo", 4500, 9000, 24, 6, "Unidad"),
        ("BEB-RED-250", "Red Bull 250ml", "Bebidas y Hielo", 6200, 12000, 24, 6, "Unidad"),
        ("BEB-HIE-01", "Bolsa de Hielo", "Bebidas y Hielo", 2000, 5000, 30, 8, "Unidad"),
        ("MEC-PAP-01", "Papas Margarita Grandes", "Mecato y Cigarrillos", 3200, 6000, 30, 8, "Unidad"),
        ("MEC-MAN-01", "Maní La Especial", "Mecato y Cigarrillos", 2200, 4500, 30, 8, "Unidad"),
        ("CIG-MAR-10", "Cigarrillos Cajetilla x10", "Mecato y Cigarrillos", 6500, 9500, 20, 5, "Unidad"),
        ("COM-PIC-01", "Picada Mixta (2-3 personas)", "Comida y Picadas", 22000, 48000, 25, 3, "Unidad"),
        ("COM-ALI-08", "Alitas BBQ x8 + Papas", "Comida y Picadas", 14000, 32000, 25, 3, "Unidad"),
    ]

    insertados = 0
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        for nombre, desc, color, orden in categorias_base:
            cursor.execute(
                "INSERT OR IGNORE INTO categorias (nombre, descripcion, color_hex, orden) VALUES (?, ?, ?, ?)",
                (nombre, desc, color, orden),
            )

        codigos_ids = {}
        for cod, nom, cat, costo, venta, stock, min_s, uni in productos_base:
            cursor.execute("SELECT id FROM productos WHERE codigo = ?", (cod,))
            existe = cursor.fetchone()
            if existe:
                codigos_ids[cod] = existe[0]
                continue
            margen = ((venta - costo) / costo * 100) if costo > 0 else 0
            cursor.execute("""
                INSERT INTO productos (codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, imagen_ruta, unidad_medida, margen_utilidad, es_combo)
                VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, ?, 0)
            """, (cod, nom, cat, costo, venta, stock, min_s, uni, margen))
            pid = cursor.lastrowid
            codigos_ids[cod] = pid
            registrar_movimiento_inventario(cursor, pid, 'Entrada', stock, 'Plantilla Inicial Estanco/Bar', 0, stock, 1)
            insertados += 1
        conn.commit()

    # Crear 2 combos de ejemplo si aún no existen
    combos_ejemplo = [
        ("CMB-CUB-POK6", "Cubeta x6 Poker", 27000, [("CER-POK-330", 6)]),
        ("CMB-AGU-BOT", "Combo Botella Antioqueño + 2 Sodas + Hielo", 88000, [("LIC-AGA-750", 1), ("BEB-SOD-300", 2), ("BEB-HIE-01", 1)]),
    ]
    for cod_c, nom_c, prec_c, comps_cod in combos_ejemplo:
        with sqlite3.connect(DB_NAME) as conn:
            c = conn.cursor()
            c.execute("SELECT id FROM productos WHERE codigo = ?", (cod_c,))
            if c.fetchone():
                continue
        comps = [{"producto_id": codigos_ids[cc], "cantidad": qty} for cc, qty in comps_cod if cc in codigos_ids]
        if comps:
            ok, _ = crear_combo(nom_c, prec_c, comps, categoria="Combos", codigo=cod_c)
            if ok:
                insertados += 1

    return True, f"Plantilla Estanco / Resto-bar cargada ({insertados} productos/combos nuevos agregados)."


def _parse_num_flexible(val, default=0.0):
    """Convierte números nativos de Excel o texto regional (Colombia/US) a float sin romper miles ni decimales."""
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return float(val)
    raw = str(val).strip()
    if not raw or raw.startswith("#"):
        return default
    cleaned = raw.replace("$", "").replace("COP", "").replace("\xa0", "").replace(" ", "").strip()
    if not cleaned:
        return default
    neg = cleaned.startswith("-")
    if neg or cleaned.startswith("+"):
        cleaned = cleaned[1:]
    if not cleaned:
        return default
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        if cleaned.count(",") > 1 or re.fullmatch(r"[1-9]\d{0,2},\d{3}", cleaned):
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
    elif "." in cleaned:
        if cleaned.count(".") > 1 or re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", cleaned):
            cleaned = cleaned.replace(".", "")
    try:
        num = float(cleaned)
        return -num if neg else num
    except ValueError:
        return default


def _normalizar_titulo_es(texto):
    """Convierte encabezados en MAYÚSCULAS (ej: 'GASEOSAS Y JUGOS') a formato legible en español."""
    raw = re.sub(r"\s+", " ", str(texto or "").strip())
    if not raw:
        return ""
    conectores = {"y", "e", "o", "de", "del", "la", "las", "el", "los", "en", "con", "sin", "para", "por"}
    if raw.isupper():
        palabras = raw.lower().split(" ")
        return " ".join(p if (i > 0 and p in conectores) else p.capitalize() for i, p in enumerate(palabras))
    return raw


def _codigo_estable_nombre(categoria, nombre):
    """Genera un código estable basado en categoría y nombre para importaciones sin columna SKU."""
    cat_ascii = re.sub(r"[^A-Z]", "", (categoria or "PRO").upper())[:3] or "PRO"
    norm = re.sub(r"\s+", " ", (nombre or "").strip().lower()).encode("utf-8")
    digest = hashlib.sha1(norm).hexdigest()[:5].upper()
    return f"{cat_ascii}-{digest}"


def _upsert_producto_importado(cursor, codigo, nombre, categoria, costo, venta, stock, min_stock, unidad, origen_label, usuario_id):
    """Inserta o actualiza un producto importado desde CSV o Excel. Retorna 'created' o 'updated'."""
    if categoria:
        cursor.execute("INSERT OR IGNORE INTO categorias (nombre) VALUES (?)", (categoria,))

    existente = None
    if codigo:
        cursor.execute("SELECT id, stock FROM productos WHERE codigo = ?", (codigo,))
        existente = cursor.fetchone()
    if existente is None:
        cursor.execute("SELECT id, stock FROM productos WHERE LOWER(TRIM(nombre)) = LOWER(TRIM(?)) LIMIT 1", (nombre,))
        existente = cursor.fetchone()

    margen = ((venta - costo) / costo * 100) if costo > 0 else 0.0
    if existente:
        pid, stock_ant = existente
        cursor.execute("""
            UPDATE productos
            SET nombre=?, categoria=?, precio_costo=?, precio_venta=?, stock=?, stock_minimo=?, unidad_medida=?, margen_utilidad=?
            WHERE id=?
        """, (nombre, categoria, costo, venta, stock, min_stock, unidad, margen, pid))
        if stock != stock_ant:
            diff = stock - stock_ant
            registrar_movimiento_inventario(cursor, pid, 'Entrada' if diff >= 0 else 'Salida', diff, origen_label, stock_ant, stock, usuario_id)
        return "updated"

    final_codigo = codigo or _codigo_estable_nombre(categoria, nombre)
    cursor.execute("SELECT id FROM productos WHERE codigo = ?", (final_codigo,))
    if cursor.fetchone():
        final_codigo = f"{final_codigo}-{uuid.uuid4().hex[:3].upper()}"
    cursor.execute("""
        INSERT INTO productos (codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, imagen_ruta, unidad_medida, margen_utilidad, es_combo)
        VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, ?, 0)
    """, (final_codigo, nombre, categoria, costo, venta, stock, min_stock, unidad, margen))
    pid = cursor.lastrowid
    registrar_movimiento_inventario(cursor, pid, 'Entrada', stock, origen_label, 0, stock, usuario_id)
    return "created"


def _mensaje_resumen_importacion(creados, actualizados, omitidos, sin_precio, sin_costo=0, extra=""):
    notas = []
    if sin_precio > 0:
        notas.append(f"{sin_precio} sin precio de venta (ocultos en Venta Rápida hasta asignar precio)")
    if sin_costo > 0:
        notas.append(f"{sin_costo} sin costo registrado")
    if extra:
        notas.append(extra)
    sufijo = f" ({'; '.join(notas)})." if notas else ""
    return f"Importación completada: {creados} creados, {actualizados} actualizados, {omitidos} omitidos.{sufijo}"


def importar_productos_csv(ruta_csv, usuario_id=1):
    """
    Importa o actualiza productos desde CSV (separado por ';' o ',').
    Columnas esperadas (encabezado flexible): codigo, nombre, categoria, costo, venta, stock, stock_minimo, unidad
    """
    contenido = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(ruta_csv, "r", encoding=enc) as f:
                contenido = f.read()
            break
        except UnicodeDecodeError:
            continue
    if contenido is None:
        return False, "No se pudo leer la codificación del archivo CSV."

    lineas = [l for l in contenido.splitlines() if l.strip()]
    if len(lineas) < 2:
        return False, "El archivo CSV no tiene filas de datos."

    delim = ";" if lineas[0].count(";") >= lineas[0].count(",") else ","
    reader = csv.DictReader(lineas, delimiter=delim)

    def _get(row, keys, default=""):
        for k in row.keys():
            if not k:
                continue
            kl = k.strip().lower()
            if kl in keys:
                return (row[k] or "").strip()
        return default

    creados = 0
    actualizados = 0
    omitidos = 0
    sin_precio = 0
    sin_costo = 0
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        for row in reader:
            codigo = _get(row, {"codigo", "código", "referencia", "ref", "sku"})
            nombre = re.sub(r"\s+", " ", _get(row, {"nombre", "producto", "descripcion", "descripción"}))
            if not nombre:
                omitidos += 1
                continue
            categoria = _get(row, {"categoria", "categoría", "linea", "línea"}, "")
            costo = max(0.0, _parse_num_flexible(_get(row, {"costo", "precio_costo", "precio costo"}, "0"), 0.0))
            venta = max(0.0, _parse_num_flexible(_get(row, {"venta", "precio", "precio_venta", "precio venta"}, "0"), 0.0))
            if venta <= 0:
                sin_precio += 1
            if costo <= 0:
                sin_costo += 1
            stock = max(0, int(_parse_num_flexible(_get(row, {"stock", "cantidad", "existencia"}, "0"), 0)))
            min_stock = max(0, int(_parse_num_flexible(_get(row, {"stock_minimo", "minimo", "mínimo", "stock minimo"}, "3"), 3)))
            unidad = _get(row, {"unidad", "unidad_medida", "medida"}, "Unidad") or "Unidad"

            estado = _upsert_producto_importado(
                cursor, codigo, nombre, categoria, costo, venta, stock, min_stock, unidad, "Importación CSV", usuario_id
            )
            if estado == "created":
                creados += 1
            else:
                actualizados += 1
        conn.commit()

    return True, _mensaje_resumen_importacion(creados, actualizados, omitidos, sin_precio, sin_costo)


def importar_productos_excel(ruta_xlsx, usuario_id=1):
    """
    Importa o actualiza productos desde Excel (.xlsx / .xlsm) usando openpyxl.
    Soporta tanto tablas planas estándar como hojas de inventario reales tipo Estanco/Bar
    (encabezados con UND POR CAJAS / COSTO POR CAJA / COSTO POR UNIDAD / PRECIO VENTA,
    sub-encabezado UNIDADES en filas siguientes y filas separadoras de categoría como CERVEZAS).
    """
    try:
        import openpyxl
    except ImportError:
        return False, "Falta la librería openpyxl para leer archivos Excel (.xlsx). Instala la última versión de Ronda."

    HEADER_ALIASES = {
        "codigo": {"codigo", "código", "referencia", "ref", "sku"},
        "nombre": {"nombre", "producto", "productos", "descripcion", "descripción", "articulo", "artículo"},
        "categoria": {"categoria", "categoría", "linea", "línea", "grupo"},
        "und_caja": {"und por caja", "und por cajas", "unidades por caja", "unidades caja", "und_caja", "empaque", "paca"},
        "costo_caja": {"costo por caja", "costo caja", "valor caja", "precio caja", "costo_caja"},
        "costo": {"costo", "precio_costo", "precio costo", "costo por unidad", "costo unidad", "costo unitario", "costo und", "costo_unitario"},
        "venta": {"venta", "precio", "precio_venta", "precio venta", "precio de venta", "pvp", "valor venta"},
        "stock": {"stock", "cantidad", "existencia", "existencias", "unidades", "cant", "inventario"},
        "stock_minimo": {"stock_minimo", "minimo", "mínimo", "stock minimo", "stock_min"},
        "unidad": {"unidad", "unidad_medida", "medida", "presentacion", "presentación"},
    }

    def _match_header(text):
        norm = re.sub(r"\s+", " ", str(text or "").strip().lower())
        if not norm:
            return None
        for field, aliases in HEADER_ALIASES.items():
            if norm in aliases:
                return field
        return None

    def _is_blank_cell(v):
        return v is None or str(v).strip() == ""

    def _cell_str(row, idx):
        if idx is None or idx >= len(row) or row[idx] is None:
            return ""
        return re.sub(r"\s+", " ", str(row[idx]).strip())

    wb = None
    try:
        wb = openpyxl.load_workbook(ruta_xlsx, data_only=True, read_only=True)
        ws = None
        rows_cache = []
        col_map = {}
        header_idx = None
        max_col = 0

        for name in wb.sheetnames:
            cand_ws = wb[name]
            cand_rows = [list(r) for r in cand_ws.iter_rows(values_only=True)]
            if not cand_rows:
                continue
            for ri in range(min(6, len(cand_rows))):
                row = cand_rows[ri]
                found = {}
                gap = 0
                last_col = -1
                for ci, cell in enumerate(row):
                    if _is_blank_cell(cell):
                        if found:
                            gap += 1
                            # Cortar antes de bloques laterales separados por 2+ columnas vacías (ej: tablas de ventas)
                            if gap >= 2:
                                break
                        continue
                    gap = 0
                    field = _match_header(cell)
                    if field and field not in found:
                        found[field] = ci
                        last_col = ci
                    elif found:
                        # Incluir columnas vecinas del mismo bloque (ej: VALOR EN INVENTARIO)
                        last_col = ci
                if "nombre" in found and any(k in found for k in ("venta", "costo", "costo_caja", "stock", "codigo")):
                    ws = cand_ws
                    rows_cache = cand_rows
                    col_map = found
                    header_idx = ri
                    max_col = max(last_col, max(found.values()))
                    break
            if ws is not None:
                break

        if ws is None or header_idx is None:
            return False, "No se encontró una tabla de productos válida en el archivo Excel."

        # Detectar sub-encabezado (ej: 'UNIDADES' en fila 3 debajo de cabecera principal) sin leer tablas laterales
        start_idx = header_idx + 1
        cat_actual = ""
        if "stock" not in col_map:
            for ri in range(header_idx + 1, min(header_idx + 3, len(rows_cache))):
                row = rows_cache[ri]
                for ci in range(min(max_col + 1, len(row))):
                    if _match_header(row[ci]) == "stock" and ci not in col_map.values():
                        col_map["stock"] = ci
                        start_idx = ri + 1
                        # Si la fila del sub-encabezado ya trae nombre de categoría (ej: A3='CERVEZAS'), tomarla
                        nom_sub = _cell_str(row, col_map.get("nombre"))
                        if nom_sub and _match_header(nom_sub) is None:
                            cat_actual = _normalizar_titulo_es(nom_sub)
                        break
                if "stock" in col_map:
                    break

        creados = 0
        actualizados = 0
        omitidos = 0
        sin_precio = 0
        sin_costo = 0
        empty_streak = 0
        seen_products = False

        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            for row in rows_cache[start_idx:]:
                nombre = _cell_str(row, col_map.get("nombre"))
                if not nombre:
                    empty_streak += 1
                    if seen_products and empty_streak >= 2:
                        break
                    continue
                empty_streak = 0
                if nombre.upper().startswith(("TOTAL", "GRAN TOTAL", "RESUMEN")):
                    if seen_products:
                        break
                    continue

                codigo = _cell_str(row, col_map.get("codigo"))
                num_keys = ("und_caja", "costo_caja", "costo", "venta", "stock")
                all_num_blank = all(
                    (col_map.get(k) is None) or (col_map[k] >= len(row)) or _is_blank_cell(row[col_map[k]])
                    for k in num_keys
                )
                # Fila divisora de categoría (ej: CERVEZAS, GASEOSAS Y JUGOS, WHISKEY, RON Y AGUARDIENTE)
                if not codigo and all_num_blank and "categoria" not in col_map:
                    cat_actual = _normalizar_titulo_es(nombre)
                    continue

                categoria = _cell_str(row, col_map.get("categoria")) if "categoria" in col_map else ""
                if not categoria:
                    categoria = cat_actual

                und_caja_raw = row[col_map["und_caja"]] if ("und_caja" in col_map and col_map["und_caja"] < len(row)) else None
                und_caja = _parse_num_flexible(und_caja_raw, 0.0)
                costo_caja_raw = row[col_map["costo_caja"]] if ("costo_caja" in col_map and col_map["costo_caja"] < len(row)) else None
                costo_caja = max(0.0, _parse_num_flexible(costo_caja_raw, 0.0))
                costo_raw = row[col_map["costo"]] if ("costo" in col_map and col_map["costo"] < len(row)) else None
                costo = max(0.0, _parse_num_flexible(costo_raw, 0.0))
                if costo <= 0 and costo_caja > 0 and und_caja > 0:
                    costo = round(costo_caja / und_caja, 2)
                venta_raw = row[col_map["venta"]] if ("venta" in col_map and col_map["venta"] < len(row)) else None
                venta = max(0.0, _parse_num_flexible(venta_raw, 0.0))

                stock_raw = row[col_map["stock"]] if ("stock" in col_map and col_map["stock"] < len(row)) else None
                if isinstance(stock_raw, str) and stock_raw.strip().upper() == "O":
                    stock = 0
                else:
                    stock = max(0, int(_parse_num_flexible(stock_raw, 0.0)))

                if "stock_minimo" in col_map and col_map["stock_minimo"] < len(row) and not _is_blank_cell(row[col_map["stock_minimo"]]):
                    min_stock = max(0, int(_parse_num_flexible(row[col_map["stock_minimo"]], 3.0)))
                elif und_caja >= 6:
                    min_stock = max(3, min(12, int(und_caja) // 3))
                elif und_caja > 0:
                    min_stock = 2
                else:
                    min_stock = 3

                unidad = _cell_str(row, col_map.get("unidad")) or "Unidad"
                if venta <= 0:
                    sin_precio += 1
                if costo <= 0:
                    sin_costo += 1

                estado = _upsert_producto_importado(
                    cursor, codigo, nombre, categoria, round(costo, 2), round(venta, 2), stock, min_stock, unidad, "Importación Excel", usuario_id
                )
                seen_products = True
                if estado == "created":
                    creados += 1
                else:
                    actualizados += 1
            conn.commit()

        hoja_info = f"hoja '{ws.title}'"
        return True, _mensaje_resumen_importacion(creados, actualizados, omitidos, sin_precio, sin_costo, extra=hoja_info)
    except Exception as exc:
        return False, f"Error leyendo archivo Excel: {str(exc)}"
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass


def importar_productos_archivo(ruta_archivo, usuario_id=1):
    """Enruta la importación según extensión (.xlsx/.xlsm o .csv)."""
    ext = os.path.splitext(str(ruta_archivo or ""))[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return importar_productos_excel(ruta_archivo, usuario_id)
    if ext == ".xls":
        return False, "Formato antiguo .xls no soportado. Guarda el archivo como .xlsx o .csv en Excel."
    return importar_productos_csv(ruta_archivo, usuario_id)


# ==========================================
# PROCESAMIENTO UNIFICADO DE VENTAS
# ==========================================

def procesar_venta_carrito(
    carrito,
    metodo_pago,
    descuento=0.0,
    propina=0.0,
    pagos_mixtos=None,
    cliente_nombre="",
    cliente_identificacion="",
    cliente_telefono="",
    impuestos_total=0.0,
    codigo_fiscal="",
    fiscal_qr_url="",
    es_cortesia=0,
    autorizado_por="",
    mesa_nombre="",
    tipo_servicio="Mostrador",
    domiciliario="",
    valor_domicilio=0.0,
    monto_recibido=0.0,
    cambio=0.0,
    usuario_id=1,
    cotizacion_id=None,
):
    """
    Registra atómicamente un carrito completo (mostrador, mesa o domicilio).
    Descuenta inventario (incluyendo componentes de combos), guarda pagos mixtos, notas,
    fiados y registra Kardex.
    Retorna (exito: bool, mensaje_o_error: str, resultado: dict).
    """
    if not carrito:
        return False, "El carrito está vacío.", {}
    if any(int(i["cantidad"]) <= 0 for i in carrito):
        return False, "Cantidad de venta no válida.", {}

    pagos_mixtos = pagos_mixtos or []
    ticket_grupo = uuid.uuid4().hex[:10].upper()

    subtotal_bruto = sum(float(it["precio"]) * int(it["cantidad"]) for it in carrito)
    es_cortesia = 1 if es_cortesia else 0
    if es_cortesia:
        descuento = 0.0
        propina = 0.0
        valor_domicilio = 0.0
        total_cobrado = 0.0
    else:
        descuento = max(0.0, float(descuento or 0.0))
        propina = max(0.0, float(propina or 0.0))
        valor_domicilio = max(0.0, float(valor_domicilio or 0.0))
        total_cobrado = max(0.0, subtotal_bruto - descuento) + propina + valor_domicilio

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            # 1. Validar stock acumulado (incluyendo múltiples líneas y componentes de combos)
            cursor.execute("BEGIN IMMEDIATE")
            if cotizacion_id is not None:
                doc = _documento_pendiente(cursor, cotizacion_id, 'COT')
                if doc['vencimiento'] < date.today().isoformat():
                    raise ValueError("La cotización ya venció.")
                esperado = [(i['id'], i['cantidad'], i['precio_unitario']) for i in doc['items']]
                actual = [(i['id'], i['cantidad'], i['precio']) for i in carrito]
                if actual != esperado or es_cortesia or descuento or cliente_nombre != doc['tercero']:
                    raise ValueError("Los datos no coinciden con la cotización.")
            requerido_fisico = {}  # producto_id -> cantidad total requerida
            nombres_prod = {}
            info_items = []

            for item in carrito:
                pid = int(item["id"])
                cant = int(item["cantidad"])
                cursor.execute("SELECT nombre, stock, precio_costo, COALESCE(es_combo, 0) FROM productos WHERE id = ?", (pid,))
                res = cursor.fetchone()
                if not res:
                    return False, f"Producto '{item.get('nombre', pid)}' no encontrado.", {}
                p_nom, p_stock, p_costo, es_combo = res
                nombres_prod[pid] = p_nom

                if es_combo == 1:
                    cursor.execute("""
                        SELECT cd.producto_id, cd.cantidad, p.nombre, p.stock
                        FROM combos_detalle cd
                        JOIN productos p ON cd.producto_id = p.id
                        WHERE cd.combo_id = ?
                    """, (pid,))
                    comps = cursor.fetchall()
                    if not comps:
                        requerido_fisico[pid] = requerido_fisico.get(pid, 0) + cant
                    else:
                        for cid, c_cant, c_nom, _c_stock in comps:
                            nombres_prod[cid] = c_nom
                            requerido_fisico[cid] = requerido_fisico.get(cid, 0) + (c_cant * cant)
                else:
                    requerido_fisico[pid] = requerido_fisico.get(pid, 0) + cant

                info_items.append((item, p_costo, es_combo))

            # Verificar stock de todos los productos físicos requeridos
            bodega_venta, vendibles = stock_venta(cursor)
            for fid, req_cant in requerido_fisico.items():
                disponible = vendibles.get(fid, 0)
                if disponible < req_cant:
                    return False, f"Stock insuficiente en {bodega_venta} para '{nombres_prod.get(fid, fid)}'. Disponible: {disponible}, requerido: {req_cant}.", {}

            # 2. Obtener turno de caja abierto
            cursor.execute("SELECT id FROM turnos_caja WHERE estado = 'Abierto' ORDER BY id DESC LIMIT 1")
            res_turno = cursor.fetchone()
            turno_id_val = res_turno[0] if res_turno else None

            # 3. Insertar ventas por ítem con reparto exacto de descuento, propina e impuestos
            venta_ids = []
            num_items = len(info_items)

            for idx, (item, precio_costo_actual, es_combo) in enumerate(info_items):
                linea_bruta = float(item["precio"]) * int(item["cantidad"])
                if subtotal_bruto > 0:
                    proporcion = linea_bruta / subtotal_bruto
                else:
                    proporcion = 1.0 / num_items

                desc_item = descuento * proporcion
                prop_item = propina * proporcion
                dom_item = 0.0 if es_cortesia else (valor_domicilio if idx == 0 else 0.0)
                imp_item = 0.0 if es_cortesia else float(impuestos_total or 0.0) * proporcion
                total_linea = 0.0 if es_cortesia else (max(0.0, linea_bruta - desc_item) + prop_item + dom_item)

                cursor.execute("""
                    INSERT INTO ventas (
                        producto_id, cantidad, precio_unitario, precio_costo_unitario, total,
                        metodo_pago, cliente_nombre, cliente_identificacion, impuestos,
                        codigo_fiscal, fiscal_qr_url, descuento, propina, es_cortesia,
                        autorizado_por, sincronizado, turno_id, mesa_nombre, tipo_servicio,
                        domiciliario, valor_domicilio, monto_recibido, cambio, ticket_grupo, usuario_id
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    item["id"],
                    item["cantidad"],
                    item["precio"],
                    precio_costo_actual,
                    total_linea,
                    metodo_pago,
                    cliente_nombre,
                    cliente_identificacion,
                    imp_item,
                    codigo_fiscal,
                    fiscal_qr_url,
                    desc_item,
                    prop_item,
                    es_cortesia,
                    autorizado_por,
                    turno_id_val,
                    mesa_nombre,
                    tipo_servicio,
                    domiciliario,
                    dom_item,
                    monto_recibido if idx == 0 else 0.0,
                    cambio if idx == 0 else 0.0,
                    ticket_grupo,
                    usuario_id,
                ))
                venta_id = cursor.lastrowid
                venta_ids.append(venta_id)

                if item.get("nota"):
                    cursor.execute("INSERT INTO notas_producto (venta_id, nota_texto) VALUES (?, ?)", (venta_id, item["nota"]))

                if metodo_pago == "Mixto" and pagos_mixtos:
                    ratio_pago = (total_linea / total_cobrado) if total_cobrado > 0 else (1.0 / num_items)
                    for mpago, monto_mp in pagos_mixtos:
                        cursor.execute(
                            "INSERT INTO ventas_pagos (venta_id, metodo_pago, monto) VALUES (?, ?, ?)",
                            (venta_id, mpago, float(monto_mp) * ratio_pago),
                        )

                # Descontar stock y registrar Kardex
                motivo_venta = f"Venta ({mesa_nombre})" if mesa_nombre else "Venta"
                if es_combo == 1:
                    cursor.execute("SELECT producto_id, cantidad FROM combos_detalle WHERE combo_id = ?", (item["id"],))
                    componentes = cursor.fetchall()
                    for comp_id, comp_cant in componentes:
                        cant_deducir = comp_cant * int(item["cantidad"])
                        cursor.execute("SELECT stock FROM productos WHERE id = ?", (comp_id,))
                        comp_stock_ant = cursor.fetchone()[0]
                        _sacar_lotes(cursor, comp_id, cant_deducir, venta_id, usuario_id)
                        comp_stock_nuevo = comp_stock_ant - cant_deducir
                        cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (comp_stock_nuevo, comp_id))
                        registrar_movimiento_inventario(
                            cursor,
                            comp_id,
                            'Salida',
                            -cant_deducir,
                            f"Combo: {item['nombre']} ({motivo_venta})",
                            comp_stock_ant,
                            comp_stock_nuevo,
                            usuario_id,
                        )
                else:
                    cursor.execute("SELECT stock FROM productos WHERE id = ?", (item["id"],))
                    stock_ant = cursor.fetchone()[0]
                    stock_nuevo = stock_ant - int(item["cantidad"])
                    _sacar_lotes(cursor, item["id"], int(item["cantidad"]), venta_id, usuario_id)
                    cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (stock_nuevo, item["id"]))
                    registrar_movimiento_inventario(
                        cursor,
                        item["id"],
                        'Salida',
                        -int(item["cantidad"]),
                        motivo_venta,
                        stock_ant,
                        stock_nuevo,
                        usuario_id,
                    )

            # 4. Si es Fiado, crear cuenta por cobrar
            if metodo_pago == "Fiado" and not es_cortesia:
                nota_fiado = f"Mesa: {mesa_nombre}" if mesa_nombre else "Venta mostrador"
                cursor.execute("""
                    INSERT INTO cuentas_cobrar (cliente_nombre, venta_id, monto_total, saldo_pendiente, estado, cliente_telefono, notas)
                    VALUES (?, ?, ?, ?, 'Pendiente', ?, ?)
                """, (cliente_nombre, venta_ids[0] if venta_ids else None, total_cobrado, total_cobrado, cliente_telefono, nota_fiado))

            if cotizacion_id is not None:
                cursor.execute("UPDATE documentos SET estado='Vendida', ticket_grupo=? WHERE id=?",
                               (ticket_grupo, cotizacion_id))
            conn.commit()
            return True, "Venta registrada con éxito.", {
                "ticket_grupo": ticket_grupo,
                "venta_ids": venta_ids,
                "total_cobrado": total_cobrado,
                "subtotal_bruto": subtotal_bruto,
                "turno_id": turno_id_val,
            }
        except Exception as e:
            conn.rollback()
            return False, f"Error al procesar la venta: {str(e)}", {}


def registrar_venta(producto_id, cantidad, precio_unitario, metodo_pago, cliente_nombre="", cliente_identificacion="", impuestos=0.0, codigo_fiscal="", fiscal_qr_url=""):
    """Compatibilidad con llamadas directas simples."""
    prod = obtener_producto_por_id(producto_id)
    if not prod:
        return False, "Producto no encontrado."
    item = {
        "id": producto_id,
        "codigo": prod[1] or "",
        "nombre": prod[2],
        "precio": precio_unitario,
        "cantidad": cantidad,
        "nota": "",
    }
    ok, msg, _ = procesar_venta_carrito(
        carrito=[item],
        metodo_pago=metodo_pago,
        cliente_nombre=cliente_nombre,
        cliente_identificacion=cliente_identificacion,
        impuestos_total=impuestos,
        codigo_fiscal=codigo_fiscal,
        fiscal_qr_url=fiscal_qr_url,
    )
    return ok, msg


# ==========================================
# REPORTES Y ANALÍTICAS
# ==========================================

def _construir_condicion_fecha(alias, filtro_fecha="Todo", fecha_especifica=None):
    pref = f"{alias}." if alias else ""
    if fecha_especifica:
        return f"WHERE date({pref}fecha) = ?", [fecha_especifica]
    if filtro_fecha == "Hoy":
        return f"WHERE date({pref}fecha) = date('now', 'localtime')", []
    if filtro_fecha == "Ayer":
        return f"WHERE date({pref}fecha) = date('now', 'localtime', '-1 day')", []
    if filtro_fecha == "Esta semana":
        return (f"WHERE date({pref}fecha) BETWEEN date('now','localtime','-6 days','weekday 1') "
                "AND date('now','localtime')"), []
    if filtro_fecha == "Últimos 7 días":
        return f"WHERE date({pref}fecha) >= date('now', 'localtime', '-7 days')", []
    if filtro_fecha in ("Este Mes", "Este mes"):
        return f"WHERE strftime('%Y-%m', {pref}fecha) = strftime('%Y-%m', 'now', 'localtime')", []
    return "", []


def obtener_ventas_reporte(filtro_fecha="Todo", fecha_especifica=None):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        condicion, params = _construir_condicion_fecha("v", filtro_fecha, fecha_especifica)
        query = f"""
            SELECT v.id, p.codigo, p.nombre, v.cantidad, v.precio_unitario, v.total,
                   v.fecha, v.metodo_pago, COALESCE(v.descuento, 0), v.cliente_nombre,
                   v.cliente_identificacion, COALESCE(v.impuestos, 0), v.codigo_fiscal,
                   v.fiscal_qr_url, COALESCE(v.es_cortesia, 0), v.autorizado_por,
                   COALESCE(v.propina, 0), COALESCE(v.mesa_nombre, ''), COALESCE(v.ticket_grupo, '')
            FROM ventas v
            JOIN productos p ON v.producto_id = p.id
            {condicion}
            ORDER BY v.fecha DESC, v.id DESC
        """
        cursor.execute(query, params)
        return cursor.fetchall()


def _calcular_desglose_pagos_cursor(cursor, where_clause_v, params):
    """Desglosa ingresos exactos por medio de pago incluyendo las fracciones de ventas Mixto.
    where_clause_v debe referenciar la tabla ventas con alias 'v' (ej: 'WHERE v.turno_id = ?' o 'WHERE date(v.fecha) = ...').
    """
    desglose = {
        "Efectivo": 0.0,
        "Nequi": 0.0,
        "Daviplata": 0.0,
        "Transferencia": 0.0,
        "Datáfono": 0.0,
        "Fiado": 0.0,
        "Otros": 0.0,
    }

    # Ventas con método directo (no Mixto, excluyendo cortesías)
    where_no_cort = f"{where_clause_v} AND COALESCE(v.es_cortesia, 0) = 0" if where_clause_v else "WHERE COALESCE(v.es_cortesia, 0) = 0"
    cursor.execute(f"""
        SELECT v.metodo_pago, COALESCE(SUM(v.total), 0)
        FROM ventas v
        {where_no_cort}
        GROUP BY v.metodo_pago
    """, params)
    for mp, monto in cursor.fetchall():
        if mp == "Mixto":
            continue
        if mp in desglose:
            desglose[mp] += float(monto)
        elif mp in ("Tarjeta Débito", "Tarjeta Crédito"):
            desglose["Datáfono"] += float(monto)
        elif mp == "Billetera Virtual":
            desglose["Nequi"] += float(monto)
        else:
            desglose["Otros"] += float(monto)

    # Ventas Mixto (leer de ventas_pagos)
    if where_clause_v:
        where_vp = f"{where_clause_v} AND v.metodo_pago = 'Mixto' AND COALESCE(v.es_cortesia, 0) = 0"
    else:
        where_vp = "WHERE v.metodo_pago = 'Mixto' AND COALESCE(v.es_cortesia, 0) = 0"

    cursor.execute(f"""
        SELECT vp.metodo_pago, COALESCE(SUM(vp.monto), 0)
        FROM ventas_pagos vp
        JOIN ventas v ON vp.venta_id = v.id
        {where_vp}
        GROUP BY vp.metodo_pago
    """, params)
    for mp, monto in cursor.fetchall():
        if mp in desglose:
            desglose[mp] += float(monto)
        elif mp in ("Tarjeta Débito", "Tarjeta Crédito"):
            desglose["Datáfono"] += float(monto)
        elif mp == "Billetera Virtual":
            desglose["Nequi"] += float(monto)
        else:
            desglose["Otros"] += float(monto)

    return desglose


def obtener_resumen_ventas(filtro_fecha="Todo", fecha_especifica=None):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        condicion_v, params = _construir_condicion_fecha("v", filtro_fecha, fecha_especifica)

        cursor.execute(f"""
            SELECT
                COALESCE(SUM(CASE WHEN COALESCE(v.es_cortesia, 0) = 1 THEN 0 ELSE v.total END), 0),
                COUNT(v.id),
                COALESCE(SUM(CASE WHEN COALESCE(v.es_cortesia, 0) = 1 THEN 0 ELSE COALESCE(v.descuento, 0) END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(v.es_cortesia, 0) = 1 THEN 0 ELSE COALESCE(v.propina, 0) END), 0),
                COALESCE(SUM((CASE WHEN COALESCE(v.es_cortesia, 0) = 1 THEN 0 ELSE (v.cantidad * v.precio_unitario - COALESCE(v.descuento, 0)) END) - (v.cantidad * v.precio_costo_unitario)), 0)
            FROM ventas v
            {condicion_v}
        """, params)
        res = cursor.fetchone()
        desglose = _calcular_desglose_pagos_cursor(cursor, condicion_v, params)

        digital_total = desglose["Nequi"] + desglose["Daviplata"] + desglose["Transferencia"] + desglose["Datáfono"]
        return {
            "total": float(res[0]),
            "cant": int(res[1]),
            "descuentos": float(res[2]),
            "propinas": float(res[3]),
            "utilidad": float(res[4]),
            "efe": desglose["Efectivo"],
            "tra": digital_total,
            "nequi": desglose["Nequi"],
            "daviplata": desglose["Daviplata"],
            "transferencia": desglose["Transferencia"],
            "datafono": desglose["Datáfono"],
            "fiado": desglose["Fiado"],
            "otros": desglose["Otros"],
            "desglose": desglose,
        }


def obtener_ventas_por_ticket(ticket_grupo):
    if not ticket_grupo:
        return []
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT v.id, p.codigo, p.nombre, v.cantidad, v.precio_unitario, v.total,
                   v.fecha, v.metodo_pago, COALESCE(v.descuento, 0), v.cliente_nombre,
                   v.cliente_identificacion, COALESCE(v.impuestos, 0), v.codigo_fiscal,
                   v.fiscal_qr_url, COALESCE(v.es_cortesia, 0), v.autorizado_por,
                   COALESCE(v.propina, 0), COALESCE(v.mesa_nombre, ''), COALESCE(v.monto_recibido, 0),
                   COALESCE(v.cambio, 0), COALESCE(v.valor_domicilio, 0)
            FROM ventas v
            JOIN productos p ON v.producto_id = p.id
            WHERE v.ticket_grupo = ?
            ORDER BY v.id ASC
        """, (ticket_grupo,))
        return cursor.fetchall()


def obtener_pagos_mixtos_venta(venta_ids):
    if not venta_ids:
        return []
    placeholders = ",".join("?" for _ in venta_ids)
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            SELECT metodo_pago, SUM(monto)
            FROM ventas_pagos
            WHERE venta_id IN ({placeholders})
            GROUP BY metodo_pago
        """, venta_ids)
        return cursor.fetchall()


def obtener_alertas_stock():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM productos WHERE COALESCE(es_combo, 0) = 0 AND stock <= stock_minimo")
        return cursor.fetchone()[0]


def obtener_top_productos(filtro_fecha="Todo", fecha_especifica=None, limite=3):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        condicion, params = _construir_condicion_fecha("v", filtro_fecha, fecha_especifica)
        query = f"""
            SELECT p.nombre, SUM(v.cantidad) as total_vendido
            FROM ventas v
            JOIN productos p ON v.producto_id = p.id
            {condicion}
            GROUP BY v.producto_id
            ORDER BY total_vendido DESC
            LIMIT ?
        """
        cursor.execute(query, params + [limite])
        return cursor.fetchall()


def _ajustar_fiado_devolucion(cursor, venta_id, importe, completa):
    # El fiado se guarda una sola vez, vinculado a la primera línea del ticket.
    cuenta = cursor.execute("""
        SELECT c.id, c.venta_id, c.saldo_pendiente, v.ticket_grupo
        FROM ventas v JOIN ventas base ON base.id=v.id OR
            (v.ticket_grupo<>'' AND v.ticket_grupo=base.ticket_grupo)
        JOIN cuentas_cobrar c ON c.venta_id=base.id
        WHERE v.id=? AND v.metodo_pago='Fiado'
    """, (venta_id,)).fetchone()
    if not cuenta:
        return
    cid, referencia, saldo, grupo = cuenta
    if round(importe - saldo, 2) > 0:
        raise ValueError("La devolución supera el saldo del fiado. Revisa los abonos antes de continuar.")
    if completa and referencia == venta_id:
        referencia = cursor.execute("""
            SELECT MIN(id) FROM ventas WHERE ticket_grupo=? AND ticket_grupo<>'' AND id<>?
        """, (grupo, venta_id)).fetchone()[0]
    nuevo = max(0, round(saldo - importe, 2))
    cursor.execute("""
        UPDATE cuentas_cobrar SET venta_id=?, monto_total=MAX(0,ROUND(monto_total-?,2)),
               saldo_pendiente=?, estado=? WHERE id=?
    """, (referencia, importe, nuevo, 'Pendiente' if nuevo else 'Pagado', cid))


def anular_venta(venta_id, usuario_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute("SELECT producto_id, cantidad, total FROM ventas WHERE id = ?", (venta_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Registro de venta no encontrado."
            producto_id, cantidad, total = res
            _ajustar_fiado_devolucion(cursor, venta_id, total, True)

            cursor.execute("SELECT nombre, stock, COALESCE(es_combo, 0) FROM productos WHERE id = ?", (producto_id,))
            res_p = cursor.fetchone()
            if res_p:
                p_nombre, stock_anterior, es_combo = res_p
                if es_combo == 1:
                    cursor.execute("SELECT producto_id, cantidad FROM combos_detalle WHERE combo_id = ?", (producto_id,))
                    for cid, c_cant in cursor.fetchall():
                        dev = c_cant * cantidad
                        cursor.execute("SELECT stock FROM productos WHERE id = ?", (cid,))
                        cs_ant = cursor.fetchone()[0]
                        _devolver_lotes(cursor, venta_id, cid, dev, usuario_id)
                        cs_nue = cs_ant + dev
                        cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (cs_nue, cid))
                        registrar_movimiento_inventario(cursor, cid, 'Entrada', dev, f'Anulación Combo: {p_nombre}', cs_ant, cs_nue, usuario_id)
                else:
                    _devolver_lotes(cursor, venta_id, producto_id, cantidad, usuario_id)
                    stock_nuevo = stock_anterior + cantidad
                    cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (stock_nuevo, producto_id))
                    registrar_movimiento_inventario(cursor, producto_id, 'Entrada', cantidad, 'Anulación Venta', stock_anterior, stock_nuevo, usuario_id)

            cursor.execute("DELETE FROM salidas_lote WHERE venta_id=?", (venta_id,))
            cursor.execute("DELETE FROM ventas WHERE id = ?", (venta_id,))
            conn.commit()
            return True, "Venta anulada con éxito. Unidades devueltas al inventario."
        except Exception as e:
            conn.rollback()
            return False, f"Error al anular: {str(e)}"


# ==========================================
# CONFIGURACIÓN Y USUARIOS
# ==========================================

def obtener_configuracion():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT nombre_empresa, propietario, telefono, direccion, mensaje_ticket,
                   impresora_ticket, pais_operacion, supabase_url, supabase_key, tema,
                   COALESCE(whatsapp_dueno, ''), COALESCE(propina_porcentaje, 10.0),
                   COALESCE(tipo_negocio, 'Estanco / Resto-bar')
            FROM configuracion WHERE id = 1
        """)
        res = cursor.fetchone()
        if res:
            return {
                "nombre_empresa": res[0],
                "propietario": res[1] or "",
                "telefono": res[2] or "",
                "direccion": res[3] or "",
                "mensaje_ticket": res[4] or "¡Gracias por su compra!",
                "impresora_ticket": res[5] or "",
                "pais_operacion": res[6] or "Colombia",
                "supabase_url": res[7] or "",
                "supabase_key": res[8] or "",
                "tema": res[9] or "System",
                "whatsapp_dueno": res[10] or "",
                "propina_porcentaje": float(res[11] if res[11] is not None else 10.0),
                "tipo_negocio": res[12] or "Estanco / Resto-bar",
            }
        return None


def guardar_configuracion(
    nombre_empresa,
    propietario,
    telefono,
    direccion,
    mensaje_ticket,
    impresora_ticket="",
    pais_operacion="Colombia",
    supabase_url="",
    supabase_key="",
    tema="System",
    whatsapp_dueno="",
    propina_porcentaje=10.0,
    tipo_negocio="Estanco / Resto-bar",
):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM configuracion WHERE id = 1")
        existe = cursor.fetchone()[0] > 0

        if existe:
            cursor.execute("""
                UPDATE configuracion
                SET nombre_empresa = ?, propietario = ?, telefono = ?, direccion = ?,
                    mensaje_ticket = ?, impresora_ticket = ?, pais_operacion = ?,
                    supabase_url = ?, supabase_key = ?, tema = ?,
                    whatsapp_dueno = ?, propina_porcentaje = ?, tipo_negocio = ?
                WHERE id = 1
            """, (
                nombre_empresa, propietario, telefono, direccion, mensaje_ticket,
                impresora_ticket, pais_operacion, supabase_url, supabase_key, tema,
                whatsapp_dueno, float(propina_porcentaje), tipo_negocio,
            ))
        else:
            cursor.execute("""
                INSERT INTO configuracion (
                    id, nombre_empresa, propietario, telefono, direccion, mensaje_ticket,
                    impresora_ticket, pais_operacion, supabase_url, supabase_key, tema,
                    whatsapp_dueno, propina_porcentaje, tipo_negocio
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                nombre_empresa, propietario, telefono, direccion, mensaje_ticket,
                impresora_ticket, pais_operacion, supabase_url, supabase_key, tema,
                whatsapp_dueno, float(propina_porcentaje), tipo_negocio,
            ))
        conn.commit()


def eliminar_configuracion():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM configuracion WHERE id = 1")
        conn.commit()


def obtener_meta(clave, default=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT valor FROM sistema_meta WHERE clave = ?", (clave,))
        res = cursor.fetchone()
        return res[0] if res else default


def guardar_meta(clave, valor):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO sistema_meta (clave, valor) VALUES (?, ?) "
            "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (clave, str(valor) if valor is not None else ""),
        )
        conn.commit()


def eliminar_meta(clave):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM sistema_meta WHERE clave = ?", (clave,))
        conn.commit()


def obtener_todas_metas():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT clave, valor FROM sistema_meta")
        return {row[0]: row[1] for row in cursor.fetchall()}


def hash_clave(clave):
    return hashlib.sha256(clave.encode('utf-8')).hexdigest()


def crear_usuario(usuario, clave, rol='Administrador', nombre=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        clave_hash = hash_clave(clave)
        try:
            cursor.execute("""
                INSERT INTO usuarios (nombre, usuario, clave, rol)
                VALUES (?, ?, ?, ?)
            """, (nombre or usuario.strip(), usuario.strip(), clave_hash, rol))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def obtener_primer_administrador():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, usuario, rol, COALESCE(nombre, usuario)
            FROM usuarios
            WHERE rol = 'Administrador'
            ORDER BY id ASC
            LIMIT 1
        """)
        res = cursor.fetchone()
        if res:
            return {"id": res[0], "usuario": res[1], "rol": res[2], "nombre": res[3]}
        return None


def verificar_usuario(usuario, clave):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        clave_hash = hash_clave(clave)
        cursor.execute("""
            SELECT id, usuario, rol, COALESCE(nombre, usuario)
            FROM usuarios
            WHERE usuario = ? AND clave = ?
        """, (usuario.strip(), clave_hash))
        res = cursor.fetchone()
        if res:
            return {"id": res[0], "usuario": res[1], "rol": res[2], "nombre": res[3]}
        return None


def eliminar_usuarios():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM usuarios")
        conn.commit()


def obtener_cantidad_usuarios():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM usuarios")
        return cursor.fetchone()[0]


def obtener_usuarios():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, usuario, rol, COALESCE(nombre, usuario) FROM usuarios ORDER BY id")
        return cursor.fetchall()


def eliminar_usuario(usuario_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM usuarios")
        total = cursor.fetchone()[0]
        if total <= 1:
            return False, "No se puede eliminar el único usuario del sistema."
        cursor.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        conn.commit()
        return True, "Usuario eliminado."


def cambiar_clave_usuario(usuario_id, nueva_clave):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE usuarios SET clave = ? WHERE id = ?", (hash_clave(nueva_clave), usuario_id))
        conn.commit()
        return True, "Contraseña actualizada."


def cambiar_rol_usuario(usuario_id, nuevo_rol):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE usuarios SET rol = ? WHERE id = ?", (nuevo_rol, usuario_id))
        conn.commit()
        return True, "Rol actualizado."


# ==========================================
# PROVEEDORES Y COMPRAS
# ==========================================

def obtener_proveedores(filtro=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if filtro:
            cursor.execute(
                "SELECT id, nombre, contacto, telefono, email, direccion, notas FROM proveedores WHERE nombre LIKE ? OR contacto LIKE ? ORDER BY nombre",
                (f"%{filtro}%", f"%{filtro}%"),
            )
        else:
            cursor.execute("SELECT id, nombre, contacto, telefono, email, direccion, notas FROM proveedores ORDER BY nombre")
        return cursor.fetchall()


def insertar_proveedor(nombre, contacto, telefono, email, direccion, notas):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO proveedores (nombre, contacto, telefono, email, direccion, notas)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (nombre, contacto, telefono, email, direccion, notas))
        conn.commit()
        return True, "Proveedor agregado exitosamente."


def actualizar_proveedor(proveedor_id, nombre, contacto, telefono, email, direccion, notas):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE proveedores
                SET nombre=?, contacto=?, telefono=?, email=?, direccion=?, notas=?
                WHERE id=?
            """, (nombre, contacto, telefono, email, direccion, notas, proveedor_id))
            conn.commit()
            return True, "Proveedor actualizado exitosamente."
        except Exception as e:
            return False, f"Error al actualizar: {str(e)}"


def eliminar_proveedor(proveedor_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            if cursor.execute("SELECT 1 FROM documentos WHERE proveedor_id=? AND estado='Pendiente'", (proveedor_id,)).fetchone():
                return False, "El proveedor tiene órdenes pendientes."
            if cursor.execute("""
                SELECT 1 FROM compras c JOIN condiciones_compra cc ON cc.compra_id=c.id
                JOIN finanzas f ON cc.deuda_id=f.id
                WHERE c.proveedor_id=? AND ROUND(f.monto-COALESCE(
                    (SELECT SUM(monto) FROM finanzas WHERE deuda_id=f.id),0),2)>0
            """, (proveedor_id,)).fetchone():
                return False, "El proveedor tiene cuentas por pagar pendientes."
            cursor.execute("UPDATE productos SET proveedor_id = NULL WHERE proveedor_id = ?", (proveedor_id,))
            cursor.execute("DELETE FROM proveedores WHERE id = ?", (proveedor_id,))
            conn.commit()
            return True, "Proveedor eliminado exitosamente."
        except Exception as e:
            return False, f"Error al eliminar: {str(e)}"


def registrar_compra(proveedor_id, usuario_id, total, notas, detalle_productos,
                     forma='Contado', anticipo=0, vencimiento=None, orden_id=None, bodega_id=1, lotes=None):
    """detalle_productos: [{"id", "cantidad", "precio_unitario"}]"""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            if orden_id is not None:
                orden = _documento_pendiente(cursor, orden_id, 'OC')
                detalle_productos, proveedor_id = orden['items'], orden['proveedor_id']
                notas = f"OC-{orden['id']} · {notas or orden['notas']}"
            proveedor = _nombre_proveedor(cursor, proveedor_id)
            _validar_bodega(cursor, bodega_id)
            if lotes is None:
                lotes = detalle_productos
            detalle_productos, total = _lineas_documento(cursor, detalle_productos, 'OC')
            if not isinstance(lotes,list) or len(lotes) != len(detalle_productos):
                raise ValueError("Revisa los lotes de la compra.")
            saldo = 0
            hoy = date.today().isoformat()
            if forma == 'Crédito':
                vencimiento = _fecha_fin(vencimiento)
                if vencimiento < hoy:
                    raise ValueError("El vencimiento no puede ser anterior a la compra.")
                anticipo = 0 if str(anticipo) in ('0','0.0','0.00','') else _monto_fin(anticipo)
                saldo = round(total - anticipo, 2)
                if saldo <= 0:
                    raise ValueError("El anticipo debe ser inferior al total. Usa Contado si ya pagaste todo.")
            elif forma == 'Contado':
                anticipo = total
            else:
                raise ValueError("Forma de pago no válida.")
            cursor.execute(
                "INSERT INTO compras (proveedor_id, usuario_id, total, notas) VALUES (?, ?, ?, ?)",
                (proveedor_id, usuario_id, total, notas),
            )
            compra_id = cursor.lastrowid
            deuda_id = None
            if saldo:
                concepto = f"Compra #{compra_id} · {proveedor} · {notas}".rstrip(' ·')[:200]
                cursor.execute("""
                    INSERT INTO finanzas(tipo,fecha,concepto,categoria,monto,origen,vencimiento,usuario_id)
                    VALUES ('Deuda',?,?,'Proveedores',?,'Crédito',?,?)
                """, (hoy, concepto, saldo, vencimiento, usuario_id))
                deuda_id = cursor.lastrowid
            cursor.execute("INSERT INTO condiciones_compra(compra_id,forma,anticipo,deuda_id) VALUES(?,?,?,?)",
                           (compra_id, forma, anticipo, deuda_id))
            if orden_id is not None:
                cursor.execute("UPDATE documentos SET estado='Recibida', compra_id=? WHERE id=?",
                               (compra_id, orden_id))

            for item, datos_lote in zip(detalle_productos, lotes):
                lote, vence = _datos_lote(datos_lote)
                _cambiar_ubicacion(cursor, item["id"], bodega_id, lote, vence, item["cantidad"])
                _traza(cursor, item["id"], 'Compra', None, bodega_id, lote, vence,
                       item["cantidad"], f"Compra #{compra_id}", usuario_id)
                subtotal = item["subtotal"]
                cursor.execute("""
                    INSERT INTO compras_detalle (compra_id, producto_id, cantidad, precio_unitario, total)
                    VALUES (?, ?, ?, ?, ?)
                """, (compra_id, item["id"], item["cantidad"], item["precio_unitario"], subtotal))

                cursor.execute("SELECT stock, precio_venta FROM productos WHERE id = ?", (item["id"],))
                res_stock = cursor.fetchone()
                stock_anterior = res_stock[0] if res_stock else 0
                precio_venta = res_stock[1] if res_stock else 0
                stock_nuevo = stock_anterior + item["cantidad"]
                nuevo_costo = item["precio_unitario"]
                nuevo_margen = ((precio_venta - nuevo_costo) / nuevo_costo * 100) if nuevo_costo > 0 else 0

                cursor.execute(
                    "UPDATE productos SET stock = ?, precio_costo = ?, margen_utilidad = ? WHERE id = ?",
                    (stock_nuevo, nuevo_costo, nuevo_margen, item["id"]),
                )
                registrar_movimiento_inventario(
                    cursor, item["id"], 'Entrada', item["cantidad"], f"Compra ({notas})", stock_anterior, stock_nuevo, usuario_id
                )

            conn.commit()
            return True, "Compra registrada y stock actualizado." + (" Saldo creado en Finanzas." if saldo else "")
        except Exception as e:
            conn.rollback()
            return False, f"Error al registrar compra: {str(e)}"


def registrar_merma(producto_id, cantidad, motivo, usuario_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT stock FROM productos WHERE id = ?", (producto_id,))
            res = cursor.fetchone()
            if not res or res[0] < cantidad:
                return False, "Stock insuficiente para registrar esta merma."

            stock_anterior = res[0]
            if cantidad <= 0:
                return False, "Indica una cantidad positiva."
            stock_nuevo = stock_anterior - cantidad
            _traza(cursor,producto_id,'Merma',1,None,'','',cantidad,motivo,usuario_id)

            cursor.execute(
                """INSERT INTO mermas (producto_id, cantidad, motivo, usuario_id, costo_unitario)
                   SELECT id, ?, ?, ?, precio_costo FROM productos WHERE id = ?""",
                (cantidad, motivo, usuario_id, producto_id),
            )
            cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (stock_nuevo, producto_id))
            registrar_movimiento_inventario(cursor, producto_id, 'Salida', -cantidad, f"Merma: {motivo}", stock_anterior, stock_nuevo, usuario_id)

            conn.commit()
            return True, "Merma registrada y stock descontado."
        except Exception as e:
            conn.rollback()
            return False, f"Error al registrar merma: {str(e)}"


def obtener_mermas():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT m.id, p.nombre, m.cantidad, m.motivo, m.fecha, u.usuario
            FROM mermas m
            JOIN productos p ON m.producto_id = p.id
            LEFT JOIN usuarios u ON m.usuario_id = u.id
            ORDER BY m.fecha DESC
        """)
        return cursor.fetchall()


def eliminar_producto(producto_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT COUNT(*) FROM ventas WHERE producto_id = ?", (producto_id,))
            if cursor.fetchone()[0] > 0:
                return False, "No se puede eliminar el producto porque tiene ventas asociadas. Puedes dejar su stock en 0."

            cursor.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
            conn.commit()
            return True, "Producto eliminado exitosamente."
        except Exception as e:
            return False, f"Error al eliminar: {str(e)}"


def actualizar_producto(p_id, codigo, nombre, categoria, costo, venta, stock, min_stock, proveedor_id, unidad_medida, usuario_id=1):
    return actualizar_producto_completo(p_id, codigo, nombre, categoria, costo, venta, stock, min_stock, None, unidad_medida, proveedor_id, usuario_id)


def obtener_historial_compras(filtro_proveedor_id=None):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if filtro_proveedor_id:
            cursor.execute("""
                SELECT c.id, p.nombre, c.fecha, c.total, c.notas, COALESCE(u.usuario, 'Admin')
                FROM compras c
                LEFT JOIN proveedores p ON c.proveedor_id = p.id
                LEFT JOIN usuarios u ON c.usuario_id = u.id
                WHERE c.proveedor_id = ?
                ORDER BY c.fecha DESC
            """, (filtro_proveedor_id,))
        else:
            cursor.execute("""
                SELECT c.id, COALESCE(p.nombre, 'Sin proveedor'), c.fecha, c.total, COALESCE(c.notas, ''), COALESCE(u.usuario, 'Admin')
                FROM compras c
                LEFT JOIN proveedores p ON c.proveedor_id = p.id
                LEFT JOIN usuarios u ON c.usuario_id = u.id
                ORDER BY c.fecha DESC
            """)
        return cursor.fetchall()


def obtener_detalle_compra(compra_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.nombre, cd.cantidad, cd.precio_unitario, cd.total
            FROM compras_detalle cd
            JOIN productos p ON cd.producto_id = p.id
            WHERE cd.compra_id = ?
        """, (compra_id,))
        return cursor.fetchall()


# ==========================================
# CAJA, GASTOS Y TURNOS NOCTURNOS
# ==========================================

def abrir_turno_caja(usuario_id, monto_apertura, caja_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO cajas (id, nombre, ubicacion) VALUES (1, 'Caja Principal', 'Mostrador')")

        cursor.execute("SELECT id FROM turnos_caja WHERE estado = 'Abierto' AND caja_id = ?", (caja_id,))
        if cursor.fetchone():
            return False, "Ya existe un turno abierto para esta caja."

        cursor.execute(
            "INSERT INTO turnos_caja (caja_id, usuario_id, monto_apertura, estado) VALUES (?, ?, ?, 'Abierto')",
            (caja_id, usuario_id, float(monto_apertura)),
        )
        turno_id = cursor.lastrowid
        if float(monto_apertura) > 0:
            cursor.execute(
                "INSERT INTO movimientos_caja (turno_id, tipo, monto, descripcion, metodo_pago) VALUES (?, 'Ingreso', ?, 'Apertura de Turno', 'Efectivo')",
                (turno_id, float(monto_apertura)),
            )
        conn.commit()
        return True, "Turno abierto exitosamente."


def registrar_movimiento_caja(turno_id, tipo, monto, descripcion, metodo_pago="Efectivo"):
    """Registra un ingreso extra o egreso/gasto en el turno de caja activo."""
    if tipo not in ("Ingreso", "Egreso"):
        return False, "Tipo de movimiento inválido."
    if float(monto) <= 0:
        return False, "El monto debe ser mayor a 0."

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT estado FROM turnos_caja WHERE id = ?", (turno_id,))
        r = cursor.fetchone()
        if not r or r[0] != "Abierto":
            return False, "No hay un turno de caja abierto."

        cursor.execute(
            "INSERT INTO movimientos_caja (turno_id, tipo, monto, descripcion, metodo_pago) VALUES (?, ?, ?, ?, ?)",
            (turno_id, tipo, float(monto), descripcion.strip(), metodo_pago),
        )
        conn.commit()
        return True, f"{tipo} registrado por ${float(monto):,.0f}."


def obtener_turno_abierto():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT tc.id, tc.monto_apertura, tc.fecha_apertura, COALESCE(u.nombre, u.usuario, 'Admin'), tc.usuario_id
            FROM turnos_caja tc
            LEFT JOIN usuarios u ON tc.usuario_id = u.id
            WHERE tc.estado = 'Abierto'
            ORDER BY tc.id DESC
            LIMIT 1
        """)
        return cursor.fetchone()


def _desglose_productos(cursor, condicion, params):
    """Agrupar por ID aunque dos referencias tengan el mismo nombre o falte el catálogo."""
    cursor.execute(f"""
        SELECT COALESCE(NULLIF(p.nombre,''), 'Producto #' || v.producto_id),
               COALESCE(p.codigo, ''),
               SUM(CASE WHEN COALESCE(v.es_cortesia,0)=1 THEN 0 ELSE v.cantidad END) vendidas,
               SUM(CASE WHEN COALESCE(v.es_cortesia,0)=1 THEN v.cantidad ELSE 0 END),
               SUM(CASE WHEN COALESCE(v.es_cortesia,0)=1 THEN 0 ELSE v.total END)
        FROM ventas v LEFT JOIN productos p ON p.id=v.producto_id
        {condicion}
        GROUP BY v.producto_id
        ORDER BY vendidas DESC, p.nombre COLLATE NOCASE, v.producto_id
    """, params)
    return cursor.fetchall()


def desglose_productos_periodo(filtro_fecha="Hoy", fecha_especifica=None):
    with sqlite3.connect(DB_NAME) as conn:
        return _desglose_productos(conn.cursor(), *_construir_condicion_fecha("v", filtro_fecha, fecha_especifica))


def obtener_resumen_turno(turno_id):
    """Resumen completo del turno: ventas por medio de pago (incluyendo Mixto), egresos, abonos, propinas y efectivo esperado."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT tc.monto_apertura, tc.fecha_apertura, tc.fecha_cierre, tc.monto_cierre_real,
                   tc.monto_cierre_esperado, tc.diferencia, tc.estado, COALESCE(u.nombre, u.usuario, 'Admin')
            FROM turnos_caja tc
            LEFT JOIN usuarios u ON tc.usuario_id = u.id
            WHERE tc.id = ?
        """, (turno_id,))
        turno_info = cursor.fetchone()
        apertura = float(turno_info[0]) if turno_info else 0.0

        cursor.execute("""
            SELECT
                COUNT(id),
                COUNT(DISTINCT CASE WHEN COALESCE(ticket_grupo, '') != '' THEN ticket_grupo ELSE CAST(id AS TEXT) END),
                COALESCE(SUM(CASE WHEN COALESCE(es_cortesia, 0) = 1 THEN 0 ELSE total END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(es_cortesia, 0) = 1 THEN 0 ELSE COALESCE(descuento, 0) END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(es_cortesia, 0) = 1 THEN 0 ELSE COALESCE(propina, 0) END), 0),
                COALESCE(SUM(CASE WHEN COALESCE(es_cortesia, 0) = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM((CASE WHEN COALESCE(es_cortesia, 0) = 1 THEN 0 ELSE (cantidad * precio_unitario - COALESCE(descuento, 0)) END) - (cantidad * precio_costo_unitario)), 0)
            FROM ventas
            WHERE turno_id = ?
        """, (turno_id,))
        res = cursor.fetchone()

        desglose = _calcular_desglose_pagos_cursor(cursor, "WHERE v.turno_id = ?", [turno_id])

        # Movimientos manuales del turno (excluyendo los asientos de apertura/cierre)
        cursor.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN tipo = 'Ingreso' AND COALESCE(metodo_pago, 'Efectivo') = 'Efectivo'
                                   AND descripcion NOT IN ('Apertura de Turno', 'Monto base de apertura', 'Cierre de Turno (Declarado)')
                             THEN monto ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN tipo = 'Egreso' AND COALESCE(metodo_pago, 'Efectivo') = 'Efectivo'
                             THEN monto ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN tipo = 'Egreso' THEN monto ELSE 0 END), 0)
            FROM movimientos_caja
            WHERE turno_id = ?
        """, (turno_id,))
        mov_res = cursor.fetchone()
        ingresos_extra_efe = float(mov_res[0])
        egresos_efe = float(mov_res[1])
        egresos_total = float(mov_res[2])

        productos_turno = _desglose_productos(cursor, "WHERE v.turno_id = ?", [turno_id])

        esperado_efectivo = apertura + desglose["Efectivo"] + ingresos_extra_efe - egresos_efe
        digital_total = desglose["Nequi"] + desglose["Daviplata"] + desglose["Transferencia"] + desglose["Datáfono"]

        return {
            "turno_id": turno_id,
            "apertura": apertura,
            "fecha_apertura": turno_info[1] if turno_info else "",
            "fecha_cierre": turno_info[2] if turno_info else "",
            "cierre_real": turno_info[3] if turno_info else None,
            "cierre_esperado": turno_info[4] if turno_info else None,
            "diferencia": turno_info[5] if turno_info else None,
            "estado": turno_info[6] if turno_info else "",
            "cajero": turno_info[7] if turno_info else "",
            "transacciones": int(res[1]),
            "lineas": int(res[0]),
            "total_ventas": float(res[2]),
            "descuentos": float(res[3]),
            "propinas": float(res[4]),
            "cortesias": int(res[5]),
            "utilidad": float(res[6]),
            "efectivo": desglose["Efectivo"],
            "nequi": desglose["Nequi"],
            "daviplata": desglose["Daviplata"],
            "transferencia": desglose["Transferencia"],
            "datafono": desglose["Datáfono"],
            "fiado": desglose["Fiado"],
            "otros": desglose["Otros"],
            "digital_total": digital_total,
            "ingresos_extra_efectivo": ingresos_extra_efe,
            "egresos_efectivo": egresos_efe,
            "egresos_total": egresos_total,
            "esperado_efectivo": esperado_efectivo,
            "productos_turno": productos_turno,
        }


def cerrar_turno_caja_mejorado(turno_id, monto_cierre_real):
    resumen = obtener_resumen_turno(turno_id)
    esperado = resumen["esperado_efectivo"]
    diferencia = float(monto_cierre_real) - esperado

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE turnos_caja
            SET fecha_cierre = datetime('now', 'localtime'),
                monto_cierre_esperado = ?,
                monto_cierre_real = ?,
                diferencia = ?,
                estado = 'Cerrado'
            WHERE id = ?
        """, (esperado, float(monto_cierre_real), diferencia, turno_id))
        conn.commit()
    return True, "Turno cerrado exitosamente.", esperado, diferencia


def cerrar_turno_caja(turno_id, monto_cierre_real):
    ok, msg, _esp, _dif = cerrar_turno_caja_mejorado(turno_id, monto_cierre_real)
    return ok, msg


def obtener_historial_turnos(limite=30):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT tc.id, COALESCE(u.nombre, u.usuario, 'Admin'), tc.fecha_apertura, tc.fecha_cierre,
                   tc.monto_apertura, COALESCE(tc.monto_cierre_esperado, 0), COALESCE(tc.monto_cierre_real, 0),
                   COALESCE(tc.diferencia, 0), tc.estado
            FROM turnos_caja tc
            LEFT JOIN usuarios u ON tc.usuario_id = u.id
            ORDER BY tc.id DESC
            LIMIT ?
        """, (limite,))
        return cursor.fetchall()


# ==========================================
# CRÉDITOS / FIADOS Y ABONOS
# ==========================================

def obtener_cuentas_cobrar():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, cliente_nombre, monto_total, saldo_pendiente, estado,
                   fecha_registro, COALESCE(cliente_telefono, ''), COALESCE(notas, '')
            FROM cuentas_cobrar
            ORDER BY CASE WHEN estado = 'Pendiente' THEN 0 ELSE 1 END, fecha_registro DESC
        """)
        return cursor.fetchall()


def registrar_abono_cuenta(cuenta_id, monto, metodo_pago="Efectivo"):
    monto = float(monto)
    if monto <= 0:
        return False, "El monto del abono debe ser mayor a 0.", 0.0

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT cliente_nombre, saldo_pendiente, estado FROM cuentas_cobrar WHERE id = ?", (cuenta_id,))
        res = cursor.fetchone()
        if not res:
            return False, "Cuenta no encontrada.", 0.0
        cliente_nombre, saldo_actual, estado = res
        if estado == "Pagado" or saldo_actual <= 0:
            return False, "Esta cuenta ya está pagada.", 0.0

        monto_aplicado = min(monto, saldo_actual)
        nuevo_saldo = max(0.0, saldo_actual - monto_aplicado)
        nuevo_estado = "Pagado" if nuevo_saldo <= 0.01 else "Pendiente"
        if nuevo_estado == "Pagado":
            nuevo_saldo = 0.0

        cursor.execute("INSERT INTO abonos (cuenta_id, monto, metodo_pago) VALUES (?, ?, ?)", (cuenta_id, monto_aplicado, metodo_pago))
        cursor.execute("UPDATE cuentas_cobrar SET saldo_pendiente = ?, estado = ? WHERE id = ?", (nuevo_saldo, nuevo_estado, cuenta_id))

        # Registrar ingreso en turno abierto si existe
        cursor.execute("SELECT id FROM turnos_caja WHERE estado = 'Abierto' ORDER BY id DESC LIMIT 1")
        res_turno = cursor.fetchone()
        if res_turno:
            cursor.execute(
                "INSERT INTO movimientos_caja (turno_id, tipo, monto, descripcion, metodo_pago) VALUES (?, 'Ingreso', ?, ?, ?)",
                (res_turno[0], monto_aplicado, f"Abono fiado #{cuenta_id} ({cliente_nombre}) [{metodo_pago}]", metodo_pago),
            )
        conn.commit()
        return True, f"Abono de ${monto_aplicado:,.0f} ({metodo_pago}) registrado.", nuevo_saldo


def obtener_abonos_cuenta(cuenta_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, fecha, monto, metodo_pago FROM abonos WHERE cuenta_id = ? ORDER BY fecha DESC",
            (cuenta_id,),
        )
        return cursor.fetchall()


# ==========================================
# MESAS, BARRA Y DOMICILIOS (CUENTAS ABIERTAS)
# ==========================================

def obtener_mesas(tipo=None):
    """Retorna lista de dicts con estado, cantidad de ítems y subtotal acumulado de cada mesa/barra/domicilio."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        params = []
        where_sql = ""
        if tipo and tipo != "Todas":
            where_sql = "WHERE m.tipo = ?"
            params.append(tipo)

        cursor.execute(f"""
            SELECT m.id, m.nombre, m.tipo, m.estado, COALESCE(m.cliente_nombre, ''),
                   COALESCE(m.cliente_telefono, ''), COALESCE(m.direccion, ''),
                   COALESCE(m.domiciliario, ''), COALESCE(m.costo_domicilio, 0.0),
                   COALESCE(m.mesero, ''), m.fecha_apertura, COALESCE(m.notas, ''),
                   COALESCE(SUM(mi.cantidad), 0) AS total_items,
                   COALESCE(SUM(mi.precio * mi.cantidad), 0.0) AS subtotal,
                   COALESCE(SUM(CASE WHEN mi.impreso_comanda = 0 THEN mi.cantidad ELSE 0 END), 0) AS pendientes_comanda
            FROM mesas m
            LEFT JOIN mesa_items mi ON mi.mesa_id = m.id
            {where_sql}
            GROUP BY m.id
            ORDER BY
                CASE m.tipo WHEN 'Mesa' THEN 1 WHEN 'Barra' THEN 2 ELSE 3 END,
                CASE m.estado WHEN 'Ocupada' THEN 0 ELSE 1 END,
                m.id ASC
        """, params)
        rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "nombre": r[1],
                "tipo": r[2],
                "estado": r[3],
                "cliente_nombre": r[4],
                "cliente_telefono": r[5],
                "direccion": r[6],
                "domiciliario": r[7],
                "costo_domicilio": float(r[8]),
                "mesero": r[9],
                "fecha_apertura": r[10],
                "notas": r[11],
                "total_items": int(r[12]),
                "subtotal": float(r[13]),
                "pendientes_comanda": int(r[14]),
            }
            for r in rows
        ]


def obtener_mesa_por_id(mesa_id):
    mesas = obtener_mesas()
    return next((m for m in mesas if m["id"] == mesa_id), None)


def crear_mesa(nombre, tipo="Mesa"):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO mesas (nombre, tipo, estado) VALUES (?, ?, 'Libre')", (nombre.strip(), tipo))
            conn.commit()
            return True, f"{tipo} '{nombre}' creada.", cursor.lastrowid
        except sqlite3.IntegrityError:
            return False, f"Ya existe una mesa/espacio llamado '{nombre}'.", None


def eliminar_mesa(mesa_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT estado FROM mesas WHERE id = ?", (mesa_id,))
        r = cursor.fetchone()
        if not r:
            return False, "Mesa no encontrada."
        if r[0] == "Ocupada":
            return False, "No puedes eliminar una mesa ocupada. Cóbrala o libérala primero."
        cursor.execute("DELETE FROM mesas WHERE id = ?", (mesa_id,))
        conn.commit()
        return True, "Mesa eliminada."


def abrir_mesa(mesa_id, cliente_nombre="", mesero="", cliente_telefono="", direccion="", domiciliario="", costo_domicilio=0.0, notas=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE mesas
            SET estado = 'Ocupada',
                cliente_nombre = ?,
                mesero = ?,
                cliente_telefono = ?,
                direccion = ?,
                domiciliario = ?,
                costo_domicilio = ?,
                notas = ?,
                fecha_apertura = COALESCE(fecha_apertura, datetime('now', 'localtime'))
            WHERE id = ?
        """, (cliente_nombre.strip(), mesero.strip(), cliente_telefono.strip(), direccion.strip(), domiciliario.strip(), float(costo_domicilio or 0), notas.strip(), mesa_id))
        conn.commit()
        return True


def crear_domicilio(cliente_nombre, cliente_telefono, direccion, domiciliario="", costo_domicilio=0.0, notas=""):
    """Crea una cuenta abierta de tipo Domicilio para seguimiento hasta el regreso del domiciliario."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM mesas WHERE tipo = 'Domicilio'")
        seq = cursor.fetchone()[0] + 1
        etiqueta = f"Dom #{seq} - {cliente_nombre.strip()[:14]}" if cliente_nombre.strip() else f"Domicilio #{seq}"
        # Garantizar nombre único
        cursor.execute("SELECT id FROM mesas WHERE nombre = ?", (etiqueta,))
        if cursor.fetchone():
            etiqueta = f"{etiqueta} ({uuid.uuid4().hex[:3].upper()})"

        cursor.execute("""
            INSERT INTO mesas (nombre, tipo, estado, cliente_nombre, cliente_telefono, direccion, domiciliario, costo_domicilio, fecha_apertura, notas)
            VALUES (?, 'Domicilio', 'Ocupada', ?, ?, ?, ?, ?, datetime('now', 'localtime'), ?)
        """, (etiqueta, cliente_nombre.strip(), cliente_telefono.strip(), direccion.strip(), domiciliario.strip(), float(costo_domicilio or 0), notas.strip()))
        mesa_id = cursor.lastrowid
        conn.commit()
        return True, etiqueta, mesa_id


def obtener_items_mesa(mesa_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, producto_id, codigo, nombre, precio, cantidad, COALESCE(nota, ''), COALESCE(impreso_comanda, 0), fecha_agregado
            FROM mesa_items
            WHERE mesa_id = ?
            ORDER BY id ASC
        """, (mesa_id,))
        return [
            {
                "item_id": r[0],
                "id": r[1],
                "codigo": r[2] or "",
                "nombre": r[3],
                "precio": float(r[4]),
                "cantidad": int(r[5]),
                "nota": r[6],
                "impreso_comanda": int(r[7]),
                "fecha_agregado": r[8],
            }
            for r in cursor.fetchall()
        ]


def agregar_item_mesa(mesa_id, producto_id, codigo, nombre, precio, cantidad=1, nota=""):
    cantidad = int(cantidad)
    if cantidad <= 0:
        return False, "La cantidad debe ser mayor a 0."

    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        disponible = obtener_stock_disponible_producto(producto_id, cursor)
        cursor.execute("SELECT COALESCE(SUM(cantidad), 0) FROM mesa_items WHERE mesa_id = ? AND producto_id = ?", (mesa_id, producto_id))
        en_mesa = int(cursor.fetchone()[0])
        if en_mesa + cantidad > disponible:
            return False, f"Stock insuficiente para '{nombre}'. Disponible: {disponible}."

        # Asegurar mesa marcada como Ocupada
        cursor.execute("""
            UPDATE mesas
            SET estado = 'Ocupada', fecha_apertura = COALESCE(fecha_apertura, datetime('now', 'localtime'))
            WHERE id = ?
        """, (mesa_id,))

        nota_clean = (nota or "").strip()
        # Si existe una línea sin comandar con mismo producto, precio y nota, sumar cantidad
        cursor.execute("""
            SELECT id, cantidad FROM mesa_items
            WHERE mesa_id = ? AND producto_id = ? AND precio = ? AND COALESCE(nota, '') = ? AND impreso_comanda = 0
            LIMIT 1
        """, (mesa_id, producto_id, float(precio), nota_clean))
        existente = cursor.fetchone()
        if existente:
            cursor.execute("UPDATE mesa_items SET cantidad = ? WHERE id = ?", (existente[1] + cantidad, existente[0]))
        else:
            cursor.execute("""
                INSERT INTO mesa_items (mesa_id, producto_id, codigo, nombre, precio, cantidad, nota, impreso_comanda)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """, (mesa_id, producto_id, codigo or "", nombre, float(precio), cantidad, nota_clean))

        conn.commit()
        return True, "Ítem agregado a la cuenta."


def actualizar_cantidad_item_mesa(item_id, nueva_cantidad):
    nueva_cantidad = int(nueva_cantidad)
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if nueva_cantidad <= 0:
            cursor.execute("DELETE FROM mesa_items WHERE id = ?", (item_id,))
        else:
            cursor.execute("SELECT producto_id, nombre FROM mesa_items WHERE id = ?", (item_id,))
            r = cursor.fetchone()
            if not r:
                return False, "Ítem no encontrado."
            disponible = obtener_stock_disponible_producto(r[0], cursor)
            if nueva_cantidad > disponible:
                return False, f"Stock insuficiente ({disponible} disponibles)."
            cursor.execute("UPDATE mesa_items SET cantidad = ? WHERE id = ?", (nueva_cantidad, item_id))
        conn.commit()
        return True, "Cantidad actualizada."


def eliminar_item_mesa(item_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM mesa_items WHERE id = ?", (item_id,))
        conn.commit()
        return True


def marcar_comanda_impresa(mesa_id):
    """Obtiene los ítems pendientes de comanda (impreso_comanda = 0) y los marca como impresos."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, nombre, cantidad, COALESCE(nota, '')
            FROM mesa_items
            WHERE mesa_id = ? AND impreso_comanda = 0
            ORDER BY id ASC
        """, (mesa_id,))
        pendientes = cursor.fetchall()
        if pendientes:
            cursor.execute("UPDATE mesa_items SET impreso_comanda = 1 WHERE mesa_id = ? AND impreso_comanda = 0", (mesa_id,))
            conn.commit()
        return pendientes


def mover_o_unir_mesa(origen_id, destino_id):
    """Mueve todos los ítems de origen_id a destino_id (sirve para cambiar de mesa o unir dos cuentas)."""
    if origen_id == destino_id:
        return False, "La mesa origen y destino son iguales."
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT cliente_nombre, mesero, fecha_apertura FROM mesas WHERE id = ?", (origen_id,))
        orig = cursor.fetchone()
        if not orig:
            return False, "Mesa origen no encontrada."

        cursor.execute("UPDATE mesa_items SET mesa_id = ? WHERE mesa_id = ?", (destino_id, origen_id))
        cursor.execute("""
            UPDATE mesas
            SET estado = 'Ocupada',
                cliente_nombre = CASE WHEN COALESCE(cliente_nombre, '') = '' THEN ? ELSE cliente_nombre END,
                mesero = CASE WHEN COALESCE(mesero, '') = '' THEN ? ELSE mesero END,
                fecha_apertura = COALESCE(fecha_apertura, ?, datetime('now', 'localtime'))
            WHERE id = ?
        """, (orig[0] or "", orig[1] or "", orig[2], destino_id))
        cursor.execute("""
            UPDATE mesas
            SET estado = 'Libre', cliente_nombre = '', cliente_telefono = '', direccion = '',
                domiciliario = '', costo_domicilio = 0.0, mesero = '', fecha_apertura = NULL, notas = ''
            WHERE id = ?
        """, (origen_id,))
        conn.commit()
        return True, "Cuenta transferida correctamente."


def liberar_mesa(mesa_id):
    """Limpia los ítems y libera la mesa (si es Domicilio, la elimina al cerrarse)."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT tipo FROM mesas WHERE id = ?", (mesa_id,))
        r = cursor.fetchone()
        if not r:
            return
        cursor.execute("DELETE FROM mesa_items WHERE mesa_id = ?", (mesa_id,))
        if r[0] == "Domicilio":
            cursor.execute("DELETE FROM mesas WHERE id = ?", (mesa_id,))
        else:
            cursor.execute("""
                UPDATE mesas
                SET estado = 'Libre', cliente_nombre = '', cliente_telefono = '', direccion = '',
                    domiciliario = '', costo_domicilio = 0.0, mesero = '', fecha_apertura = NULL, notas = ''
                WHERE id = ?
            """, (mesa_id,))
        conn.commit()


# ==========================================
# SINCRONIZACIÓN NUBE, CLIENTES, DEVOLUCIONES Y KARDEX
# ==========================================

def obtener_ventas_no_sincronizadas():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT v.id, p.codigo, p.nombre, v.cantidad, v.precio_unitario, v.total, v.fecha, v.metodo_pago, COALESCE(v.descuento, 0), v.cliente_nombre, COALESCE(v.impuestos, 0)
            FROM ventas v
            JOIN productos p ON v.producto_id = p.id
            WHERE v.sincronizado = 0
        """)
        return cursor.fetchall()


def confirmar_ventas(ruta, lote):
    # Una devolución durante la petición debe permanecer pendiente de envío.
    with closing(sqlite3.connect(ruta)) as db, db:
        changed = db.executemany("UPDATE ventas SET sincronizado=1 WHERE id=? AND cantidad=? AND total=? AND fecha=?",
                       [(v[0],v[3],v[5],v[6]) for v in lote])
        return changed.rowcount == len(lote)


def marcar_venta_sincronizada(venta_id):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE ventas SET sincronizado = 1 WHERE id = ?", (venta_id,))
        conn.commit()


def obtener_todos_productos():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, codigo, nombre, categoria, precio_venta, stock, stock_minimo FROM productos")
        return cursor.fetchall()


def obtener_productos_stock_bajo():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, codigo, nombre, stock, stock_minimo
            FROM productos
            WHERE COALESCE(es_combo, 0) = 0 AND stock <= stock_minimo
            ORDER BY stock ASC
        """)
        return cursor.fetchall()


def devolucion_parcial(venta_id, cantidad_devolver, usuario_id=1):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute("SELECT producto_id, cantidad, total FROM ventas WHERE id = ?", (venta_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Venta no encontrada."

            producto_id, cant_original, total_original = res
            if cantidad_devolver >= cant_original:
                return False, f"Para devolver todo ({cant_original} unidades), usa 'Anular Venta'."
            if cantidad_devolver <= 0:
                return False, "La cantidad a devolver debe ser mayor a 0."

            cursor.execute("SELECT nombre, stock, COALESCE(es_combo, 0) FROM productos WHERE id = ?", (producto_id,))
            res_p = cursor.fetchone()
            p_nombre, stock_anterior, es_combo = res_p

            nueva_cantidad = cant_original - cantidad_devolver
            factor = nueva_cantidad / cant_original
            _ajustar_fiado_devolucion(cursor, venta_id, total_original * (1 - factor), False)
            cursor.execute("""
                UPDATE ventas SET sincronizado=0, cantidad=?, total=total*?, descuento=descuento*?,
                    impuestos=impuestos*?, propina=propina*?, valor_domicilio=valor_domicilio*?
                WHERE id=?
            """, (nueva_cantidad, factor, factor, factor, factor, factor, venta_id))
            cursor.execute("UPDATE ventas_pagos SET monto=monto*? WHERE venta_id=?", (factor, venta_id))

            if es_combo == 1:
                cursor.execute("SELECT producto_id, cantidad FROM combos_detalle WHERE combo_id = ?", (producto_id,))
                for cid, c_cant in cursor.fetchall():
                    dev = c_cant * cantidad_devolver
                    cursor.execute("SELECT stock FROM productos WHERE id = ?", (cid,))
                    cs_ant = cursor.fetchone()[0]
                    _devolver_lotes(cursor, venta_id, cid, dev, usuario_id)
                    cs_nue = cs_ant + dev
                    cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (cs_nue, cid))
                    registrar_movimiento_inventario(cursor, cid, 'Entrada', dev, f'Devolución Parcial Combo: {p_nombre}', cs_ant, cs_nue, usuario_id)
            else:
                _devolver_lotes(cursor, venta_id, producto_id, cantidad_devolver, usuario_id)
                stock_nuevo = stock_anterior + cantidad_devolver
                cursor.execute("UPDATE productos SET stock = ? WHERE id = ?", (stock_nuevo, producto_id))
                registrar_movimiento_inventario(cursor, producto_id, 'Entrada', cantidad_devolver, 'Devolución Parcial', stock_anterior, stock_nuevo, usuario_id)

            conn.commit()
            return True, f"Devolución parcial exitosa: {cantidad_devolver} unidades devueltas al inventario."
        except Exception as e:
            conn.rollback()
            return False, f"Error: {str(e)}"


def obtener_clientes(filtro=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        if filtro:
            q = f"%{filtro}%"
            cursor.execute("SELECT id, nombre, identificacion, telefono, email, direccion FROM clientes WHERE nombre LIKE ? OR identificacion LIKE ? OR telefono LIKE ? ORDER BY nombre", (q, q, q))
        else:
            cursor.execute("SELECT id, nombre, identificacion, telefono, email, direccion FROM clientes ORDER BY nombre")
        return cursor.fetchall()


def insertar_cliente(nombre, identificacion="", telefono="", email="", direccion="", notas=""):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO clientes (nombre, identificacion, telefono, email, direccion, notas) VALUES (?, ?, ?, ?, ?, ?)",
            (nombre, identificacion, telefono, email, direccion, notas),
        )
        conn.commit()
        return True, "Cliente guardado."


def guardar_cliente(nombre, identificacion, telefono, email, direccion):
    return insertar_cliente(nombre, identificacion, telefono, email, direccion, "")


def buscar_cliente_por_identificacion(identificacion):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, identificacion, telefono, email, direccion FROM clientes WHERE identificacion = ?", (identificacion,))
        return cursor.fetchone()


def buscar_clientes_autocompletar(texto):
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT nombre, identificacion FROM clientes WHERE nombre LIKE ? OR identificacion LIKE ? LIMIT 8", (f"%{texto}%", f"%{texto}%"))
        return cursor.fetchall()


# --- KARDEX DE INVENTARIO ---

def registrar_movimiento_inventario(cursor, producto_id, tipo, cantidad, motivo, stock_anterior, stock_nuevo, usuario_id=1):
    """Inserta un registro de movimiento de stock en la tabla de auditoría movimientos_inventario."""
    cursor.execute("""
        INSERT INTO movimientos_inventario (producto_id, tipo, cantidad, motivo, stock_anterior, stock_nuevo, usuario_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (producto_id, tipo, cantidad, motivo, stock_anterior, stock_nuevo, usuario_id))


def obtener_kardex_producto(producto_id):
    """Consulta el historial cronológico completo de movimientos de inventario para un producto."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT m.fecha, m.tipo, m.cantidad, m.stock_anterior, m.stock_nuevo, m.motivo, COALESCE(u.usuario, 'Sistema')
            FROM movimientos_inventario m
            LEFT JOIN usuarios u ON m.usuario_id = u.id
            WHERE m.producto_id = ?
            ORDER BY m.fecha DESC, m.id DESC
        """, (producto_id,))
        return cursor.fetchall()


def modificar_codigo_producto(producto_id, nuevo_codigo):
    """Modifica el código de un producto en la base de datos."""
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE productos SET codigo = ? WHERE id = ?", (nuevo_codigo, producto_id))
        conn.commit()


# ==========================================
# GESTIÓN MULTI-NEGOCIO LOCAL (AISLADA POR SQLITE)
# ==========================================

def _negocios_root_dir():
    return os.path.dirname(os.path.abspath(obtener_ruta_db()))


def _negocios_registry_path():
    return os.path.join(_negocios_root_dir(), "negocios.json")


def _slug_negocio(nombre):
    base = unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:32]
    return slug or "negocio"


def _resolver_ruta_negocio(entry):
    root = _negocios_root_dir()
    if not entry or entry.get("principal"):
        return os.path.abspath(obtener_ruta_db())
    rel = str(entry.get("db_rel") or "").replace("\\", "/")
    cand = os.path.realpath(os.path.join(root, rel))
    base = os.path.realpath(root)
    if cand.startswith(base + os.sep):
        return cand
    return os.path.abspath(obtener_ruta_db())


def _leer_meta_db(db_path):
    """Lee nombre, licencia, conteo de productos/usuarios/ventas, vínculo nube y WhatsApp sin mutar DB_NAME."""
    info = {
        "nombre_db": "",
        "tipo_negocio": "Estanco / Resto-bar",
        "whatsapp_dueno": "",
        "local_id": "",
        "lic_estado": "SIN_ACTIVAR",
        "lic_plan": "",
        "lic_vence": "",
        "supabase_negocio_id": "",
        "supabase_email": "",
        "num_productos": 0,
        "num_usuarios": 0,
        "num_ventas": 0,
        "num_clientes": 0,
        "num_turnos": 0,
    }
    if not os.path.isfile(db_path):
        return info
    try:
        with sqlite3.connect(db_path) as conn:
            cur = conn.cursor()
            try:
                row = cur.execute(
                    "SELECT nombre_empresa, COALESCE(whatsapp_dueno, ''), COALESCE(tipo_negocio, 'Estanco / Resto-bar') FROM configuracion WHERE id = 1"
                ).fetchone()
                if row:
                    info["nombre_db"] = row[0] or ""
                    info["whatsapp_dueno"] = row[1] or ""
                    info["tipo_negocio"] = row[2] or "Estanco / Resto-bar"
            except Exception:
                try:
                    row = cur.execute("SELECT nombre_empresa, COALESCE(whatsapp_dueno, '') FROM configuracion WHERE id = 1").fetchone()
                    if row:
                        info["nombre_db"] = row[0] or ""
                        info["whatsapp_dueno"] = row[1] or ""
                except Exception:
                    pass
            try:
                metas = dict(cur.execute("SELECT clave, valor FROM sistema_meta").fetchall())
                info["local_id"] = metas.get("local.id") or ""
                info["lic_estado"] = metas.get("local.license_status") or "SIN_ACTIVAR"
                info["lic_plan"] = metas.get("local.license_plan") or ""
                info["lic_vence"] = metas.get("local.license_expires_at") or ""
                info["supabase_negocio_id"] = metas.get("supabase.negocio_id") or ""
                info["supabase_email"] = metas.get("supabase.email") or ""
            except Exception:
                pass
            for key, tabla in (
                ("num_productos", "productos"),
                ("num_usuarios", "usuarios"),
                ("num_ventas", "ventas"),
                ("num_clientes", "clientes"),
                ("num_turnos", "turnos_caja"),
            ):
                try:
                    info[key] = int(cur.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0] or 0)
                except Exception:
                    pass
    except Exception:
        pass
    return info


def _leer_registro_negocios():
    root = _negocios_root_dir()
    principal_path = os.path.abspath(obtener_ruta_db())
    principal_rel = os.path.relpath(principal_path, root).replace("\\", "/")
    rpath = _negocios_registry_path()
    reg = None
    if os.path.isfile(rpath):
        try:
            with open(rpath, "r", encoding="utf-8") as f:
                reg = json.load(f)
        except Exception:
            reg = None
    if not isinstance(reg, dict) or not isinstance(reg.get("negocios"), list):
        reg = {"active_id": "principal", "negocios": []}

    principal_meta = _leer_meta_db(principal_path)
    principal_entry = next((n for n in reg["negocios"] if n.get("id") == "principal" or n.get("principal")), None)
    if principal_entry is None:
        reg["negocios"].insert(0, {
            "id": "principal",
            "nombre": principal_meta["nombre_db"] or "Local principal",
            "db_rel": principal_rel,
            "principal": True,
        })
    else:
        principal_entry["id"] = "principal"
        principal_entry["principal"] = True
        principal_entry["db_rel"] = principal_rel
        if principal_meta["nombre_db"]:
            principal_entry["nombre"] = principal_meta["nombre_db"]

    ids = {n.get("id") for n in reg["negocios"]}
    if reg.get("active_id") not in ids:
        reg["active_id"] = "principal"
    return reg


def _guardar_registro_negocios(reg):
    rpath = _negocios_registry_path()
    os.makedirs(os.path.dirname(rpath), exist_ok=True)
    tmp = rpath + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, rpath)


def obtener_negocio_activo_id():
    reg = _leer_registro_negocios()
    cur_abs = os.path.abspath(DB_NAME)
    for n in reg["negocios"]:
        if os.path.abspath(_resolver_ruta_negocio(n)) == cur_abs:
            return str(n.get("id") or "principal")
    return str(reg.get("active_id") or "principal")


def cargar_negocio_activo():
    """Activa el último negocio seleccionado en negocios.json si su BD existe."""
    global DB_NAME
    reg = _leer_registro_negocios()
    active_id = reg.get("active_id") or "principal"
    entry = next((n for n in reg["negocios"] if n.get("id") == active_id), None)
    if entry and not entry.get("principal"):
        cand = _resolver_ruta_negocio(entry)
        if os.path.isfile(cand):
            DB_NAME = cand
            return active_id
        # Si fue borrada externamente, regresar seguro al principal
        reg["active_id"] = "principal"
        _guardar_registro_negocios(reg)
    DB_NAME = os.path.abspath(obtener_ruta_db())
    return "principal"


def listar_negocios():
    reg = _leer_registro_negocios()
    active_abs = os.path.abspath(DB_NAME)
    out = []
    for n in reg["negocios"]:
        path = _resolver_ruta_negocio(n)
        meta = _leer_meta_db(path)
        out.append({
            "id": str(n.get("id")),
            "nombre": meta["nombre_db"] or str(n.get("nombre") or n.get("id")),
            "tipo_negocio": meta["tipo_negocio"],
            "principal": bool(n.get("principal")),
            "activo": os.path.abspath(path) == active_abs,
            "db_path": path,
            "whatsapp_dueno": meta["whatsapp_dueno"],
            "local_id": meta["local_id"],
            "lic_estado": meta["lic_estado"],
            "lic_plan": meta["lic_plan"],
            "lic_vence": meta["lic_vence"],
            "supabase_negocio_id": meta["supabase_negocio_id"],
            "supabase_email": meta["supabase_email"],
            "num_productos": meta["num_productos"],
            "num_usuarios": meta["num_usuarios"],
            "num_ventas": meta["num_ventas"],
            "num_clientes": meta["num_clientes"],
            "num_turnos": meta["num_turnos"],
        })
    return out


def renombrar_negocio_en_registro(negocio_id, nuevo_nombre):
    clean = str(nuevo_nombre or "").strip()
    if not clean:
        return
    reg = _leer_registro_negocios()
    changed = False
    for n in reg["negocios"]:
        if n.get("id") == negocio_id:
            n["nombre"] = clean
            changed = True
            break
    if changed:
        _guardar_registro_negocios(reg)


def propagar_meta_negocios(clave, valor):
    """Mantiene sincronizadas claves globales del creador (PIN maestro / WhatsApp soporte) en todos los negocios locales."""
    reg = _leer_registro_negocios()
    for n in reg["negocios"]:
        path = _resolver_ruta_negocio(n)
        if not os.path.isfile(path):
            continue
        try:
            with sqlite3.connect(path) as conn:
                conn.execute(
                    "INSERT INTO sistema_meta (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
                    (clave, str(valor)),
                )
                conn.commit()
        except Exception:
            pass


def cambiar_negocio_activo(negocio_id):
    global DB_NAME
    reg = _leer_registro_negocios()
    entry = next((n for n in reg["negocios"] if n.get("id") == negocio_id), None)
    if not entry:
        return False, "Negocio no encontrado.", None
    target_path = _resolver_ruta_negocio(entry)
    if not entry.get("principal") and not os.path.isfile(target_path):
        return False, "No se encontró la base de datos de ese negocio.", None
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    DB_NAME = target_path
    init_db()
    reg["active_id"] = str(entry["id"])
    _guardar_registro_negocios(reg)
    return True, f"Cambiado a {entry.get('nombre') or entry['id']}.", {"id": entry["id"], "db_path": target_path}


def crear_negocio_local(
    nombre,
    tipo_negocio="Estanco / Resto-bar",
    whatsapp_dueno="",
    admin_usuario="",
    admin_clave="",
    plan="Anual",
    fecha_vence="",
    plantilla_bar=False,
    activar_ahora=True,
    meta_copiar=None,
):
    """Crea un nuevo negocio 100% aislado en su propia BD SQLite (negocios/<slug>/ronda.db)."""
    global DB_NAME
    nom = str(nombre or "").strip()
    usr = str(admin_usuario or "").strip()
    pwd = str(admin_clave or "")
    if not nom:
        return False, "Ingresa el nombre del nuevo negocio.", None
    if not usr:
        return False, "Ingresa el usuario Administrador para este negocio.", None
    if len(pwd) < 4:
        return False, "La contraseña del Administrador debe tener al menos 4 caracteres.", None

    reg = _leer_registro_negocios()
    existing_ids = {n.get("id") for n in reg["negocios"]}
    base_slug = _slug_negocio(nom)
    slug = base_slug
    counter = 2
    while slug in existing_ids or slug == "principal":
        slug = f"{base_slug}-{counter}"
        counter += 1

    root = _negocios_root_dir()
    db_rel = os.path.join("negocios", slug, "ronda.db").replace("\\", "/")
    target_path = os.path.join(root, "negocios", slug, "ronda.db")
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    prev_db = DB_NAME
    created_ok = False
    try:
        # Leer PIN maestro y WhatsApp vendedor del negocio actual si no se pasaron
        if meta_copiar is None:
            meta_copiar = {}
            if os.path.isfile(prev_db):
                try:
                    with sqlite3.connect(prev_db) as c_prev:
                        rows = c_prev.execute(
                            "SELECT clave, valor FROM sistema_meta WHERE clave IN ('creator.master_pin_hash', 'creator.vendor_whatsapp')"
                        ).fetchall()
                        meta_copiar = dict(rows)
                except Exception:
                    pass

        DB_NAME = target_path
        init_db()

        propina = 0.0 if "Licorera" in (tipo_negocio or "") else 10.0
        guardar_configuracion(
            nombre_empresa=nom,
            propietario="",
            telefono="",
            direccion="",
            mensaje_ticket=f"¡Gracias por visitar {nom}!",
            impresora_ticket="",
            pais_operacion="Colombia",
            supabase_url="",
            supabase_key="",
            tema="Light",
            whatsapp_dueno=str(whatsapp_dueno or "").strip(),
            propina_porcentaje=propina,
            tipo_negocio=str(tipo_negocio or "Estanco / Resto-bar").strip(),
        )
        res_u = crear_usuario(usr, pwd, "Administrador", nombre=usr)
        if isinstance(res_u, tuple):
            ok_u, msg_u = bool(res_u[0]), str(res_u[1])
        else:
            ok_u, msg_u = bool(res_u), "El usuario ya existe o los datos son inválidos."
        if not ok_u:
            return False, f"No se pudo crear el usuario Administrador: {msg_u}", None

        for mk, mv in (meta_copiar or {}).items():
            guardar_meta(mk, mv)

        # Generar licencia firmada con el plan elegido
        from utils import licensing as _lic
        code, vence = _lic.generar_codigo_activacion(str(plan or "Anual"), str(fecha_vence or "").strip() or None)
        _lic.guardar_licencia_manual(estado="ACTIVA", plan=str(plan or "Anual"), fecha_vence=vence or "", codigo=code)

        if plantilla_bar:
            cargar_plantilla_estanco_bar()

        reg["negocios"].append({
            "id": slug,
            "nombre": nom,
            "db_rel": db_rel,
            "principal": False,
        })
        if activar_ahora:
            reg["active_id"] = slug
        _guardar_registro_negocios(reg)
        created_ok = True
        return True, f"Negocio '{nom}' creado correctamente.", {"id": slug, "nombre": nom, "db_path": target_path, "codigo": code, "vence": vence or ""}
    except Exception as exc:
        return False, f"Error creando el negocio: {exc}", None
    finally:
        if not (created_ok and activar_ahora):
            DB_NAME = prev_db
        if not created_ok and os.path.isdir(os.path.dirname(target_path)):
            shutil.rmtree(os.path.dirname(target_path), ignore_errors=True)


def exportar_negocio_db(negocio_id, dest_path):
    """Exporta una copia consistente SQLite (.db) del negocio seleccionado."""
    reg = _leer_registro_negocios()
    entry = next((n for n in reg["negocios"] if n.get("id") == negocio_id), None)
    if not entry:
        return False, "Negocio no encontrado."
    src = _resolver_ruta_negocio(entry)
    if not os.path.isfile(src):
        return False, "No se encontró la base de datos del negocio."
    try:
        with sqlite3.connect(src) as sconn, sqlite3.connect(dest_path) as dconn:
            sconn.backup(dconn)
        return True, f"Base de datos de '{entry.get('nombre') or negocio_id}' exportada en {dest_path}."
    except Exception as exc:
        return False, f"Error exportando BD: {exc}"


def eliminar_negocio_local(negocio_id):
    reg = _leer_registro_negocios()
    entry = next((n for n in reg["negocios"] if n.get("id") == negocio_id), None)
    if not entry:
        return False, "Negocio no encontrado."
    if entry.get("principal"):
        return False, "No se puede eliminar el local principal."
    target_path = _resolver_ruta_negocio(entry)
    if os.path.abspath(target_path) == os.path.abspath(DB_NAME):
        return False, "Primero cambia a otro negocio antes de eliminar este."
    reg["negocios"] = [n for n in reg["negocios"] if n.get("id") != negocio_id]
    if reg.get("active_id") == negocio_id:
        reg["active_id"] = "principal"
    _guardar_registro_negocios(reg)
    target_dir = os.path.dirname(target_path)
    root = os.path.realpath(_negocios_root_dir())
    if os.path.realpath(target_dir).startswith(os.path.join(root, "negocios") + os.sep):
        shutil.rmtree(target_dir, ignore_errors=True)
    return True, f"Negocio '{entry.get('nombre') or negocio_id}' eliminado."


def obtener_ruta_negocio_por_id(negocio_id):
    """Retorna (entry, abs_path) de un negocio local registrado sin cambiar DB_NAME."""
    reg = _leer_registro_negocios()
    entry = next((n for n in reg["negocios"] if str(n.get("id")) == str(negocio_id or "").strip()), None)
    if not entry:
        return None, ""
    return entry, _resolver_ruta_negocio(entry)


def obtener_productos_de_db(db_path):
    """Retorna todos los productos de una BD SQLite local (mismo formato que obtener_productos) sin mutar DB_NAME."""
    if not db_path or not os.path.isfile(db_path):
        return []
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        return cur.execute("""
            SELECT id, codigo, nombre, categoria, precio_costo, precio_venta,
                   stock, stock_minimo, margen_utilidad, unidad_medida, COALESCE(es_combo, 0),
                   COALESCE(imagen_ruta, '')
            FROM productos
            ORDER BY COALESCE(categoria, 'General'), nombre
        """).fetchall()


def leer_datos_sync_de_db(db_path):
    """Lee todos los datos operativos y metadatos de una BD SQLite local sin mutar DB_NAME."""
    datos = {
        "productos": [],
        "ventas": [],
        "clientes": [],
        "turnos_caja": [],
        "config": {
            "nombre_empresa": "",
            "tipo_negocio": "Estanco / Resto-bar",
            "whatsapp_dueno": "",
            "supabase_url": "",
            "supabase_key": "",
        },
        "meta": {},
    }
    if not db_path or not os.path.isfile(db_path):
        return datos
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        try:
            row = cur.execute("""
                SELECT nombre_empresa, COALESCE(tipo_negocio, 'Estanco / Resto-bar'),
                       COALESCE(whatsapp_dueno, ''), COALESCE(supabase_url, ''), COALESCE(supabase_key, '')
                FROM configuracion WHERE id = 1
            """).fetchone()
            if row:
                datos["config"] = {
                    "nombre_empresa": row[0] or "",
                    "tipo_negocio": row[1] or "Estanco / Resto-bar",
                    "whatsapp_dueno": row[2] or "",
                    "supabase_url": row[3] or "",
                    "supabase_key": row[4] or "",
                }
        except Exception:
            try:
                row = cur.execute("SELECT nombre_empresa, COALESCE(whatsapp_dueno, '') FROM configuracion WHERE id = 1").fetchone()
                if row:
                    datos["config"]["nombre_empresa"] = row[0] or ""
                    datos["config"]["whatsapp_dueno"] = row[1] or ""
            except Exception:
                pass
        try:
            datos["meta"] = dict(cur.execute("SELECT clave, valor FROM sistema_meta").fetchall())
        except Exception:
            datos["meta"] = {}
        try:
            datos["productos"] = cur.execute(
                "SELECT id, codigo, nombre, categoria, precio_venta, stock, stock_minimo FROM productos ORDER BY id"
            ).fetchall()
        except Exception:
            pass
        try:
            datos["clientes"] = cur.execute(
                "SELECT id, nombre, telefono, email FROM clientes ORDER BY id"
            ).fetchall()
        except Exception:
            pass
        try:
            datos["ventas"] = cur.execute("""
                SELECT v.id,
                       COALESCE(p.codigo, ''),
                       COALESCE(NULLIF(TRIM(p.nombre), ''), 'Producto #' || COALESCE(v.producto_id, 0)),
                       v.cantidad, v.precio_unitario, v.total, v.fecha,
                       v.metodo_pago, COALESCE(v.descuento, 0), v.cliente_nombre, COALESCE(v.impuestos, 0)
                FROM ventas v
                LEFT JOIN productos p ON v.producto_id = p.id
                ORDER BY v.id
            """).fetchall()
        except Exception:
            pass
        try:
            datos["turnos_caja"] = cur.execute("""
                SELECT id, caja_id, usuario_id, fecha_apertura, fecha_cierre,
                       monto_apertura, monto_cierre_esperado, monto_cierre_real, diferencia, estado
                FROM turnos_caja
                ORDER BY id
            """).fetchall()
        except Exception:
            pass
    return datos


def vincular_negocio_nube_en_db(db_path, supabase_negocio_id, supabase_url="", supabase_key="", marcar_ventas_sincronizadas=False):
    """Guarda el vínculo supabase.negocio_id (y credenciales públicas) en la BD local indicada."""
    if not db_path or not os.path.isfile(db_path) or not str(supabase_negocio_id or "").strip():
        return False
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO sistema_meta (clave, valor) VALUES ('supabase.negocio_id', ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (str(supabase_negocio_id).strip(),),
        )
        if supabase_url or supabase_key:
            try:
                cur.execute(
                    "UPDATE configuracion SET supabase_url = COALESCE(NULLIF(?, ''), supabase_url), supabase_key = COALESCE(NULLIF(?, ''), supabase_key) WHERE id = 1",
                    (str(supabase_url or "").strip(), str(supabase_key or "").strip()),
                )
            except Exception:
                pass
        if marcar_ventas_sincronizadas:
            try:
                cur.execute("UPDATE ventas SET sincronizado = 1 WHERE sincronizado = 0")
            except Exception:
                pass
        conn.commit()
    return True


def obtener_clientes_sync():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, telefono, email FROM clientes ORDER BY id")
        return cursor.fetchall()


def obtener_turnos_caja_sync():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, caja_id, usuario_id, fecha_apertura, fecha_cierre,
                   monto_apertura, monto_cierre_esperado, monto_cierre_real, diferencia, estado
            FROM turnos_caja
            ORDER BY id
        """)
        return cursor.fetchall()


def contar_registros_operativos():
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        p = cursor.execute("SELECT COUNT(*) FROM productos").fetchone()[0]
        v = cursor.execute("SELECT COUNT(*) FROM ventas").fetchone()[0]
        return int(p or 0), int(v or 0)


def upsert_usuario_nube(email, clave, rol="Administrador", nombre=""):
    """Crea o actualiza el usuario autenticado por Supabase Auth en SQLite local (modo offline)."""
    em = str(email or "").strip().lower()
    if not em:
        return None
    rol_val = rol if rol in ("Administrador", "Cajero", "Mesero") else "Administrador"
    nom_val = str(nombre or "").strip() or em.split("@")[0]
    clave_hash = hash_clave(clave)
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        row = cursor.execute("SELECT id FROM usuarios WHERE lower(usuario) = ?", (em,)).fetchone()
        if row:
            uid = int(row[0])
            cursor.execute(
                "UPDATE usuarios SET usuario = ?, nombre = ?, clave = ?, rol = ? WHERE id = ?",
                (em, nom_val, clave_hash, rol_val, uid),
            )
        else:
            cursor.execute(
                "INSERT INTO usuarios (nombre, usuario, clave, rol) VALUES (?, ?, ?, ?)",
                (nom_val, em, clave_hash, rol_val),
            )
            uid = int(cursor.lastrowid)
        conn.commit()
    return {"id": uid, "usuario": em, "rol": rol_val, "nombre": nom_val}


def asegurar_negocio_nube_local(slug, nombre, tipo_negocio="Estanco / Resto-bar", whatsapp_dueno=""):
    """Selecciona o crea una BD local aislada para un negocio de Supabase sin mezclar locales."""
    global DB_NAME
    slug_norm = _slug_negocio(slug or nombre or "negocio-nube")
    nom = str(nombre or slug_norm).strip()
    reg = _leer_registro_negocios()
    existing = next((n for n in reg["negocios"] if n.get("id") == slug_norm), None)

    if existing:
        target_path = _resolver_ruta_negocio(existing)
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        changed = os.path.abspath(DB_NAME) != os.path.abspath(target_path)
        DB_NAME = target_path
        init_db()
        reg["active_id"] = str(existing["id"])
        existing["nombre"] = nom
        _guardar_registro_negocios(reg)
        return True, {"id": slug_norm, "nombre": nom, "db_path": target_path, "switched": changed}

    # Si es el negocio principal vacío (sin usuarios ni productos), reutilizarlo en lugar de duplicar
    try:
        if (
            reg.get("active_id") == "principal"
            and obtener_cantidad_usuarios() == 0
            and contar_registros_operativos() == (0, 0)
        ):
            for n in reg["negocios"]:
                if n.get("id") == "principal":
                    n["nombre"] = nom
                    break
            _guardar_registro_negocios(reg)
            return True, {"id": "principal", "nombre": nom, "db_path": DB_NAME, "switched": False}
    except Exception:
        pass

    prev_db = DB_NAME
    meta_copiar = {}
    if os.path.isfile(prev_db):
        try:
            with sqlite3.connect(prev_db) as c_prev:
                rows = c_prev.execute(
                    "SELECT clave, valor FROM sistema_meta WHERE clave IN ('creator.master_pin_hash', 'creator.vendor_whatsapp')"
                ).fetchall()
                meta_copiar = dict(rows)
        except Exception:
            pass

    root = _negocios_root_dir()
    db_rel = os.path.join("negocios", slug_norm, "ronda.db").replace("\\", "/")
    target_path = os.path.join(root, "negocios", slug_norm, "ronda.db")
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    DB_NAME = target_path
    init_db()
    propina = 0.0 if "Licorera" in (tipo_negocio or "") else 10.0
    guardar_configuracion(
        nombre_empresa=nom,
        propietario="",
        telefono="",
        direccion="",
        mensaje_ticket=f"¡Gracias por visitar {nom}!",
        impresora_ticket="",
        pais_operacion="Colombia",
        supabase_url="",
        supabase_key="",
        tema="Light",
        whatsapp_dueno=str(whatsapp_dueno or "").strip(),
        propina_porcentaje=propina,
        tipo_negocio=str(tipo_negocio or "Estanco / Resto-bar").strip(),
    )
    for mk, mv in meta_copiar.items():
        guardar_meta(mk, mv)

    reg["negocios"].append({
        "id": slug_norm,
        "nombre": nom,
        "db_rel": db_rel,
        "principal": False,
    })
    reg["active_id"] = slug_norm
    _guardar_registro_negocios(reg)
    return True, {"id": slug_norm, "nombre": nom, "db_path": target_path, "switched": True}


def _iso_a_sqlite_local(valor):
    if not valor:
        return None
    txt = str(valor).strip()
    if not txt:
        return None
    txt = txt.replace("T", " ").replace("Z", "")
    if "+" in txt[10:]:
        txt = txt[: txt.rfind("+")]
    return txt[:19]


def aplicar_pull_nube(productos_rows=None, ventas_rows=None, clientes_rows=None, turnos_rows=None):
    """Aplica registros descargados de Supabase sin borrar ventas locales pendientes (sincronizado=0)."""
    res = {"productos": 0, "ventas": 0, "clientes": 0, "turnos_caja": 0}
    with sqlite3.connect(DB_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")

        # 1. Productos
        for p in (productos_rows or []):
            pid = int(p.get("id") or 0)
            if pid <= 0:
                continue
            raw_cod = str(p.get("codigo") or "").strip()
            cod = raw_cod if raw_cod else None
            nom = str(p.get("nombre") or f"Producto #{pid}").strip()
            cat = str(p.get("categoria") or "").strip()
            pv = float(p.get("precio_venta") or 0.0)
            st = int(p.get("stock") or 0)
            st_min = int(p.get("stock_minimo") if p.get("stock_minimo") is not None else 3)

            # Evitar choque UNIQUE(codigo) con otro ID
            if cod:
                other = cursor.execute("SELECT id FROM productos WHERE codigo = ? AND id != ?", (cod, pid)).fetchone()
                if other:
                    cod = f"{cod}-{pid}"

            existing = cursor.execute("SELECT id FROM productos WHERE id = ?", (pid,)).fetchone()
            if existing:
                cursor.execute(
                    """
                    UPDATE productos
                    SET codigo = ?, nombre = ?, categoria = ?, precio_venta = ?,
                        stock = CASE WHEN EXISTS(SELECT 1 FROM ubicaciones WHERE producto_id=productos.id)
                                     THEN stock ELSE ? END, stock_minimo = ?
                    WHERE id = ?
                    """,
                    (cod, nom, cat, pv, st, st_min, pid),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO productos (id, codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo)
                    VALUES (?, ?, ?, ?, 0.0, ?, ?, ?)
                    """,
                    (pid, cod, nom, cat, pv, st, st_min),
                )
            res["productos"] += 1

        # 2. Clientes
        for c in (clientes_rows or []):
            cid = int(c.get("id") or 0)
            if cid <= 0:
                continue
            nom = str(c.get("nombre") or "").strip()
            if not nom:
                continue
            tel = str(c.get("telefono") or "").strip()
            em = str(c.get("email") or "").strip()
            existing = cursor.execute("SELECT id FROM clientes WHERE id = ?", (cid,)).fetchone()
            if existing:
                cursor.execute(
                    "UPDATE clientes SET nombre = ?, telefono = ?, email = ? WHERE id = ?",
                    (nom, tel, em, cid),
                )
            else:
                cursor.execute(
                    "INSERT INTO clientes (id, nombre, telefono, email) VALUES (?, ?, ?, ?)",
                    (cid, nom, tel, em),
                )
            res["clientes"] += 1

        # 3. Ventas (no pisar ventas locales aún pendientes de subir)
        pending_ids = {
            int(r[0]) for r in cursor.execute("SELECT id FROM ventas WHERE sincronizado = 0").fetchall()
        }
        for v in (ventas_rows or []):
            vid = int(v.get("id") or 0)
            if vid <= 0 or vid in pending_ids:
                continue
            if cursor.execute("SELECT id FROM ventas WHERE id = ?", (vid,)).fetchone():
                continue

            cod = str(v.get("codigo") or "").strip()
            nom = str(v.get("nombre") or "").strip()
            prod_row = None
            if cod:
                prod_row = cursor.execute("SELECT id, precio_costo FROM productos WHERE codigo = ?", (cod,)).fetchone()
            if not prod_row and nom:
                prod_row = cursor.execute("SELECT id, precio_costo FROM productos WHERE nombre = ?", (nom,)).fetchone()
            if not prod_row:
                prod_row = cursor.execute("SELECT id, precio_costo FROM productos ORDER BY id LIMIT 1").fetchone()
            if not prod_row:
                cursor.execute(
                    "INSERT INTO productos (codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo) VALUES (?, ?, '', 0.0, ?, 0, 0)",
                    (cod or f"IMP-{vid}", nom or f"Producto #{vid}", float(v.get("precio_unitario") or 0.0)),
                )
                prod_id, prod_costo = int(cursor.lastrowid), 0.0
            else:
                prod_id, prod_costo = int(prod_row[0]), float(prod_row[1] or 0.0)

            fecha_sql = _iso_a_sqlite_local(v.get("fecha"))
            cursor.execute(
                """
                INSERT INTO ventas (
                    id, producto_id, cantidad, precio_unitario, precio_costo_unitario, total,
                    metodo_pago, fecha, cliente_nombre, impuestos, descuento, sincronizado
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now', 'localtime')), ?, ?, ?, 1)
                """,
                (
                    vid,
                    prod_id,
                    int(v.get("cantidad") or 1),
                    float(v.get("precio_unitario") or 0.0),
                    prod_costo,
                    float(v.get("total") or 0.0),
                    str(v.get("metodo_pago") or "Efectivo"),
                    fecha_sql,
                    str(v.get("cliente_nombre") or ""),
                    float(v.get("impuestos") or 0.0),
                    float(v.get("descuento") or 0.0),
                ),
            )
            res["ventas"] += 1

        # 4. Turnos de caja
        caja_row = cursor.execute("SELECT id FROM cajas ORDER BY id LIMIT 1").fetchone()
        if caja_row:
            default_caja_id = int(caja_row[0])
        else:
            cursor.execute("INSERT INTO cajas (nombre, ubicacion, activa) VALUES ('Caja Principal', 'Mostrador', 1)")
            default_caja_id = int(cursor.lastrowid)
        user_row = cursor.execute("SELECT id FROM usuarios ORDER BY id LIMIT 1").fetchone()
        default_user_id = int(user_row[0]) if user_row else None

        if default_user_id is not None:
            for t in (turnos_rows or []):
                tid = int(t.get("id") or 0)
                if tid <= 0:
                    continue
                if cursor.execute("SELECT id FROM turnos_caja WHERE id = ?", (tid,)).fetchone():
                    continue
                cid = int(t.get("caja_id") or default_caja_id)
                if not cursor.execute("SELECT id FROM cajas WHERE id = ?", (cid,)).fetchone():
                    cid = default_caja_id
                uid = int(t.get("usuario_id") or default_user_id)
                if not cursor.execute("SELECT id FROM usuarios WHERE id = ?", (uid,)).fetchone():
                    uid = default_user_id
                cursor.execute(
                    """
                    INSERT INTO turnos_caja (
                        id, caja_id, usuario_id, fecha_apertura, fecha_cierre,
                        monto_apertura, monto_cierre_esperado, monto_cierre_real, diferencia, estado
                    )
                    VALUES (?, ?, ?, COALESCE(?, datetime('now', 'localtime')), ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tid,
                        cid,
                        uid,
                        _iso_a_sqlite_local(t.get("fecha_apertura")),
                        _iso_a_sqlite_local(t.get("fecha_cierre")),
                        float(t.get("monto_apertura") or 0.0),
                        t.get("monto_cierre_esperado"),
                        t.get("monto_cierre_real"),
                        t.get("diferencia"),
                        str(t.get("estado") or "Abierto"),
                    ),
                )
                res["turnos_caja"] += 1

        conn.commit()
    return res



# Finanzas locales. Los pagos cancelan pasivos sin volver a causar el gasto.
CATEGORIAS_GASTO = ('Arriendo', 'Servicios', 'Personal', 'Transporte', 'Insumos',
                    'Mantenimiento', 'Publicidad', 'Comisiones', 'Otros')


def _fecha_fin(valor):
    try:
        dia = date.fromisoformat(str(valor))
    except ValueError:
        raise ValueError("Revisa la fecha indicada.") from None
    return dia.isoformat()


def _monto_fin(valor):
    try:
        n = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError("Monto inválido.") from None
    if not n.is_finite() or not 0 < n <= 999999999999 or n != n.quantize(Decimal('0.01')):
        raise ValueError("Ingresa un monto positivo con máximo dos decimales.")
    return float(n)


_SALDOS_FIN = """
    SELECT f.id, f.concepto, f.fecha, f.vencimiento, f.monto,
           ROUND(f.monto - COALESCE(SUM(p.monto),0),2) AS saldo
    FROM finanzas f LEFT JOIN finanzas p ON p.deuda_id = f.id
    WHERE f.origen = 'Crédito'
    GROUP BY f.id HAVING saldo > 0 ORDER BY f.vencimiento, f.id
"""


def registrar_finanza(datos, usuario_id):
    hoy = date.today().isoformat()
    tipo = datos.get('tipo')
    origen = datos.get('origen')
    concepto = str(datos.get('concepto') or '').strip()
    categoria = datos.get('categoria')
    if tipo not in ('Gasto', 'Deuda', 'Pago') or origen not in ('Caja', 'Externo', 'Crédito', 'Egreso'):
        raise ValueError("Tipo u origen inválido.")
    if (tipo == 'Deuda' and origen != 'Crédito') or (tipo == 'Pago' and origen == 'Crédito'):
        raise ValueError("Revisa la forma de pago.")
    if tipo == 'Gasto' and categoria not in CATEGORIAS_GASTO:
        raise ValueError("Selecciona una categoría.")
    if tipo != 'Gasto':
        categoria = 'Proveedores'
    movimiento = deuda = vencimiento = None
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if origen == 'Egreso':
            row = db.execute("""
                SELECT id, date(fecha), descripcion, monto FROM movimientos_caja m
                WHERE id=? AND tipo='Egreso'
                AND NOT EXISTS (SELECT 1 FROM finanzas WHERE movimiento_id=m.id)
            """, (datos.get('movimiento_id'),)).fetchone()
            if not row:
                raise ValueError("Egreso inexistente o ya clasificado.")
            movimiento, fecha, concepto, monto = row
            concepto = concepto or 'Egreso de caja'
            monto = _monto_fin(monto)
        else:
            fecha = _fecha_fin(datos.get('fecha'))
            monto = _monto_fin(datos.get('monto'))
        if fecha > hoy:
            raise ValueError("No se admiten movimientos futuros.")
        if origen == 'Crédito':
            vencimiento = _fecha_fin(datos.get('vencimiento'))
            if vencimiento < fecha:
                raise ValueError("El vencimiento debe ser igual o posterior al registro.")
        if tipo == 'Pago':
            row = db.execute("SELECT id,concepto,fecha,saldo FROM (" + _SALDOS_FIN + ") WHERE id=?",
                             (datos.get('deuda_id'),)).fetchone()
            if not row or monto > row[3] or fecha < row[2]:
                raise ValueError("Verifica el saldo y la fecha de la deuda.")
            deuda, concepto = row[:2]
        if not concepto or len(concepto) > 200:
            raise ValueError("Escribe un concepto de hasta 200 caracteres.")
        if origen == 'Caja':
            turno = db.execute("SELECT id FROM turnos_caja WHERE estado='Abierto' ORDER BY id DESC LIMIT 1").fetchone()
            if fecha != hoy or not turno:
                raise ValueError("El pago en caja requiere un turno abierto y fecha de hoy.")
            movimiento = db.execute("""
                INSERT INTO movimientos_caja(turno_id,tipo,monto,descripcion,metodo_pago)
                VALUES (?, 'Egreso', ?, ?, 'Efectivo')
            """, (turno[0], monto, tipo + ' · ' + concepto)).lastrowid
        db.execute("""
            INSERT INTO finanzas(tipo,fecha,concepto,categoria,monto,origen,vencimiento,
                                 deuda_id,movimiento_id,usuario_id)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (tipo, fecha, concepto, categoria, monto, origen, vencimiento, deuda, movimiento, usuario_id))


def resumen_financiero(desde=None, hasta=None):
    hoy = date.today()
    rango = (_fecha_fin(desde or hoy.replace(day=1)), _fecha_fin(hasta or hoy))
    if rango[0] > rango[1]:
        raise ValueError("La fecha inicial debe ser anterior o igual a la final.")
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        def filas(sql, argumentos=rango):
            return [dict(r) for r in db.execute(sql, argumentos)]

        ventas, costo, sin_costo = db.execute("""
            SELECT COALESCE(SUM(CASE WHEN es_cortesia=1 THEN 0 ELSE total -
                COALESCE(propina,0) - COALESCE(valor_domicilio,0) - COALESCE(impuestos,0) END),0),
                COALESCE(SUM(cantidad*precio_costo_unitario),0),
                COUNT(CASE WHEN precio_costo_unitario=0 THEN 1 END)
            FROM ventas WHERE date(fecha) BETWEEN ? AND ?
        """, rango).fetchone()
        mermas, estimadas = db.execute("""
            SELECT COALESCE(SUM(m.cantidad * COALESCE(m.costo_unitario,p.precio_costo,0)),0),
                   COUNT(*) - COUNT(m.costo_unitario)
            FROM mermas m LEFT JOIN productos p ON p.id=m.producto_id
            WHERE date(m.fecha) BETWEEN ? AND ?
        """, rango).fetchone()
        movimientos = filas("""
            SELECT tipo,fecha,concepto,categoria,monto,origen FROM finanzas
            WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC,id DESC
        """)
        categorias = {}
        for mov in movimientos:
            if mov['tipo'] == 'Gasto':
                cat = mov['categoria']
                categorias[cat] = categorias.get(cat, 0) + mov['monto']
        gastos = sum(categorias.values())
        bruto = ventas - costo
        utilidad = bruto - gastos - mermas
        deudas = filas(_SALDOS_FIN, ())
        cobrar = db.execute("SELECT COALESCE(SUM(saldo_pendiente),0) FROM cuentas_cobrar WHERE saldo_pendiente>0").fetchone()[0]
        egresos = filas("""
            SELECT id,date(fecha) AS fecha,descripcion,monto FROM movimientos_caja m
            WHERE tipo='Egreso' AND date(fecha) BETWEEN ? AND ?
            AND NOT EXISTS (SELECT 1 FROM finanzas WHERE movimiento_id=m.id)
            ORDER BY id DESC
        """)
        return dict(desde=rango[0], hasta=rango[1], hoy=hoy.isoformat(),
                    ventas=ventas, costo=costo, bruto=bruto, gastos=gastos, mermas=mermas,
                    utilidad=round(utilidad, 2), margen=100*utilidad/ventas if ventas > 0 else None,
                    sin_costo=sin_costo, estimadas=estimadas, categorias=categorias,
                    opciones=CATEGORIAS_GASTO, movimientos=movimientos, egresos=egresos,
                    cobrar=cobrar, pagar=sum(d['saldo'] for d in deudas), deudas=deudas)


def _nombre_proveedor(cur, proveedor_id):
    row = cur.execute("SELECT nombre FROM proveedores WHERE id=?", (proveedor_id,)).fetchone()
    if not row:
        raise ValueError("Selecciona un proveedor vigente.")
    return row[0]


def _lineas_documento(cur, items, tipo):
    if not isinstance(items, list) or not items:
        raise ValueError("Agrega al menos un producto.")
    lineas = []
    for it in items:
        pid, cantidad = it.get('id'), it.get('cantidad')
        if type(cantidad) is not int or not 1 <= cantidad <= 1000000:
            raise ValueError("La cantidad debe ser un entero positivo.")
        producto = cur.execute("SELECT nombre,codigo,es_combo FROM productos WHERE id=?", (pid,)).fetchone()
        if not producto or (tipo == 'OC' and producto[2]):
            raise ValueError("Producto no disponible para este documento.")
        precio = float(it.get('precio_unitario', 0))
        if tipo == 'COT':
            precio = _monto_fin(precio)
        if not 0 < precio <= 999999999999:
            raise ValueError("Revisa el precio de cada producto.")
        # Una caja puede tener un costo por unidad con decimales periódicos.
        subtotal = _monto_fin(round(precio * cantidad, 2))
        lineas.append(dict(id=pid, nombre=producto[0], codigo=producto[1] or '',
                           cantidad=cantidad, precio_unitario=precio, subtotal=subtotal))
    return lineas, _monto_fin(round(sum(i['subtotal'] for i in lineas), 2))


def _documento_pendiente(cur, identificador, tipo):
    row = cur.execute("""SELECT proveedor_id, tercero, vencimiento, lineas, notas, id
                         FROM documentos WHERE id=? AND tipo=? AND estado='Pendiente'""",
                      (identificador, tipo)).fetchone()
    if not row:
        raise ValueError("El documento ya se procesó o no existe.")
    return dict(proveedor_id=row[0], tercero=row[1], vencimiento=row[2],
                items=json.loads(row[3]), notas=row[4], id=row[5])


def crear_documento(datos, usuario_id):
    tipo = datos.get('tipo')
    if tipo not in ('OC', 'COT'):
        raise ValueError("Tipo de documento inválido.")
    hoy = date.today().isoformat()
    vence = _fecha_fin(datos.get('vencimiento'))
    if vence < hoy:
        raise ValueError("La fecha prevista no puede ser anterior a hoy.")
    notas = str(datos.get('notas') or '').strip()
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        proveedor = datos.get('proveedor_id') if tipo == 'OC' else None
        tercero = _nombre_proveedor(db, proveedor) if tipo == 'OC' else str(datos.get('cliente') or '').strip()
        if not tercero or len(tercero) > 180 or len(notas) > 1000:
            raise ValueError("Revisa el cliente o proveedor y las observaciones.")
        lineas, total = _lineas_documento(db, datos.get('items'), tipo)
        return db.execute("""
            INSERT INTO documentos(tipo,tercero,proveedor_id,fecha,vencimiento,notas,lineas,total,usuario_id)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (tipo, tercero, proveedor, hoy, vence, notas, json.dumps(lineas), total, usuario_id)).lastrowid


def documentos_comerciales(identificador=None):
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.row_factory = sqlite3.Row
        sql = "SELECT * FROM documentos"
        args = ()
        if identificador is not None:
            sql += " WHERE id=?"
            args = (identificador,)
        docs = [dict(r) for r in db.execute(sql + " ORDER BY id DESC", args)]
        for doc in docs:
            doc['items'] = json.loads(doc.pop('lineas'))
            if doc['tipo'] == 'COT' and doc['estado'] == 'Pendiente' and doc['vencimiento'] < date.today().isoformat():
                doc['estado'] = 'Vencida'
        return docs


def cancelar_documento(identificador):
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        if not db.execute("UPDATE documentos SET estado='Cancelada' WHERE id=? AND estado='Pendiente'",
                          (identificador,)).rowcount:
            raise ValueError("Solo se pueden cancelar documentos pendientes.")


def condiciones_compras():
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.row_factory = sqlite3.Row
        return {r['compra_id']: dict(r) for r in db.execute("""
            SELECT c.compra_id,c.forma,c.anticipo,f.vencimiento,
                   ROUND(COALESCE(f.monto,0)-COALESCE(SUM(p.monto),0),2) AS saldo
            FROM condiciones_compra c LEFT JOIN finanzas f ON c.deuda_id=f.id
            LEFT JOIN finanzas p ON p.deuda_id=f.id GROUP BY c.compra_id
        """)}


# El saldo sin lote de Principal es el remanente del stock físico global.
# Así los catálogos anteriores y las importaciones no necesitan duplicar saldos.
def _init_bodegas(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS bodegas(
        id INTEGER PRIMARY KEY, nombre TEXT NOT NULL UNIQUE COLLATE NOCASE,
        activa INTEGER NOT NULL DEFAULT 0)""")
    cur.execute("INSERT OR IGNORE INTO bodegas(id,nombre,activa) VALUES(1,'Principal',1)")
    cur.execute("""CREATE TABLE IF NOT EXISTS ubicaciones(
        id INTEGER PRIMARY KEY, producto_id INTEGER NOT NULL REFERENCES productos(id),
        bodega_id INTEGER NOT NULL REFERENCES bodegas(id), lote TEXT NOT NULL,
        vence TEXT NOT NULL, cantidad INTEGER NOT NULL CHECK(cantidad>=0),
        UNIQUE(producto_id,bodega_id,lote))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS trazas_stock(
        id INTEGER PRIMARY KEY, fecha TEXT DEFAULT(datetime('now','localtime')),
        producto_id INTEGER NOT NULL, producto TEXT NOT NULL, tipo TEXT NOT NULL,
        origen INTEGER, destino INTEGER, lote TEXT, vence TEXT, cantidad INTEGER NOT NULL,
        motivo TEXT NOT NULL, usuario_id INTEGER NOT NULL)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS salidas_lote(
        id INTEGER PRIMARY KEY, venta_id INTEGER NOT NULL, producto_id INTEGER NOT NULL,
        bodega_id INTEGER NOT NULL, lote TEXT NOT NULL, vence TEXT NOT NULL, cantidad INTEGER NOT NULL)""")
    cur.execute("CREATE INDEX IF NOT EXISTS salida_venta ON salidas_lote(venta_id,producto_id)")
    cur.execute("""CREATE VIEW IF NOT EXISTS stock_ubicado AS
        SELECT p.id producto_id,1 bodega_id,'' lote,'' vence,
          p.stock-COALESCE((SELECT SUM(u.cantidad) FROM ubicaciones u WHERE u.producto_id=p.id),0) cantidad
        FROM productos p WHERE COALESCE(p.es_combo,0)=0
        UNION ALL SELECT producto_id,bodega_id,lote,vence,cantidad FROM ubicaciones WHERE cantidad>0""")
    cur.execute("""CREATE TRIGGER IF NOT EXISTS proteger_ubicaciones BEFORE UPDATE OF stock ON productos
        WHEN NEW.stock < (SELECT SUM(cantidad) FROM ubicaciones WHERE producto_id=NEW.id)
        BEGIN SELECT RAISE(ABORT,'El stock asignado se ajusta desde Bodegas.'); END""")
    cur.execute("""CREATE TRIGGER IF NOT EXISTS proteger_borrado BEFORE DELETE ON productos
        BEGIN
          SELECT RAISE(ABORT,'El producto aún tiene existencias asignadas.')
            WHERE EXISTS(SELECT 1 FROM ubicaciones WHERE producto_id=OLD.id AND cantidad>0);
          DELETE FROM ubicaciones WHERE producto_id=OLD.id;
        END""")


def _bodega_venta(cur):
    return cur.execute("SELECT id,nombre FROM bodegas WHERE activa=1").fetchone()


def _validar_bodega(cur, bid):
    if type(bid) is not int or not cur.execute("SELECT 1 FROM bodegas WHERE id=?", (bid,)).fetchone():
        raise ValueError("Selecciona una bodega válida.")


def _cambiar_ubicacion(cur, pid, bid, lote, vence, delta):
    _validar_bodega(cur, bid)
    if bid == 1 and not lote:
        return
    if lote and cur.execute("SELECT 1 FROM ubicaciones WHERE producto_id=? AND lote=? AND vence<>?",
                            (pid, lote, vence)).fetchone():
        raise ValueError("Ese lote ya tiene otra fecha de vencimiento.")
    cur.execute("""INSERT OR IGNORE INTO ubicaciones(producto_id,bodega_id,lote,vence,cantidad)
                   VALUES (?,?,?,?,0)""", (pid, bid, lote, vence))
    if not cur.execute("""UPDATE ubicaciones SET cantidad=cantidad+?
                          WHERE producto_id=? AND bodega_id=? AND lote=? AND cantidad+?>=0""",
                       (delta, pid, bid, lote, delta)).rowcount:
        raise ValueError("Saldo insuficiente en el lote.")


def _datos_lote(datos):
    lote = str(datos.get('lote') or '').strip().upper()
    vence = _fecha_fin(datos['vence']) if datos.get('vence') else ''
    if len(lote)>60 or (vence and not lote):
        raise ValueError("Indica un código de lote de hasta 60 caracteres para la fecha.")
    return lote, vence


def _traza(cur, pid, tipo, origen, destino, lote, vence, cantidad, motivo, usuario):
    cur.execute("""INSERT INTO trazas_stock(producto_id,producto,tipo,origen,destino,lote,vence,cantidad,motivo,usuario_id)
                   SELECT id,nombre,?,?,?,?,?,?,?,? FROM productos WHERE id=?""",
                (tipo, origen, destino, lote, vence, cantidad, motivo, usuario, pid))


def _sacar_lotes(cur, pid, cantidad, venta_id, usuario):
    bid = _bodega_venta(cur)[0]
    lotes = cur.execute("""SELECT lote,vence,cantidad FROM stock_ubicado
        WHERE producto_id=? AND bodega_id=? AND cantidad>0 AND (vence='' OR vence>=?)
        ORDER BY vence='', vence, lote='', lote""", (pid, bid, date.today().isoformat())).fetchall()
    for lote, vence, saldo in lotes:
        n = min(cantidad, saldo)
        _cambiar_ubicacion(cur, pid, bid, lote, vence, -n)
        cur.execute("""INSERT INTO salidas_lote(venta_id,producto_id,bodega_id,lote,vence,cantidad)
                       VALUES(?,?,?,?,?,?)""", (venta_id, pid, bid, lote, vence, n))
        _traza(cur,pid,'Venta',bid,None,lote,vence,n,f'Venta #{venta_id}',usuario)
        cantidad -= n
        if cantidad == 0:
            return
    raise ValueError("Stock vendible insuficiente en la bodega activa.")


def _devolver_lotes(cur, venta_id, pid, cantidad, usuario):
    filas = cur.execute("""SELECT id,bodega_id,lote,vence,cantidad FROM salidas_lote
        WHERE venta_id=? AND producto_id=? AND cantidad>0 ORDER BY id DESC""",(venta_id,pid)).fetchall()
    for sid, bid, lote, vence, saldo in filas:
        n = min(cantidad, saldo)
        _cambiar_ubicacion(cur,pid,bid,lote,vence,n)
        cur.execute("UPDATE salidas_lote SET cantidad=cantidad-? WHERE id=?", (n,sid))
        _traza(cur,pid,'Devolución',None,bid,lote,vence,n,f'Venta #{venta_id}',usuario)
        cantidad -= n
        if not cantidad:
            return
    # Las ventas anteriores a 2.7 no tienen asignación histórica.
    _traza(cur,pid,'Devolución',None,1,'','',cantidad,f'Venta anterior #{venta_id}',usuario)


def stock_venta(cur):
    bid, nombre = _bodega_venta(cur)
    cantidades = dict(cur.execute("""SELECT producto_id,SUM(cantidad) FROM stock_ubicado
        WHERE bodega_id=? AND (vence='' OR vence>=?) GROUP BY producto_id""",
        (bid,date.today().isoformat())).fetchall())
    combos = {}
    for combo,pid,n in cur.execute("SELECT combo_id,producto_id,cantidad FROM combos_detalle WHERE cantidad>0"):
        disponibles = cantidades.get(pid,0)//n
        combos[combo] = min(combos.get(combo,disponibles),disponibles)
    cantidades.update(combos)
    return nombre,cantidades


def catalogo_bodegas():
    with closing(sqlite3.connect(DB_NAME)) as db:
        return [dict(id=r[0], nombre=r[1], activa=r[2]) for r in
                db.execute("SELECT id,nombre,activa FROM bodegas ORDER BY id")]


def stock_pos():
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.execute("BEGIN")
        return stock_venta(db)


def resumen_bodegas():
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        def filas(sql):
            return [dict(r) for r in db.execute(sql)]
        return dict(hoy=date.today().isoformat(),
            bodegas=filas("SELECT * FROM bodegas ORDER BY id"),
            stock=filas("""SELECT s.*,p.nombre,p.codigo,p.precio_costo,p.stock_minimo
                FROM stock_ubicado s JOIN productos p ON p.id=s.producto_id
                ORDER BY s.vence='',s.vence,p.nombre"""),
            historial=filas("""SELECT t.*,COALESCE(u.nombre,u.usuario) responsable
                FROM trazas_stock t LEFT JOIN usuarios u ON u.id=t.usuario_id ORDER BY t.id DESC LIMIT 300"""))


def operar_bodega(accion, datos, usuario):
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if accion == 'crear':
            nombre = str(datos.get('nombre') or '').strip()
            if not 1 <= len(nombre) <= 60:
                raise ValueError("Escribe un nombre de hasta 60 caracteres.")
            if not db.execute("INSERT OR IGNORE INTO bodegas(nombre) VALUES(?)",(nombre,)).rowcount:
                raise ValueError("Ya existe una bodega con ese nombre.")
            return
        bid = datos.get('bodega_id')
        _validar_bodega(db,bid)
        if accion == 'activar':
            db.execute("UPDATE bodegas SET activa=(id=?)",(bid,))
            return
        pid = datos.get('producto_id')
        n = datos.get('cantidad')
        motivo = str(datos.get('motivo') or '').strip()[:200]
        if type(n) is not int or not 0 <= n <= 100000000 or (not n and accion != 'conteo'):
            raise ValueError("Revisa la cantidad indicada.")
        lote, vence = _datos_lote(datos)
        disponible = db.execute("""SELECT cantidad FROM stock_ubicado WHERE producto_id=? AND bodega_id=?
                                    AND lote=? AND vence=?""",(pid,bid,lote,vence)).fetchone()
        if accion == 'conteo':
            if not disponible or disponible[0] != datos.get('esperado'):
                raise ValueError("El saldo cambió. Actualiza la vista antes de ajustar.")
            delta = n - disponible[0]
            if not motivo or not delta:
                raise ValueError("Indica el motivo y una cantidad diferente.")
            anterior = db.execute("SELECT stock FROM productos WHERE id=?", (pid,)).fetchone()[0]
            _cambiar_ubicacion(db,pid,bid,lote,vence,delta)
            db.execute("UPDATE productos SET stock=stock+? WHERE id=?", (delta,pid))
            registrar_movimiento_inventario(db,pid,'Entrada' if delta>0 else 'Salida',delta,
                                            'Conteo: '+motivo,anterior,anterior+delta,usuario)
            _traza(db,pid,'Conteo',bid if delta<0 else None,bid if delta>0 else None,
                   lote,vence,abs(delta),motivo,usuario)
            return
        if not disponible or disponible[0] < n:
            raise ValueError("No hay suficientes unidades en ese origen.")
        destino = datos.get('destino')
        if accion == 'trasladar':
            _validar_bodega(db,destino)
            if bid == destino:
                raise ValueError("Selecciona otra bodega.")
            tipo = 'Traslado'
        elif accion == 'asignar':
            if lote:
                raise ValueError("El stock ya tiene un lote asignado.")
            destino = bid
            tipo = 'Asignación'
        elif accion == 'merma' and motivo:
            destino = None
            tipo = 'Merma'
        else:
            raise ValueError("Indica el motivo de la merma o revisa la operación.")
        _cambiar_ubicacion(db,pid,bid,lote,vence,-n)
        if accion == 'asignar':
            lote, vence = _datos_lote(dict(lote=datos.get('nuevo_lote'),vence=datos.get('nueva_fecha')))
            if not lote:
                raise ValueError("Escribe el lote.")
        if destino:
            _cambiar_ubicacion(db,pid,destino,lote,vence,n)
        else:
            anterior = db.execute("SELECT stock FROM productos WHERE id=?",(pid,)).fetchone()[0]
            db.execute("""INSERT INTO mermas(producto_id,cantidad,motivo,usuario_id,costo_unitario)
                          SELECT id,?,?,?,precio_costo FROM productos WHERE id=?""",(n,motivo,usuario,pid))
            db.execute("UPDATE productos SET stock=stock-? WHERE id=?",(n,pid))
            registrar_movimiento_inventario(db,pid,'Salida',-n,'Merma: '+motivo,anterior,anterior-n,usuario)
        _traza(db,pid,tipo,bid,destino,lote,vence,n,motivo,usuario)
