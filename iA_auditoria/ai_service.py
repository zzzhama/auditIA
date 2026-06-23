import os
import platform
import re
import shutil
import subprocess
import time
import unicodedata

import requests

MODELOS_OLLAMA = {
    "rapido": "llama3.2:3b",
    "equilibrado": "mistral",
    "calidad": "llama3.1:8b",
}

MODELOS_OLLAMA_CLOUD_FALLBACK = {
    "rapido": "gemma4:31b",
    "equilibrado": "gpt-oss:120b",
    "calidad": "deepseek-v3.1:671b",
}

PROVEEDORES_IA = {
    "ollama_local": {
        "nombre": "Ollama Local",
        "descripcion": "IA local ejecutada en tu equipo.",
    },
    "ollama_nube": {
        "nombre": "Ollama Cloud (IA en la nube)",
        "descripcion": "IA en la nube con Ollama Cloud.",
    },
}

CAMPOS_CHAT = ["nombre", "tipo", "descripcion", "objetivo", "alcance"]
CAMPOS_GUIADOS = ["tipo_auditoria", "riesgos_principales", "alcance_exclusiones"]

SALUDOS_GENERICOS = {
    "hola",
    "buenas",
    "buenos dias",
    "buenas tardes",
    "buenas noches",
    "hello",
    "hey",
    "saludos",
    "empezar",
    "inicio",
}

AFIRMACIONES = {
    "si",
    "sí",
    "usa eso",
    "me parece",
    "correcto",
    "confirmo",
    "ok",
    "vale",
    "adelante",
    "perfecto",
    "dale",
    "esta bien",
    "está bien",
}

def _pregunta_fija(campo):
    preguntas = {
        "nombre": "¿Cómo se llama el sistema que quieres auditar?",
        "tipo": "¿Qué tipo de sistema es? web, móvil, desktop, API...",
        "descripcion": "Descríbelo en palabras simples: ¿qué hace el sistema?",
        "objetivo": "¿Qué quieres evaluar en la auditoría? Ej: calidad, seguridad, mantenibilidad.",
        "alcance": "¿Qué componentes o áreas quieres auditar? Ej: usuarios, accesos, código, base de datos.",
        "tipo_auditoria": "Según el área que quieres auditar, puedo recomendar un tipo de auditoría. ¿Quieres que te recomiende uno?",
        "riesgos_principales": "Puedo recomendar riesgos principales según el área auditada. ¿Quieres que los proponga?",
        "alcance_exclusiones": "Puedo proponerte un alcance preliminar con exclusiones. ¿Quieres usar una recomendación?"
    }
    return preguntas.get(campo, f"Indica el dato para: {campo}")


def es_confirmacion(mensaje):
    texto = normalizar(mensaje)
    confirmaciones = [
        "si", "sí", "ok", "okay", "dale", "bueno", "perfecto",
        "correcto", "confirmo", "me parece", "me parece correcto",
        "usa eso", "usar eso", "lo que recomiendes", "ok sigamos",
        "sigamos", "continua", "continúa", "acepto"
    ]
    return any(c in texto for c in confirmaciones)


def es_rechazo(mensaje):
    texto = normalizar(mensaje)
    rechazos = [
        "no", "no quiero", "otra opcion", "otra opción",
        "cambia", "cambiar", "no me parece"
    ]
    return any(r == texto or r in texto for r in rechazos)


def es_pregunta_recomendacion(mensaje):
    texto = normalizar(mensaje)
    frases = [
        "cuales", "cuáles", "que riesgos", "qué riesgos",
        "muestralos", "muéstralos", "dime", "dime cuales",
        "dime cuáles", "no se", "no sé", "nose", "ni idea",
        "recomiendame", "recomiéndame", "ayudame", "ayúdame",
        "lo que recomiendes"
    ]
    return any(f in texto for f in frases)


CONFIRMACIONES = {
    "si",
    "sí",
    "ok",
    "okay",
    "dale",
    "bueno",
    "perfecto",
    "correcto",
    "confirmo",
    "me parece",
    "me parece correcto",
    "usa eso",
    "usar eso",
    "lo que recomiendes",
    "ok sigamos",
    "sigamos",
    "continua",
    "continúa",
    "acepto",
}

AMBIGUOS = {
    "no se",
    "no sé",
    "recomiendame",
    "recomiéndame",
    "ayudame",
    "ayúdame",
    "lo que recomiendes",
    "como quieras",
    "lo que tu digas",
    "lo que tú digas",
    "no tengo idea",
}

RECHAZOS = {
    "no",
    "cambia",
    "otra opcion",
    "otra opción",
    "no quiero eso",
    "no eso",
}

PEDIDOS_DE_MOSTRAR = {
    "cuales",
    "cuáles",
    "que",
    "qué",
    "que riesgos",
    "qué riesgos",
    "muestrelos",
    "muéstralos",
    "mostralos",
    "muestros",
    "mostrame",
    "muéstrame",
}


def normalizar(texto):
    texto = str(texto or "").strip().lower()
    texto = texto.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    texto = texto.replace("¿", "").replace("?", "")
    texto = texto.replace("ñ", "n")
    return " ".join(texto.split())


def _normalizar_texto(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.lower().strip().split())


def _es_saludo_generico(texto):
    return _normalizar_texto(texto) in SALUDOS_GENERICOS


def _es_afirmacion(texto):
    return _normalizar_texto(texto) in AFIRMACIONES or _normalizar_texto(texto) in CONFIRMACIONES


def _es_ambiguo(texto):
    texto_n = _normalizar_texto(texto)
    return texto_n in AMBIGUOS or any(p in texto_n for p in AMBIGUOS)


