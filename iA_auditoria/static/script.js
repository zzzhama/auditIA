const chatBox = document.getElementById("chatBox");
const chatInput = document.getElementById("chatInput");
const btnChatEnviar = document.getElementById("btnChatEnviar");
const btnMiniConfig = document.getElementById("btnMiniConfig");

const btnModoChat = document.getElementById("btnModoChat");
const btnModoFormulario = document.getElementById("btnModoFormulario");
const btnAbrirHistorial = document.getElementById("btnAbrirHistorial");
const btnMenu = document.getElementById("btnMenu");
const sidebar = document.getElementById("sidebar");

const chatView = document.getElementById("chatView");
const formView = document.getElementById("formView");

const configModal = document.getElementById("configModal");
const btnAbrirConfig = document.getElementById("btnAbrirConfig");
const btnCerrarConfig = document.getElementById("btnCerrarConfig");
const btnGuardarConfig = document.getElementById("btnGuardarConfig");

const historialModal = document.getElementById("historialModal");
const btnCerrarHistorial = document.getElementById("btnCerrarHistorial");
const historial = document.getElementById("historial");

const detalleModal = document.getElementById("detalleModal");
const btnCerrarDetalle = document.getElementById("btnCerrarDetalle");
const detalleTitulo = document.getElementById("detalleTitulo");
const detalleMeta = document.getElementById("detalleMeta");
const detallePlan = document.getElementById("detallePlan");
const btnPdfPronto = document.getElementById("btnPdfPronto");

const auditForm = document.getElementById("auditForm");
const btnGenerar = document.getElementById("btnGenerar");

const proveedorSelect = document.getElementById("proveedor");
const modoSelect = document.getElementById("modo_ia");

const configProveedor = document.getElementById("configProveedor");
const configModo = document.getElementById("configModo");
const modoActualTexto = document.getElementById("modoActualTexto");
const modoHelp = document.getElementById("modoHelp");
const configModoHelp = document.getElementById("configModoHelp");
const cloudKeyBox = document.getElementById("cloudKeyBox");
const cloudApiKey = document.getElementById("cloudApiKey");
const cloudKeyEstado = document.getElementById("cloudKeyEstado");
const btnGuardarCloudKey = document.getElementById("btnGuardarCloudKey");

const MODO_HELP_OLLAMA = "Solo aplica a Ollama: rapido, equilibrado o calidad.";
const MODO_HELP_CLOUD = "Selecciona el modelo disponible de Ollama Cloud.";
const MODELOS_LOCALES = [
    ["rapido", "Rapido - gemma3:4b"],
    ["equilibrado", "Equilibrado - mistral"],
    ["calidad", "Calidad - llama3.1:8b"]
];
const MODELOS_CLOUD_FALLBACK = ["gemma4:31b", "gpt-oss:120b", "deepseek-v3.1:671b"];

let ultimoPlan = null;
let planDetalleActualId = null;
let historialChat = [];
let datosChat = {};
let campoActualChat = "";
let recomendacionPendienteChat = null;

let estado = crearEstadoInicial();
let cloudKeyConfigurada = false;

function crearEstadoInicial(base = {}) {
    return {
        proveedor: base.proveedor || "ollama_local",
        modo_ia: base.modo_ia || "equilibrado"
    };
}

function etiquetaProveedor(valor) {
    if (valor === "ollama_nube") return "Ollama Cloud";
    return "Ollama local (IA real)";
}

