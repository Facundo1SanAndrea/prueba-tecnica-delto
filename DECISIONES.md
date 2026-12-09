# Registro de decisiones — Asistente Banco Nimbo (insumo para el README)

> Documento vivo. Cada decisión lleva: qué se eligió, por qué, qué alternativas se evaluaron. Al final se convierte en la sección "cómo funciona y por qué" del README.
> Los "por qué" resumen las razones discutidas al evaluar las opciones. **Revisalos y ajustalos con tus palabras**: en la charla tenés que poder defenderlos como propios.

Última actualización: miércoles 9/12/2026, ~13:15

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
- **Riesgo conocido:** la búsqueda por palabras clave falla con sinónimos ("me afanaron la tarjeta" vs "robo"). Se mitiga con la descripción de la tool y los términos que use el modelo (definido en la 1.21).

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
- **Ampliación del miércoles 9/12 (después de cerrar el Paso 5).** Con lo obligatorio terminado y probado con la API real, se amplía el alcance y se corre la entrega.
  - **Entrega: jueves 10/12 a la mañana, sin avisar a Delto.** Por qué: Delto no fijó una fecha; el "miércoles 9/12 antes de las 17 h" era una fecha objetivo propia. Correrla da tiempo para los extras sin recortar la calidad de lo obligatorio.
  - **Features, en este orden:** (1) derivación a una persona con número de gestión (`add-human-escalation`); (2) "no reconozco este movimiento"; (3) resumen de la conversación para el humano, adjunto al ticket; (4) medición de conversaciones; (5) alerta de posible estafa; (6) resumen del mes. Por qué este orden: la derivación es la base de (2), (3) y (5), que terminan en un ticket, y (4) cuenta derivaciones; (6) no depende de nada y va al final.
  - **Regla de corte:** lo que no esté cerrado a las 22:00 del miércoles 9/12 pasa a "con más tiempo" en el README.
  - **Una sola idea propia para presentar:** "no reconozco este movimiento", el resumen para el humano y la alerta de estafa son una misma idea: **el asistente protege al cliente ante un fraude y le pasa el caso al banco completo** (el movimiento en cuestión, la conversación enmascarada y la prioridad), para que la persona que lo atiende no tenga que volver a preguntar.
  - **Persistencia: un SQLite chico (`sqlite3` de la biblioteca estándar) para tickets y métricas.** El historial de la conversación sigue en memoria. Por qué: los tickets y las métricas tienen que sobrevivir al cierre del programa para poder mostrarlos; el historial en memoria ya funciona y está probado. **Pasan a "con más tiempo":** el historial en SQLite (`add-conversation-history`) y el canal de Telegram (`add-telegram-channel`).
  - **Proceso:** un change de OpenSpec por feature, con artefactos cortos y 2 o 3 grupos; la comprobación por mutación queda solo para las reglas de seguridad (derivación, el cliente del ticket sale de la sesión, la alerta). Por qué: con el proceso completo de los changes anteriores entraban 2 o 3 features antes del corte. El README se actualiza al final, no en cada change.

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
- **Mitigación probada (Paso 5):** si `uv add` falla con "Acceso denegado" sobre `.venv/`, correr `uv add <paquete> --no-sync` (escribe `pyproject.toml` y `uv.lock` sin tocar `.venv/`) y después `uv sync` (instala). Por el mismo motivo, durante el desarrollo los comandos se corrieron con `uv run --no-sync`.

### 1.18 Capa de datos de clientes (change `add-client-accounts`)
- **Representación: dataclasses frozen con una función de parseo a mano.** Por qué: sin magia (el parseo se lee línea por línea y se defiende solo), inmutables (los datos de un cliente no se modifican por accidente) y alcanza para 3 clientes fijos. Alternativas: Pydantic (validación declarativa con errores más descriptivos; el SDK de Anthropic ya depende de él, así que no suma una dependencia real, pero para estos datos la validación aporta poco) y dicts sueltos (descartados: sin tipos, cada `cliente["saldo"]` es un error de tipeo esperando a pasar).
- **Montos: `Decimal`, cargados con `json.load(..., parse_float=Decimal)`.** Por qué: en un banco no es defendible usar `float` (`0.1 + 0.2 != 0.3`) y así el número nunca pasa por `float`. Alternativas: `float` (lo que da `json.load` sin hacer nada) y centavos como `int` (exacto, pero menos legible al convertir al cargar y al mostrar).
- **Formato de montos: función propia `format_amount()`** (`$254.300,50`, `USD 1.200,00`). Descartados `locale` (en Windows depende de la configuración regional de la máquina, no es confiable) y Babel (otra dependencia para una sola función).
- **Casos borde:**
  - Saldo negativo con el signo adelante: `-$18.500,00` (Martín); `$-18.500,00` se lee raro y no es como lo muestran los home banking argentinos.
  - Cliente sin movimientos (Ana): lista vacía, no un error; saldo `$0,00`.
  - Cuentas en dos monedas (Lucía): un saldo por cuenta, nunca se suman monedas.
  - Movimientos ordenados por fecha descendente al leer, sin depender de que el JSON ya venga ordenado.
- **El DNI (`documento`) se carga pero no se expone a las tools.** Por qué: minimización de datos; el LLM no recibe datos personales que no necesita.
- **Teléfono:** se normaliza solo quitando espacios, guiones y paréntesis, y se compara exacto (un teléfono parcial no debe coincidir con un cliente). Un teléfono inexistente devuelve `None`.
- **Moneda que el cliente no tiene (por ejemplo EUR): lista vacía.** Alternativa: una señal explícita de "no hay cuenta en esa moneda". Limitación conocida: con lista vacía no se distingue "no tenés movimientos en EUR" de "no tenés cuenta en EUR".
- **Límite de movimientos:** 5 por defecto, rango válido de 1 a 20 (el máximo es arbitrario; se aclara como supuesto en el README). **Fuera de rango: `ValueError` con el rango válido (error claro)**; la capa de tools lo convierte en un mensaje para el LLM. Alternativa descartada: corregir en silencio (`limit=50` pasa a 20): nunca falla, pero el LLM podría afirmar que muestra 50 movimientos cuando recibió 20, y el asistente estaría mintiendo. El límite se valida antes de filtrar, para que un pedido inválido falle aunque el cliente no tenga movimientos.
- **Teléfono sin `+` (por ejemplo `5491155550001`): no encuentra al cliente** (`None`). Alternativa: normalización agresiva (agregar el `+`, quitar el `9` o el `0` de área), más tolerante pero adivina formatos y podría identificar al cliente equivocado. Consecuencia: el mensaje de `/login` (change `add-assistant-agent`) tiene que mostrar el formato esperado.
- **Filtro de moneda sin distinguir mayúsculas** (`"usd"` equivale a `"USD"`): el modelo puede mandar la moneda en minúsculas y no tiene sentido fallar por eso.
- **Negativo en dólares como `-USD 35,90`**, con el signo delante del símbolo, coherente con `-$18.500,00`.
- **Tipo de cuenta desconocido: se humaniza** (`plazo_fijo` pasa a `Plazo fijo`) con un diccionario de etiquetas para los tipos conocidos (`caja_ahorro` es "Caja de ahorro", `cuenta_corriente` es "Cuenta corriente"). Por qué: el texto lo lee el cliente, y un identificador con guion bajo en el chat de un banco parece un error. Alternativas descartadas: mostrar el valor crudo (se nota enseguida que falta un tipo, pero el cliente ve el identificador interno) y fallar ante un tipo desconocido. Contras asumidos: puede ocultar que falta un tipo en el diccionario (se cubre con un test que verifica que todos los tipos de `clientes.json` están en el diccionario) y queda raro con siglas (`cuenta_usd` sería "Cuenta usd").
- **La capa de datos expone ambas cosas:** los modelos con `Decimal` y `format_amount()`. Qué recibe el LLM (montos crudos o ya formateados) se decide en el change del agente. Ojo: `Decimal` no es serializable a JSON, así que a las tools tiene que ir como texto.

