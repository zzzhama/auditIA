import json
import sqlite3
from datetime import datetime

DB_NAME = "auditorias.db"


def conectar_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def asegurar_columna(cursor, nombre, definicion):
    cursor.execute("PRAGMA table_info(auditorias)")
    columnas = {row[1] for row in cursor.fetchall()}

    if nombre not in columnas:
        cursor.execute(f"ALTER TABLE auditorias ADD COLUMN {nombre} {definicion}")


def init_db():
    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS auditorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            tipo TEXT NOT NULL,
            descripcion TEXT NOT NULL,
            objetivo TEXT NOT NULL,
            proveedor TEXT NOT NULL,
            modelo TEXT NOT NULL,
            modo_ia TEXT NOT NULL,
            plan TEXT NOT NULL,
            fecha_creacion TEXT NOT NULL
        )
    """)

    asegurar_columna(cursor, "fuentes_rag", "TEXT DEFAULT '[]'")

    conn.commit()
    conn.close()


def guardar_plan(
    nombre,
    tipo,
    descripcion,
    objetivo,
    proveedor,
    modelo,
    modo_ia,
    plan,
    fuentes_rag=None
):
    conn = conectar_db()
    cursor = conn.cursor()

    fecha_creacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fuentes_rag = fuentes_rag or []

    cursor.execute("""
        INSERT INTO auditorias (
            nombre,
            tipo,
            descripcion,
            objetivo,
            proveedor,
            modelo,
            modo_ia,
            plan,
            fecha_creacion,
            fuentes_rag
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        nombre,
        tipo,
        descripcion,
        objetivo,
        proveedor,
        modelo,
        modo_ia,
        plan,
        fecha_creacion,
        json.dumps(fuentes_rag, ensure_ascii=False)
    ))

    conn.commit()
    nuevo_id = cursor.lastrowid
    conn.close()

    return nuevo_id


def decodificar_json(valor, por_defecto):
    if not valor:
        return por_defecto

    try:
        return json.loads(valor)
    except (TypeError, json.JSONDecodeError):
        return por_defecto


def obtener_planes():
    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            id,
            nombre,
            tipo,
            objetivo,
            proveedor,
            modelo,
            modo_ia,
            fecha_creacion
        FROM auditorias
        ORDER BY id DESC
    """)

    planes = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return planes


def obtener_plan_por_id(plan_id):
    conn = conectar_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM auditorias
        WHERE id = ?
    """, (plan_id,))

    row = cursor.fetchone()
    conn.close()

    if row is None:
        return None

    plan = dict(row)
    plan["fuentes_rag"] = decodificar_json(plan.get("fuentes_rag"), [])

    return plan
