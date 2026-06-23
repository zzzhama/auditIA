import os
import unicodedata

from ai_service import generar_respuesta
from rag import buscar_contexto_rag


PROVEEDORES_VALIDOS = {"ollama_local", "ollama_nube"}
MODOS_VALIDOS = {"rapido", "equilibrado", "calidad"}


def skill_analizar_solicitud(datos):
    proveedor = datos.get("proveedor", "ollama_local")
    modo_ia = datos.get("modo_ia", "equilibrado")
    if proveedor not in PROVEEDORES_VALIDOS:
        proveedor = "ollama_local"
    if proveedor == "ollama_nube" and not modo_ia:
        modo_ia = "gpt-oss:120b"
    if proveedor != "ollama_nube" and modo_ia not in MODOS_VALIDOS:
        modo_ia = "equilibrado"
    return {
        "nombre": datos.get("nombre", "").strip(),
        "tipo": datos.get("tipo", "").strip(),
        "descripcion": datos.get("descripcion", "").strip(),
        "objetivo": datos.get("objetivo", "").strip(),
        "tipo_auditoria": datos.get("tipo_auditoria", "").strip(),
        "riesgos_principales": datos.get("riesgos_principales", []),
        "alcance_exclusiones": datos.get("alcance_exclusiones", {}),
        "proveedor": proveedor,
        "modo_ia": modo_ia,
        "fecha_inicio": datos.get("fecha_inicio", "").strip(),
        "duracion": datos.get("duracion", "").strip(),
        "fecha_cierre": datos.get("fecha_cierre", "").strip(),
        "responsable": datos.get("responsable", "").strip(),
        "tecnologias": datos.get("tecnologias", "").strip(),
        "arquitectura": datos.get("arquitectura", "").strip(),
        "usuarios_afectados": datos.get("usuarios_afectados", "").strip(),
        "alcance": datos.get("alcance", "").strip(),
    }


def skill_buscar_contexto_rag(datos):
    consulta = f"""
Sistema: {datos["nombre"]}
Tipo: {datos["tipo"]}
Descripcion: {datos["descripcion"]}
Objetivo: {datos["objetivo"]}

Buscar informacion relevante sobre ISO 25040, ISO 12207, ISO 14764, ISO 19011,
fases de auditoria de software, requerimientos de evaluacion, diseno de evaluacion,
metodos de auditoria, checklist, calidad de software, ciclo de vida y mantenimiento.
"""
    return buscar_contexto_rag(consulta)