def _es_rechazo(texto):
    texto_n = _normalizar_texto(texto)
    return texto_n in RECHAZOS or any(p in texto_n for p in RECHAZOS)


def _pide_mostrar_recomendacion(texto):
    texto_n = _normalizar_texto(texto)
    return texto_n in PEDIDOS_DE_MOSTRAR or any(p in texto_n for p in PEDIDOS_DE_MOSTRAR)


def _es_fuera_de_contexto(texto, campo_actual):
    texto_n = _normalizar_texto(texto)
    if not texto_n:
        return False
    if campo_actual == "nombre":
        return any(
            p in texto_n
            for p in (
                "eres",
                "quien eres",
                "quien eres?",
                "que eres",
                "inteligente",
                "ayuda",
                "como estas",
            )
        ) or "?" in texto
    return False


def _ayuda_para_campo(campo):
    ayudas = {
        "nombre": "Dime el nombre del sistema que quieres auditar. Por ejemplo: Jellyfin, Sistema de ventas o Portal de clientes.",
        "tipo": "Dime qué tipo de sistema es. Por ejemplo: web, móvil, desktop o API.",
        "descripcion": "No hay problema. Descríbelo en palabras simples: ¿qué hace el sistema? Por ejemplo: vende productos, administra usuarios, gestiona inventario o reproduce contenido.",
        "objetivo": "Dime qué quieres evaluar en la auditoría. Por ejemplo: calidad, seguridad, mantenibilidad o cumplimiento.",
        "alcance": "Dime qué partes quieres auditar. Por ejemplo: usuarios, accesos, código, base de datos o procesos.",
    }
    return ayudas.get(campo, "Dime un poco más para continuar.")


def _formato_lista(items):
    items = [str(item).strip() for item in (items or []) if str(item).strip()]
    return "\n".join(f"* {item}" for item in items)


def _limpiar_valor(texto):
    texto = (texto or "").strip()
    texto = re.sub(
        r"^(?:se llama|nombre(?: del sistema)?|sistema(?: se llama)?|proyecto(?: se llama)?|es)\s*[:\-]?\s*",
        "",
        texto,
        flags=re.IGNORECASE,
    )
    return texto.strip(" \t\r\n-:;\"'`")


def _lista_desde_texto(texto):
    if isinstance(texto, list):
        return [str(item).strip() for item in texto if str(item).strip()]
    texto = (texto or "").strip()
    if not texto:
        return []
    partes = re.split(r"[,;/\n]| y ", texto, flags=re.IGNORECASE)
    return [parte.strip() for parte in partes if parte.strip()]


def obtener_modelo(modo):
    return MODELOS_OLLAMA.get(modo, MODELOS_OLLAMA["equilibrado"])


def _modelo_cloud(modo):
    return MODELOS_OLLAMA_CLOUD_FALLBACK.get(modo, MODELOS_OLLAMA_CLOUD_FALLBACK["equilibrado"])


def _responder_ollama_local(prompt, modelo="mistral", num_predict=2200, temperatura=0.2):
    mensajes = prompt if isinstance(prompt, list) else [{"role": "user", "content": str(prompt)}]
    respuesta = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": modelo,
            "messages": mensajes,
            "stream": False,
            "options": {"temperature": temperatura, "num_predict": num_predict},
        },
        timeout=240,
    )
    if respuesta.status_code != 200:
        raise Exception(f"Error Ollama local: {respuesta.text}")
    data = respuesta.json()
    return {
        "proveedor": "ollama_local",
        "modelo": modelo,
        "respuesta": data.get("message", {}).get("content", "") or "",
    }


def _responder_ollama_cloud(prompt, modelo="gpt-oss:120b", max_tokens=2200, temperatura=0.2):
    api_key = os.environ.get("OLLAMA_API_KEY", "")
    if not api_key:
        raise Exception("OLLAMA_API_KEY no configurada.")
    mensajes = prompt if isinstance(prompt, list) else [{"role": "user", "content": str(prompt)}]
    respuesta = requests.post(
        "https://ollama.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": modelo,
            "messages": mensajes,
            "max_tokens": max_tokens,
            "temperature": temperatura,
        },
        timeout=240,
    )
    if respuesta.status_code != 200:
        raise Exception(f"Error Ollama Cloud: {respuesta.text}")
    data = respuesta.json()
    choices = data.get("choices", [])
    contenido = choices[0].get("message", {}).get("content", "") if choices else ""
    return {
        "proveedor": "ollama_nube",
        "modelo": modelo,
        "respuesta": contenido or "",
    }


