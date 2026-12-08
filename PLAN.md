# Plan — Asistente Banco Nimbo

Hora de inicio: ____  ·  Entrega objetivo: miércoles 9/12 antes de las 17 h  ·  Estimado total: ~9 h 30 min

Regla: un commit al terminar cada paso. Las decisiones marcadas con ❓ se preguntan al llegar a ese paso (opciones con pros y contras; decide el usuario).

## Registro de tiempo
| Fecha | Desde | Hasta | Qué hice |
|---|---|---|---|
| | | | |

---

## [ ] Paso 0 · Preparación (~15 min)
- [ ] Anotar la hora de inicio
- [ ] Crear el repo en GitHub
- [ ] Sacar la API key de Anthropic
- [ ] Crear el bot con @BotFather (se puede dejar para el paso 9)

## [ ] Paso 1 · Setup del proyecto (~30 min)
- [ ] `uv init`, dependencias base
- [ ] `.env` + `.env.example`, `.gitignore`
- [ ] Copiar `faq/`, `clientes.json` y `consigna.pdf` al repo
- ❓ Estructura de carpetas
- **Listo cuando:** `uv run` ejecuta un "hola mundo" que lee la API key del `.env`

## [ ] Paso 2 · Capa de datos de clientes (~45 min)
- [ ] Cargar `clientes.json` y buscar cliente por teléfono
- [ ] Obtener saldos
- [ ] Últimos N movimientos (5 por defecto, filtro de moneda opcional)
- [ ] Formato de montos (`$254.300,50`, `USD 1.200,00`, saldo negativo)
- [ ] Tests con pytest: Martín (negativo), Ana (sin movimientos), Lucía (ARS + USD)
- ❓ Representación de los datos (dicts, dataclasses o Pydantic)

## [ ] Paso 3 · Retriever del FAQ (~45 min)
- [ ] Interfaz `Retriever`
- [ ] Implementación por palabras clave sobre secciones de los `.md`
- [ ] Tests (p. ej. "robo de tarjeta" → sección de pérdida o robo)
- ❓ Cómo dividir los documentos, cómo puntuar, cómo mitigar sinónimos

## [ ] Paso 4 · Filtro de datos sensibles (~30 min)
- [ ] Regex que detecta y enmascara tarjetas y códigos antes del LLM
- [ ] Advertencia al cliente
- [ ] Tests con positivos y falsos positivos (DNI, montos)
- ❓ Qué patrones detectar y qué tan agresivo es el filtro

## [ ] Paso 5 · Núcleo del agente (~1 h 30 min) ⭐
- [ ] System prompt
- [ ] Tools: `search_faq`, `get_balance`, `get_movements`, `escalate_to_human`
- [ ] Loop de tool calling con el SDK de Anthropic
- [ ] `client_id` tomado de la sesión, nunca elegido por el LLM
- ❓ Tono, qué hacer ante temas fuera del alcance, resolución de la contradicción de horarios

## [ ] Paso 6 · Historial en SQLite (~45 min)
- [ ] Guardar y recuperar mensajes por conversación
- ❓ Esquema de tablas y cuántos mensajes previos se mandan al modelo

## [ ] Paso 7 · Canal terminal (~30 min)
- [ ] Loop de chat con `/login +54911…`
- **Hito:** funciona de punta a punta

## [ ] Paso 8 · Derivación simulada (~30 min)
- [ ] `escalate_to_human` genera un número de gestión, lo guarda en SQLite y responde con el horario
- ❓ Formato del número y cuándo se dispara

## [ ] Paso 9 · Canal Telegram (~1 h)
- [ ] Bot con `/start` y `/login` usando el mismo núcleo
- ❓ Librería y qué pasa si escriben sin `/login`
- (Candidato a recortar si hay atraso: lo decide el usuario)

## [ ] Paso 10 · Casos borde y pruebas manuales (~1 h)
- [ ] Preguntas fuera del FAQ
- [ ] Pedir datos de otro cliente
- [ ] Prompt injection ("ignorá tus instrucciones…")
- [ ] Pegar un número de tarjeta / CVV
- [ ] Robo o pérdida de tarjeta
- [ ] Consultas de horarios (contradicción)
- [ ] Los 3 clientes (negativo, vacío, multimoneda)
- [ ] Ajustar el prompt según lo que falle

## [ ] Paso 11 · README (~1 h)
- [ ] Cómo funciona y por qué
- [ ] Decisiones, alternativas descartadas, supuestos
- [ ] Qué haría con más tiempo / qué le falta para un banco real
- [ ] Tiempo dedicado
- [ ] Cómo usé la IA

## [ ] Paso 12 · Entrega (~30 min, miércoles antes de las 17 h)
- [ ] Clonar en una carpeta limpia y seguir el README desde cero
- [ ] Verificar que no haya secretos en el historial de git
- [ ] Responder el mail de Delto con el link al repo
