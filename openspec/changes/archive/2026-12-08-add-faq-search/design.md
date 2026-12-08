# Design

## Context

- El FAQ son 4 archivos cortos en `data/faq/`. Solo `tarjetas.md` tiene un subtítulo (`## Pérdida o robo`); los otros tres son un único bloque bajo su `#`. Cortando por títulos, el corpus entero son **5 secciones**.
- Decisiones previas que este diseño no reabre (ver `DECISIONES.md` 1.5 y 1.21): interfaz con `typing.Protocol` más un test de contrato; sinónimos con normalización en código más reformulación por el LLM; horario del 0800 resuelto por contexto en `add-assistant-agent`.
- `nimbo.config.data_dir()` ya resuelve la carpeta de datos y `NIMBO_DATA_DIR`. `clients.py` sentó el estilo: dataclasses `frozen`, funciones simples, `ValueError` claro ante parámetros inválidos.

## Goals / Non-Goals

**Goals:**
- Un buscador determinista, sin dependencias nuevas, que se pueda explicar línea por línea.
- Una interfaz que permita cambiar la implementación (embeddings, híbrida) sin tocar el agente, con un test de contrato que lo garantice.
- Tests parafraseados que muestren con honestidad dónde falla la búsqueda por palabras clave.

**Non-Goals:**
- Calidad de búsqueda a escala: el diseño está pensado para pocos documentos cortos.
- Presentación al LLM (formato de texto, mensaje de "sin resultados"): es de la capa de tools.

## Decisions

### 1. Cómo dividir los documentos
- **Elegida: A. Por título (`#` y `##`).** Un archivo sin `##` es una sola sección. La subsección lleva el título del padre: "Tarjetas > Pérdida o robo".
  - Pros: simple; "Pérdida o robo" queda como bloque propio con su título (lo que necesita la regla del 0800); cada sección conserva su contexto (la lista de seguridad no se separa de "nunca te va a pedir").
  - Contras: `atencion.md` mezcla horario, sucursales y reclamos en una sección; con este tamaño no molesta.
- B. Por párrafo con el título como prefijo. Pros: más preciso. Contras: rompe listas y tablas, pide más resultados para cubrir una respuesta y el LLM pierde contexto.
- C. Archivo entero. Pros: lo más simple. Contras: "Pérdida o robo" queda mezclado con la tabla de tarjetas.
- **Título con el padre** (elegido) vs solo "Pérdida o robo": con el padre, "tarjeta" del título cuenta para esa sección, que es lo que escribe quien perdió la tarjeta.
- **Tabla como markdown crudo** (elegido) vs convertirla en oraciones: el LLM lee tablas markdown sin problema y los términos para el puntaje son los mismos; convertirla es código extra sin ganancia.
- Detalles: el texto de la sección no incluye su línea de título (el título va aparte). Una sección sin texto (un `#` seguido directamente de un `##`) no se indexa. Un archivo sin línea `# ` usa el nombre del archivo sin extensión como título (supuesto: no pasa en el material; `test_data_files.py` ya controla los títulos). Los `###` y más quedan dentro del texto.

### 2. Normalización
Se aplica **la misma función** a la pregunta y a cada sección (título y texto), en este orden:
1. Minúsculas y sin tildes: `unicodedata.normalize("NFD")` y se descartan las marcas combinantes. Efecto conocido: la `ñ` queda `n` ("año" → "ano"); en este FAQ no hay palabras con `ñ` que importen.
2. Tokens: secuencias de letras y dígitos (`re.findall`). Los dígitos se conservan, así "0800-555-6462" da `0800`, `555` y `6462`.
3. Palabras vacías: se descartan con una lista corta y genérica escrita en el código (artículos, preposiciones, pronombres y conjunciones frecuentes, y formas comunes de ser, estar, tener, hacer, poder y querer). **La lista no se arma para que pase un caso puntual.**
4. Recorte de sufijos: reglas generales del español (plurales y terminaciones verbales y nominales frecuentes), de la más larga a la más corta, y solo si la raíz que queda tiene un largo mínimo. **La lista exacta la definen los tests** (pares como robaron/robo, perdí/pérdida, bloqueo/bloqueala), pero cada regla tiene que ser general, nunca escrita para una palabra.