### 1.19 Incidente: contenidos de los archivos de la consigna mezclados
- **Qué pasó:** al copiar los archivos de la consigna al repo, sus contenidos quedaron corridos: `consigna.pdf` tenía el JSON de los clientes, `data/clientes.json` el texto de Seguridad, `seguridad.md` el de Transferencias, `transferencias.md` el de Tarjetas y `tarjetas.md` un duplicado de Atención. Ya venía así desde el commit `92ec3c9`; fue un error al copiar, no de los pasos posteriores.
- **Cómo se detectó:** Claude Code leyó los datos reales al empezar el explore de `add-client-accounts`. El test de `config.py` no lo detectó porque solo comprobaba que `clientes.json` existiera, no que fuera un JSON válido. Los tamaños de archivo confirmaron el diagnóstico (por ejemplo `consigna.pdf` medía 1315 bytes, igual que `clientes.json`; el PDF real pesa 87473).
- **Cómo se resolvió:** los cuatro `.md` del FAQ se reemplazaron con los originales; `data/clientes.json` y `consigna.pdf` se extrajeron con un script directamente del zip de Delto (en `Downloads`), leyendo solo esos dos archivos por nombre, para no depender de nombres con sufijo ni de copias a mano. Se comparó cada archivo del zip con el del repo byte a byte y se verificó: títulos del FAQ correctos, `clientes.json` con 3 clientes, `consigna.pdf` como PDF real de 2 páginas y `pytest` en verde (8 tests). La corrección se commitea encima del historial ya subido, sin reescribirlo.
- **Causa probable:** Windows abrió el zip varias veces sin extraerlo y dejó copias con sufijos `(1)`, `(2)`, `(3)` en carpetas temporales; al copiar archivos de distintas aperturas se mezclaron los contenidos. Es una hipótesis, no está confirmada.
- **Qué se agregó para que no se repita:** un test (`tests/test_data_files.py`) que comprueba que cada archivo del FAQ empieza con su título esperado y que son exactamente los 4 archivos. Que `clientes.json` carga bien lo cubren los tests de `tests/test_clients.py`.
- **Lección:** que los tests pasen no prueba que detecten el error; hay que verificar el contenido, no solo que el archivo exista.

### 1.20 Capa de datos de clientes: decisiones de implementación (change `add-client-accounts`)
Complementa la 1.18 con lo que se definió al implementar. Cada regla tiene un test que falla si se rompe; se comprobó rompiendo el código a propósito (comprobación por mutación).
- **Teléfono:**
  - Se normalizan **ambos lados**: lo que escribe el cliente y lo guardado en `clientes.json`. Por qué: si el JSON trajera `+54 9 11 …`, la búsqueda tiene que seguir funcionando; hoy los teléfonos guardados vienen limpios, así que un test arma un cliente con separadores para cubrir ese lado.
  - Solo se quitan espacios, guiones y paréntesis; después se compara **exacto**. Sin `+` o inexistente da `None`, y un prefijo del número no coincide.
  - Se implementó con una tabla de `str.translate` y no con una regex ni con `replace()` encadenados. Por qué: la lista de caracteres queda en un solo lugar (`_PHONE_SEPARATORS`) y se lee de un vistazo.
- **Movimientos (`get_movements`):**
  - Límite por defecto 5, rango de 1 a 20; fuera de rango, `ValueError` con el rango y el valor recibido. **Se valida primero**, así un pedido inválido falla aunque el cliente no tenga movimientos.
  - El filtro de moneda no distingue mayúsculas y se aplica sobre la **moneda del movimiento, no de la cuenta**. Una moneda sin movimientos da lista vacía (también si el cliente tuviera una cuenta en esa moneda pero sin movimientos).
  - Orden descendente por fecha, **estable**: los movimientos del mismo día mantienen el orden del archivo (el ordenamiento de Python es estable también con `reverse=True`).
  - **El límite se aplica después del filtro.** Por qué: si se cortara antes, "mis movimientos en USD" podría dar vacío aunque haya movimientos en USD más viejos que los 5 últimos en ARS. Este caso lo señaló Claude (el asistente del chat) al revisar los tests, y se pidió a Claude Code agregar dos.
- **Montos (`format_amount`):**
  - Formato argentino armado a mano, sin `locale` ni Babel (ver 1.18).
  - Se redondea a 2 decimales con `ROUND_HALF_UP`: en el empate se aleja del cero (`10.005` da `10,01` y `-10.005` da `-10,01`). Alternativa descartada: `ROUND_HALF_EVEN` (el redondeo por defecto de `Decimal`, "del banquero"). Elegí `ROUND_HALF_UP` porque es el redondeo que espera una persona (10,005 da 10,01); el de Python por defecto da 10,00 y sorprende a quien no lo conoce.
  - `$` sin espacio para ARS; para el resto, el código en mayúsculas y un espacio (`USD 1.200,00`, `EUR 10,00`). El código se compara sin distinguir mayúsculas, igual que el filtro de movimientos.
  - El cero va siempre sin signo, y **el signo se decide después de redondear**: `-0.001` sale `$0,00` y no `-$0,00`.
- **Test de saldos por cliente:** se agregó `test_accounts_of_each_client` (las cuentas completas de Lucía, Martín y Ana) porque la revisión de cierre encontró que la spec tenía escenarios de saldos (negativo, ARS + USD) sin test sobre los datos cargados.

