# Design

## Context

- Ver `proposal.md`. Decidido antes del explore, sin reabrir: los totales los calcula el código con `Decimal`, nunca el modelo; solo con cliente identificado; es una tool más. Las decisiones del explore las tomó el usuario el 9/12 (se registran en `DECISIONES.md` en el cierre).
- `clients.py` ya tiene `Movement.amount` como `Decimal` exacto y `format_amount`, que redondea *half up* recién al mostrar. Todos los movimientos de prueba son de noviembre de 2026; hoy es diciembre.
- El prompt es una constante y no trae la fecha. `Assistant.today` ya existe (métricas), pero `run_tool` no la recibe.
- `classify_turn` no mira nombres de tool, solo etiquetas: `ok` da `con_datos` y `sin_resultados` da `sin_informacion`. La tool nueva queda bien clasificada con solo fijar sus etiquetas; se agregan tests igual. `TOOL_NAMES` sí hay que actualizarlo, o las métricas la registran como `desconocida`.

## Goals / Non-Goals

**Goals:**
- Que el modelo nunca sume ni reste dinero ni calcule fechas: todo llega armado.
- Cálculo testeable con valores exactos y mutación sobre signo, moneda y redondeo.

**Non-Goals:**
- Categorías, totales entre monedas, comparaciones entre meses.

## Decisions

### 1. Cómo se indica el mes (decisión del usuario: relativos resueltos en código)
- `month` acepta `actual`, `anterior` o `AAAA-MM`. `run_tool` recibe `today` (un callable, por defecto `datetime.date.today`, como `Assistant.today`) y `run_turn` le pasa `assistant.today`; solo esta tool lo llama.
- **Elegida.** Pros: el modelo solo traduce "este mes" y "el mes pasado"; el borde de enero lo resuelve el código y se testea con un día fijo; el prompt sigue siendo una constante. Contras: un parámetro más rico y `run_tool` con un argumento más.
- Alternativas: `AAAA-MM` obligatorio con la fecha en el prompt (el modelo hace la cuenta y puede errar en enero; el prompt deja de ser constante); `month` opcional que toma el último mes con movimientos ("este mes" daría noviembre sin aviso).

### 2. Qué devuelve (decisiones del usuario)
- `{"month": {"code", "name"}, "currencies": [...], "available_months": [{"code", "name"}, ...]}`; sin movimientos, `currencies` vacío y una nota fija.
- Por moneda, en orden alfabético del código: `income`, `expenses` (valor absoluto), `net` (con signo), `movements` (entero) y `largest_expense` (`date`, `description`, `amount` en valor absoluto, como los egresos) o `null`.
- El nombre del mes ("noviembre de 2026") lo arma el código con una tabla fija de meses en español.
- Solo textos ya formateados: no hay números de dinero que el modelo pueda sumar. No trae el saldo de la cuenta (para eso está `get_balance`).

### 3. Cálculo (decisiones del usuario)
- `monthly_summary(client, year, month) -> list[CurrencySummary]` y `available_months(client) -> list[tuple[int, int]]` en `clients.py`, funciones puras sobre `client.movements`.
- Monedas comparadas en mayúsculas (como `get_movements`). Suma exacta de `Decimal`; el redondeo ocurre una sola vez, en `format_amount`.
- Mayor gasto: el monto más negativo; en un empate, la fecha más reciente; con la misma fecha, el primero en el archivo. Ninguno si la moneda no tuvo gastos.
- Alternativa descartada: calcular en `tools.py` (mezcla el dinero con el JSON y lo hace más difícil de testear).

### 4. Validación del mes (decisión del usuario)
- `_parse_month(value, today) -> tuple[int, int] | None` en `tools.py`, como `_parse_limit`: texto; `actual` o `anterior` sin distinguir mayúsculas; o `AAAA-MM` exacto con dígitos ASCII y mes 01 a 12. Cualquier otra cosa da `MONTH_ERROR`. El esquema de la tool lleva un `pattern` como pista, pero se valida en código.
- Un mes futuro o muy viejo es válido y da vacío.

### 5. Mes o cliente sin movimientos (decisión del usuario)
- Etiqueta `sin_resultados`, con los meses disponibles. `get_movements` queda como está (lista vacía da `ok`): alinearlo toca una feature archivada y queda para "con más tiempo" (límite b de la 1.29). La inconsistencia se documenta.

### 6. Prompt (decisión del usuario)
- En "Cuentas del cliente": usar la tool y copiar las cifras sin sumar movimientos; decir de qué mes es; "diferencia del mes", nunca "saldo"; no sumar monedas; ofrecer los meses disponibles si está vacío; "este mes" es `actual` y "el mes pasado" es `anterior`.

## Risks / Trade-offs

- [El modelo igual dice "saldo del mes" o suma monedas] → Regla del prompt; el dato correcto ya viene armado.
- [Los nombres de los meses dependen de una tabla propia] → Fija y testeada; no depende del locale del sistema.
- [Inconsistencia con `get_movements` vacío] → Documentada; con más tiempo.