function escaparHtml(texto) {
    return String(texto || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function aplicarMarkdownInline(texto) {
    return texto.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function convertirMarkdownAHtml(markdown) {
    const lineas = escaparHtml(markdown || "No hay contenido.").split(/\r?\n/);
    const html = [];
    let listaAbierta = false;
    let tabla = [];

    const cerrarLista = () => {
        if (listaAbierta) {
            html.push("</ul>");
            listaAbierta = false;
        }
    };

    const cerrarTabla = () => {
        if (tabla.length === 0) return;
        html.push("<table>");
        tabla.forEach((fila, indice) => {
            const celdas = fila.split("|").slice(1, -1).map((celda) => aplicarMarkdownInline(celda.trim()));
            if (celdas.length === 0) return;
            const tag = indice === 0 ? "th" : "td";
            html.push(`<tr>${celdas.map((celda) => `<${tag}>${celda}</${tag}>`).join("")}</tr>`);
        });
        html.push("</table>");
        tabla = [];
    };

    lineas.forEach((linea) => {
        const texto = linea.trim();

        if (!texto) {
            cerrarLista();
            cerrarTabla();
            html.push("<br>");
            return;
        }

        if (/^\|.+\|$/.test(texto)) {
            cerrarLista();
            if (!/^\|\s*-+/.test(texto)) tabla.push(texto);
            return;
        }

        cerrarTabla();

        const heading = texto.match(/^(#{1,3})\s+(.+)$/);
        if (heading) {
            cerrarLista();
            html.push(`<h${heading[1].length}>${aplicarMarkdownInline(heading[2])}</h${heading[1].length}>`);
            return;
        }

        const item = texto.match(/^[-*]\s+(.+)$/);
        if (item) {
            if (!listaAbierta) {
                html.push("<ul>");
                listaAbierta = true;
            }
            html.push(`<li>${aplicarMarkdownInline(item[1])}</li>`);
            return;
        }

        cerrarLista();
        html.push(`<p>${aplicarMarkdownInline(texto)}</p>`);
    });

    cerrarLista();
    cerrarTabla();
    return html.join("");
}

function llenarOpciones(select, opciones, seleccionado = "") {
    select.textContent = "";
    opciones.forEach(([value, label]) => {
        if (["auditai", "auditai_oficial", "demo"].includes(value)) return;
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        select.appendChild(option);
    });
    if (seleccionado && opciones.some(([value]) => value === seleccionado)) {
        select.value = seleccionado;
    }
}

async function obtenerModelosCloudFrontend() {
    try {
        const response = await fetch("/api/modelos-cloud");
        const data = await response.json();
        if (!response.ok) {
            throw new Error("No se pudieron cargar modelos cloud.");
        }
        return Array.isArray(data.modelos) && data.modelos.length > 0
            ? data.modelos
            : MODELOS_CLOUD_FALLBACK;
    } catch (error) {
        return MODELOS_CLOUD_FALLBACK;
    }
}

async function verificarKeyCloud() {
    try {
        const response = await fetch("/api/key-configurada");
        const data = await response.json();
        cloudKeyConfigurada = response.ok && data.configurada === true;
    } catch (error) {
        cloudKeyConfigurada = false;
    }
    actualizarVistaKeyCloud();
}

function actualizarVistaKeyCloud() {
    const visible = configProveedor.value === "ollama_nube";
    cloudKeyBox.classList.toggle("hidden", !visible);

    if (!visible) return;

    cloudApiKey.classList.toggle("hidden", cloudKeyConfigurada);
    btnGuardarCloudKey.classList.toggle("hidden", cloudKeyConfigurada);
    cloudKeyEstado.textContent = cloudKeyConfigurada
        ? "Key activa"
        : "La key se guarda solo en memoria mientras la app esta activa.";
    cloudKeyEstado.style.color = cloudKeyConfigurada ? "#22c55e" : "";
}

async function recargarModelosCloud(selectModo, ayudaModo, seleccionado = "") {
    selectModo.disabled = true;
    ayudaModo.textContent = "Cargando modelos...";
    llenarOpciones(selectModo, [["", "Cargando modelos..."]]);
    const modelos = await obtenerModelosCloudFrontend();
    llenarOpciones(selectModo, modelos.map((modelo) => [modelo, modelo]), seleccionado || modelos[0]);
    selectModo.disabled = false;
    ayudaModo.textContent = MODO_HELP_CLOUD;
}

async function aplicarEstadoModo(proveedor, selectModo, ayudaModo, seleccionado = "") {
    if (proveedor === "ollama_nube") {
        await recargarModelosCloud(selectModo, ayudaModo, seleccionado);
        return;
    }

    if (proveedor === "ollama_local") {
        llenarOpciones(selectModo, MODELOS_LOCALES, MODELOS_LOCALES.some(([value]) => value === seleccionado) ? seleccionado : "equilibrado");
        selectModo.disabled = false;
        ayudaModo.textContent = MODO_HELP_OLLAMA;
        return;
    }

    llenarOpciones(selectModo, MODELOS_LOCALES, "equilibrado");
    selectModo.disabled = true;
    ayudaModo.textContent = MODO_HELP_OLLAMA;
}

function actualizarTextoConfig() {
    modoActualTexto.textContent = `${etiquetaProveedor(estado.proveedor)} - ${estado.modo_ia}`;

    if (proveedorSelect) proveedorSelect.value = estado.proveedor;
    if (modoSelect) modoSelect.value = estado.modo_ia;

    configProveedor.value = estado.proveedor;
    configModo.value = estado.modo_ia;

    aplicarEstadoModo(proveedorSelect.value, modoSelect, modoHelp, estado.modo_ia);
    aplicarEstadoModo(configProveedor.value, configModo, configModoHelp, estado.modo_ia);
}

function abrirModal(modal) {
    modal.classList.remove("hidden");
}

function cerrarModal(modal) {
    modal.classList.add("hidden");
}

function cambiarVista(vista) {
    const mostrarChat = vista === "chat";

    chatView.classList.toggle("hidden", !mostrarChat);
    formView.classList.toggle("hidden", mostrarChat);
    btnModoChat.classList.toggle("active", mostrarChat);
    btnModoFormulario.classList.toggle("active", !mostrarChat);
    sidebar.classList.remove("open");
}

function agregarMensaje(contenido, tipo = "bot", esNodo = false) {
    const div = document.createElement("div");
    div.className = `message ${tipo}`;

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    if (tipo === "bot") {
        const esOllama = estado.proveedor === "ollama_local" || estado.proveedor === "ollama_nube";
        avatar.textContent = esOllama ? "OL" : "AI";
        avatar.classList.add("provider-ollama");
    } else {
        avatar.textContent = "Tu";
    }

    const content = document.createElement("div");
    content.className = "message-content";
    if (esNodo) {
        content.appendChild(contenido);
    } else {
        content.classList.add("plain");
        content.textContent = contenido;
    }

    div.appendChild(avatar);
    div.appendChild(content);
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;

    return content;
}

function agregarMensajeChat(texto, tipo) {
    return agregarMensaje(texto, tipo, false);
}

function crearBotonAccion(texto, accion) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = texto;
    button.addEventListener("click", accion);
    return button;
}

function crearElemento(tag, opciones = {}) {
    const elemento = document.createElement(tag);
    if (opciones.className) elemento.className = opciones.className;
    if (opciones.text !== undefined) elemento.textContent = opciones.text;
    (opciones.children || []).forEach((child) => elemento.appendChild(child));
    return elemento;
}

function crearFilaTexto(label, value) {
    const strong = crearElemento("strong", { text: `${label}: ` });
    return crearElemento("p", {
        children: [strong, document.createTextNode(String(value ?? ""))]
    });
}

function reiniciarChat() {
  historialChat = [];
  datosChat = {};
  campoActualChat = "";
  recomendacionPendienteChat = null;
    chatBox.textContent = "";
    agregarMensajeChat(
    "Hola. Soy AuditAI. Cuentame libremente que sistema quieres auditar y te guiara con recomendaciones cuando no sepas responder conceptos tecnicos.",
        "bot"
    );
}

function crearBotonGenerarDesdeChat(datos) {
    return crearElemento("div", {
        className: "message-actions",
        children: [
            crearBotonAccion("Confirmar y generar", async () => {
                const payload = {
                    ...datos,
                    confirmado: true,
                    historial_chat: historialChat,
                    datos_chat: datosChat,
                    campo_actual: campoActualChat,
                    recomendacion_pendiente: recomendacionPendienteChat,
                    proveedor: estado.proveedor,
                    modo_ia: estado.modo_ia
                };
                agregarMensajeChat("Perfecto. Estoy generando el plan de auditoria con RAG, normas ISO y el proveedor seleccionado...", "bot");
                await generarPlan(payload);
            })
        ]
    });
}

function mostrarAccionGenerar(datos) {
    const contenedor = crearElemento("div");
    contenedor.appendChild(crearElemento("p", {
        text: "Los datos estan listos. Puedes generar el plan cuando quieras."
    }));
    contenedor.appendChild(crearBotonGenerarDesdeChat(datos));
    agregarMensaje(contenedor, "bot", true);
}

async function procesarChat(mensaje) {
    const texto = mensaje.trim();
    if (!texto) return;

    agregarMensajeChat(texto, "user");
    historialChat.push({ role: "user", content: texto });
    btnChatEnviar.disabled = true;
    chatInput.disabled = true;

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                mensaje: texto,
        historial: historialChat.slice(0, -1),
        datos_actuales: datosChat,
        campo_actual: campoActualChat,
        recomendacion_pendiente: recomendacionPendienteChat,
        proveedor: estado.proveedor,
                modo_ia: estado.modo_ia
            })
        });

        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "No se pudo responder el chat.");
        }

    const respuesta = data.respuesta || "No recibi respuesta del asistente.";
    agregarMensajeChat(respuesta, "bot");
    historialChat.push({ role: "assistant", content: respuesta });

    if (data && data.datos) {
      datosChat = data.datos;
    }
    campoActualChat = data.campo_actual || "";
    recomendacionPendienteChat = data.recomendacion_pendiente || null;
    if (data.listo && data.datos) {
      console.log("[DEBUG generar]", data.datos);
      mostrarAccionGenerar(data.datos);
    }
    } catch (error) {
        agregarMensajeChat(`Ocurrio un error en el chat: ${error.message}`, "bot");
    } finally {
        btnChatEnviar.disabled = false;
        chatInput.disabled = false;
        chatInput.focus();
    }
}