### 1.21 Decisiones previas al Paso 3 (FAQ)
- **Interfaz del `Retriever`: `typing.Protocol`.** Por qué: el único sentido de la interfaz es poder cambiar la implementación (palabras clave hoy, embeddings después) y probar con falsos de pocas líneas; con `Protocol` sirve cualquier clase que tenga el método `search`, sin heredar de nada. Alternativa descartada: `ABC` (da error al crear el objeto si falta un método, pero obliga a heredar y es más ceremonia para una sola implementación). Costo asumido: el proyecto no tiene verificador de tipos, así que nada obliga a cumplir el contrato en ejecución; la garantía es un test de contrato que corre lo mismo contra cada implementación.
- **Sinónimos: normalización en código más reformulación por el LLM.** Por qué: la normalización (minúsculas, sin tildes, recorte simple de sufijos) es determinista y no agrega dependencias; la reformulación aprovecha que `search_faq` la llama el LLM: la descripción de la tool le pide usar el vocabulario del banco y reintentar con otras palabras si no hay resultados. Se verifica con una lista de preguntas parafraseadas en los tests. Alternativas descartadas: diccionario manual de sinónimos (con 4 documentos se arma a medida de las preguntas conocidas y disimula la debilidad; se retoma solo si los tests muestran fallas que lo justifiquen) y embeddings (fuera de alcance, ver 1.5). Costo asumido: la reformulación depende del prompt, no es determinista y puede costar una llamada más.
- **Horario del 0800: se resuelve por contexto.** Si el cliente pregunta por pérdida o robo de tarjeta, se usa el horario de `tarjetas.md` (8 a 20 h); para atención general, el de `atencion.md` (9 a 18 h). Por qué: es una lectura razonable (una línea de emergencia con horario extendido) y da respuestas limpias. **Es un supuesto no confirmado:** el asistente da por cierto algo que el material no aclara, y por eso va en el README junto con lo que haría un banco real (pedirle a quien mantiene el contenido que lo corrija en la fuente). Alternativas descartadas: ser transparente (informar ambos datos y avisar que difieren, más honesto pero con una respuesta menos prolija) y usar una sola fuente (`atencion.md`; podría decirle a un cliente que no atienden cuando sí). En pérdida o robo, el asistente ofrece primero bloquear desde la app, que no tiene horario en el FAQ, así que el horario telefónico pesa menos.
  - **Consecuencia para el Paso 3:** el retriever corta el FAQ por secciones, para que "Pérdida o robo" quede como bloque propio con su título y no pierda contexto.
  - **Queda sin resolver:** qué responde si preguntan el horario del 0800 sin decir el tema. Se define en `add-assistant-agent`, porque depende del prompt. → resuelto en 1.25.

### 1.22 Búsqueda en el FAQ: decisiones de implementación (change `add-faq-search`)
Complementa la 1.5 y la 1.21 con lo que se definió al implementar. Cada regla tiene un test que falla si se rompe; se comprobó rompiendo el código a propósito (comprobación por mutación).
- **División por título (`#` y `##`), con el título del padre.** Un archivo sin `##` es una sola sección; la subsección se titula "Tarjetas > Pérdida o robo". Por qué: "Pérdida o robo" queda como bloque propio (lo pide la regla del 0800) y "tarjeta" en el título cuenta para quien perdió la tarjeta. Las tablas quedan en markdown crudo (el LLM las lee bien). Una sección sin texto no se indexa, un archivo sin `# ` se titula con su nombre sin extensión y los `###` quedan dentro del texto. Alternativas descartadas: cortar por párrafo (rompe listas y tablas) y archivo entero (mezcla la pérdida o robo con la tabla de tarjetas).
- **Normalización, la misma para la pregunta y para las secciones:** minúsculas, sin tildes, tokens de letras y dígitos, sin palabras vacías y con recorte de sufijos.
  - **Palabras vacías de clase cerrada:** artículos, preposiciones, conjunciones, pronombres, posesivos, demostrativos, interrogativos y las formas comunes de ser, estar, haber, tener, hacer, poder y querer. Criterio: palabras que no dicen el tema de una pregunta; nunca se agrega una para que pase un caso puntual.
  - **Recorte de sufijos con reglas generales del español**, el más largo primero, y solo si quedan al menos **3 letras de raíz** ("robo" da "rob", pero "oro" queda "oro"). Une robaron/robo, perdí/pérdida, transferir/transferencias. Puede unir mal palabras como llegó/llega o cuenta/cuento; se aceptó porque una regla escrita para una palabra sería peor.
  - **Pronombres pegados al verbo: `la`, `lo`, `las`, `los`** ("bloqueala" da "bloquea"), solo si antes hay 4 letras o más terminadas en a, e, i o r (así "sala" y "malo" no se cortan). **`le` y `les` quedaron afuera:** "sucursales" perdía "les" y el singular "sucursal" no, y dejaban de coincidir (pasaba igual con mensuales y digitales).
  - Alternativa descartada: un stemmer de librería (`nltk`): más preciso, pero agrega una dependencia y una caja negra difícil de defender.
- **Puntaje por términos distintos, con el título ×2.** Cada término de la pregunta suma 2 si está en el título y 1 si está solo en el texto; uno que está en los dos cuenta 2, no 3, y la repetición en la sección no suma. Por qué: con secciones cortas, cuántas palabras de la pregunta aparecen es la señal que importa, y es fácil de explicar. Alternativas descartadas: contar apariciones (premia la repetición) y BM25 (con 5 secciones el IDF es muy grueso; queda como otra implementación posible, ver sección 6).
- **Top 3 con umbral > 0**, `search(query, limit=3)` y `ValueError` si `limit < 1`, que se valida antes que nada. Por qué: el caso del 0800 necesita dos secciones (atención y pérdida o robo) y top 3 da margen; el LLM descarta lo que sobra. Sin coincidencias, lista vacía; el mensaje para el LLM es de la capa de tools.
- **Empates por nombre de archivo (como texto) y por posición en el archivo**, con un ordenamiento estable sobre el índice ya ordenado. Por qué como texto: ordenar las rutas compara sin distinguir mayúsculas en Windows y distinguiéndolas en Linux, y el orden de desempate tiene que ser el mismo en cualquier sistema.
- **Tipo interno `_IndexedSection` (opción B).** Al cargar no hay puntaje: el índice guarda secciones sin puntaje, con los términos del título y del texto calculados una sola vez, y se convierten en `FaqSection` con su puntaje al buscar. Así `FaqSection` es siempre un resultado. Alternativas descartadas: `score = 0` por defecto (no distingue "sin puntuar" de "no coincide"), `score: int | None` (obliga a contemplar `None`) y sacar el puntaje de `FaqSection` (cambiaba la spec).
- **Lectura con `encoding="utf-8-sig"`:** UTF-8 explícito (en Windows el encoding por defecto puede no serlo) y además descarta un BOM inicial, que agregan PowerShell 5.1 y algunos editores; sin eso, `"\ufeff# Título"` no se reconoce como título. Los finales `\r\n` dan las mismas secciones que `\n`.
- **`FileNotFoundError` al crear el buscador** si la carpeta del FAQ no existe o no tiene `.md`, con la ruta en el mensaje. Por qué: un FAQ que no cargó haría que el asistente conteste "no tengo esa información" a todo sin que nadie se entere.
- **Contrato del `Retriever` con un `FakeRetriever`.** Los mismos tests corren contra `KeywordRetriever` y contra un falso mínimo (en `tests/fakes.py`, que también van a usar los tests del agente), y verifican solo lo que promete la interfaz: puntaje > 0, orden descendente, límite, lista vacía sin coincidencias y `ValueError`. Se comprobó rompiendo el falso a propósito.
- **Preguntas parafraseadas sobre el FAQ real: pasan 13 de 15.** Las otras dos quedan con `xfail(strict=True)` y su motivo (si un día empiezan a pasar, el test avisa):
  - "¿me pueden pedir el CVV?": "CVV" no aparece en el FAQ (dice "código de seguridad") y ninguna regla general los une; se espera que el LLM reformule la búsqueda.
  - "¿cómo pido un préstamo?": "pedir" es un verbo genérico y, con umbral > 0, una sola palabra compartida devuelve Seguridad ("te los pide"); el agente tiene que descartar secciones que no tratan lo que se preguntó (pendiente (f)). **"pedir" no se agregó a las palabras vacías** porque es justamente el tema de `seguridad.md` (lo que el banco nunca te va a pedir).

