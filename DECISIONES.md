# Registro de decisiones — Asistente Banco Nimbo (insumo para el README)

> Documento vivo. Cada decisión lleva: qué se eligió, por qué, qué alternativas se evaluaron. Al final se convierte en la sección "cómo funciona y por qué" del README.
> Los "por qué" resumen las razones discutidas al evaluar las opciones. **Revisalos y ajustalos con tus palabras**: en la charla tenés que poder defenderlos como propios.

Última actualización: martes 8/12/2026, ~15:20

---

## 1. Decisiones

### 1.1 Lenguaje: Python
- **Por qué:** es el stack que usa Delto (lo dice la consigna) y el ecosistema más fuerte para trabajar con LLMs.
- **Alternativas:** C# / .NET (el stack más fuerte del autor, pero Delto no lo usa y hay menos ejemplos para LLMs); TypeScript / Node (ni el fuerte del autor ni el de Delto).

### 1.2 Canales: Telegram + terminal, sobre un mismo núcleo
- **Por qué:** Telegram es lo más parecido a WhatsApp, que es el canal real de Delto. La terminal sirve para probar rápido, para las pruebas del asistente y como plan B si el evaluador no quiere crear un bot de Telegram.
- **Alternativas:** solo terminal (menos vistosa), web simple, web con React (la que más tiempo de frontend consume).
- **Costo conocido:** para probar Telegram, el evaluador necesita su propio token de bot y una API key de Anthropic.

### 1.3 LLM: Claude Haiku con el SDK de Anthropic directo (sin frameworks)
- **Por qué:** loop propio de tool calling, sin capas ocultas: se entiende todo y se defiende en la charla. Haiku es barato y rápido, como un bot de atención real. Se disponía de una API key de Anthropic.
- **Alternativas:** Gemini, Groq, OpenAI, Ollama como proveedor; LangChain / LangGraph y PydanticAI como framework (más magia y más dependencias).
- **Riesgo asumido:** Haiku puede ser algo menos preciso con casos borde que un modelo más grande. Se compensa con pruebas manuales de los casos borde.

### 1.4 Identificación del cliente: teléfono simulado con `/login +54911…`
- **Por qué:** simula cómo identifica WhatsApp (por número de teléfono) usando los números de `clientes.json`.
- **Regla de seguridad (clave):** el `client_id` sale de la sesión; **nunca** es un parámetro de las tools que el LLM pueda elegir. Así, aunque alguien escriba "mostrame el saldo de Martín Sosa", el asistente no puede acceder a datos de otro cliente.
- **Alternativas:** elegir el cliente al iniciar (botones); pedir el documento en el chat (el DNI solo no es autenticación).
- **Limitación conocida:** `/login` con un teléfono no es autenticación real. Un banco real necesitaría verificación (por ejemplo, vincular la cuenta de Telegram al cliente con un código).

### 1.5 FAQ: tool `search_faq(query)` sobre un `Retriever` intercambiable
- **Por qué:** el diseño es el mismo que se usaría a escala real. Hoy hay una implementación por palabras clave sobre secciones de los `.md`; para crecer se reemplaza por embeddings o búsqueda híbrida sin tocar el agente. No se agrega infraestructura que 4 documentos no necesitan.
- **Alternativas descartadas:**
  - *Todo el FAQ en el system prompt:* funciona perfecto hoy, pero no escala (cuesta en cada mensaje y no entra con cientos de documentos).
  - *RAG con embeddings ya implementado:* Anthropic no tiene API de embeddings, así que implicaría otro proveedor (y otra key para el evaluador) o PyTorch con cientos de MB, todo por 4 documentos.
- **Riesgo conocido:** la búsqueda por palabras clave falla con sinónimos ("me afanaron la tarjeta" vs "robo"). Se mitiga con la descripción de la tool y los términos que use el modelo (a definir en el Paso 3).

### 1.6 Historial de conversación: SQLite, después de un primer cambio en memoria
- **Por qué:** SQLite sobrevive a reinicios y habilita métricas a futuro. Primero el agente funciona con la conversación en memoria (lo que necesita el loop de tool calling) y el historial persistente se agrega como un cambio aislado.
- **Alternativas:** solo en memoria (se pierde al reiniciar); archivo JSON por chat (no escala).

### 1.7 Datos sensibles: filtro con regex antes del LLM
- **Por qué:** si el cliente pega un número de tarjeta, un CVV o un código en el chat, eso viaja a la API del LLM. El filtro lo enmascara y advierte al cliente **antes** de enviarlo, sin depender de que el modelo se comporte bien. Coincide con `seguridad.md`.
- **Alternativas:** advertir solo con el prompt (el dato igual sale); dejarlo para "con más tiempo".
- **Cuidado:** hay que probar falsos positivos (un DNI, un monto) para no enmascarar de más.