def conversar_chat(datos_actuales, mensaje, proveedor, modo_ia, campo_actual="", recomendacion_pendiente=None):
    if proveedor not in ("ollama_local", "ollama_nube"):
        raise Exception("Proveedor de chat no valido.")

    campos_orden = [
        "nombre",
        "tipo",
        "descripcion",
        "objetivo",
        "alcance",
        "tipo_auditoria",
        "riesgos_principales",
        "alcance_exclusiones",
    ]
    campos_basicos = {"nombre", "tipo", "descripcion", "objetivo", "alcance"}
    campos_guiados = {"tipo_auditoria", "riesgos_principales", "alcance_exclusiones"}
    texto = normalizar(mensaje)
    datos = {campo: datos_actuales.get(campo, "") or "" for campo in campos_orden}

    def _vaciar(valor):
        if isinstance(valor, str):
            return not valor.strip()
        if isinstance(valor, list):
            return not any(str(item).strip() for item in valor)
        if isinstance(valor, dict):
            return not any(str(v).strip() for v in valor.values())
        return not bool(valor)

    def _siguiente_campo():
        for campo in campos_orden:
            if _vaciar(datos.get(campo)):
                return campo
        return ""

    def _es_basura(texto_normalizado):
        basura = {
            "cuales", "cuáles", "que riesgos", "qué riesgos", "muestralos", "muéstralos",
            "dime", "dime cuales", "dime cuáles", "no se", "no sé", "nose", "ni idea",
            "recomiendame", "recomiéndame", "ayudame", "ayúdame", "lo que recomiendes",
            "si", "sí", "ok", "okay", "dale", "bueno", "perfecto", "correcto",
            "confirmo", "me parece", "me parece correcto", "usa eso", "usar eso",
            "ok sigamos", "sigamos", "continua", "continúa", "acepto"
        }
        return texto_normalizado in basura or any(f in texto_normalizado for f in basura)

    def _es_question_like(texto_normalizado):
        return any(p in texto_normalizado for p in (
            "cuales", "cuáles", "que", "qué", "como", "cómo", "dime", "muestr", "no se",
            "no sé", "nose", "ni idea", "recomiendame", "recomiéndame", "ayudame", "ayúdame"
        ))

    def _asegurar_lista(valor):
        if isinstance(valor, list):
            return [str(item).strip() for item in valor if str(item).strip()]
        if isinstance(valor, str):
            partes = []
            for pedazo in valor.replace("\n", ",").replace(" y ", ",").split(","):
                limpio = pedazo.strip(" -•\t")
                if limpio:
                    partes.append(limpio)
            return partes
        return []

    def _normalizar_pending(pending):
        if not isinstance(pending, dict):
            return None
        campo = pending.get("campo", "")
        if campo not in campos_orden:
            return None
        return {
            "campo": campo,
            "valor": pending.get("valor"),
            "texto": pending.get("texto", ""),
        }

    def _recomendar_para(campo):
        contexto = " ".join(
            str(datos.get(campo_clave, "") or "")
            for campo_clave in ("alcance", "descripcion", "objetivo", "tipo")
        ).lower()
        tiene_usuarios = any(p in contexto for p in ("usuario", "usuarios", "acceso", "accesos", "login", "permis", "autentic"))
        tiene_codigo = any(p in contexto for p in ("codigo", "código", "desarrollo", "static", "estatico", "estático"))
        tiene_bd = any(p in contexto for p in ("base de datos", "bd", "datos", "tabla", "tablas", "sql"))
        tiene_procesos = any(p in contexto for p in ("proceso", "procesos", "documentacion", "documentación", "politica", "política"))

        if campo == "tipo_auditoria":
            tipos = []
            if tiene_usuarios:
                tipos.append("auditoria de seguridad y cumplimiento")
            if tiene_codigo:
                tipos.append("auditoria de codigo estatico y mantenibilidad")
            if tiene_bd:
                tipos.append("auditoria de seguridad de datos e integridad")
            if tiene_procesos:
                tipos.append("auditoria de cumplimiento y calidad")
            if not tipos:
                tipos = ["auditoria de seguridad y cumplimiento"]
            tipo_texto = ", ".join(dict.fromkeys(tipos))
            if len(tipos) == 1:
                justificacion = "Por el area detectada, recomiendo esta auditoria porque permite revisar autenticacion, permisos, roles y buenas practicas."
            else:
                justificacion = "Por el area detectada, recomiendo combinar estos enfoques porque cubren seguridad, cumplimiento, calidad y mantenimiento segun el sistema."
            texto = f"{justificacion}\n\nRecomiendo: {tipo_texto}.\n\n¿Quieres usar esta recomendacion?"
            return {"campo": campo, "valor": tipo_texto, "texto": texto}

        if campo == "riesgos_principales":
            riesgos = []
            if tiene_usuarios:
                riesgos.extend([
                    "accesos no autorizados",
                    "contrasenas debiles",
                    "permisos mal configurados",
                    "fuga de datos personales",
                    "sesiones inseguras",
                ])
            if tiene_codigo:
                riesgos.extend([
                    "vulnerabilidades OWASP",
                    "errores logicos",
                    "deuda tecnica",
                    "falta de pruebas",
                    "malas practicas de desarrollo",
                ])
            if tiene_bd:
                riesgos.extend([
                    "exposicion de datos",
                    "inyeccion SQL",
                    "respaldos insuficientes",
                    "permisos excesivos",
                    "perdida de integridad",
                ])
            if tiene_procesos:
                riesgos.extend([
                    "requisitos incompletos",
                    "falta de trazabilidad",
                    "cambios sin control",
                    "incumplimiento normativo",
                ])
            if not riesgos:
                riesgos = [
                    "accesos no autorizados",
                    "contrasenas debiles",
                    "permisos mal configurados",
                    "fuga de datos personales",
                    "sesiones inseguras",
                ]
            riesgos = list(dict.fromkeys(riesgos))
            valor = riesgos
            texto = "Para el area detectada recomiendo estos riesgos principales:\n\n"
            texto += _formato_lista(riesgos)
            texto += "\n¿Quieres usar estos riesgos?"
            return {"campo": campo, "valor": valor, "texto": texto}

        if campo == "alcance_exclusiones":
            if tiene_usuarios:
                alcance = "registro, inicio de sesion, roles, permisos, gestion de usuarios y recuperacion de contrasena"
                exclusiones = "infraestructura del servidor, red, rendimiento de streaming y catalogo multimedia"
            elif tiene_codigo:
                alcance = "modulos de codigo, validaciones, logica de negocio, pruebas y revisiones de mantenibilidad"
                exclusiones = "infraestructura, configuracion de red y tareas de despliegue no vinculadas al codigo"
            elif tiene_bd:
                alcance = "esquemas, tablas, consultas, permisos, integridad y respaldos"
                exclusiones = "red, infraestructura, rendimiento general y componentes no relacionados con datos"
            else:
                alcance = "componentes principales del sistema, sus flujos de uso y evidencias asociadas"
                exclusiones = "infraestructura, red y elementos fuera del objetivo de auditoria"
            texto = (
                "Te propongo este alcance preliminar:\n"
                f"Alcance: {alcance}.\n"
                f"Exclusiones: {exclusiones}.\n\n"
                "¿Confirmas este alcance?"
            )
            return {"campo": campo, "valor": {"alcance": alcance, "exclusiones": exclusiones}, "texto": texto}

        return {"campo": campo, "valor": "", "texto": _pregunta_fija(campo)}

    def _aplicar_valor(campo, valor):
        if campo == "riesgos_principales":
            datos[campo] = _asegurar_lista(valor)
        elif campo == "alcance_exclusiones":
            if isinstance(valor, dict):
                datos[campo] = valor
            elif isinstance(valor, str):
                datos[campo] = {"alcance": valor.strip(), "exclusiones": ""}
            else:
                datos[campo] = valor
        else:
            datos[campo] = valor

    def _resumen():
        riesgos = datos.get("riesgos_principales", [])
        if isinstance(riesgos, str):
            riesgos = [riesgos] if riesgos.strip() else []
        if isinstance(riesgos, dict):
            riesgos = [f"{k}: {v}" for k, v in riesgos.items() if str(v).strip()]
        salida = [
            "Resumen de datos:",
            f"- Nombre: {datos.get('nombre', '')}",
            f"- Tipo: {datos.get('tipo', '')}",
            f"- Descripcion: {datos.get('descripcion', '')}",
            f"- Objetivo: {datos.get('objetivo', '')}",
            f"- Alcance: {datos.get('alcance', '')}",
        ]
        if datos.get("tipo_auditoria"):
            salida.append(f"- Tipo de auditoria: {datos.get('tipo_auditoria', '')}")
        if riesgos:
            salida.append("- Riesgos principales:")
            salida.extend([f"  - {item}" for item in riesgos])
        ae = datos.get("alcance_exclusiones", {})
        if isinstance(ae, dict) and any(str(v).strip() for v in ae.values()):
            salida.append(f"- Alcance preliminar: {ae.get('alcance', '')}")
            salida.append(f"- Exclusiones: {ae.get('exclusiones', '')}")
        elif isinstance(ae, str) and ae.strip():
            salida.append(f"- Alcance preliminar: {ae.strip()}")
        salida.append("")
        salida.append("¿Confirmas que genere el plan?")
        return "\n".join(salida)

    pendiente = _normalizar_pending(recomendacion_pendiente)
    campo_actual = campo_actual if campo_actual in campos_orden else _siguiente_campo()

    if pendiente:
        campo_pendiente = pendiente["campo"]
        if es_pregunta_recomendacion(mensaje):
            return {
                "respuesta": pendiente.get("texto") or _pregunta_fija(campo_pendiente),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": "",
                "campo_actual": campo_pendiente,
                "recomendacion_pendiente": pendiente,
            }
        if es_confirmacion(mensaje):
            _aplicar_valor(campo_pendiente, pendiente.get("valor"))
            pendiente = None
            campo_actual = _siguiente_campo()
        elif es_rechazo(mensaje):
            return {
                "respuesta": f"De acuerdo. Escribe una alternativa para {campo_pendiente.replace('_', ' ')} o escribe 'recomiendame' para sugerirte otra opción.",
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": "",
                "campo_actual": campo_pendiente,
                "recomendacion_pendiente": None,
            }
        else:
            if not _es_question_like(texto) and not _es_basura(texto):
                _aplicar_valor(campo_pendiente, mensaje.strip())
                pendiente = None
                campo_actual = _siguiente_campo()
            else:
                return {
                    "respuesta": pendiente.get("texto") or _pregunta_fija(campo_pendiente),
                    "datos": datos,
                    "listo": False,
                    "proveedor": proveedor,
                    "modelo": "",
                    "campo_actual": campo_pendiente,
                    "recomendacion_pendiente": pendiente,
                }

    if campo_actual == "nombre" and (_es_question_like(texto) or "intelig" in texto or "eres" in texto):
        return {
            "respuesta": "Soy un asistente de IA para ayudarte a crear planes de auditoría de software. Ahora dime el nombre del sistema que quieres auditar.",
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": "",
            "campo_actual": campo_actual,
            "recomendacion_pendiente": None,
        }

    if campo_actual in campos_basicos:
        if not _es_question_like(texto) and not _es_basura(texto):
            datos = _extraer_datos_basicos(mensaje, datos)
        if _vaciar(datos.get(campo_actual)):
            return {
                "respuesta": _pregunta_fija(campo_actual),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": "",
                "campo_actual": campo_actual,
                "recomendacion_pendiente": None,
            }
        campo_actual = _siguiente_campo()

    if campo_actual in campos_guiados:
        rec = _recomendar_para(campo_actual)
        return {
            "respuesta": rec.get("texto") or _pregunta_fija(campo_actual),
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": "",
            "campo_actual": campo_actual,
            "recomendacion_pendiente": rec,
        }

    if all(not _vaciar(datos.get(campo)) for campo in campos_orden):
        if es_confirmacion(mensaje) or "generar" in texto:
            return {
                "respuesta": "Listo. Generare el plan de auditoria.",
                "datos": datos,
                "listo": True,
                "proveedor": proveedor,
                "modelo": "",
                "campo_actual": campo_actual,
                "recomendacion_pendiente": None,
            }
        return {
            "respuesta": _resumen(),
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": "",
            "campo_actual": campo_actual,
            "recomendacion_pendiente": None,
        }

    if campo_actual in campos_guiados:
        rec = _recomendar_para(campo_actual)
        return {
            "respuesta": rec.get("texto") or _pregunta_fija(campo_actual),
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": "",
            "campo_actual": campo_actual,
            "recomendacion_pendiente": rec,
        }

    return {
        "respuesta": _pregunta_fija(campo_actual),
        "datos": datos,
        "listo": False,
        "proveedor": proveedor,
        "modelo": "",
        "campo_actual": campo_actual,
        "recomendacion_pendiente": None,
    }