### 1.23 Decisiones previas al Paso 4 (filtro de datos sensibles)
**Por qué un filtro en código:** el dato sensible no debe llegar a la API del LLM, sin depender de que el modelo se porte bien. Coincide con `seguridad.md` ("nunca compartas el número completo de tu tarjeta en una conversación").
- **Número de tarjeta: 13 a 19 dígitos (seguidos o con espacios o guiones entre grupos) que además pasen el algoritmo de Luhn.** Por qué: Luhn es el dígito verificador de las tarjetas, así que descarta la mayoría de los números largos que no lo son. Alternativa descartada: solo por largo, sin Luhn (enmascararía cualquier número largo, como un CBU o un número de gestión).
- **CVV, token y códigos de SMS: solo con una palabra de contexto cerca** (cvv, código de seguridad, token, código, sms, clave…). Por qué: un código de pocos dígitos no se distingue de un monto o una cantidad si no se mira lo que lo rodea. Alternativa descartada: cualquier grupo de 3 a 6 dígitos (rompe montos, horarios y "mostrame 10 movimientos").
- **Clave de home banking: con contexto** ("mi clave es X", "contraseña: X"), enmascarando lo que sigue. Por qué: una clave no tiene formato, así que solo se reconoce por lo que dice el cliente antes. Alternativa descartada: no detectarla (solo quedaría la advertencia del prompt).
- **Al detectar: enmascarar, advertir al cliente y seguir;** el LLM recibe el mensaje con el dato oculto. Alternativa descartada: bloquear el mensaje entero (el cliente pierde su pregunta).
- **El filtro es una función pura, sin LLM ni canal:** devuelve el texto enmascarado y qué tipos encontró; el texto de la advertencia lo arma el agente o el canal. Alternativa descartada: que el filtro devuelva la advertencia ya escrita (mezcla presentación con detección).
- **Regla del historial:** nunca se guarda el texto original, solo el enmascarado (aplica al change `add-conversation-history`).
- **Resoluciones del explore de `add-sensitive-data-filter`** (los puntos que habían quedado abiertos):
  - **Formato de tarjeta: dígitos pegados, o grupos 4-4-4-4 (más 1 a 3) o 4-6-5 separados por espacio o guion; sin dígitos pegados antes ni después; una secuencia que empieza con "+" es un teléfono y no se evalúa.** Por qué: así se escribe una tarjeta; puntos, comas y barras (montos y fechas) nunca arman una. Los bordes de dígitos dejan afuera el CBU (22 dígitos): sin ellos, 5 de sus 49 ventanas de 13 a 19 dígitos pasan Luhn. La regla del "+" resuelve el teléfono, porque alrededor del 10% de los `+54911…` pasa Luhn (se prueba con uno que lo pasa). Riesgo residual documentado: un teléfono escrito sin "+" ni separadores que justo pase Luhn se enmascara. Alternativa descartada: cualquier separador entre dígitos (montos o fechas seguidos pueden sumar 13 dígitos).
  - **Contexto de códigos: una palabra de contexto (cvv, cvc, codigo, token, sms, pin, clave, comparadas sin tildes ni mayúsculas) y, entre las 5 palabras siguientes y sin cruzar `. ? !`, un número de 3 a 8 dígitos con bordes.** Por qué: cubre "mi cvv es 123", "el código del sms es 482913" y "el cvv de mi tarjeta es 123" sin tocar un número de otra oración. Criterio, el mismo que para "código" a secas: enmascarar de más es barato y dejar pasar un dato no. Falso positivo aceptado y documentado con un test: "el pin lo cambié hace 120 días". Alternativas descartadas: ventana de 3 palabras (era la primera resolución; se cambió al revisar la propuesta porque dejaba pasar "el cvv de mi tarjeta es 123"); cualquier número en la misma oración ("clave? tengo 1500 pesos" enmascara el monto); el número pegado a la palabra (deja escapar frases comunes).
  - **"Código" a secas dispara.** Por qué: es lo que dice la decisión 2 y el caso más común ("el código que me llegó es 482913"). Costo: "mi código de gestión es 12345" se enmascara; se evita con el formato del número de gestión (ver pendientes, `add-human-escalation`). Alternativa descartada: exigir un calificador como "de seguridad" o "del sms" (deja escapar el caso más común).
  - **Clave: "clave", "contraseña" o "password", hasta 3 palabras en el medio (sin cruzar `. ? !`), un conector (`es`, `:` o `=`) y se enmascara la palabra siguiente, sin la puntuación final.** Por qué: el resto de la pregunta sobrevive ("mi clave es [CLAVE OCULTA] y no puedo entrar"), y las palabras en el medio cubren "mi clave de home banking es Nimbo2024", con el mismo criterio de enmascarar de más. Falsos positivos aceptados y documentados con tests: "mi clave es incorrecta" y "la clave de home banking es incorrecta". Alternativas descartadas: sin palabras en el medio (era la primera resolución; dejaba pasar "mi clave de home banking es Nimbo2024"); enmascarar hasta el fin de la oración (se come la pregunta); la palabra siguiente sin conector ("clave nueva", "clave bloqueada" se enmascaran); una lista de palabras que no son claves (más reglas para mantener).
  - **Orden: tarjeta, contraseña, código.** Por qué: la regla de contraseña es más específica (exige conector), así que "mi clave es 1234" y "mi clave del token es 482913" son claves; "la clave del token 482913", sin conector, lo toma la regla de código. Todas las expresiones usan `re.IGNORECASE`, así "CVV", "Código" y "PASSWORD" también entran.
  - **Máscara con etiqueta: `[TARJETA OCULTA]`, `[CÓDIGO OCULTO]`, `[CLAVE OCULTA]`.** Por qué: el LLM entiende qué pasó y puede explicárselo al cliente, y como no quedan dígitos, filtrar dos veces da lo mismo que una (test de idempotencia; la regla de clave no toma un `[CLAVE…]` como clave). Alternativas descartadas: dejar los últimos 4 dígitos (el asistente no los necesita y complica refiltrar); asteriscos sin etiqueta (el LLM no sabe qué dato era).
  - **Resultado: `FilterResult(text, found: frozenset[SensitiveKind])`, dataclass inmutable, con `SensitiveKind` como `StrEnum` CARD / CODE / PASSWORD.** Por qué: explícito y tipado; el agente o el canal arma una advertencia por tipo. Alternativas descartadas: una tupla con strings sueltos; la lista de posiciones de cada hallazgo (nadie la usa).
  - **`/login` lo procesa el canal antes del filtro:** el teléfono del comando nunca pasa por el filtro ni llega al LLM.
    - **Corregido en 1.25:** los comandos los procesa el núcleo (`handle_message`), no el canal. Se mantiene lo importante: el comando se procesa antes del filtro y el teléfono nunca llega al filtro ni al LLM.