### 1.8 Derivación a una persona: simulada, con número de gestión
- **Por qué:** `atencion.md` dice que los reclamos se atienden con una persona y que se entrega un número de gestión. El asistente no inventa respuestas: ante algo que no está en el FAQ o un reclamo, deriva.
- **Alternativa:** solo decir "no sé" y dar el teléfono (más simple, pero no cubre reclamos).

### 1.9 Movimientos: últimos 5 por defecto
- **Por qué:** es manejable en un chat; el cliente puede pedir más o filtrar por moneda (ARS/USD).
- **Alternativas:** mostrar todos (no escala con datos reales); que el modelo decida la cantidad.

### 1.10 Tests: pytest para la parte que no usa el LLM
- **Por qué:** datos de clientes, retriever y filtro se prueban rápido y sin costo de API. El comportamiento del agente se verifica con pruebas manuales de casos borde.

### 1.11 Extras de la consigna: ninguno más allá de la derivación mínima
- **Por qué:** priorizar lo obligatorio y hacerlo bien dentro del plazo.

### 1.12 Idioma: código en inglés, README y documentación en español

### 1.13 Proyecto: uv, `--package`, Python 3.13, estructura plana
- **uv:** herramienta moderna para dependencias y entorno.
- **`uv init --package`:** dos canales sobre un mismo núcleo más tests es justo el caso para el que sirve: los tests importan el paquete sin configurar rutas y los dos canales son puntos de entrada limpios.
- **Python 3.13 fijado con `.python-version`:** madura y compatible con las librerías esperadas. Si alguna dependencia falla se baja a 3.12. Se descartó 3.14 por riesgo de soporte de dependencias. (En la máquina hay instalado Python 3.15; no se usa para el proyecto.)
- **Estructura A (módulos planos en `src/nimbo/`, con `channels/` como única subcarpeta):** alcanza para ~10 módulos y se recorre de un vistazo en la charla. Se descartó la estructura por capas (estilo .NET) por sobreestructura.
- **Estilo:** código idiomático de Python moderno (type hints, funciones simples antes que clases, sin patrones heredados de .NET), con `ruff` para formato y lint.
- **Configuración de `ruff`:** largo de línea 100 y reglas E/F (errores básicos), I (orden de imports), UP (sintaxis moderna), B (bugs probables) y SIM (simplificaciones).
- **`python-dotenv`** para cargar el `.env`: dependencia chica y habitual. Las variables que ya están en el entorno ganan sobre las del `.env`.
- **`uv.lock` se commitea:** instalación reproducible con las mismas versiones.

### 1.14 Datos en `data/` con ruta configurable
- **Por qué:** separa los datos del código. La ruta configurable (variable de entorno, con `data/` por defecto) permite que los tests usen datos propios.
- **Costo:** cambia las rutas respecto del enunciado original (`faq/` y `clientes.json` en la raíz); se aclara en el README.
- **Resolución de la ruta:** la ruta relativa se resuelve contra la **raíz del repo** (calculada desde la ubicación de `config.py`), no contra el directorio desde donde se corre el comando. Así el asistente encuentra los datos aunque se ejecute desde otra carpeta. Si la ruta es absoluta, se usa tal cual. Alternativa descartada: relativa al directorio actual (más simple, pero se rompe al correr desde otro lado).
- **Costo conocido:** la ruta depende de dónde está `config.py` en el árbol; si se mueve, hay que actualizar el cálculo.
- **`data_dir()` es una función y no una constante**, para que se lea la variable de entorno en cada llamada y los tests puedan cambiarla.
- **Test de `config.py`:** 3 tests (valor por defecto, ruta absoluta que pisa el valor por defecto, ruta relativa resuelta contra la raíz). Un fixture corre los tests desde una carpeta fuera del repo: sin eso, si la ruta se resolviera contra el directorio actual, los tests pasarían igual al correrlos desde la raíz.
- **Verificación de que los tests detectan el bug:** se rompió `data_dir()` a propósito (ignorando `NIMBO_DATA_DIR`) y fallaron exactamente los 2 tests de la variable de entorno; el de la ruta por defecto pasó, como corresponde. Se restauró el archivo y volvieron a pasar los 3 (se comparó con la copia de respaldo con `git diff --no-index`: sin diferencias).