- Se indexa **una sola vez**, al crear el buscador: cada sección guarda sus conjuntos de términos normalizados del título y del texto. Pros: buscar no relee archivos ni renormaliza el FAQ. Contra: si cambia un `.md`, hay que recrear el buscador (fuera de alcance).
- Alternativas descartadas: un stemmer de librería (por ejemplo, Snowball con `nltk`): más preciso pero agrega una dependencia y una caja negra difícil de defender en la charla; y no recortar sufijos: rompe robaron/robo y perdí/pérdida.

### 3. Puntaje
- **Elegida: P2. Términos distintos de la pregunta presentes en la sección,** con **peso 2 si el término está en el título** y 1 si está solo en el texto.
  - Pros: no la sesga la repetición; con secciones cortas, "cuántas palabras de la pregunta están acá" es la señal que importa; fácil de explicar.
  - Contras: todos los términos pesan igual ("banco" vale lo mismo que "robo"); depende de la lista de palabras vacías.
- P1. Conteo de apariciones con peso al título. Pros: lo más simple. Contras: premia la repetición.
- P3. BM25. Pros: estándar; el IDF baja el peso de palabras comunes sin lista manual. Contras: con 5 secciones el IDF es muy grueso, hay más fórmula que defender y la librería agrega una dependencia. **Queda como mejora natural:** otra implementación del mismo `Protocol`.
- **Empates:** el orden de los archivos (por nombre, para que no dependa del sistema operativo) y la posición de la sección en el archivo. Se implementa con un ordenamiento estable sobre las secciones ya indexadas en ese orden, igual que los movimientos en `clients.py`.

### 4. Cantidad de resultados y umbral
- **Elegida: `search(query, limit=3)`, solo secciones con puntaje > 0,** y `ValueError` si `limit < 1`. Sin máximo: con 5 secciones, pedir más simplemente devuelve todas las que coinciden.
  - Pros: cubre el caso del 0800 (atención y pérdida o robo) con margen; el LLM descarta lo irrelevante; son pocos tokens.
  - Contras: a veces entra una sección poco relevante.
- Top 1: rompe el 0800 y las preguntas que tocan dos temas. Top 2: poco margen.
- Umbral relativo (≥ 50 % del mejor): corta ruido pero es otra regla que explicar; se adopta solo si los tests muestran mucho ruido. Umbral absoluto (≥ 2 términos): rompe preguntas de una palabra ("¿horarios?").

### 5. Sin resultados
- **Elegida: lista vacía.** El mensaje para el LLM vive en la capa de tools (`add-assistant-agent`). Pros: el buscador queda puro y testeable, igual que el `ValueError` de movimientos. Contra: hay que acordarse de definir el mensaje en el otro change (anotado como pendiente).
- Alternativas descartadas: devolver un texto de "no encontré" (mezcla presentación con búsqueda) y lanzar una excepción (no encontrar nada es un resultado normal).
- Una pregunta vacía o hecha solo de palabras vacías también da lista vacía.

### 6. Interfaz y modelo del resultado
- `Retriever` es un `typing.Protocol` con un único método `search(query: str, limit: int = 3) -> list[FaqSection]`.
- `FaqSection` es una dataclass `frozen` con `source` (nombre del archivo, por ejemplo `tarjetas.md`), `title`, `text` (markdown crudo) y `score`.
- Al cargar todavía no hay puntaje: el índice usa un tipo interno privado, `_IndexedSection` (`frozen`, con `source`, `title`, `text` y los términos del título y del texto calculados una vez), que se convierte en `FaqSection` con su puntaje al buscar. Así `FaqSection` es siempre un resultado y nunca lleva un puntaje "de relleno". Alternativas descartadas: un `score = 0` por defecto (no distingue "sin puntuar" de "no coincide"), `score: int | None` (obliga a contemplar `None`) y sacar el puntaje de `FaqSection` (cambiaba la spec).
- **El `score` queda en el modelo para tests y depuración, pero no se le muestra al LLM** (un número suelto puede llevarlo a decir "estoy 60 % seguro"); lo decide la tool en el otro change.
- La implementación es una clase, `KeywordRetriever(faq_dir: Path | None = None)`, porque guarda el índice armado al crearla; sin argumento usa `data_dir() / "faq"`. La interfaz y el modelo van separados de la implementación dentro de `src/nimbo/faq.py`.