- **Agregados durante la implementación** (en la revisión de cada grupo del change):
  - **Plural opcional para codigo, token, pin y clave** ("los códigos son 1234 y 5678" enmascara los dos). cvv, cvc y sms quedan sin plural.
  - **La ventana de códigos no cruza `. ? !`:** una palabra de contexto pegada a esa puntuación ("clave?", "token.") no abre ventana, y una `. ? !` más adentro la corta ("el token llegó tarde. Pagué 1500 pesos" no enmascara nada). El punto entre dígitos no corta: "10.30" y "1.500" son una sola palabra, así que "el sms de las 10.30 decía 4829" enmascara el 4829.
  - **Se enmascaran todos los números de la ventana, y las ventanas se pueden superponer** ("el código es 123 o 456"; "el cvv es 123 y el pin es 4567"). La búsqueda consume solo la palabra de contexto y lee la ventana hacia adelante sin consumirla, así una palabra de contexto dentro de otra ventana abre la suya. Las posiciones de los números se juntan y se reemplazan al final, de derecha a izquierda. Mismo criterio: enmascarar de más es barato.
  - **Reintento sin el grupo final de la tarjeta:** "4111 1111 1111 1111 123" (tarjeta y un CVV sin palabra de contexto) entra como 4-4-4-4 con grupo final, son 19 dígitos y no pasa Luhn; sin el reintento, la tarjeta entera pasaba. Ahora se prueban los 16 sin el grupo final y queda "[TARJETA OCULTA] 123".
  - **Por qué la tarjeta va primero en el orden tarjeta, clave, código** (además de lo de clave antes que código, arriba): son los dos casos de fuga que encontró la comprobación por mutación (ver 1.24). Si la clave fuera antes, "mi clave es 4111 1111 1111 1111" tomaría solo "4111" como clave y dejaría a la vista dígitos de la tarjeta, que ya no tendrían largo de tarjeta. Si el código fuera antes, "el sms decía que mi tarjeta 4111 1111 1111 1111 está bloqueada" enmascararía "4111" como código (es la 5.ª palabra después de "sms") y quedarían 12 dígitos a la vista.

### 1.24 Filtro de datos sensibles: lo que encontró la comprobación por mutación
Cada regla se rompió a propósito para ver si algún test fallaba. Estas mutaciones sobrevivieron al principio y cada una se resolvió con un caso nuevo (o sacando código que ningún test podía romper):
- **`re.sub` y el CBU (corrige la explicación de 1.23).** En 1.23 se dijo que, sin bordes, 5 de las 49 ventanas de 13 a 19 dígitos del CBU pasan Luhn. Pero `re.sub` no evalúa todas las ventanas: en cada posición toma la más larga (19 dígitos), y si Luhn falla la deja como está y sigue buscando después de ella. Sin bordes, entonces, solo se evalúan los primeros 19 dígitos (sin borde derecho) o los últimos 19 (sin borde izquierdo). Con el CBU de la spec ninguno de los dos pasa Luhn, así que las mutaciones de bordes sobrevivían. Se agregó un número de 22 dígitos armado para que los primeros y los últimos 19 pasen Luhn (`2850590940090418137000`), que sí las detecta.
- **El `\b` de "cónclave".** Sin el `\b` inicial, "clave" se encuentra dentro de otra palabra: "el cónclave es mañana" enmascaraba "mañana" (regla de clave) y "el cónclave de 2025 fue largo" enmascaraba el 2025 (regla de código). El `\b` final se sacó de la regla de clave y no se puso en la de código: lo que sigue a la palabra (un espacio, `:` o `=`, y en la de código también una coma o un punto y coma) ya excluye una letra pegada, así que ninguna prueba podía romperlo.
- **Palabras del medio codiciosas en la clave.** Las hasta 3 palabras entre "clave" y el conector se buscan de a una, de menos a más (`{0,3}?`), y así gana el primer conector. Sin el `?`, gana el más lejano: "mi clave es Nimbo2024 y es nueva" enmascaraba "nueva" y dejaba pasar la clave.
- **La guarda `(?<!\[)` por idempotencia.** Las máscaras contienen palabras clave: `[CLAVE OCULTA]` tiene "CLAVE" y `[CÓDIGO OCULTO]` tiene "CÓDIGO". Sin la guarda, una segunda pasada sobre "mi clave es [CLAVE OCULTA] y no es fácil" enmascaraba "fácil". En la regla de código pasa ya en la primera pasada, porque corre después de la de clave: en "mi clave es Nimbo2024 y después pagué 1500 pesos", el 1500 queda a 5 palabras de la "CLAVE" de la máscara.
- **Los dos órdenes de reglas que sobrevivían:** clave > tarjeta > código y clave > código > tarjeta. Ningún caso tenía una tarjeta donde otra regla pudiera tomarla primero. Se agregaron los dos casos de fuga descritos en 1.23 (tarjeta después de "clave es" y tarjeta dentro de la ventana de "sms").
- **También en la regla de códigos:** el corte por `. ? !` sobrevivía porque los casos tenían la puntuación pegada a la palabra de contexto, donde ya corta el separador; y que el punto entre dígitos no corte la ventana sobrevivía porque en ningún caso había un número después de un monto. Se resolvieron con "el token llegó tarde. Pagué 1500 pesos", "el pin no anda? Pagué 1500 pesos" y "el sms de las 10.30 decía 4829".

