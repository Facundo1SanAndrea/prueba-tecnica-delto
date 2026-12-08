# Tasks

## 1. Normalización de texto

- [x] 1.1 En `src/nimbo/faq.py`, implementar la normalización compartida por la pregunta y las secciones: minúsculas, sin tildes (`unicodedata` NFD), tokens de letras y dígitos, lista corta y genérica de palabras vacías, y recorte de sufijos con reglas generales y largo mínimo de raíz; verificar con `uv run ruff check .`
- [x] 1.2 Tests en `tests/test_faq.py`: mayúsculas y tildes no importan ("Pérdida" y "perdi" dan el mismo término); "0800-555-6462" conserva `0800`; una frase hecha solo de palabras vacías da cero términos; pares que deben coincidir (robaron/robo, perdí/pérdida, bloqueo/bloqueala, transferir/transferencias) y una palabra corta que no se recorta. Verificar con `uv run pytest` y con comprobación por mutación (sin quitar tildes, sin palabras vacías, sin recorte de sufijos), borrando `__pycache__` antes de cada corrida
- [x] 1.3 Revisión del usuario y commit

## 2. Carga y división del FAQ

- [x] 2.1 Implementar la dataclass `frozen` privada `_IndexedSection(source, title, text, title_terms, text_terms)` (sin puntaje), la función que arma las secciones indexadas con `terms()` sobre el título y sobre el texto por separado, y la lectura de `data_dir() / "faq"` (o la carpeta recibida) con `encoding="utf-8"`, archivos en orden por nombre, corte por `#` y `##`, título con el padre para las subsecciones, tablas crudas, sin secciones vacías, y `FileNotFoundError` con la ruta si la carpeta no existe o no tiene `.md`; verificar con `uv run ruff check .`
- [x] 2.2 Tests: el FAQ real da 5 secciones con sus títulos ("Atención al cliente", "Seguridad", "Tarjetas", "Tarjetas > Pérdida o robo", "Transferencias"); la sección "Tarjetas" contiene la tabla en markdown y no el texto de pérdida o robo; un `.md` con tildes armado en `tmp_path` se lee bien; `NIMBO_DATA_DIR` apuntando a `tmp_path` usa ese FAQ; carpeta inexistente y carpeta vacía (o solo con archivos que no son `.md`) dan `FileNotFoundError` con la ruta; un `.md` con `#` seguido directamente de `##` no da una sección vacía y la subsección lleva igual el título del padre; un `horarios.md` sin línea `# ` da una sección titulada "horarios". Verificar con `uv run pytest` y comprobación por mutación (sin título del padre, sin cortar en `##`, indexar secciones vacías, título vacío o con extensión para el archivo sin `# `)
- [x] 2.3 Revisión del usuario y commit

## 3. Búsqueda por palabras clave

- [x] 3.1 Implementar la dataclass `frozen` `FaqSection(source, title, text, score)`, que se arma desde una `_IndexedSection` con su puntaje al buscar, el `Protocol` `Retriever` y `KeywordRetriever` que indexa una sola vez al crearse y busca con `search(query, limit=3)`: términos distintos, título ×2, solo puntaje > 0, orden estable por puntaje (empates por archivo y posición), `ValueError` si `limit < 1`; verificar con `uv run ruff check .`
- [x] 3.2 Tests sobre un FAQ armado en `tmp_path`: el título pesa doble; un término repetido cuenta una vez (dos términos distintos le ganan a uno repetido); empate por orden de archivo y de posición; `limit` por defecto 3 y `limit=1`; `limit=0` y `limit=-1` dan `ValueError`; pregunta sin coincidencias, vacía o solo con palabras vacías dan `[]`; la normalización se aplica igual a la pregunta y a las secciones ("perdi" encuentra la sección "Pérdida o robo"). Verificar con `uv run pytest` y comprobación por mutación (sin peso de título, contar repeticiones, desempate distinto, cortar antes de ordenar)
- [ ] 3.3 Revisión del usuario y commit

## 4. Contrato del Retriever y falso

- [x] 4.1 Crear `tests/fakes.py` con un `FakeRetriever` mínimo que cumple el `Protocol` y `tests/test_retriever_contract.py` parametrizado contra `KeywordRetriever` y `FakeRetriever`: `ValueError` con `limit < 1`, nunca más de `limit`, resultados `FaqSection` con puntaje > 0 y en orden descendente, `[]` sin coincidencias y con pregunta vacía, al menos un resultado con una pregunta que coincide. Verificar con `uv run pytest` y rompiendo a propósito el falso (por ejemplo, ignorar `limit`) para ver que el contrato falla
- [ ] 4.2 Revisión del usuario y commit

## 5. Preguntas parafraseadas sobre el FAQ real

- [ ] 5.1 Escribir en `tests/test_faq.py` la tabla de preguntas parafraseadas con su sección esperada: "primero" para "me robaron la tarjeta", "perdí mi tarjeta, ¿qué hago?", "¿cómo bloqueo la tarjeta?", "¿cuánto sale el mantenimiento de la Oro?", "¿cuál es el límite de la clásica?", "¿cuánto puedo transferir por día?", "¿horario de las sucursales?", "me pidieron la clave por WhatsApp", "¿me pueden pedir el CVV?"; "dentro de los 2 primeros" para "¿a qué hora atiende el 0800?" (atención y pérdida o robo), "quiero hacer un reclamo" y "mandé plata y no llegó"; y `[]` para "¿qué tasa tiene el plazo fijo?", "¿cómo pido un préstamo?" y "hola". Sin ningún `xfail` por adelantado
- [ ] 5.2 Correr los tests y mostrarle al usuario qué falla y por qué. Con su OK, ajustar las reglas generales de normalización o marcar `pytest.mark.xfail(strict=True, reason=...)` solo lo que falle de verdad; verificar con `uv run pytest` que no quedan fallas sin explicar
- [ ] 5.3 Revisión del usuario y commit

## 6. Cierre

- [ ] 6.1 Correr `uv run ruff format --check .`, `uv run ruff check .` y `uv run pytest` en verde
- [ ] 6.2 Actualizar `PLAN.md` (Paso 3) y `DECISIONES.md` (solo agregando) con las decisiones de este change; verificar que coincidan con `design.md`

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
