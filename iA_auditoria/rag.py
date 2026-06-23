import hashlib
import math
import os
import re
import unicodedata

import chromadb

NORMAS_DIR = "normas"
CHROMA_DIR = "chroma_db"
COLECCION = "normas_iso"

DIMENSION_VECTOR = 384


def normalizar_texto(texto):
    texto = texto.lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9n\s]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def generar_embedding(texto):
    """
    Embedding local simple basado en hashing.
    Sirve para RAG demostrable sin depender de APIs externas de embeddings.
    """
    texto = normalizar_texto(texto)
    tokens = texto.split()

    vector = [0.0] * DIMENSION_VECTOR

    if not tokens:
        return vector

    for token in tokens:
        hash_token = hashlib.md5(token.encode("utf-8")).hexdigest()
        indice = int(hash_token, 16) % DIMENSION_VECTOR
        vector[indice] += 1.0

    norma = math.sqrt(sum(x * x for x in vector))

    if norma == 0:
        return vector

    return [x / norma for x in vector]


def dividir_en_fragmentos(texto, tamano=900, solapamiento=150):
    fragmentos = []
    inicio = 0

    while inicio < len(texto):
        fin = inicio + tamano
        fragmento = texto[inicio:fin].strip()

        if fragmento:
            fragmentos.append(fragmento)

        inicio = fin - solapamiento

    return fragmentos


def obtener_coleccion():
    cliente = chromadb.PersistentClient(path=CHROMA_DIR)
    return cliente.get_or_create_collection(name=COLECCION)


def cargar_normas():
    """
    Lee los archivos .txt dentro de /normas y los guarda en ChromaDB.
    """
    coleccion = obtener_coleccion()

    if not os.path.exists(NORMAS_DIR):
        os.makedirs(NORMAS_DIR)

    archivos = [a for a in os.listdir(NORMAS_DIR) if a.endswith(".txt")]

    if not archivos:
        return {
            "mensaje": "No hay archivos .txt en la carpeta normas.",
            "documentos_cargados": 0
        }

    ids = []
    documentos = []
    metadatos = []
    embeddings = []

    contador = 0

    for archivo in archivos:
        ruta = os.path.join(NORMAS_DIR, archivo)

        with open(ruta, "r", encoding="utf-8") as f:
            texto = f.read()

        fragmentos = dividir_en_fragmentos(texto)

        for i, fragmento in enumerate(fragmentos):
            doc_id = f"{archivo}_{i}"

            ids.append(doc_id)
            documentos.append(fragmento)
            metadatos.append({
                "fuente": archivo,
                "fragmento": i
            })
            embeddings.append(generar_embedding(fragmento))
            contador += 1

    try:
        ids_existentes = coleccion.get()["ids"]
        if ids_existentes:
            coleccion.delete(ids=ids_existentes)
    except Exception:
        pass

    if ids:
        coleccion.add(
            ids=ids,
            documents=documentos,
            metadatas=metadatos,
            embeddings=embeddings
        )

    return {
        "mensaje": "Normas cargadas correctamente en ChromaDB.",
        "documentos_cargados": contador,
        "archivos": archivos
    }


FUENTES_OBLIGATORIAS = [
    "iso25040.txt",
    "iso12207.txt",
    "iso14764.txt",
    "fases_auditoria_software.txt",
    "requerimiento_evaluacion.txt",
    "diseno_evaluacion.txt",
    "metodos_auditoria_software.txt",
    "checklist_auditoria_software.txt",
    "plantilla_plan_auditoria_software.txt",
]

CONSULTAS_COMPLEMENTARIAS = [
    "ISO 25040 evaluacion de calidad de software requisitos diseno evaluacion",
    "ISO 12207 procesos del ciclo de vida del software auditoria software",
    "ISO 14764 mantenimiento de software auditoria mantenibilidad",
    "fases de auditoria de software planificacion ejecucion informe seguimiento",
    "requerimiento de evaluacion diseno de evaluacion metodos de auditoria checklist",
]


def agregar_fragmentos_sin_duplicar(contexto_partes, fuentes, documentos, metadatos, vistos):
    for doc, meta in zip(documentos, metadatos):
        fuente = meta.get("fuente", "desconocida")
        fragmento = meta.get("fragmento", "")
        clave = fuente

        if clave in vistos:
            continue

        vistos.add(clave)
        contexto_partes.append(f"Fuente: {fuente}, fragmento {fragmento}\n{doc}")
        fuentes.append({
            "fuente": fuente,
            "fragmento": fragmento
        })


def buscar_por_consulta(coleccion, consulta, n_resultados):
    embedding_consulta = generar_embedding(consulta)
    resultados = coleccion.query(
        query_embeddings=[embedding_consulta],
        n_results=n_resultados
    )

    return (
        resultados.get("documents", [[]])[0],
        resultados.get("metadatas", [[]])[0]
    )


def buscar_por_fuente(coleccion, fuente):
    try:
        resultados = coleccion.get(where={"fuente": fuente}, limit=1)
    except Exception:
        return [], []

    return (
        resultados.get("documents", []),
        resultados.get("metadatas", [])
    )


def buscar_contexto_rag(consulta, n_resultados=5):
    """
    Busca fragmentos relevantes para una consulta.
    """
    coleccion = obtener_coleccion()

    if coleccion.count() == 0:
        cargar_normas()

    if coleccion.count() == 0:
        return {
            "contexto": "No se encontro contexto RAG porque no hay normas cargadas.",
            "fuentes": []
        }

    contexto_partes = []
    fuentes = []
    vistos = set()

    documentos, metadatos = buscar_por_consulta(coleccion, consulta, n_resultados)
    agregar_fragmentos_sin_duplicar(contexto_partes, fuentes, documentos, metadatos, vistos)

    for consulta_complementaria in CONSULTAS_COMPLEMENTARIAS:
        documentos, metadatos = buscar_por_consulta(coleccion, consulta_complementaria, 2)
        agregar_fragmentos_sin_duplicar(contexto_partes, fuentes, documentos, metadatos, vistos)

    fuentes_presentes = {fuente["fuente"] for fuente in fuentes}
    for fuente_obligatoria in FUENTES_OBLIGATORIAS:
        if fuente_obligatoria in fuentes_presentes:
            continue

        documentos, metadatos = buscar_por_fuente(coleccion, fuente_obligatoria)
        agregar_fragmentos_sin_duplicar(contexto_partes, fuentes, documentos, metadatos, vistos)

    contexto = "\n\n---\n\n".join(contexto_partes)

    return {
        "contexto": contexto,
        "fuentes": fuentes
    }


def estado_rag():
    coleccion = obtener_coleccion()

    return {
        "coleccion": COLECCION,
        "documentos_indexados": coleccion.count(),
        "carpeta_normas": NORMAS_DIR
    }