### 1.25 Decisiones previas al Paso 5 (agente y canal terminal)
Tomadas antes del explore de `add-assistant-agent`; el explore no las reabre.
- **El LLM recibe los montos ya formateados con `format_amount` (`$254.300,50`, `-$18.500,00`, `USD 1.200,00`), nunca un `Decimal` ni un número para calcular.** Por qué: el formato argentino queda en un solo lugar (el código, probado con tests) y el modelo no tiene que convertir, redondear ni elegir el símbolo; además `Decimal` no se serializa a JSON (ver 1.18). Cierra el pendiente (b): `format_amount` solo recibe montos que vienen de los datos. Alternativa descartada: montos crudos para que el LLM los formatee (puede equivocar el separador, el redondeo o el signo, y el formato tendría que explicarse en el prompt). Costo asumido: si el cliente pide una cuenta ("¿cuánto gasté en total?"), el modelo tendría que sumar texto; no es un requisito de la consigna.
- **Antes de `/login` el LLM solo tiene `search_faq`; las tools de cuentas (saldos y movimientos) se agregan recién con un cliente identificado.** El `client_id` sale siempre de la sesión y nunca es un parámetro de una tool. El prompt le indica al cliente usar `/login +54911…`, con el "+", porque sin el "+" el teléfono no coincide (ver 1.18). Por qué: lo que el modelo no tiene no lo puede llamar; la protección no depende de que el modelo interprete bien un mensaje de error. Alternativa descartada: todas las tools siempre disponibles, que respondan "cliente no identificado" (lista de tools fija y más simple, pero el modelo puede intentar llamarlas y la seguridad queda en el texto del error).
- **Horario del 0800 preguntado sin contexto: se dan los dos, cada uno con su contexto** (atención general de 9 a 18 h; pérdida o robo de tarjeta de 8 a 20 h). Completa la 1.21. Por qué: el cliente recibe la respuesta en un solo mensaje y, si era por un robo, no pierde un turno. Alternativa descartada: preguntar primero para qué es (respuesta más limpia, pero un turno más, justo cuando puede ser urgente).
- **La advertencia de datos sensibles es un texto fijo en código, uno por tipo (tarjeta, código, clave), y se muestra antes de la respuesta del LLM.** El LLM recibe solo el texto enmascarado; `/login` se procesa antes del filtro (ver 1.23). Por qué: la advertencia sale siempre, igual y con lo que dice `seguridad.md`, sin depender del modelo, y se prueba sin la API. Alternativa descartada: que la escriba el LLM a partir de las máscaras (puede omitirla, suavizarla o cambiarla, y no se prueba sin llamar a la API).
- **Como máximo 5 rondas de tool calling por mensaje. Si la API falla o se supera el límite, se muestra un mensaje fijo y amable, sin el error.** Por qué: corta un modelo que llama tools en círculo, acota el costo de cada mensaje y el cliente nunca ve un error técnico. Alternativa descartada: sin límite de rondas (un bucle del modelo consume tokens sin fin y el cliente queda esperando).
- **Comandos `/login` y `/logout`.** Por qué: `/logout` cierra la sesión de forma explícita, y en la terminal permite probar los tres clientes sin reiniciar. Alternativa descartada: solo `/login` (para cambiar de cliente habría que pisar la sesión con otro `/login`, y no hay forma de volver a "no identificado").
- **Tests del agente sin la API: un cliente LLM falso con respuestas guionadas, más el `FakeRetriever` de `tests/fakes.py`.** Por qué: prueban el loop, el límite de rondas, qué tools ve el modelo según la sesión, la advertencia y el mensaje de error de forma rápida, gratis y repetible. Alternativa descartada: solo pruebas manuales (cuestan tokens, no son repetibles y no detectan una regresión). Las pruebas manuales con la API real siguen, para lo que depende del modelo (tono, no inventar, prompt injection).
- **Resoluciones del explore de `add-assistant-agent`:**
  - **Los comandos (`/login`, `/logout`) los procesa el núcleo (`handle_message`), no el canal.** Por qué: Telegram (change 7) reusa el mismo parseo y el mismo orden sin duplicar código; el canal solo pasa el texto y muestra la respuesta. Se mantiene el orden comando antes que filtro. Corrige la 1.23. Alternativa descartada: cada canal procesa los comandos (duplicación y riesgo de que un canal se olvide del orden).
  - **Módulos: `session.py` (sesión y comandos), `tools.py` (definiciones y ejecución), `prompt.py` (texto del system prompt), `agent.py` (loop y `handle_message`) y `channels/terminal.py`.** Por qué: cada archivo tiene un tema y se prueba solo; la garantía de que el `client_id` sale de la sesión se muestra en `tools.py`. Alternativas descartadas: todo en `agent.py` (un archivo que mezcla seguridad, texto y control) y solo `tools.py` aparte (el prompt queda enterrado en el loop).
  - **System prompt en español y fijo** (no cambia según el cliente; el nombre no va en el prompt). Por qué: el asistente responde en español y el prompt es contenido, no código; uno fijo es una variable menos para probar y no mete datos de la sesión en el prompt. Alternativas descartadas: prompt en inglés; prompt con el nombre del cliente (saluda por el nombre, pero cambia con la sesión).
  - **Las tools devuelven JSON con los montos y las fechas en texto.** Por qué: se prueba con `json.loads`, el modelo lo lee bien y los casos vacíos son explícitos (`"movements": []` con una nota). Alternativa descartada: texto ya armado (más legible, pero tests frágiles y vacíos implícitos). `search_faq` devuelve fuente, título y texto, sin el puntaje.
  - **Fechas de movimientos en formato argentino `dd/mm/aaaa`**, por la misma razón que los montos: el formato queda en el código y el modelo no convierte nada. Alternativa descartada: la fecha ISO (`2026-11-28`) para que el modelo la convierta.
  - **`limit` de `get_movements`: se convierte y se valida (cierra el pendiente (a)).** Acepta un entero o un string de solo dígitos (`"5"` pasa a 5); rechaza `bool` de forma explícita (en Python `True` vale 1), `"cinco"`, `5.5` y lo que esté fuera de 1 a 20, con un error claro para el modelo. Por qué: ahorra una ronda si el modelo manda el número como texto, sin adivinar nada más. Alternativa descartada: validar sin convertir (`"5"` da error y el modelo reintenta).
  - **Historial en memoria: solo el texto de cada turno** (mensaje enmascarado del cliente y respuesta final), sin los bloques de tools ni de thinking. Por qué: pasa uno a uno a SQLite (change 5) y los datos se piden siempre frescos. Alternativa descartada: la transcripción completa (recuerda resultados anteriores, pero hay que serializar bloques y puede reusar saldos viejos). Dos reglas: **el turno se guarda solo si terminó bien** (si falla, el historial queda como estaba, sin un mensaje sin respuesta) y **`/login` y `/logout` vacían el historial** (los datos de un cliente nunca quedan en el contexto de otro).
  - **Sin `escalate_to_human` en este change:** el prompt ofrece el 0800-555-6462 (lunes a viernes de 9 a 18 h) y, para reclamos, pedir hablar con una persona del equipo de atención, como dice `atencion.md`. La tool llega con `add-human-escalation`. Por qué: respeta el orden de los changes y no deja una tool a medias. Alternativa descartada: una derivación provisoria en este change.
  - **Sin API key, el programa falla al arrancar** con un mensaje que dice qué hacer (copiar `.env.example` a `.env` y completar la key). Por qué: el evaluador sabe qué falta en el primer segundo. Alternativa descartada: arrancar y fallar en el primer mensaje (parece que el bot anda mal). Límite: las credenciales de `ant auth login` sin la variable se rechazan; el camino documentado es la key.
  - **Errores técnicos a stderr con `logging`, nunca con el texto del cliente.** Por qué: quien opera el bot ve qué falló (key inválida, error de la API), y un log no guarda mensajes que pueden tener datos personales. Alternativa descartada: no registrar nada (un error de configuración queda invisible).
  - **`/login` con un teléfono que no existe responde que no se encontró y muestra el formato esperado**, sin listar ni insinuar teléfonos válidos. Por qué: no le da a nadie una pista para adivinar números de clientes.
  - **Modelo `claude-haiku-5-5` como constante en el código, con esfuerzo `low`**, `max_tokens` con margen para el thinking y sin `temperature` (en Haiku 5.5 un valor distinto al de defecto da error). Por qué: para un bot de atención alcanza y es más rápido y barato; si falla con casos borde en las pruebas manuales, se sube a `medium`. Alternativas descartadas: el esfuerzo por defecto (`medium`); el modelo en una variable de entorno (otra perilla sin necesidad). Una respuesta cortada (`max_tokens`) o rechazada por seguridad (`refusal`) da el mismo mensaje fijo que un error de la API.
  - **Primera prueba manual con la API real:** confirmar el model id, que Haiku 5.5 piensa por defecto y que el historial de solo texto no da error en el segundo turno.
  - **Costo observado del historial de solo texto (D2), en las pruebas manuales:** después de mostrar el único movimiento en USD de Lucía (correcto), en el turno siguiente el modelo se "corrigió" solo y dijo que no había dado la lista completa, lo que era falso. Causa: con D2 el modelo ya no ve el resultado de la tool que respaldaba su respuesta anterior y duda de ella. Mitigación: una regla en la sección "Información" del system prompt ("Tus respuestas anteriores salieron de datos que ya no ves: no las corrijas ni las pongas en duda salvo que el cliente lo pida; si hace falta, volvé a consultar la herramienta."), con un test que fija el texto y su sección. Se mantiene D2: guardar la transcripción completa evitaría el problema, pero tiene los costos ya descritos (serializar bloques y reusar saldos viejos).
  - **Pendiente (f) reforzado tras la prueba manual:** con "¿cómo pido un préstamo?" el modelo dijo que no tenía la información, pero además contó lo de la sección de tarjetas que devolvió el buscador. La regla de "Información" pasó de "tomalo como que no hay información" a "tomalo como que no hay información y no la menciones", con un test que fija el texto.
  - **Decisiones del diseño aprobadas en la revisión de la propuesta:**
    - **Comando desconocido (un mensaje que empieza con `/`): mensaje fijo que lista los comandos válidos, sin llegar al LLM.** Por qué: no gasta un pedido a la API y la respuesta es siempre la misma y se prueba sin la API. Costo asumido: una pregunta que empiece con `/` nunca llega al modelo.
    - **`Assistant` como dataclass inmutable (`frozen`) con las dependencias** (cliente del LLM, buscador y clientes), armada una vez al arrancar; cada conversación tiene su `Session`. Por qué: una sola cosa para pasar, y Telegram la comparte entre chats sin riesgo de que una conversación la modifique. Alternativa descartada: pasar las tres dependencias en cada llamada (firmas largas que se repiten en cada canal).
    - **Log sin `str(exc)`:** solo el tipo de error, el `status_code` y el `request_id` si existen; para errores inesperados, además el archivo y la línea donde se lanzó (sin traza). Por qué: el texto de una excepción o el cuerpo de un error de la API pueden citar lo que escribió el cliente. Costo asumido: menos detalle para depurar; el `request_id` y el archivo y la línea alcanzan para ubicar el problema.
    - **Tools sin `strict: true`.** Por qué: lo decidido es tolerar `"5"` como límite en el código (ver el `limit` de `get_movements` arriba), no depender de que el esquema lo impida; la validación queda en un solo lugar y probada con tests.

