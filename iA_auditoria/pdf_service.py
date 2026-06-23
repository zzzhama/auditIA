from io import BytesIO
import os
import re


def _import_reportlab():
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
            HRFlowable,
        )
    except ImportError as exc:
        raise RuntimeError("pip install reportlab") from exc

    return {
        "colors": colors,
        "TA_CENTER": TA_CENTER,
        "TA_JUSTIFY": TA_JUSTIFY,
        "A4": A4,
        "ParagraphStyle": ParagraphStyle,
        "getSampleStyleSheet": getSampleStyleSheet,
        "cm": cm,
        "Paragraph": Paragraph,
        "SimpleDocTemplate": SimpleDocTemplate,
        "Spacer": Spacer,
        "Table": Table,
        "TableStyle": TableStyle,
        "HRFlowable": HRFlowable,
        "pdfmetrics": pdfmetrics,
        "TTFont": TTFont,
    }


def _buscar_fuente_pair():
    candidatos = [
        (
            r"C:\Windows\Fonts\DejaVuSans.ttf",
            r"C:\Windows\Fonts\DejaVuSans-Bold.ttf",
        ),
        (
            r"C:\Windows\Fonts\LiberationSans-Regular.ttf",
            r"C:\Windows\Fonts\LiberationSans-Bold.ttf",
        ),
        (
            r"/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            r"/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (
            r"/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            r"/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ),
        (
            r"/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            r"/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ),
    ]
    for regular, bold in candidatos:
        if os.path.exists(regular):
            return regular, bold if os.path.exists(bold) else regular
    return None, None


def registrar_fuente_unicode(rl):
    regular, bold = _buscar_fuente_pair()
    if not regular:
        return "Helvetica", "Helvetica-Bold"
    try:
        rl["pdfmetrics"].registerFont(rl["TTFont"]("AuditAIUnicode", regular))
        if bold and bold != regular:
            rl["pdfmetrics"].registerFont(rl["TTFont"]("AuditAIUnicode-Bold", bold))
            return "AuditAIUnicode", "AuditAIUnicode-Bold"
        return "AuditAIUnicode", "AuditAIUnicode"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def _normalizar_busqueda(texto):
    texto = limpiar_texto(texto).lower()
    return re.sub(r"\s+", " ", texto).strip()


def limpiar_texto(texto):
    if texto is None:
        return ""
    reemplazos = {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00a0": " ",
        "\u2022": "-",
        "■": "-",
        "�": "",
        "\u200b": "",
        "\u00ad": "-",
        "â– ": "-",
    }
    texto = str(texto)
    for original, reemplazo in reemplazos.items():
        texto = texto.replace(original, reemplazo)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return texto


def limpiar_markdown_inline(texto):
    texto = limpiar_texto(texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
    texto = re.sub(r"\*(.+?)\*", r"<i>\1</i>", texto)
    texto = re.sub(r"`(.+?)`", r"\1", texto)
    return texto


def etiqueta_proveedor(valor):
    mapa = {
        "auditai": "AuditAI",
        "auditai_oficial": "AuditAI",
        "demo": "AuditAI",
        "ollama_local": "Ollama Local",
        "ollama_nube": "Ollama Cloud",
    }
    return mapa.get(valor, valor or "AuditAI")


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColorRGB(0.5, 0.5, 0.5)
    canvas.drawString(1.7 * 28.35, 1.0 * 28.35, limpiar_texto("Generado por AuditAI"))
    canvas.drawRightString(19.3 * 28.35, 1.0 * 28.35, limpiar_texto(f"Pagina {doc.page}"))
    canvas.restoreState()


def hacer_estilos(rl):
    base = rl["getSampleStyleSheet"]()
    c = rl["colors"]
    fuente_regular, fuente_bold = registrar_fuente_unicode(rl)
    rojo = c.HexColor("#7F1D1D")
    gris = c.HexColor("#1F2937")
    return {
        "titulo": rl["ParagraphStyle"](
            "Ti",
            parent=base["Title"],
            fontName=fuente_bold,
            fontSize=22,
            leading=28,
            alignment=rl["TA_CENTER"],
            textColor=rojo,
            spaceAfter=4,
        ),
        "subtitulo": rl["ParagraphStyle"](
            "Su",
            parent=base["Normal"],
            fontName=fuente_regular,
            fontSize=11,
            leading=15,
            alignment=rl["TA_CENTER"],
            textColor=c.HexColor("#6B7280"),
            spaceAfter=16,
        ),
        "meta_label": rl["ParagraphStyle"](
            "ML",
            parent=base["Normal"],
            fontName=fuente_bold,
            fontSize=9,
            textColor=gris,
        ),
        "meta_val": rl["ParagraphStyle"](
            "MV",
            parent=base["Normal"],
            fontName=fuente_regular,
            fontSize=9,
            textColor=c.HexColor("#4B5563"),
        ),
        "h1": rl["ParagraphStyle"](
            "H1",
            parent=base["Normal"],
            fontName=fuente_bold,
            fontSize=11,
            leading=14,
            textColor=c.white,
            backColor=rojo,
            borderPadding=(5, 8, 5, 8),
            spaceBefore=14,
            spaceAfter=6,
        ),
        "h2": rl["ParagraphStyle"](
            "H2",
            parent=base["Normal"],
            fontName=fuente_bold,
            fontSize=10,
            leading=13,
            textColor=rojo,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "h3": rl["ParagraphStyle"](
            "H3",
            parent=base["Normal"],
            fontName=fuente_bold,
            fontSize=9.5,
            leading=12,
            textColor=gris,
            spaceBefore=6,
            spaceAfter=2,
        ),
        "body": rl["ParagraphStyle"](
            "Bo",
            parent=base["Normal"],
            fontName=fuente_regular,
            fontSize=9,
            leading=13,
            textColor=gris,
            alignment=rl["TA_JUSTIFY"],
            spaceAfter=3,
        ),
        "item": rl["ParagraphStyle"](
            "It",
            parent=base["Normal"],
            fontName=fuente_regular,
            fontSize=9,
            leading=13,
            leftIndent=14,
            firstLineIndent=-8,
            textColor=gris,
            spaceAfter=2,
        ),
        "tabla_header": rl["ParagraphStyle"](
            "TH",
            parent=base["Normal"],
            fontName=fuente_bold,
            fontSize=8,
            textColor=c.white,
            alignment=rl["TA_CENTER"],
        ),
        "tabla_cell": rl["ParagraphStyle"](
            "TC",
            parent=base["Normal"],
            fontName=fuente_regular,
            fontSize=8,
            leading=11,
            textColor=gris,
        ),
    }


def nivel_heading_markdown(linea):
    m = re.match(r"^(#{1,3})\s+(.*)", linea.strip())
    if m:
        return len(m.group(1)), m.group(2).strip()
    return 0, ""


def es_linea_tabla(linea):
    s = linea.strip()
    return s.startswith("|") and s.endswith("|")


def parsear_tabla_markdown(lineas_tabla, rl, estilos):
    filas_raw = []
    for linea in lineas_tabla:
        linea = linea.strip()
        if re.match(r"^\|[-| :]+\|$", linea):
            continue
        if linea.startswith("|") and linea.endswith("|"):
            celdas = [c.strip() for c in linea[1:-1].split("|")]
            filas_raw.append(celdas)

    if not filas_raw:
        return None

    max_cols = max(len(f) for f in filas_raw)
    filas = []
    for i, fila in enumerate(filas_raw):
        while len(fila) < max_cols:
            fila.append("")
        estilo = estilos["tabla_header"] if i == 0 else estilos["tabla_cell"]
        filas.append([rl["Paragraph"](limpiar_markdown_inline(c), estilo) for c in fila])

    col_w = 17.6 / max_cols
    col_widths = [col_w * 28.35] * max_cols
    tabla = rl["Table"](filas, colWidths=col_widths, repeatRows=1, splitByRow=1, splitInRow=1)
    rojo = rl["colors"].HexColor("#7F1D1D")
    tabla.setStyle(
        rl["TableStyle"](
            [
                ("BACKGROUND", (0, 0), (-1, 0), rojo),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [rl["colors"].HexColor("#FEF2F2"), rl["colors"].white]),
                ("GRID", (0, 0), (-1, -1), 0.3, rl["colors"].HexColor("#E5E7EB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tabla


def renderizar_contenido(elementos, texto_ia, rl, estilos):
    if not texto_ia:
        return

    Paragraph = rl["Paragraph"]
    Spacer = rl["Spacer"]
    HRFlowable = rl["HRFlowable"]

    lineas = (texto_ia or "").splitlines()
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        texto = linea.strip()

        if not texto:
            i += 1
            continue

        if re.match(r"^[-_]{3,}$", texto):
            elementos.append(
                HRFlowable(
                    width="100%",
                    thickness=0.5,
                    color=rl["colors"].HexColor("#E5E7EB"),
                    spaceBefore=4,
                    spaceAfter=4,
                )
            )
            i += 1
            continue

        if es_linea_tabla(linea):
            bloque_tabla = []
            while i < len(lineas) and (
                es_linea_tabla(lineas[i]) or re.match(r"^\|[-| :]+\|$", lineas[i].strip())
            ):
                bloque_tabla.append(lineas[i])
                i += 1
            tabla = parsear_tabla_markdown(bloque_tabla, rl, estilos)
            if tabla:
                elementos.append(Spacer(1, 4))
                elementos.append(tabla)
                elementos.append(Spacer(1, 6))
            continue

        nivel, titulo = nivel_heading_markdown(linea)
        if nivel == 1:
            elementos.append(Paragraph(limpiar_texto(titulo), estilos["h1"]))
            i += 1
            continue
        if nivel == 2:
            elementos.append(Paragraph(limpiar_markdown_inline(titulo), estilos["h2"]))
            i += 1
            continue
        if nivel == 3:
            elementos.append(Paragraph(limpiar_markdown_inline(titulo), estilos["h3"]))
            i += 1
            continue

        if texto.startswith("- ") or texto.startswith("* ") or re.match(r"^\d+\.\s", texto):
            contenido = re.sub(r"^[-*]\s+", "• ", texto)
            elementos.append(Paragraph(limpiar_markdown_inline(contenido), estilos["item"]))
            i += 1
            continue

        elementos.append(Paragraph(limpiar_markdown_inline(texto), estilos["body"]))
        i += 1


def _seccion_normas_por_defecto():
    return (
        "## Justificacion de normas seleccionadas\n"
        "Norma principal: ISO 25040\n"
        "Normas complementarias: ISO 12207, ISO 14764\n"
        "Motivo: auditoria enfocada en calidad, seguridad, usuarios, accesos y control del producto.\n\n"
        "| Norma | Rol en esta auditoria | Justificacion | Uso dentro del plan |\n"
        "| --- | --- | --- | --- |\n"
        "| ISO 25040 | Principal | Se usa porque la auditoria evalua calidad del producto software, seguridad, funcionalidad, usabilidad y mantenibilidad. | Define criterios de evaluacion, metricas y caracteristicas de calidad. |\n"
        "| ISO 12207 | Complementaria | Se usa para revisar procesos del ciclo de vida como requisitos, diseno, desarrollo, pruebas, operacion y documentacion. | Apoya la revision de procesos y evidencias. |\n"
        "| ISO 14764 | Complementaria | Se usa para aspectos de mantenimiento, gestion de cambios, soporte, evolucion e incidencias. | Apoya la evaluacion de mantenimiento y control de cambios. |\n"
    )


def _seccion_diseno_evaluacion_por_defecto():
    return (
        "## 10. Diseño de Evaluación\n"
        "| Requerimiento | Método de evaluación | Evidencia esperada | Criterio de aceptación |\n"
        "| --- | --- | --- | --- |\n"
        "| R1 - Autenticación segura | Inspección de configuración y prueba de login | Configuración TLS, código de autenticación, reporte de prueba | Uso de HTTPS y hash seguro de contraseñas |\n"
        "| R2 - Gestión de contraseñas | Revisión de políticas y pruebas funcionales | Política de contraseñas, logs de cambio, configuración del sistema | Cumple longitud, complejidad y expiración definida |\n"
        "| R3 - Control de acceso basado en roles | Pruebas de autorización y revisión de roles | Matriz de roles, código de autorización, casos de prueba | Cada acción valida permisos correctamente |\n"
        "| R4 - Registro de auditoría | Revisión de logs y trazabilidad | Logs de acceso, eventos críticos, base de auditoría | Eventos críticos registrados con usuario y fecha |\n"
        "| R5 - Recuperación de contraseña | Prueba funcional y revisión de tokens | Código de recuperación, logs de uso, pruebas de expiración | Tokens de un solo uso y expiración corta |\n"
        "| R6 - Mantenimiento y gestión de cambios | Revisión de repositorio y CI/CD | Commits, pull requests, pruebas automatizadas | Cambios revisados y con evidencia de pruebas |\n"
        "| R7 - Protección de datos personales | Revisión de cifrado y configuración | Configuración de BD, TLS, scripts de migración | Datos cifrados en tránsito y reposo |\n"
        "| R8 - Usabilidad | Pruebas de usuario y checklist de accesibilidad | Resultados de pruebas, métricas de abandono | Flujo comprensible y accesible |\n"
    )


def _seccion_diseno_incompleta(contenido):
    texto = _normalizar_busqueda(contenido)
    if "diseno de evaluacion" not in texto:
        return False
    idx = texto.find("10. diseno de evaluacion")
    if idx == -1:
        return True
    resto = texto[idx:]
    filas = re.findall(r"(?m)^\s*\|.*\|\s*$", resto)
    if len(filas) < 4:
        return True
    tail = resto[-200:]
    return any(p in tail for p in ("| ins", "| en", "| par", "| conf", "| met"))


def generar_pdf_auditoria(plan):
    rl = _import_reportlab()
    estilos = hacer_estilos(rl)
    colors = rl["colors"]
    rojo = colors.HexColor("#7F1D1D")

    buffer = BytesIO()
    doc = rl["SimpleDocTemplate"](
        buffer,
        pagesize=rl["A4"],
        rightMargin=1.7 * rl["cm"],
        leftMargin=1.7 * rl["cm"],
        topMargin=1.8 * rl["cm"],
        bottomMargin=1.8 * rl["cm"],
        title=f"Plan AuditAI - {plan.get('nombre', 'auditoria')}",
        author="AuditAI",
    )

    elementos = []

    elementos.append(rl["Spacer"](1, 20))
    elementos.append(rl["Paragraph"]("Plan de Auditoria de Software", estilos["titulo"]))
    elementos.append(rl["Paragraph"](limpiar_texto(plan.get("nombre", "Sistema de software")), estilos["subtitulo"]))
    elementos.append(
        rl["HRFlowable"](width="100%", thickness=2, color=rojo, spaceBefore=4, spaceAfter=16)
    )

    proveedor = etiqueta_proveedor(plan.get("proveedor", ""))
    modelo = limpiar_texto(plan.get("modelo", "No especificado"))
    fecha = limpiar_texto(plan.get("fecha_creacion", "No especificada"))
    tipo = limpiar_texto(plan.get("tipo", "No especificado"))

    meta_data = [
        ["Sistema", limpiar_texto(plan.get("nombre", ""))],
        ["Tipo", tipo],
        ["Fecha", fecha],
        ["Proveedor IA", proveedor],
        ["Modelo IA", modelo],
    ]

    meta_tabla = rl["Table"](
        [[rl["Paragraph"](limpiar_texto(k), estilos["meta_label"]), rl["Paragraph"](limpiar_texto(v), estilos["meta_val"])]
         for k, v in meta_data],
        colWidths=[3.5 * 28.35, 13.5 * 28.35],
        splitByRow=1,
        splitInRow=1,
    )
    meta_tabla.setStyle(
        rl["TableStyle"](
            [
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.HexColor("#FEF2F2"), colors.white]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E7EB")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elementos.append(meta_tabla)
    elementos.append(rl["Spacer"](1, 20))
    elementos.append(
        rl["HRFlowable"](width="100%", thickness=1, color=colors.HexColor("#E5E7EB"), spaceBefore=4, spaceAfter=16)
    )

    contenido = plan.get("plan", "")
    print("[PDF] len(plan_text):", len(contenido or ""))
    print("[PDF] tail(plan_text):", (contenido or "")[-1000:])
    texto_norm = _normalizar_busqueda(contenido)
    variantes = [
        "justificacion de normas seleccionadas",
        "justificación de normas seleccionadas",
        "justificacion de normas iso",
        "justificación de normas iso",
        "normas seleccionadas",
    ]
    if not any(variante in texto_norm for variante in variantes):
        contenido = _seccion_normas_por_defecto() + "\n" + contenido
    else:
        if "justificacion de normas seleccionadas" not in texto_norm and "justificación de normas seleccionadas" not in texto_norm:
            contenido = "## Justificacion de normas seleccionadas\n" + contenido

    if _seccion_diseno_incompleta(contenido):
        print("[PDF] Seccion 'Diseno de Evaluacion' incompleta, insertando respaldo.")
        patron = r"(?is)(##\s*10\.\s*dise[oñ]o de evaluacion.*?)(?=\n##\s*\d+\.|\Z)"
        if re.search(patron, contenido):
            contenido = re.sub(
                patron,
                _seccion_diseno_evaluacion_por_defecto() + "\n",
                contenido,
                count=1,
            )
        else:
            contenido = contenido.rstrip() + "\n\n" + _seccion_diseno_evaluacion_por_defecto()
    renderizar_contenido(elementos, contenido, rl, estilos)

    doc.build(elementos, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer
