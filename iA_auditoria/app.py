import atexit
import os
import platform
import shutil
import signal
import subprocess
import re
import traceback
import time

from flask import Flask, jsonify, render_template, request, send_file

from ai_service import MODELOS_OLLAMA, MODELOS_OLLAMA_CLOUD_FALLBACK, PROVEEDORES_IA, conversar_chat, obtener_modelos_cloud, ollama_disponible
from database import guardar_plan, init_db, obtener_plan_por_id, obtener_planes
from rag import cargar_normas, estado_rag
from agent import ejecutar_agente
from pdf_service import generar_pdf_auditoria


app = Flask(__name__)
init_db()
try:
    cargar_normas()
except Exception:
    pass

_ollama_key_memory = {"key": os.environ.get("OLLAMA_API_KEY", "")}
_ollama_serve_proc = None
_ollama_serve_iniciado_por_app = False
_ollama_serve_verificado = False
PREGUNTAS_CHAT = [
    "Como se llama el sistema que quieres auditar?",
    "Que tipo de sistema es? web, movil, desktop, API...",
    "Describe brevemente que hace el sistema.",
    "Que quieres evaluar en la auditoria? Ej: calidad, seguridad, mantenibilidad.",
    "Que componentes o areas quieres auditar? Ej: usuarios, accesos, codigo, base de datos.",
]
CAMPOS_CHAT = ["nombre", "tipo", "descripcion", "objetivo", "alcance"]
SALUDOS_GENERICOS = {
    "hola",
    "buenas",
    "buen dia",
    "buenos dias",
    "buenas tardes",
    "buenas noches",
    "hey",
    "hello",
    "quiero hablar con la ia",
}


def normalizar_proveedor_chat(proveedor):
    return proveedor if proveedor in ("ollama_local", "ollama_nube") else "ollama_local"


def datos_base_chat(proveedor, modo_ia):
    return {
        "nombre": "",
        "tipo": "",
        "descripcion": "",
        "objetivo": "",
        "alcance": "",
        "tipo_auditoria": "",
        "riesgos_principales": [],
        "alcance_exclusiones": {},
        "campo_actual": "",
        "recomendacion_pendiente": None,
        "proveedor": proveedor,
        "modo_ia": modo_ia or "equilibrado",
        "fecha_inicio": "",
        "duracion": "",
        "fecha_cierre": "",
        "responsable": "",
        "tecnologias": "",
        "arquitectura": "",
        "usuarios_afectados": "",
    }


def _contenido(item):
    return (item.get("content") or item.get("texto") or item.get("contenido") or "").strip()


def _normalizar_texto(texto):
    texto = texto.lower()
    return "".join(c for c in texto if c.isalnum() or c.isspace()).strip()


def _es_saludo_generico(texto):
    return _normalizar_texto(texto) in SALUDOS_GENERICOS


def _normalizar_lista_valores(valor):
    if isinstance(valor, list):
        return [str(item).strip() for item in valor if str(item).strip()]
    if not isinstance(valor, str):
        return []
    partes = re.split(r"[,;/\n]", valor)
    return [parte.strip() for parte in partes if parte.strip()]


def _validar_datos_chat(datos):
    datos = datos or {}
    errores = []
    for campo in CAMPOS_CHAT:
        if not (datos.get(campo) or "").strip():
            errores.append(campo)
    usuarios = datos.get("usuarios_afectados")
    if usuarios:
        if not _normalizar_lista_valores(usuarios):
            errores.append("usuarios_afectados")
    return errores


def _normalizar_datos_generar(datos):
    datos = dict(datos or {})
    usuarios = _normalizar_lista_valores(datos.get("usuarios_afectados"))
    if usuarios:
        datos["usuarios_afectados"] = usuarios
    return datos


def _reconstruir_respaldo(historial, mensaje, proveedor, modo_ia):
    datos = datos_base_chat(proveedor, modo_ia)
    indice = 0
    for item in historial or []:
        rol = item.get("role", item.get("rol", "")).lower()
        texto = _contenido(item)
        if not texto:
            continue
        if rol in ("assistant", "bot"):
            for i, pregunta in enumerate(PREGUNTAS_CHAT):
                if texto == pregunta:
                    indice = i
                    break
        elif rol in ("user", "usuario") and indice < len(CAMPOS_CHAT):
            if indice == 0 and _es_saludo_generico(texto):
                continue
            datos[CAMPOS_CHAT[indice]] = texto
            indice += 1
    if mensaje and indice < len(CAMPOS_CHAT):
        if indice == 0 and _es_saludo_generico(mensaje):
            return datos, indice
        datos[CAMPOS_CHAT[indice]] = mensaje.strip()
        indice += 1
    return datos, indice