---

## 2. Supuestos tomados
- `atencion.md` y `tarjetas.md` se contradicen en el horario del 0800-555-6462 (9 a 18 h vs 8 a 20 h para pérdida o robo). **Se resuelve por contexto** (pérdida o robo: 8 a 20 h; atención general: 9 a 18 h), decisión 1.21. Es un supuesto no confirmado y va al README. Falta definir qué responde si preguntan el horario sin contexto (change del agente). → resuelto en 1.25.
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
- **Modelo en el trailer de los commits:** los commits con trailer hasta `eef6b33` (grupo 4 de `add-faq-search`) dicen "Claude Sonnet 5.5", pero Claude Code indicaba que corría con Opus 5.5. Desde el grupo 5 (`69d3d84`) se confirmó con `/model` y se usa "Claude Opus 5.5". Los commits anteriores no se reescribieron, para no forzar un push sobre el historial.

## 5. Tiempo dedicado
- Domingo 6/12: ~4 h, investigación (consigna, material, trampas y opciones).
- Lunes 7/12: ~[N] h, planificación (decisiones y plan).
- Martes 8/12: 14:15 a ~19:20, Pasos 1 a 3 (setup, capa de datos y buscador del FAQ).
- Martes 8/12: ~19:30 a ~21:15, Paso 4 (filtro de datos sensibles).
- Martes 8/12, ~21:15 a ~00:40, Paso 5, grupos 1 a 6.
- Miércoles 9/12, ~12:50 a ~13:20, pruebas manuales y ajustes del prompt.
- [Completar franjas reales y sumar el total al final.]

## 6. Ideas para "qué le faltaría a un banco real" (a evaluar; todavía no decididas)
- Autenticación real del cliente (no alcanza con el teléfono).
- Retriever con embeddings o búsqueda híbrida y citas de fuente.
- BM25 o embeddings como otra implementación del `Retriever`: el agente no cambia, y el test de contrato verifica que la nueva implementación cumple lo mismo que la actual.
- Auditoría, cifrado, rate limiting y monitoreo.
- Defensas más fuertes contra prompt injection.
- Derivación real a agentes humanos.
- Cumplimiento normativo y política de retención de datos.

