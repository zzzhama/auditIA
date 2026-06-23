# AuditAI

AuditAI es una app en Flask para guiar una auditoria de software, generar el plan final y exportarlo a PDF.

## Que hace

- Recolecta datos del sistema por chat.
- Genera el plan de auditoria con Ollama local o Ollama Cloud.
- Usa contexto RAG con normas y documentos del proyecto.
- Guarda historiales y planes en SQLite.
- Exporta el plan a PDF.

## Requisitos

- Python 3.10 o superior.
- Ollama local si vas a usar `ollama_local`.
- API key de Ollama Cloud si vas a usar `ollama_nube`.

## Instalacion

### Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install flask requests chromadb reportlab
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install flask requests chromadb reportlab
```

## Ejecutar

### Windows

```powershell
py app.py
```

### Linux

```bash
python3 app.py
```

Abre:

```text
http://127.0.0.1:5000
```

## Flujo

1. Abre la app.
2. Completa el chat o el formulario avanzado.
3. Confirma los datos.
4. Genera el plan.
5. Revisa el historial o descarga el PDF.

## Proveedores

- `ollama_local`: usa la IA local.
- `ollama_nube`: usa la API de Ollama Cloud con la key configurada desde la interfaz.

## Archivos principales

- `app.py`: rutas Flask y flujo HTTP.
- `agent.py`: prompt, RAG y construccion del plan.
- `ai_service.py`: chat y acceso a Ollama local / Cloud.
- `database.py`: persistencia en SQLite.
- `rag.py`: carga y consulta de normas.
- `pdf_service.py`: generacion del PDF.
- `templates/index.html`: interfaz principal.
- `static/script.js`: logica del frontend.

## Validacion

### Windows

```powershell
py -m py_compile app.py agent.py ai_service.py database.py rag.py pdf_service.py
node --check static/script.js
```

### Linux

```bash
python3 -m py_compile app.py agent.py ai_service.py database.py rag.py pdf_service.py
node --check static/script.js
```

## Notas

- El flujo principal del plan usa `ollama_local` o `ollama_nube`.
- La key de Ollama Cloud se puede configurar desde la interfaz.
- Los planes quedan guardados automaticamente en la base de datos.
- Si Ollama local no esta corriendo, la app intenta iniciarlo automaticamente.
- En Linux normalmente funciona igual, siempre que tengas Python, Ollama y las dependencias instaladas.