def _resumen(datos):
    return (
        "Resumen de datos:\n"
        f"- Nombre: {datos.get('nombre', '')}\n"
        f"- Tipo: {datos.get('tipo', '')}\n"
        f"- Descripcion: {datos.get('descripcion', '')}\n"
        f"- Objetivo: {datos.get('objetivo', '')}\n"
        f"- Alcance: {datos.get('alcance', '')}\n\n"
        "Esta correcto? Escribe generar para continuar."
    )


def _confirma_generar(mensaje):
    texto = mensaje.lower()
    return any(clave in texto for clave in ("generar", "confirmar", "adelante", "si", "listo"))


def _chat_respaldo(historial, mensaje, proveedor, modo_ia):
    datos, indice = _reconstruir_respaldo(historial, mensaje, proveedor, modo_ia)
    if all(datos.get(campo, "").strip() for campo in CAMPOS_CHAT):
        if _confirma_generar(mensaje):
            resultado = {"respuesta": "Listo. Generare el plan de auditoria.", "listo": True, "datos": datos, "proveedor": proveedor}
            print("[DEBUG listo]", resultado)
            return resultado
        return {"respuesta": _resumen(datos), "listo": False, "datos": datos, "proveedor": proveedor}
    siguiente = min(indice, len(PREGUNTAS_CHAT) - 1)
    return {"respuesta": PREGUNTAS_CHAT[siguiente], "listo": False, "datos": datos, "proveedor": proveedor}


def _iniciar_ollama_serve_si_es_necesario():
    global _ollama_serve_proc, _ollama_serve_iniciado_por_app, _ollama_serve_verificado
    if _ollama_serve_verificado:
        return
    _ollama_serve_verificado = True
    if _ollama_serve_iniciado_por_app:
        return
    if ollama_disponible():
        return

    ruta_ollama = shutil.which("ollama")
    if not ruta_ollama:
        return

    kwargs = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if platform.system() == "Windows":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        _ollama_serve_proc = subprocess.Popen([ruta_ollama, "serve"], **kwargs)
        _ollama_serve_iniciado_por_app = True
        for _ in range(5):
            if ollama_disponible():
                return
            time.sleep(1)
    except Exception:
        _ollama_serve_proc = None
        _ollama_serve_iniciado_por_app = False


def _detener_ollama_serve():
    global _ollama_serve_proc, _ollama_serve_iniciado_por_app
    if not _ollama_serve_iniciado_por_app or _ollama_serve_proc is None:
        return
    if _ollama_serve_proc.poll() is None:
        try:
            _ollama_serve_proc.terminate()
            _ollama_serve_proc.wait(timeout=5)
        except Exception:
            try:
                _ollama_serve_proc.kill()
            except Exception:
                pass
    _ollama_serve_proc = None
    _ollama_serve_iniciado_por_app = False


atexit.register(_detener_ollama_serve)


def _manejar_salida(signum, frame):
    _detener_ollama_serve()
    raise SystemExit(0)


for _signo in (signal.SIGINT, signal.SIGTERM):
    try:
        signal.signal(_signo, _manejar_salida)
    except Exception:
        pass


@app.before_request
def asegurar_ollama_serve():
    _iniciar_ollama_serve_si_es_necesario()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/modelos", methods=["GET"])
def listar_modelos():
    return jsonify(MODELOS_OLLAMA)


@app.route("/api/modelos-cloud", methods=["GET"])
def listar_modelos_cloud():
    if not _ollama_key_memory["key"]:
        return jsonify({"modelos": []})
    modelos = obtener_modelos_cloud()
    if not modelos:
        modelos = list(MODELOS_OLLAMA_CLOUD_FALLBACK.values())
    return jsonify({"modelos": modelos})


@app.route("/api/configurar-key", methods=["POST"])
def configurar_key():
    data = request.get_json(silent=True) or {}
    api_key = data.get("api_key", "").strip()
    _ollama_key_memory["key"] = api_key
    os.environ["OLLAMA_API_KEY"] = api_key
    return jsonify({"ok": True})


@app.route("/api/key-configurada", methods=["GET"])
def key_configurada():
    return jsonify({"configurada": bool(_ollama_key_memory["key"])})


@app.route("/api/proveedores", methods=["GET"])
def listar_proveedores():
    return jsonify(PROVEEDORES_IA)


@app.route("/api/chat", methods=["POST"])
def chat_conversacional():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "No se recibio JSON valido."}), 400
    mensaje = data.get("mensaje", "").strip()
    datos_actuales = data.get("datos_actuales") or {}
    historial = data.get("historial", [])
    campo_actual = data.get("campo_actual", "")
    recomendacion_pendiente = data.get("recomendacion_pendiente")
    proveedor = normalizar_proveedor_chat(data.get("proveedor", "ollama_local"))
    modo_ia = data.get("modo_ia", "equilibrado")
    if not mensaje:
        return jsonify({"error": "Mensaje vacio."}), 400
    try:
        resultado = conversar_chat(datos_actuales, mensaje, proveedor, modo_ia, campo_actual, recomendacion_pendiente)
        if resultado.get("listo"):
            print("[DEBUG listo]", resultado)
        return jsonify(resultado)
    except Exception:
        print("[ERROR chat]", traceback.format_exc())
        return jsonify(_chat_respaldo(historial, mensaje, proveedor, modo_ia))


def _generar_plan_con_validacion(datos):
    datos = _normalizar_datos_generar(datos)
    faltantes = _validar_datos_chat(datos)
    if faltantes:
        return {"error": f"Faltan datos obligatorios: {', '.join(faltantes)}"}, 400
    if not datos.get("confirmado", True) and not datos.get("listo", False):
        return {"error": "Debes confirmar la generacion del plan."}, 400
    resultado = ejecutar_agente(datos)
    if resultado.get("error"):
        return {"error": resultado["error"]}, 400
    plan_id = guardar_plan(
        resultado["datos"]["nombre"],
        resultado["datos"]["tipo"],
        resultado["datos"]["descripcion"],
        resultado["datos"]["objetivo"],
        resultado["proveedor"],
        resultado["modelo"],
        resultado["datos"]["modo_ia"],
        resultado["plan"],
    )
    resultado["id"] = plan_id
    resultado["datos"]["usuarios_afectados"] = datos.get("usuarios_afectados", "")
    resultado["historial_chat"] = datos.get("historial_chat", [])
    resultado["datos_chat"] = {
        "nombre": datos.get("nombre", ""),
        "tipo": datos.get("tipo", ""),
        "descripcion": datos.get("descripcion", ""),
        "objetivo": datos.get("objetivo", ""),
        "alcance": datos.get("alcance", ""),
        "tipo_auditoria": datos.get("tipo_auditoria", ""),
        "riesgos_principales": datos.get("riesgos_principales", []),
        "alcance_exclusiones": datos.get("alcance_exclusiones", {}),
    }
    return resultado, 200


@app.route("/api/generar-plan", methods=["POST"])
def generar_plan():
    datos = request.get_json(silent=True) or {}
    print("[DEBUG generar-plan recibio]", datos)
    print("[DEBUG] OLLAMA_API_KEY en generar-plan:", "CONFIGURADA" if os.environ.get("OLLAMA_API_KEY") else "NO CONFIGURADA")
    print("[DEBUG] proveedor recibido:", datos.get("proveedor"))
    resultado, status = _generar_plan_con_validacion(datos)
    return jsonify(resultado), status


@app.route("/api/planes", methods=["GET"])
def listar_historial_planes():
    return jsonify(obtener_planes())


@app.route("/api/planes/<int:plan_id>", methods=["GET"])
def ver_plan(plan_id):
    plan = obtener_plan_por_id(plan_id)
    if not plan:
        return jsonify({"error": "Plan no encontrado."}), 404
    return jsonify(plan)


@app.route("/api/planes/<int:plan_id>/pdf", methods=["GET"])
def descargar_pdf(plan_id):
    plan = obtener_plan_por_id(plan_id)
    if not plan:
        return jsonify({"error": "Plan no encontrado."}), 404
    pdf_buffer = generar_pdf_auditoria(plan)
    pdf_buffer.seek(0)
    return send_file(pdf_buffer, as_attachment=True, download_name=f"plan_auditoria_{plan_id}.pdf", mimetype="application/pdf")


@app.route("/api/estado-rag", methods=["GET"])
def estado_rag_api():
    return jsonify(estado_rag())


_generar_plan_con_validacion_original = _generar_plan_con_validacion


def _es_texto_basura_chat(valor):
    texto = str(valor or "").strip().lower()
    texto = texto.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    texto = texto.replace("¿", "").replace("?", "")
    basura = {
        "cuales", "cuáles", "que riesgos", "qué riesgos", "muestralos", "muéstralos",
        "dime", "dime cuales", "dime cuáles", "no se", "no sé", "nose", "ni idea",
        "recomiendame", "recomiéndame", "ayudame", "ayúdame", "lo que recomiendes"
    }
    return not texto or texto in basura or any(f in texto for f in basura)