function construirResumenResultado(data) {
    const proveedorResumen = data.proveedor || data.origen;
    const container = crearElemento("div");
    container.appendChild(crearElemento("p", { text: "Listo. Genere el plan de auditoria." }));

    const planTexto = String(data.plan || "");
    const normaPrincipal = (planTexto.match(/Norma principal:\s*(.+)/i) || [])[1] || "ISO 25040";
    const normasComplementarias = (planTexto.match(/Normas complementarias:\s*(.+)/i) || [])[1] || "ISO 12207, ISO 14764";
    const motivoNormas = (planTexto.match(/Motivo:\s*(.+)/i) || [])[1] || "auditoría enfocada en usuarios, accesos, seguridad y calidad del producto.";

    const filas = [
        ["ID", data.id],
        ["Proveedor", etiquetaProveedor(proveedorResumen)],
        ["Modelo", data.modelo],
        ["Modo", data.modo_ia],
        ["Norma principal", normaPrincipal],
        ["Complementarias", normasComplementarias],
        ["Motivo", motivoNormas],
        ["Fuentes RAG", (data.fuentes_rag || []).length]
    ];

    const report = crearElemento("div", {
        className: "report-card",
        children: [
            crearElemento("div", { className: "report-title", text: "Plan de auditoria generado" }),
            ...filas.map(([label, value]) => crearFilaTexto(label, value))
        ]
    });

    container.appendChild(report);

    container.appendChild(crearElemento("div", {
        className: "message-actions",
        children: [
            crearBotonAccion("Ver plan completo", abrirDetalleUltimoPlan),
            crearBotonAccion("Fuentes RAG", mostrarFuentesUltimoPlan),
            crearBotonAccion("Descargar PDF", () => descargarPdf(ultimoPlan.id))
        ]
    }));

    return container;
}