### 7. Lectura de archivos y errores
- Los `.md` se leen con **`encoding="utf-8"` explícito**: en Windows el encoding por defecto puede no ser UTF-8 y rompería las tildes.
- En concreto se usa **`"utf-8-sig"`**, que es UTF-8 y además descarta un BOM inicial: PowerShell 5.1 y algunos editores de Windows lo agregan, y sin esto `"\ufeff# Título"` no se reconoce como título. Los finales de línea `\r\n` se leen igual que `\n`.
- Si la carpeta no existe o no tiene ningún `.md`, crear el buscador lanza **`FileNotFoundError` con la ruta en el mensaje**.
  - Pros: es la excepción estándar de "no está el archivo"; un solo tipo para los dos casos.
  - Alternativa: `ValueError` para la carpeta vacía. Contra: separa en dos tipos algo que para quien lo usa es lo mismo (no hay FAQ que leer).
  - Por qué fallar al crear y no devolver siempre vacío: un FAQ que no se cargó haría que el asistente responda "no tengo esa información" a todo, sin que nadie se entere.

### 8. Test de contrato y falso
- `tests/test_retriever_contract.py` corre los mismos tests contra cada implementación, parametrizado con un caso por implementación: el `KeywordRetriever` sobre un FAQ armado en `tmp_path` y un falso mínimo.
- Contrato: `limit < 1` da `ValueError`; nunca devuelve más de `limit`; todos los resultados son `FaqSection` con puntaje > 0; vienen ordenados de mayor a menor puntaje; una pregunta sin coincidencias y una pregunta vacía dan lista vacía; una pregunta que coincide devuelve al menos un resultado.
- **Dónde vive el falso:**
  - **Elegida: `tests/fakes.py`** (por ejemplo, `FakeRetriever(sections)`, que devuelve las secciones cuyo título o texto contienen alguna palabra de la pregunta). Pros: no se envía código de prueba en el paquete; los tests del agente lo importan igual que el contrato. Contra: depende de que pytest agregue `tests/` al `sys.path` (lo hace con el modo de import por defecto, porque `tests/` no es un paquete).
  - Alternativa: dentro de `src/nimbo/faq.py`. Pro: importable desde cualquier lado. Contra: código de prueba en producción.
  - Alternativa: una fixture en `conftest.py`. Contra: una fixture no se importa como clase, y los tests del agente pueden necesitar armarlo con secciones propias.

### 9. Tests parafraseados
- Lista de preguntas sobre el FAQ real con la sección esperada. Se exige **"primero"** cuando hay una sección obvia y **"dentro de los 2 primeros"** en los casos ambiguos (horario del 0800, reclamo, "mandé plata y no llegó").
- **Ningún `xfail` por adelantado:** se escriben las expectativas, se corren y se marca `pytest.mark.xfail(strict=True, reason=...)` solo lo que falle de verdad y no se pueda arreglar con una regla general. `strict=True` hace que el test avise si un día empieza a pasar. Esos `xfail` son la evidencia para decidir si hace falta el diccionario de sinónimos.

## Risks / Trade-offs

- [El recorte de sufijos une palabras distintas: "llegó" (transferencias) con "llega" (tarjetas), o "pido" con "pedí" de atención] → los tests parafraseados incluyen esos casos; si una regla general causa un falso positivo grave, se ajusta la regla, no se agrega una excepción para una palabra.
- [Sinónimos sin términos en común ("CVV" vs "código de seguridad", "afanaron" vs "robo")] → no los resuelve este change; quedan como `xfail` si fallan, y los mitiga la reformulación del LLM (`add-assistant-agent`).
- [Con top 3 y umbral > 0 entra ruido] → el LLM filtra; si los tests muestran mucho ruido, se evalúa el umbral relativo.
- [Términos frecuentes como "banco", "nimbo", "cuenta" pesan lo mismo que los específicos] → asumido con P2; BM25 lo resolvería como otra implementación.
- [El falso de `tests/fakes.py` depende de cómo pytest arma el `sys.path`] → si falla, se agrega `pythonpath = ["tests"]` a la configuración de pytest.

## Open Questions

- La lista exacta de sufijos y el largo mínimo de la raíz: los definen los tests del grupo de normalización y los parafraseados, con reglas generales.