def generar_respuesta_chat(mensajes, proveedor, modo):
    if proveedor == "ollama_local":
        return _responder_ollama_local(mensajes, obtener_modelo(modo), num_predict=220, temperatura=0.1)
    if proveedor == "ollama_nube":
        return _responder_ollama_cloud(mensajes, _modelo_cloud(modo), max_tokens=220, temperatura=0.1)
    raise Exception("Proveedor de chat no valido.")


def generar_respuesta(prompt, proveedor, modo, datos_auditai=None, **kwargs):
    if proveedor == "ollama_local":
        return _responder_ollama_local(prompt, obtener_modelo(modo), num_predict=8192, temperatura=0.2)
    if proveedor == "ollama_nube":
        return _responder_ollama_cloud(prompt, _modelo_cloud(modo), max_tokens=8192, temperatura=0.2)
    raise Exception(
        "No hay un proveedor de IA disponible. Verifica que Ollama este corriendo o configura tu API key de Ollama Cloud."
    )


def interpretar_con_ollama(prompt, proveedor, modo="equilibrado", datos_auditai=None, **kwargs):
    return generar_respuesta(prompt, proveedor, modo, datos_auditai=datos_auditai, **kwargs)


def ollama_disponible():
    try:
        respuesta = requests.get("http://localhost:11434/api/tags", timeout=5)
        return respuesta.status_code == 200
    except Exception:
        return False


def iniciar_ollama_si_es_necesario():
    if ollama_disponible():
        return True
    if not shutil.which("ollama"):
        return False
    try:
        comando = ["ollama", "serve"]
        if platform.system().lower().startswith("win"):
            subprocess.Popen(
                comando,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            subprocess.Popen(comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        return ollama_disponible()
    except Exception:
        return False


def obtener_modelos_cloud():
    api_key = os.environ.get("OLLAMA_API_KEY", "")
    if not api_key:
        return []
    try:
        respuesta = requests.get(
            "https://ollama.com/v1/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10,
        )
        if respuesta.status_code != 200:
            return []
        data = respuesta.json()
        return [item.get("id", "") for item in data.get("data", []) if item.get("id")]
    except Exception:
        return []


def _extraer_datos_basicos(mensaje, datos):
    texto = (mensaje or "").strip()
    texto_n = _normalizar_texto(texto)
    if not texto_n or _es_saludo_generico(texto_n) or _pide_mostrar_recomendacion(texto_n):
        return datos

    if not datos["nombre"]:
        m = re.search(
            r"(?:se llama|nombre(?: del sistema)?|sistema(?: se llama)?|proyecto(?: se llama)?)\s*[:\-]?\s*(.+)$",
            texto,
            flags=re.IGNORECASE,
        )
        if m:
            datos["nombre"] = _limpiar_valor(m.group(1))
        elif len(texto_n.split()) <= 6 and not any(p in texto_n for p in ("web", "movil", "móvil", "desktop", "api")):
            datos["nombre"] = _limpiar_valor(texto)

    if not datos["tipo"]:
        if any(p in texto_n for p in ("web", "aplicacion web", "aplicación web")):
            datos["tipo"] = "web"
        elif any(p in texto_n for p in ("movil", "móvil")):
            datos["tipo"] = "movil"
        elif "desktop" in texto_n:
            datos["tipo"] = "desktop"
        elif "api" in texto_n:
            datos["tipo"] = "API"

    if not datos["descripcion"]:
        if any(p in texto_n for p in ("gestiona", "administra", "permite", "sirve", "streaming", "como un", "como ", "parece", "similar a", "es como")):
            if "netflix" in texto_n or "streaming" in texto_n:
                datos["descripcion"] = "Sistema similar a Netflix para streaming de contenido multimedia."
            else:
                datos["descripcion"] = _limpiar_valor(texto)

    if not datos["objetivo"]:
        if any(
            p in texto_n
            for p in (
                "calidad",
                "seguridad",
                "mantenibilidad",
                "rendimiento",
                "usabilidad",
                "disponibilidad",
                "todo",
                "completo",
            )
        ):
            datos["objetivo"] = _limpiar_valor(texto)

    if not datos["alcance"]:
        if any(
            p in texto_n
            for p in (
                "usuarios",
                "accesos",
                "login",
                "permisos",
                "autenticacion",
                "autenticación",
                "codigo",
                "código",
                "base de datos",
                "bd",
                "procesos",
                "documentacion",
                "documentación",
                "politicas",
                "políticas",
            )
        ):
            datos["alcance"] = _limpiar_valor(texto)

    return datos


def _detectar_areas(datos):
    texto = " ".join(
        _normalizar_texto(datos.get(campo, ""))
        for campo in ("alcance", "descripcion", "objetivo", "nombre")
    )
    areas = []
    if any(p in texto for p in ("usuarios", "accesos", "login", "permisos", "autenticacion")):
        areas.append("usuarios_accesos")
    if "codigo" in texto or "código" in texto:
        areas.append("codigo")
    if any(p in texto for p in ("base de datos", "bd", "datos")):
        areas.append("base_datos")
    if any(p in texto for p in ("proceso", "procesos", "documentacion", "documentación", "politicas", "políticas")):
        areas.append("procesos_documentacion")
    return areas or ["general"]


def _opciones_tipo_auditoria(datos):
    areas = _detectar_areas(datos)
    opciones = []
    if "usuarios_accesos" in areas:
        opciones.append("auditoría de seguridad y cumplimiento")
    if "codigo" in areas:
        opciones.append("auditoría de código estático y mantenibilidad")
    if "base_datos" in areas:
        opciones.append("auditoría de seguridad de datos e integridad")
    if "procesos_documentacion" in areas:
        opciones.append("auditoría de cumplimiento y calidad")
    if not opciones:
        opciones = ["auditoría de seguridad y cumplimiento"]
    return opciones


def recomendar_tipo_auditoria(datos):
    opciones = _opciones_tipo_auditoria(datos)
    if len(opciones) == 1:
        valor = opciones[0]
        texto = (
            f"Por el área detectada, recomiendo {valor}. "
            "Esto permitirá revisar autenticación, permisos, roles y cumplimiento de buenas prácticas. "
            "¿Quieres usar esta recomendación?"
        )
    else:
        valor = "auditoría de seguridad y cumplimiento"
        texto = (
            "Por el área detectada, te recomiendo una auditoría mixta. "
            f"Puedes empezar con {opciones[0]} o combinarla con {opciones[1]}. "
            "Esto permitirá revisar seguridad, cumplimiento y calidad según el alcance. "
            "¿Quieres usar esta recomendación?"
        )
    return {"campo": "tipo_auditoria", "valor": valor, "texto": texto, "opciones": opciones}


def recomendar_riesgos_principales(datos):
    areas = _detectar_areas(datos)
    riesgos = []
    if "usuarios_accesos" in areas:
        riesgos.extend([
            "accesos no autorizados",
            "contraseñas débiles",
            "permisos mal configurados",
            "fuga de datos personales",
            "sesiones inseguras",
        ])
    if "codigo" in areas:
        riesgos.extend([
            "errores lógicos",
            "vulnerabilidades OWASP",
            "deuda técnica",
            "falta de pruebas",
            "malas prácticas de desarrollo",
        ])
    if "base_datos" in areas:
        riesgos.extend([
            "exposición de datos",
            "inyección SQL",
            "respaldos insuficientes",
            "permisos excesivos",
            "pérdida de integridad",
        ])
    if "procesos_documentacion" in areas:
        riesgos.extend([
            "requisitos incompletos",
            "falta de trazabilidad",
            "cambios sin control",
            "incumplimiento normativo",
        ])
    if not riesgos:
        riesgos = [
            "falta de trazabilidad",
            "controles de acceso débiles",
            "incumplimiento normativo",
        ]
    texto = "Para este alcance recomiendo estos riesgos principales:\n\n" + _formato_lista(riesgos[:5]) + "\n\n¿Quieres usar estos riesgos?"
    return {
        "campo": "riesgos_principales",
        "valor": riesgos[:5],
        "texto": texto,
    }


def recomendar_alcance_exclusiones(datos):
    areas = _detectar_areas(datos)
    if "usuarios_accesos" in areas:
        alcance = "registro, inicio de sesión, roles, permisos, gestión de usuarios y recuperación de contraseña"
        exclusiones = "infraestructura del servidor, red, rendimiento de streaming y catálogo multimedia"
    elif "codigo" in areas:
        alcance = "módulos de negocio, validaciones, capas críticas, repositorios y lógica de autorización"
        exclusiones = "infraestructura, rendimiento general, despliegue y monitoreo"
    elif "base_datos" in areas:
        alcance = "modelo de datos, accesos, consultas críticas, respaldos y controles de integridad"
        exclusiones = "red, interfaz gráfica y componentes de streaming"
    else:
        alcance = "procesos, documentación, políticas y controles relacionados con el sistema"
        exclusiones = "infraestructura, red y detalles puramente operativos"
    texto = (
        "Te propongo este alcance:\n"
        f"Alcance: {alcance}.\n"
        f"Exclusiones: {exclusiones}.\n"
        "¿Confirmas este alcance?"
    )
    return {"campo": "alcance_exclusiones", "valor": {"alcance": alcance, "exclusiones": exclusiones}, "texto": texto}


def _respuesta_no_sabe(campo, datos):
    if campo == "descripcion":
        return _ayuda_para_campo("descripcion")
    if campo == "tipo":
        return "No hay problema. Puedo ayudarte: web, móvil, desktop o API. Si quieres, dime el área y te recomiendo una opción."
    if campo == "objetivo":
        return "No pasa nada. Puedes elegir calidad, seguridad, mantenibilidad o cumplimiento."
    if campo == "alcance":
        return "No hay problema. Dime partes como usuarios, accesos, código, base de datos o procesos, y te propongo un alcance."
    return _ayuda_para_campo(campo)


def _resumen_fijo(datos):
    riesgos = datos.get("riesgos_principales", [])
    if isinstance(riesgos, list):
        riesgos_txt = "\n".join(f"- {r}" for r in riesgos) if riesgos else "- No definidos"
    else:
        riesgos_txt = str(riesgos or "- No definidos")
    alcance_ex = datos.get("alcance_exclusiones", {})
    if isinstance(alcance_ex, dict):
        alcance_txt = alcance_ex.get("alcance", "")
        exclusiones_txt = alcance_ex.get("exclusiones", "")
    else:
        alcance_txt = str(alcance_ex or "")
        exclusiones_txt = ""
    return (
        "Resumen de datos:\n"
        f"- Nombre: {datos.get('nombre', '')}\n"
        f"- Tipo: {datos.get('tipo', '')}\n"
        f"- Descripcion: {datos.get('descripcion', '')}\n"
        f"- Objetivo: {datos.get('objetivo', '')}\n"
        f"- Alcance: {datos.get('alcance', '')}\n"
        f"- Tipo de auditoria: {datos.get('tipo_auditoria', '')}\n"
        f"- Riesgos principales:\n{riesgos_txt}\n"
        f"- Alcance preliminar: {alcance_txt}\n"
        f"- Exclusiones: {exclusiones_txt}\n\n"
        "Esta correcto? Escribe generar para continuar."
    )


def _normalizar_estado_chat(datos_actuales):
    datos = dict(datos_actuales or {})
    for campo in CAMPOS_CHAT:
        datos[campo] = datos.get(campo, "") or ""
    datos.setdefault("tipo_auditoria", "")
    datos.setdefault("riesgos_principales", [])
    datos.setdefault("alcance_exclusiones", {})
    return datos


def _aceptar_recomendacion(datos, recomendacion):
    if not recomendacion:
        return datos
    datos = dict(datos)
    campo = recomendacion.get("campo", "")
    valor = recomendacion.get("valor")
    if campo == "riesgos_principales":
        datos[campo] = valor if isinstance(valor, list) else _lista_desde_texto(valor)
    else:
        datos[campo] = valor
    return datos


def _siguiente_recomendacion(datos):
    if not datos.get("tipo_auditoria"):
        return recomendar_tipo_auditoria(datos)
    if not datos.get("riesgos_principales"):
        return recomendar_riesgos_principales(datos)
    if not datos.get("alcance_exclusiones"):
        return recomendar_alcance_exclusiones(datos)
    return None


def conversar_chat(datos_actuales, mensaje, proveedor, modo_ia, campo_actual="", recomendacion_pendiente=None):
    if proveedor not in ("ollama_local", "ollama_nube"):
        raise Exception("Proveedor de chat no valido.")

    datos = _normalizar_estado_chat(datos_actuales)
    mensaje_limpio = (mensaje or "").strip()
    mensaje_norm = _normalizar_texto(mensaje_limpio)
    pending = recomendacion_pendiente or {}
    fase = (campo_actual or "").strip() or "nombre"

    if mensaje_limpio and not _es_saludo_generico(mensaje_limpio):
        if _es_fuera_de_contexto(mensaje_limpio, fase):
            return {
                "respuesta": "Soy un asistente de IA para ayudarte a crear planes de auditoría. Ahora dime el nombre del sistema que quieres auditar.",
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": fase or "nombre",
                "recomendacion_pendiente": pending or None,
            }
        datos = _extraer_datos_basicos(mensaje_limpio, datos)

    if pending and pending.get("campo"):
        if _es_afirmacion(mensaje_limpio):
            datos = _aceptar_recomendacion(datos, pending)
            campo_aceptado = pending.get("campo")
            pending = {}
            if campo_aceptado == "alcance_exclusiones":
                return {
                    "respuesta": _resumen_fijo(datos),
                    "datos": datos,
                    "listo": False,
                    "proveedor": proveedor,
                    "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                    "campo_actual": "confirmacion",
                    "recomendacion_pendiente": None,
                }
        elif _es_ambiguo(mensaje_limpio):
            return {
                "respuesta": pending.get("texto", "Te propongo una recomendación."),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": pending.get("campo", campo_actual or ""),
                "recomendacion_pendiente": pending,
            }
        elif _pide_mostrar_recomendacion(mensaje_limpio):
            return {
                "respuesta": pending.get("texto", "Te propongo una recomendación."),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": pending.get("campo", campo_actual or ""),
                "recomendacion_pendiente": pending,
            }
        elif _es_rechazo(mensaje_limpio):
            if pending.get("campo") == "tipo_auditoria":
                opciones = pending.get("opciones") or _opciones_tipo_auditoria(datos)
                texto = "Puedo enfocarla en " + ", ".join(opciones[:2]) + ". ¿Cuál prefieres?"
                return {
                    "respuesta": texto,
                    "datos": datos,
                    "listo": False,
                    "proveedor": proveedor,
                    "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                    "campo_actual": "tipo_auditoria",
                    "recomendacion_pendiente": {
                        "campo": "tipo_auditoria",
                        "valor": opciones[0] if opciones else pending.get("valor", ""),
                        "opciones": opciones,
                        "texto": texto,
                    },
                }
            return {
                "respuesta": "De acuerdo. Indícame otra opción o corrige el dato.",
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": pending.get("campo", campo_actual or ""),
                "recomendacion_pendiente": pending,
            }
        elif mensaje_limpio and not _es_saludo_generico(mensaje_limpio):
            if pending.get("campo") == "riesgos_principales":
                datos["riesgos_principales"] = _lista_desde_texto(mensaje_limpio)
            elif pending.get("campo") == "alcance_exclusiones":
                datos["alcance_exclusiones"] = {
                    "alcance": mensaje_limpio,
                    "exclusiones": "Por definir si el usuario no especifica más detalles.",
                }
            else:
                datos[pending.get("campo")] = mensaje_limpio
            pending = {}

    faltantes = [campo for campo in CAMPOS_CHAT if not datos.get(campo)]
    if faltantes:
        if _es_ambiguo(mensaje_limpio):
            return {
                "respuesta": _respuesta_no_sabe(faltantes[0], datos),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": faltantes[0],
                "recomendacion_pendiente": pending or None,
            }
        if _pide_mostrar_recomendacion(mensaje_limpio) and pending:
            return {
                "respuesta": pending.get("texto", "Te propongo una recomendación."),
                "datos": datos,
                "listo": False,
                "proveedor": proveedor,
                "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
                "campo_actual": pending.get("campo", faltantes[0]),
                "recomendacion_pendiente": pending,
            }
        return {
            "respuesta": _pregunta_fija(faltantes[0]) if faltantes[0] != "descripcion" else _ayuda_para_campo("descripcion"),
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
            "campo_actual": faltantes[0],
            "recomendacion_pendiente": pending or None,
        }

    next_rec = pending if pending else _siguiente_recomendacion(datos)
    if next_rec:
        return {
            "respuesta": next_rec["texto"],
            "datos": datos,
            "listo": False,
            "proveedor": proveedor,
            "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
            "campo_actual": next_rec["campo"],
            "recomendacion_pendiente": next_rec,
        }

    if fase == "confirmacion" and mensaje_norm in {"generar", "confirmar", "si", "sí", "adelante", "listo", "ok", "correcto"}:
        return {
            "respuesta": "Listo. Generare el plan de auditoria.",
            "datos": datos,
            "listo": True,
            "proveedor": proveedor,
            "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
            "campo_actual": "confirmacion",
            "recomendacion_pendiente": None,
        }

    return {
        "respuesta": _resumen_fijo(datos),
        "datos": datos,
        "listo": False,
        "proveedor": proveedor,
        "modelo": obtener_modelo(modo_ia) if proveedor == "ollama_local" else _modelo_cloud(modo_ia),
        "campo_actual": "confirmacion",
        "recomendacion_pendiente": None,
    }


def _ayuda_para_campo(campo):
    ayudas = {
        "nombre": "Dime el nombre del sistema que quieres auditar. Por ejemplo: Jellyfin, Sistema de ventas o Portal de clientes.",
        "tipo": "Dime qué tipo de sistema es. Por ejemplo: web, móvil, desktop o API.",
        "descripcion": "Perfecto. Ahora descríbeme brevemente qué hace el sistema. Por ejemplo: vende productos, gestiona inventario, procesa pagos o genera reportes.",
        "objetivo": "Dime qué quieres evaluar en la auditoría. Por ejemplo: calidad, seguridad, mantenibilidad o cumplimiento.",
        "alcance": "Dime qué partes quieres auditar. Por ejemplo: usuarios, accesos, código, base de datos o procesos.",
    }
    return ayudas.get(campo, "Dime un poco más para continuar.")


def _respuesta_no_sabe(campo, datos):
    if campo == "descripcion":
        return "No hay problema. Descríbelo en palabras simples: ¿qué hace el sistema? Por ejemplo: vende productos, administra usuarios, gestiona inventario o reproduce contenido."
    if campo == "tipo":
        return "No hay problema. Puedo ayudarte: web, móvil, desktop o API. Si quieres, dime el área y te recomiendo una opción."
    if campo == "objetivo":
        return "No pasa nada. Puedes elegir calidad, seguridad, mantenibilidad o cumplimiento."
    if campo == "alcance":
        return "No hay problema. Dime partes como usuarios, accesos, código, base de datos o procesos, y te propongo un alcance."
    return _ayuda_para_campo(campo)


def _extraer_datos_basicos(mensaje, datos):
    texto = (mensaje or "").strip()
    texto_n = _normalizar_texto(texto)
    if not texto_n or _es_saludo_generico(texto_n) or _pide_mostrar_recomendacion(texto_n):
        return datos

    if not datos["nombre"]:
        m = re.search(
            r"(?:se llama|nombre(?: del sistema)?|sistema(?: se llama)?|proyecto(?: se llama)?)\s*[:\-]?\s*(.+)$",
            texto,
            flags=re.IGNORECASE,
        )
        if m:
            datos["nombre"] = _limpiar_valor(m.group(1))
        elif len(texto_n.split()) <= 6 and not any(p in texto_n for p in ("web", "movil", "móvil", "desktop", "api")):
            datos["nombre"] = _limpiar_valor(texto)

    if not datos["tipo"]:
        if any(p in texto_n for p in ("web", "aplicacion web", "aplicación web")):
            datos["tipo"] = "web"
        elif any(p in texto_n for p in ("movil", "móvil")):
            datos["tipo"] = "movil"
        elif "desktop" in texto_n:
            datos["tipo"] = "desktop"
        elif "api" in texto_n:
            datos["tipo"] = "API"

    if not datos["descripcion"]:
        basura = {
            "no se", "no sé", "nose", "ni idea", "ok", "okay", "si", "sí", "dime",
            "cuales", "cuáles", "ayudame", "ayúdame", "que pongo", "qué pongo",
            "no entiendo"
        }
        if len(texto_n.split()) >= 2 and texto_n not in basura and not any(f in texto_n for f in basura):
            if "netflix" in texto_n or "streaming" in texto_n:
                datos["descripcion"] = "Sistema similar a Netflix para streaming de contenido multimedia."
            elif any(p in texto_n for p in ("como un", "similar a", "como ", "parece", "gestiona", "administra", "permite", "sirve", "vende", "controla", "procesa", "reproduce", "almacena")):
                datos["descripcion"] = _limpiar_valor(texto)
            else:
                datos["descripcion"] = _limpiar_valor(texto)

    if not datos["objetivo"]:
        if any(
            p in texto_n
            for p in (
                "calidad",
                "seguridad",
                "mantenibilidad",
                "rendimiento",
                "usabilidad",
                "disponibilidad",
                "todo",
                "completo",
            )
        ):
            datos["objetivo"] = _limpiar_valor(texto)

    if not datos["alcance"]:
        if any(
            p in texto_n
            for p in (
                "usuarios",
                "accesos",
                "codigo",
                "código",
                "base de datos",
                "procesos",
                "modulo",
                "módulo",
                "catalogo",
                "catálogo",
                "series",
                "peliculas",
                "películas",
                "documentos",
                "reportes",
            )
        ):
            datos["alcance"] = _limpiar_valor(texto)

    return datos