async function generarPlan(payload) {
    btnChatEnviar.disabled = true;
    chatInput.disabled = true;
    console.log("[DEBUG generar]", payload);

    try {
        const response = await fetch("/api/generar-plan", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Error desconocido.");
        }

        ultimoPlan = data;
        agregarMensaje(construirResumenResultado(data), "bot", true);
    } catch (error) {
        agregarMensajeChat(`Ocurrio un error al generar el plan: ${error.message}`, "bot");
    } finally {
        btnChatEnviar.disabled = false;
        chatInput.disabled = false;
        chatInput.focus();
    }
}

function abrirDetalleUltimoPlan() {
    if (!ultimoPlan) return;

    detalleTitulo.textContent = "Plan de auditoria";
    detalleMeta.textContent = `${etiquetaProveedor(ultimoPlan.proveedor || ultimoPlan.origen)} - ${ultimoPlan.modelo}`;
    detallePlan.innerHTML = convertirMarkdownAHtml(ultimoPlan.plan || "No hay contenido.");
    planDetalleActualId = ultimoPlan.id;
    abrirModal(detalleModal);
}

function mostrarFuentesUltimoPlan() {
    if (!ultimoPlan) return;

    const fuentes = ultimoPlan.fuentes_rag || [];

    if (fuentes.length === 0) {
        agregarMensajeChat("No se recuperaron fuentes RAG en esta generacion.", "bot");
        return;
    }

    const listado = fuentes
        .map((f, i) => `${i + 1}. ${f.fuente} - fragmento ${f.fragmento}`)
        .join("\n");

    agregarMensajeChat(`Fuentes RAG utilizadas:\n\n${listado}`, "bot");
}

function crearItemHistorial(plan) {
    const boton = crearBotonAccion("Ver detalle", () => cargarDetallePlan(plan.id));
    return crearElemento("div", {
        className: "history-item",
        children: [
            crearElemento("strong", { text: plan.nombre }),
            crearElemento("span", { text: `${plan.tipo} - ${etiquetaProveedor(plan.proveedor)} - ${plan.modelo}` }),
            document.createElement("br"),
            crearElemento("small", { text: plan.fecha_creacion }),
            document.createElement("br"),
            boton
        ]
    });
}

btnChatEnviar.addEventListener("click", () => {
    const mensaje = chatInput.value;
    chatInput.value = "";
    procesarChat(mensaje);
});

chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        btnChatEnviar.click();
    }
});

btnMiniConfig.addEventListener("click", () => {
    abrirModal(configModal);
    verificarKeyCloud();
});
btnAbrirConfig.addEventListener("click", () => {
    abrirModal(configModal);
    verificarKeyCloud();
});
btnCerrarConfig.addEventListener("click", () => cerrarModal(configModal));

btnGuardarConfig.addEventListener("click", () => {
    Object.assign(estado, {
        proveedor: configProveedor.value,
        modo_ia: configModo.value
    });

    actualizarTextoConfig();
    cerrarModal(configModal);

    agregarMensajeChat(
        `Configuracion actualizada:\n\nProveedor: ${etiquetaProveedor(estado.proveedor)}\nModo IA: ${estado.modo_ia}`,
        "bot"
    );
});

proveedorSelect.addEventListener("change", () => {
    aplicarEstadoModo(proveedorSelect.value, modoSelect, modoHelp, modoSelect.value);
});

configProveedor.addEventListener("change", () => {
    aplicarEstadoModo(configProveedor.value, configModo, configModoHelp, configModo.value);
    actualizarVistaKeyCloud();
});