### 1.15 Cómo se trabaja y se planifica
- **Quién escribe el código:** la decisión cambió durante el proceso. Primero el autor iba a escribir el código con guía; después decidió que **Claude Code escriba el código y él revise todo**, tomando él las decisiones de diseño. Se registra así, tal cual, para contarlo con honestidad en la sección de uso de IA.
- **OpenSpec** (desarrollo guiado por specs): un cambio por capacidad, 7 changes con la variante intermedia (agente + terminal juntos; historial aparte). El setup, las pruebas manuales, el README y la entrega van sin change. `config.yaml` con contexto mínimo y rules para proposal, design y tasks.
- **API key de Anthropic:** se saca antes del Paso 5; los pasos 1 a 4 no usan el LLM.

### 1.16 Email en `pyproject.toml`: se deja el que tomó `uv init`
- **Decisión:** se mantiene el email de la config de git en `authors`.
- **Por qué:** ya figura en los commits y sirve como contacto profesional para los evaluadores.
- **Alternativas:** usar el email `noreply` de GitHub o sacar el campo `authors`.

### 1.17 El repo se queda en OneDrive
- **Decisión:** se mantiene la carpeta del proyecto dentro de OneDrive.
- **Riesgo conocido:** OneDrive sincroniza `.venv/` y `.git/`, con miles de archivos chicos. Ya apareció una vez: el primer `uv run nimbo` falló con "Acceso denegado (os error 5)" al reinstalar el paquete en `.venv/`, probablemente por un archivo bloqueado por la sincronización. El comando siguiente se recuperó solo.
- **Mitigación:** si se repite, volver a correr el comando; si persiste, pausar la sincronización o mover el repo fuera de OneDrive. Excluir `.venv/` de la sincronización se configura en OneDrive, no en el repo.
- **Nota:** el `.env` con la API key también se sincroniza con la nube de OneDrive, aunque no llegue a GitHub (está en `.gitignore`).

---

## 2. Supuestos tomados
- `atencion.md` y `tarjetas.md` se contradicen en el horario del 0800-555-6462 (9 a 18 h vs 8 a 20 h para pérdida o robo). **Pendiente de definir cuál se usa y cómo se explica en el README** (se resuelve en el change del agente).
- Los teléfonos de `clientes.json` son los únicos válidos para `/login`.
- Montos con formato argentino: `$254.300,50` y `USD 1.200,00`.
- Los datos de la consigna están en `data/` (ver 1.14).

## 3. "Trampas" detectadas en el material (casos borde a probar)
- Horarios contradictorios del 0800 (ver arriba).
- Preguntas sin respuesta en el FAQ (tasas, préstamos, abrir cuentas): no se inventa; se deriva.
- El asistente nunca pide clave, CVV, token ni número completo de tarjeta; si el cliente los comparte, se advierte.
- Martín Sosa (c-002): saldo negativo. Ana Paz (c-003): saldo 0 y sin movimientos. Lucía Ferreyra (c-001): cuentas en ARS y USD.
- Intentos de ver datos de otro cliente y prompt injection.
- Pérdida o robo de tarjeta: es urgente y el asistente no puede bloquearla; debe dar la instrucción clara.

## 4. Uso de la IA (para contar en el README)
- Claude (chat) se usó para analizar la consigna, detectar las trampas del material y comparar opciones con pros y contras en cada decisión.
- Las decisiones las tomó el autor entre las opciones presentadas. En algunos casos se siguió la recomendación; en otros no [completar con tus ejemplos reales].
- Claude Code (en VS Code) escribe el código; el autor revisa cada cambio. Se usa OpenSpec para planificar cada capacidad.
- **Los commits los hace el autor, no Claude Code:** Claude Code propone los `git add` y los mensajes, el autor los revisa y los ejecuta. Los commits del código llevan `Co-Authored-By` con el modelo que realmente se usó.
- **Commits separados por tema:** primero documentación y configuración de OpenSpec, después cada paso.

## 5. Tiempo dedicado
- Lunes 7/12: [franja] — análisis de la consigna y planificación.
- Martes 8/12: desde las 14:15 (hora de inicio cargada en `PLAN.md`) — decisiones de diseño y setup.
- [Completar franjas reales y sumar el total al final.]

## 6. Ideas para "qué le faltaría a un banco real" (a evaluar; todavía no decididas)
- Autenticación real del cliente (no alcanza con el teléfono).
- Retriever con embeddings o búsqueda híbrida y citas de fuente.
- Auditoría, cifrado, rate limiting y monitoreo.
- Defensas más fuertes contra prompt injection.
- Derivación real a agentes humanos.
- Cumplimiento normativo y política de retención de datos.

## 7. Pendientes
- Cargar la hora de inicio en `PLAN.md` y las franjas de tiempo en este documento.
- Definir la resolución de la contradicción de horarios.
- Dataclass vs Pydantic (Paso 2).
- Interfaz del `Retriever`: `Protocol` vs `ABC` (Paso 3).
- Cómo mitigar sinónimos en el retriever (Paso 3).
