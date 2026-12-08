# Proposal

## Why

La consigna pide responder preguntas de clientes con la información de `faq/`. El agente (change `add-assistant-agent`) va a hacerlo a través de una tool `search_faq(query)`, y antes necesita un buscador testeado que, dada una pregunta, devuelva las secciones del FAQ que la tratan, sin inventar nada y sin depender del LLM.

## What Changes

- Leer los `.md` del FAQ desde la carpeta de datos configurable (`NIMBO_DATA_DIR`, subcarpeta `faq/`), una sola vez al crear el buscador, con un error claro si la carpeta no existe o no tiene ningún `.md`.
- Dividir cada documento en secciones por título: un documento sin subtítulos es una sola sección; una subsección lleva el título del documento delante ("Tarjetas > Pérdida o robo"). Las tablas se conservan tal cual.
- Buscar con la misma normalización para la pregunta y para las secciones: minúsculas, sin tildes, sin palabras vacías y con un recorte simple de sufijos.
- Puntuar cada sección por la cantidad de términos distintos de la pregunta que contiene, con peso doble si el término está en el título. Empates por orden de archivo y de posición.
- Devolver hasta 3 secciones por defecto (cantidad configurable, error si es menor que 1), solo las que tienen puntaje mayor que cero. Sin coincidencias, lista vacía.
- Cada resultado trae la fuente (archivo y título), el texto de la sección y su puntaje.
- Una interfaz intercambiable para el buscador, con un test de contrato que corre lo mismo contra la implementación por palabras clave y contra un falso mínimo (que también van a usar los tests del agente).
- Tests con preguntas parafraseadas sobre el FAQ real.

## Capabilities

### New Capabilities
- `faq-search`: búsqueda de las secciones del FAQ del banco que responden una pregunta en lenguaje natural.

### Modified Capabilities
<!-- Ninguna: client-accounts no cambia. -->

## Fuera de alcance

- La tool `search_faq`, su descripción para el LLM (vocabulario del banco, reintentar con otras palabras), el mensaje de "sin resultados" y la instrucción de responder solo si las secciones tratan lo que se preguntó (change `add-assistant-agent`).
- La resolución de la contradicción de horarios del 0800: este change solo garantiza que "Pérdida o robo" sea una sección propia con su título (la regla se aplica en `add-assistant-agent`).
- Diccionario manual de sinónimos (solo si los tests parafraseados muestran fallas que lo justifiquen) y búsqueda por embeddings o híbrida.
- Recargar el FAQ si cambian los archivos mientras corre el asistente.
- Títulos de nivel 3 o más (`###`): no se usan en el material y quedan dentro del texto de su sección.

## Impact

- Nuevo módulo `src/nimbo/faq.py` (interfaz y modelo del resultado, separados de la implementación por palabras clave).
- Tests nuevos: `tests/test_faq.py`, `tests/test_retriever_contract.py` y el falso en `tests/fakes.py`.
- Usa `nimbo.config.data_dir()` (ya existente). Sin dependencias nuevas: solo la biblioteca estándar (`dataclasses`, `re`, `unicodedata`, `typing`, `pathlib`).