btnGuardarCloudKey.addEventListener("click", async () => {
    const apiKey = cloudApiKey.value.trim();
    if (!apiKey) {
        cloudKeyEstado.textContent = "Ingresa una API key antes de guardar.";
        cloudKeyEstado.style.color = "#ef4444";
        return;
    }

    btnGuardarCloudKey.disabled = true;
    cloudKeyEstado.textContent = "Guardando key...";
    cloudKeyEstado.style.color = "";

    try {
        const response = await fetch("/api/configurar-key", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({api_key: apiKey})
        });

        if (!response.ok) {
            throw new Error("No se pudo guardar la key.");
        }

        cloudKeyConfigurada = true;
        cloudApiKey.value = "";
        actualizarVistaKeyCloud();
        cloudKeyEstado.textContent = "Key guardada";
        cloudKeyEstado.style.color = "#22c55e";
        await recargarModelosCloud(configModo, configModoHelp, configModo.value);
    } catch (error) {
        cloudKeyEstado.textContent = error.message;
        cloudKeyEstado.style.color = "#ef4444";
    } finally {
        btnGuardarCloudKey.disabled = false;
    }
});

btnModoChat.addEventListener("click", () => cambiarVista("chat"));
btnModoFormulario.addEventListener("click", () => cambiarVista("form"));

if (btnMenu) {
    btnMenu.addEventListener("click", () => {
        sidebar.classList.toggle("open");
    });
}

btnAbrirHistorial.addEventListener("click", async () => {
    abrirModal(historialModal);
    historial.textContent = "Cargando historial...";

    try {
        const response = await fetch("/api/planes");
        const planes = await response.json();

        if (!response.ok) {
            throw new Error("No se pudo cargar el historial.");
        }

        if (planes.length === 0) {
            historial.textContent = "No hay planes guardados.";
            return;
        }

        historial.textContent = "";

        planes.forEach((plan) => historial.appendChild(crearItemHistorial(plan)));
    } catch (error) {
        historial.textContent = error.message;
    }
});

btnCerrarHistorial.addEventListener("click", () => cerrarModal(historialModal));
btnCerrarDetalle.addEventListener("click", () => cerrarModal(detalleModal));

btnPdfPronto.addEventListener("click", () => {
    if (!planDetalleActualId) {
        alert("No hay un plan cargado para descargar.");
        return;
    }

    descargarPdf(planDetalleActualId);
});

function descargarPdf(id) {
    if (!id) return;
    window.location.href = `/api/planes/${id}/pdf`;
}

async function cargarDetallePlan(id) {
    try {
        const response = await fetch(`/api/planes/${id}`);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "No se pudo cargar el plan.");
        }

        detalleTitulo.textContent = data.nombre;
        detalleMeta.textContent = `${etiquetaProveedor(data.proveedor || data.origen)} - ${data.modelo} - ${data.fecha_creacion}`;
        detallePlan.innerHTML = convertirMarkdownAHtml(data.plan || "No hay contenido.");
        planDetalleActualId = data.id;
        cerrarModal(historialModal);
        abrirModal(detalleModal);
    } catch (error) {
        alert(error.message);
    }
}

auditForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
        nombre: document.getElementById("nombre").value,
        tipo: document.getElementById("tipo").value,
        descripcion: document.getElementById("descripcion").value,
        objetivo: document.getElementById("objetivo").value,
        confirmado: true,
        historial_chat: historialChat,
        datos_chat: datosChat,
        proveedor: proveedorSelect.value,
        modo_ia: modoSelect.value
    };

    btnGenerar.disabled = true;
    cambiarVista("chat");

    agregarMensajeChat(
        "Estoy generando el plan desde el formulario avanzado...",
        "bot"
    );

    await generarPlan(payload);

    btnGenerar.disabled = false;
});

actualizarTextoConfig();
verificarKeyCloud();