**Límites conocidos del filtro de datos sensibles** (para el README; decididos y documentados con tests o en los riesgos del diseño de `add-sensitive-data-filter`):
- Tarjetas escritas con punto o barra entre grupos ("4111.1111.1111.1111") no se enmascaran: solo espacio o guion separan grupos, para que montos y fechas nunca armen una tarjeta.
- Tarjetas con agrupaciones poco comunes ("4111 11111111 1111", 14 dígitos en 4-6-4) no se enmascaran, y tampoco una tarjeta mal tipeada que no pasa Luhn.
- Un teléfono escrito pegado y sin "+" que justo pasa Luhn ("5491155550003") se enmascara como tarjeta. Con "+" no pasa, y el teléfono del `/login` no pasa por el filtro.
- Un PIN o código escrito con punto o coma ("mi pin es 1.234") se toma como monto y no se enmascara.
- Un número que está a 6 palabras o más de la palabra de contexto no se enmascara. Las palabras de contexto en plural sí cuentan (códigos, tokens, pins, claves); "código" a secas también dispara, así que "mi código es 1234" sí se enmascara.
- Una clave con espacios se enmascara a medias. Tampoco se enmascara una clave sin conector ("clave Nimbo2024") o con más de 3 palabras antes del conector ("mi clave de la app nueva es Nimbo2024").
- Falsos positivos aceptados (enmascarar de más es barato, dejar pasar un dato no): "mi clave es incorrecta", "la clave de home banking es incorrecta", "el pin lo cambié hace 120 días", un año cerca de una palabra de contexto ("el token vence en 2027") y "mi código de gestión es 12345" (este último se evita con el formato del número de gestión, `add-human-escalation`).

**Límites conocidos del agente y del canal de terminal** (change `add-assistant-agent`):
- La confirmación de `/login` muestra el nombre del cliente a cualquiera que escriba su teléfono. Es consecuencia de que `/login` no es autenticación real (ver 1.4).
- `NO_FAQ_RESULTS` (en `tools.py`) repite el 0800-555-6462 y su horario de `atencion.md`: si el FAQ cambia, hay que actualizarlo a mano. Con `add-human-escalation` conviene simplificarlo para que ofrezca la derivación.
- El system prompt repite a propósito el 0800 y sus dos horarios: es la resolución de la contradicción (1.21 y 1.25), que el FAQ no trae resuelta. Si el FAQ cambia, hay que actualizar el prompt a mano.
- Peor caso de tiempo de un turno con `timeout=30.0` y `max_retries=2` (verificado en el SDK 2.18.0): cada pedido puede hacer 3 intentos de hasta 30 s más las esperas entre reintentos (~0,5 s y ~1 s), unos 92 s, y un turno tiene hasta 6 pedidos: unos 9 minutos en teoría. Mientras tanto la terminal queda esperando (Ctrl+C la corta).
- Si la API responde con el encabezado `retry-after` (por ejemplo en un 429), el SDK espera lo que diga el encabezado, sin un tope práctico.
- Con más tiempo: un tope de tiempo total por turno y un aviso de "estoy pensando".

## 7. Pendientes
- Cargar la hora de inicio en `PLAN.md` y las franjas de tiempo en este documento.
- ~~Definir la resolución de la contradicción de horarios.~~ **Resuelto en parte:** por contexto (ver 1.21). Falta el caso del horario preguntado sin contexto (`add-assistant-agent`).
  - **Resuelto:** sin contexto se dan los dos horarios, cada uno con su contexto (ver 1.25).
- ~~Límite de movimientos fuera de rango: corregir en silencio o error claro (Paso 2).~~ **Resuelto:** error claro (`ValueError`), para que el asistente no afirme mostrar más movimientos de los que recibió (ver 1.18).
- ~~Commitear la corrección de los archivos de la consigna junto con `tests/test_data_files.py`, y subirla.~~ **Resuelto:** commiteado y subido en `566c54d`, junto con los artefactos del change.
- ~~Revisar los artefactos del change `add-client-accounts` (propuesta, specs, diseño y tareas) antes del commit.~~ **Resuelto:** revisados y aprobados por el autor antes del commit `566c54d`.
- ~~Interfaz del `Retriever`: `Protocol` vs `ABC` (Paso 3).~~ **Resuelto:** `Protocol` (ver 1.21).
- ~~Cómo mitigar sinónimos en el retriever (Paso 3).~~ **Resuelto:** normalización más reformulación por el LLM (ver 1.21).
- **Para el change `add-assistant-agent`** (surgieron al cerrar `add-client-accounts`):
  - (a) La capa de tools debe validar y convertir el tipo de `limit` antes de llamar a `get_movements`: hoy un string (`"5"`) da `TypeError` y `True` pasa la validación (en Python, `True` vale 1). → **Resuelto** en `add-assistant-agent`: `limit` se convierte y se valida en `tools.py` (ver 1.25).
  - (b) `format_amount` espera un `Decimal` que viene de los datos, nunca un número convertido o calculado por el LLM. → **Resuelto** en `add-assistant-agent`: el LLM recibe los montos ya formateados (ver 1.25).
  - (c) Espacios sobrantes del teléfono en el parseo de `/login`: no hace falta `.strip()`, porque la normalización del teléfono ya los borra, también los de los extremos. Solo quedarían tabulaciones y saltos de línea, que casi nunca llegan por `input()` ni por Telegram. Sin acción, salvo que aparezca un caso real.
  - (d) Las tools nunca serializan el `Client` completo ni su DNI: arman las respuestas desde `Account` y `Movement`. → **Resuelto** en `add-assistant-agent`: verificado con tests (sin DNI ni teléfono en los resultados).
- **Para el change `add-assistant-agent`** (surgieron en el explore de `add-faq-search`):
  - (e) Definir el mensaje que devuelve `search_faq` cuando el retriever no encuentra nada (`[]`): que el LLM diga que no tiene esa información, reintente con otras palabras y ofrezca derivar. → **Resuelto** en `add-assistant-agent`: texto fijo `NO_FAQ_RESULTS` en `tools.py` (por ahora ofrece el 0800; la derivación llega con `add-human-escalation`).
  - (f) Instruir al LLM para que responda solo si las secciones devueltas tratan lo que se preguntó: con top 3 y puntaje > 0 puede llegar una sección que comparte palabras pero no responde la pregunta. → **Resuelto** en `add-assistant-agent`: regla en el system prompt, reforzada tras la prueba manual (ver 1.25).
- **Para el change `add-human-escalation`** (surgió en el explore de `add-sensitive-data-filter`):
  - (g) El número de gestión no puede contener 3 a 8 dígitos seguidos (por ejemplo, `NIM-` con letras y dígitos), para que un cliente que lo cite junto a la palabra "código" no lo pierda enmascarado.