def skill_construir_prompt(datos, resultado_rag):
    enfoque_normas = []
    texto_base = " ".join([
        datos["nombre"],
        datos["tipo"],
        datos["descripcion"],
        datos["objetivo"],
        datos["alcance"],
        datos["tipo_auditoria"],
        str(datos["riesgos_principales"]),
        str(datos["alcance_exclusiones"]),
    ]).lower()
    if any(p in texto_base for p in ("calidad", "seguridad", "usabilidad", "funcionalidad", "mantenibilidad", "calidad en uso")):
        enfoque_normas.append("ISO 25040 como norma principal para evaluar calidad, seguridad, funcionalidad, usabilidad, mantenibilidad y calidad en uso.")
    else:
        enfoque_normas.append("ISO 25040 como referencia complementaria para criterios de calidad del producto cuando aplique.")
    if any(p in texto_base for p in ("requisit", "diseñ", "disen", "desarroll", "prueba", "operacion", "operación", "document")):
        enfoque_normas.append("ISO 12207 como norma principal para revisar requisitos, diseño, desarrollo, pruebas, operación y documentación.")
    else:
        enfoque_normas.append("ISO 12207 como referencia complementaria para el ciclo de vida y trazabilidad si el caso lo requiere.")
    if any(p in texto_base for p in ("manten", "cambio", "soporte", "evoluc", "incidenc")):
        enfoque_normas.append("ISO 14764 como norma principal para mantenimiento, cambios, soporte, evolución del software y gestión de incidencias.")
    else:
        enfoque_normas.append("ISO 14764 como referencia complementaria para mantenimiento y control de cambios cuando sea pertinente.")
    return f"""
Eres AuditAI, un agente experto en auditoria de software.
Usa el CONTEXTO RAG y entrega un plan profesional en markdown real:
# para el titulo principal, ## para cada seccion, ### para subsecciones.
Usa listas con - y tablas markdown cuando compare criterios o metodos.
No uses separadores ====.
El plan debe incluir estas 14 secciones:
1. Informacion General
2. Resumen Ejecutivo
3. Contexto del Sistema
4. Alcance y Objetivos
5. Justificacion de normas seleccionadas
6. Marco Normativo Seleccionado
7. Metodologia
8. Fases del Proceso de Auditoria
9. Requerimientos de Evaluacion
10. Diseno de Evaluacion
11. Evaluacion de Riesgos
12. Checklist de Auditoria
13. Plan de Accion
14. Conclusiones y Recomendaciones
15. Fuentes y Referencias RAG

Reglas para normas ISO:
- No menciones todas las normas al mismo nivel.
- Decide cuales son principales y cuales complementarias segun el sistema, el tipo de auditoria, las areas auditadas y los riesgos.
- Usa ISO 25040 cuando el caso evalua calidad del producto software, seguridad, funcionalidad, usabilidad, mantenibilidad o calidad en uso.
- Usa ISO 12207 cuando el plan revisa procesos del ciclo de vida: requisitos, diseño, desarrollo, pruebas, operacion o documentacion.
- Usa ISO 14764 cuando el plan incluye mantenimiento, cambios, soporte, evolucion del software o gestion de incidencias.
- Si una norma no es central, presentala como apoyo o referencia complementaria.
- Explica por que se eligio cada norma con base en el contexto RAG y los datos del sistema.
- No copies definiciones genericas; adapta la justificacion al caso concreto.
- Incluye una comparacion breve si ayuda a distinguir norma principal y complementarias.
- Debes incluir una tabla markdown con estas columnas exactas:
Norma | Rol en esta auditoria | Justificacion | Uso dentro del plan
- En esa tabla deben aparecer al menos ISO 25040, ISO 12207 e ISO 14764.
- Antes de la tabla, agrega un resumen corto con:
Norma principal:
Normas complementarias:
Motivo:
- La seccion debe llamarse exactamente "Justificacion de normas seleccionadas" o "Justificación de normas seleccionadas".

Normas a priorizar segun el caso:
{chr(10).join(f"- {linea}" for linea in enfoque_normas)}

CONTEXTO RAG:
{resultado_rag["contexto"]}

DATOS:
Nombre: {datos["nombre"]}
Tipo: {datos["tipo"]}
Descripcion: {datos["descripcion"]}
Objetivo: {datos["objetivo"]}
Alcance: {datos["alcance"]}
Tipo de auditoria: {datos["tipo_auditoria"]}
Riesgos principales: {datos["riesgos_principales"]}
Alcance y exclusiones: {datos["alcance_exclusiones"]}
Responsable: {datos["responsable"]}
Tecnologias: {datos["tecnologias"]}
Arquitectura: {datos["arquitectura"]}
Usuarios afectados: {datos["usuarios_afectados"]}
Fecha inicio: {datos["fecha_inicio"]}
Duracion: {datos["duracion"]}
Fecha cierre: {datos["fecha_cierre"]}
"""


def skill_preparar_resultado(datos, resultado_ia, resultado_rag):
    return {
        "datos": datos,
        "proveedor": resultado_ia["proveedor"],
        "modelo": resultado_ia["modelo"],
        "plan": resultado_ia["respuesta"],
        "fuentes_rag": resultado_rag["fuentes"],
    }


def ejecutar_agente(datos):
    datos_normalizados = skill_analizar_solicitud(datos)
    if not all(datos_normalizados[campo] for campo in ("nombre", "tipo", "descripcion", "objetivo")):
        return {"error": "Faltan datos obligatorios."}
    if datos_normalizados["proveedor"] == "ollama_nube" and not os.environ.get("OLLAMA_API_KEY", "").strip():
        return {"error": "Ollama Cloud requiere una API key. Configurala en el boton Configuracion."}

    resultado_rag = skill_buscar_contexto_rag(datos_normalizados)
    prompt = skill_construir_prompt(datos_normalizados, resultado_rag)
    try:
        resultado_ia = generar_respuesta(
            prompt=prompt,
            proveedor=datos_normalizados["proveedor"],
            modo=datos_normalizados["modo_ia"],
            datos_auditai={
                "nombre": datos_normalizados["nombre"],
                "tipo": datos_normalizados["tipo"],
                "descripcion": datos_normalizados["descripcion"],
                "objetivo": datos_normalizados["objetivo"],
                "tipo_auditoria": datos_normalizados["tipo_auditoria"],
                "riesgos_principales": datos_normalizados["riesgos_principales"],
                "alcance_exclusiones": datos_normalizados["alcance_exclusiones"],
                "fecha_inicio": datos_normalizados["fecha_inicio"],
                "duracion": datos_normalizados["duracion"],
                "fecha_cierre": datos_normalizados["fecha_cierre"],
                "responsable": datos_normalizados["responsable"],
                "tecnologias": datos_normalizados["tecnologias"],
                "arquitectura": datos_normalizados["arquitectura"],
                "usuarios_afectados": datos_normalizados["usuarios_afectados"],
                "alcance": datos_normalizados["alcance"],
                "contexto_rag": resultado_rag["contexto"],
                "fuentes_rag": resultado_rag["fuentes"],
            },
        )
    except Exception as e:
        return {"error": str(e)}

    return skill_preparar_resultado(datos_normalizados, resultado_ia, resultado_rag)
