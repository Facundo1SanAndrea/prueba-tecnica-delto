# faq-search Specification

## Purpose

Encuentra las secciones del FAQ de Banco Nimbo que responden una pregunta en lenguaje natural, para que el asistente conteste solo con información del banco.

## Requirements

### Requirement: Carga del FAQ
El sistema SHALL leer todos los archivos `.md` de la carpeta `faq/` dentro de la carpeta de datos configurada, como texto UTF-8, una sola vez al crear el buscador. Si la carpeta no existe o no tiene ningún `.md`, SHALL fallar al crearlo con un error que indique la carpeta.

#### Scenario: FAQ del material
- **WHEN** se crea el buscador con la carpeta de datos por defecto
- **THEN** quedan disponibles las secciones de `atencion.md`, `seguridad.md`, `tarjetas.md` y `transferencias.md`

#### Scenario: Carpeta de datos alternativa
- **WHEN** `NIMBO_DATA_DIR` apunta a otra carpeta con su propio `faq/`
- **THEN** se buscan las secciones de esa carpeta

#### Scenario: Carpeta del FAQ inexistente
- **WHEN** se crea el buscador y la carpeta `faq/` no existe
- **THEN** se produce un error que nombra la carpeta

#### Scenario: Carpeta del FAQ sin documentos
- **WHEN** se crea el buscador y la carpeta `faq/` existe pero no tiene ningún `.md`
- **THEN** se produce un error que nombra la carpeta

### Requirement: Secciones por título
El sistema SHALL dividir cada documento en secciones según sus títulos de nivel 1 y 2. Un documento sin subtítulos SHALL ser una sola sección; una subsección SHALL llevar como título el del documento y el suyo ("Tarjetas > Pérdida o robo"). Las tablas y listas SHALL conservarse sin cambios dentro de su sección.

#### Scenario: Documento sin subtítulos
- **WHEN** se divide `atencion.md`
- **THEN** se obtiene una sola sección titulada "Atención al cliente" con el horario, el teléfono, las sucursales y los reclamos

#### Scenario: Documento con subtítulo
- **WHEN** se divide `tarjetas.md`
- **THEN** se obtienen dos secciones: "Tarjetas" (con la tabla de tarjetas en markdown) y "Tarjetas > Pérdida o robo" (con el bloqueo y el horario del 0800 para ese caso)

#### Scenario: Título sin texto
- **WHEN** un documento tiene un título seguido directamente de un subtítulo, sin texto entre los dos
- **THEN** no se obtiene una sección vacía para ese título, y la subsección igual lleva el título del documento delante

#### Scenario: Documento sin título principal
- **WHEN** un archivo `horarios.md` no tiene una línea de título de nivel 1
- **THEN** su sección se titula con el nombre del archivo sin la extensión ("horarios")

### Requirement: Normalización de la pregunta y de las secciones
El sistema SHALL comparar la pregunta y las secciones con la misma normalización: sin distinguir mayúsculas ni tildes, ignorando palabras vacías (artículos, preposiciones y verbos muy comunes) y tolerando variaciones de una misma palabra mediante un recorte simple de sufijos.

#### Scenario: Mayúsculas, tildes y variación de la palabra
- **WHEN** se busca "perdi la tarjeta" y una sección se titula "Pérdida o robo"
- **THEN** esa sección coincide

#### Scenario: Solo palabras vacías
- **WHEN** se busca "¿qué es lo que tengo que hacer?"
- **THEN** no se obtiene ninguna sección

### Requirement: Puntaje y orden de los resultados
El sistema SHALL puntuar cada sección por la cantidad de términos distintos de la pregunta que contiene, contando doble un término presente en el título, y SHALL devolver las secciones de mayor a menor puntaje. Un término repetido en la sección SHALL contar una sola vez. Ante un empate SHALL respetar el orden de los archivos y la posición en el archivo.

#### Scenario: El título pesa doble
- **WHEN** un término de la pregunta está en el título de una sección y solo en el texto de otra
- **THEN** la sección con el término en el título queda primero

#### Scenario: La repetición no suma
- **WHEN** una sección repite varias veces un término de la pregunta y otra contiene dos términos distintos de la pregunta
- **THEN** la sección con dos términos distintos queda primero

#### Scenario: Empate
- **WHEN** dos secciones tienen el mismo puntaje
- **THEN** queda primero la del archivo que va antes y, en el mismo archivo, la que aparece antes

### Requirement: Cantidad de resultados
El sistema SHALL devolver como máximo 3 secciones por defecto, o la cantidad pedida, y solo secciones con puntaje mayor que cero. Una cantidad menor que 1 SHALL producir un error que indique el valor válido.

#### Scenario: Cantidad por defecto
- **WHEN** se busca una pregunta que coincide con más de 3 secciones sin indicar cantidad
- **THEN** se obtienen 3 secciones

#### Scenario: Cantidad fuera de rango
- **WHEN** se piden 0 resultados
- **THEN** se produce un error que indica que la cantidad debe ser al menos 1

### Requirement: Sin resultados
El sistema SHALL devolver una lista vacía, sin error, cuando ninguna sección coincide con la pregunta, incluida una pregunta vacía.

#### Scenario: Tema que no está en el FAQ
- **WHEN** se busca "¿qué tasa tiene el plazo fijo?"
- **THEN** se obtiene una lista vacía

#### Scenario: Pregunta vacía
- **WHEN** se busca un texto vacío
- **THEN** se obtiene una lista vacía

### Requirement: Fuente de cada resultado
Cada resultado SHALL incluir el nombre del archivo de origen, el título de la sección, su texto y su puntaje.

#### Scenario: Resultado de pérdida o robo
- **WHEN** se busca "me robaron la tarjeta"
- **THEN** el primer resultado viene de `tarjetas.md`, se titula "Tarjetas > Pérdida o robo" y su texto incluye el horario de 8 a 20 hs

### Requirement: Preguntas parafraseadas del material
El sistema SHALL encontrar la sección correcta para preguntas formuladas con palabras distintas a las del FAQ cuando comparten términos con ella después de normalizar.

#### Scenario: Horario del 0800
- **WHEN** se busca "¿a qué hora atiende el 0800?"
- **THEN** las secciones "Atención al cliente" y "Tarjetas > Pérdida o robo" están entre los 2 primeros resultados

#### Scenario: Pregunta por seguridad
- **WHEN** se busca "me pidieron la clave por WhatsApp"
- **THEN** el primer resultado es la sección "Seguridad"
