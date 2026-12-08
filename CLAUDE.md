# Challenge Delto — Asistente para Banco Nimbo

## Contexto
Prueba técnica (Trainee/Junior) de Delto, empresa que hace asistentes conversacionales para bancos y fintechs.
Hay que construir un asistente conversacional para **Banco Nimbo** (banco ficticio). La consigna completa está en `consigna.pdf`.

**Requisitos obligatorios**
1. Responder preguntas de clientes con la información de `faq/` (atencion.md, tarjetas.md, transferencias.md, seguridad.md).
2. Consultar saldo y últimos movimientos de un cliente con los datos de `clientes.json` (3 clientes ficticios).

**Entrega**
- Repo de GitHub con el código y lo necesario para correrlo.
- Documento (README) en español con: cómo funciona y por qué, decisiones, alternativas descartadas, supuestos; qué agregaría con más tiempo y qué le falta para un banco real; tiempo dedicado; cómo se usó la IA.
- Se responde el mail de Delto con el link. **Fecha objetivo: miércoles 9/12/2026 antes de las 17 h.**
- Después hay una charla de 1 hora para recorrer la solución: el usuario tiene que entender y poder defender cada línea.

## Cómo trabajar (reglas del usuario, MUY importantes)
- **El usuario escribe el código.** Claude guía, explica, revisa y sugiere; no escribe la implementación salvo que el usuario lo pida explícitamente.
- **No dar nada por sentado.** Ante cualquier duda o decisión, preguntar antes de hacer algo.
- Para cada decisión: presentar **opciones con pros y contras**, recomendar si se pide, y dejar que el usuario elija.
- Si hay algo dentro del alcance que el usuario no está viendo, señalarlo y preguntar.
- Hablar en español (rioplatense). Código en inglés.
- Seguir `PLAN.md` paso a paso y actualizar los checkboxes y las decisiones a medida que se toman.

## Decisiones ya tomadas
| Tema | Decisión |
|---|---|
| Lenguaje / dependencias | Python + **uv** |
| LLM | Claude **Haiku**, con el **SDK de Anthropic directo** (loop propio de tool calling, sin frameworks) |
| Canales | **Telegram** + **terminal**, compartiendo el mismo núcleo |
| Identificación del cliente | Comando `/login +54911…` con un teléfono de `clientes.json` |
| Seguridad de datos de clientes | El `client_id` sale de la sesión; **no** es un parámetro de las tools que el LLM pueda elegir |
| Historial de conversación | **SQLite** |
| Datos sensibles (tarjeta, CVV, códigos) | **Filtro con regex antes del LLM**: enmascara y advierte |
| FAQ | **Opción B**: tool `search_faq(query)` sobre una interfaz `Retriever` intercambiable; hoy implementación por palabras clave sobre secciones de los `.md`; a futuro se reemplaza por embeddings/híbrida sin tocar el agente |
| Sin respuesta en el FAQ o reclamo | **Derivación mínima simulada** (`escalate_to_human`) con número de gestión |
| Movimientos | Últimos **5** por defecto; el cliente puede pedir más o filtrar por moneda |
| Contradicción de horarios del 0800 | Decidir y documentar en el README (todavía no se definió cuál) |
| Tests | **pytest** para la parte sin LLM (datos, retriever, filtro) |
| Extras opcionales de la consigna | Ninguno por ahora (más allá de la derivación mínima) |
| Idioma | Código en inglés, README en español |

Alternativas descartadas (para el README): todo el FAQ en el system prompt (no escala); RAG con embeddings (Anthropic no tiene API de embeddings, implicaría otra key o PyTorch, y es sobreingeniería para 4 documentos); LangChain/PydanticAI (más magia y dependencias); web/React (más tiempo de frontend).

## Detalles del material a tener en cuenta ("trampas")
- **Horarios contradictorios:** `atencion.md` dice que el 0800-555-6462 atiende L–V de 9 a 18 h; `tarjetas.md` dice que el mismo número atiende L–V de 8 a 20 h para pérdida/robo. Sucursales: L–V 10 a 15 h.
- **Información que no está en el FAQ** (tasas, préstamos, abrir cuentas…): el asistente nunca inventa; dice que no tiene la información y ofrece derivar.
- **Seguridad:** el asistente nunca pide clave de home banking, CVV, código de token/SMS ni el número completo de la tarjeta. Si el cliente los comparte, advertir.
- **Reclamos:** según el FAQ se derivan a una persona con número de gestión.
- **Transferencias:** si no llegó, esperar 2 horas hábiles antes de reclamar.
- **Casos borde de clientes:** Martín Sosa (c-002) tiene saldo **negativo** en cuenta corriente; Ana Paz (c-003) tiene saldo 0 y **ningún movimiento**; Lucía Ferreyra (c-001) tiene cuentas en **ARS y USD**.
- Banco de estilo argentino: formatear montos como `$254.300,50` y `USD 1.200,00`.
- Probar intentos de ver datos de otro cliente y prompt injection.

## Estado actual
Ver `PLAN.md`. Próximo paso: **Paso 0 (preparación)** y después **Paso 1 (setup)**, empezando por preguntar la estructura de carpetas.