def _generar_plan_con_validacion(datos):
    requeridos = [
        "nombre",
        "tipo",
        "descripcion",
        "objetivo",
        "alcance",
        "tipo_auditoria",
        "riesgos_principales",
        "alcance_exclusiones",
    ]
    faltantes = []
    for campo in requeridos:
        valor = datos.get(campo)
        if campo == "riesgos_principales":
            lista = _normalizar_lista_valores(valor)
            if not lista or all(_es_texto_basura_chat(item) for item in lista):
                faltantes.append(campo)
        elif campo == "alcance_exclusiones":
            if isinstance(valor, dict):
                if not any(str(v).strip() for v in valor.values()):
                    faltantes.append(campo)
            elif _es_texto_basura_chat(valor):
                faltantes.append(campo)
        else:
            if _es_texto_basura_chat(valor):
                faltantes.append(campo)
    if faltantes:
        return {"error": f"Faltan datos validos para generar el plan: {', '.join(faltantes)}."}, 400
    return _generar_plan_con_validacion_original(datos)


if __name__ == "__main__":
    _iniciar_ollama_serve_si_es_necesario()
    app.run(debug=True)
def _es_texto_basura_chat(valor):
    texto = str(valor or "").strip().lower()
    texto = texto.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    texto = texto.replace("¿", "").replace("?", "")
    basura = {
        "cuales", "cuáles", "que riesgos", "qué riesgos", "muestralos", "muéstralos",
        "dime", "dime cuales", "dime cuáles", "no se", "no sé", "nose", "ni idea",
        "recomiendame", "recomiéndame", "ayudame", "ayúdame", "lo que recomiendes"
    }
    return not texto or texto in basura or any(f in texto for f in basura)


def _generar_plan_con_validacion(datos):
    requeridos = ["nombre", "tipo", "descripcion", "objetivo", "alcance", "tipo_auditoria", "riesgos_principales", "alcance_exclusiones"]
    faltantes = []
    for campo in requeridos:
        valor = datos.get(campo)
        if campo == "riesgos_principales":
            lista = _normalizar_lista_valores(valor)
            if not lista or all(_es_texto_basura_chat(item) for item in lista):
                faltantes.append(campo)
        elif campo == "alcance_exclusiones":
            if isinstance(valor, dict):
                if not any(str(v).strip() for v in valor.values()):
                    faltantes.append(campo)
            elif _es_texto_basura_chat(valor):
                faltantes.append(campo)
        else:
            if _es_texto_basura_chat(valor):
                faltantes.append(campo)
    if faltantes:
        return {
            "error": f"Faltan datos validos para generar el plan: {', '.join(faltantes)}."
        }
    return {"error": "La validacion robusta se cargara al final del archivo."}
_generar_plan_con_validacion_original = _generar_plan_con_validacion


def _es_texto_basura_chat(valor):
    texto = str(valor or "").strip().lower()
    texto = texto.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    texto = texto.replace("¿", "").replace("?", "")
    basura = {
        "cuales", "cuáles", "que riesgos", "qué riesgos", "muestralos", "muéstralos",
        "dime", "dime cuales", "dime cuáles", "no se", "no sé", "nose", "ni idea",
        "recomiendame", "recomiéndame", "ayudame", "ayúdame", "lo que recomiendes"
    }
    return not texto or texto in basura or any(f in texto for f in basura)


def _generar_plan_con_validacion(datos):
    requeridos = [
        "nombre",
        "tipo",
        "descripcion",
        "objetivo",
        "alcance",
        "tipo_auditoria",
        "riesgos_principales",
        "alcance_exclusiones",
    ]
    faltantes = []
    for campo in requeridos:
        valor = datos.get(campo)
        if campo == "riesgos_principales":
            lista = _normalizar_lista_valores(valor)
            if not lista or all(_es_texto_basura_chat(item) for item in lista):
                faltantes.append(campo)
        elif campo == "alcance_exclusiones":
            if isinstance(valor, dict):
                if not any(str(v).strip() for v in valor.values()):
                    faltantes.append(campo)
            elif _es_texto_basura_chat(valor):
                faltantes.append(campo)
        else:
            if _es_texto_basura_chat(valor):
                faltantes.append(campo)
    if faltantes:
        return {"error": f"Faltan datos validos para generar el plan: {', '.join(faltantes)}."}
    return _generar_plan_con_validacion_original(datos)
