# Tasks

## 1. Cálculo del resumen

- [x] 1.1 En `src/nimbo/clients.py`: `CurrencySummary`, `monthly_summary(client, year, month)` y `available_months(client)` (decisión 3). Verificar con `uv run ruff check .`
- [x] 1.2 Tests con valores exactos: Lucía en noviembre (ARS y USD por separado), Martín (diferencia positiva con saldo negativo), Ana (vacío), mes sin movimientos, cliente armado en el test con dos gastos de 0,005 (egresos $0,01), empate del mayor gasto por monto (gana el más reciente) y por monto y fecha (gana el primero del archivo), moneda solo con ingresos (sin mayor gasto), moneda en minúsculas en los datos, meses disponibles del más reciente al más viejo. Verificar con `uv run pytest` y comprobación por mutación del cálculo con dinero, borrando `__pycache__` antes de cada corrida: signo (ingresos y egresos invertidos, egresos sin valor absoluto, diferencia como suma, mayor gasto como el mayor positivo), moneda (todas las monedas juntas, comparación que distingue mayúsculas) y redondeo (redondear cada movimiento antes de sumar, `ROUND_DOWN`, pasar por `float`)
- [ ] 1.3 Revisión del usuario y commit

## 2. Tool, validación, prompt y métricas

- [ ] 2.1 En `src/nimbo/tools.py`: `GET_MONTHLY_SUMMARY_TOOL` (solo `month`, ofrecida solo con cliente), `_parse_month` (decisión 4), nombres de los meses, `MONTH_ERROR`, nota de mes vacío, etiquetas `ok` y `sin_resultados`, `get_monthly_summary` en `TOOL_NAMES`; `run_tool` recibe `today`. En `src/nimbo/agent.py`: `run_turn` pasa `assistant.today`. En `src/nimbo/prompt.py`: las reglas de la decisión 6. Verificar con `uv run ruff check .`
- [ ] 2.2 Tests: JSON exacto de Lucía y Martín en noviembre (textos formateados, nombre del mes, meses disponibles con código y nombre); `actual` y `anterior` con día fijo, incluido el 15/01/2027 que da `2026-12`; `actual` en diciembre da vacío y ofrece noviembre; Ana vacío; mes futuro vacío; meses inválidos (`2026-13`, `2026-1`, `11-2026`, `noviembre`, `２０２６-11`, `202611`, `True`, sin parámetro) dan error; sin cliente no se ofrece ni se ejecuta; etiquetas `ok`, `sin_resultados` y `error`; `TOOL_NAMES` incluye `get_monthly_summary`; con el `FakeLLM`, un resumen queda `con_datos` y uno vacío `sin_informacion`, con el evento `get_monthly_summary`; de punta a punta por `handle_message` con el `FakeLLM` y el día fijo 15/01/2027, el modelo pide `anterior` y el resultado que recibe es de diciembre de 2026 (falla si `run_turn` deja de pasarle `assistant.today` a `run_tool`); reglas del prompt presentes; los tests de tools ofrecidas y del esquema de parámetros actualizados. Verificar con `uv run pytest`
- [ ] 2.3 Revisión del usuario y commit

## 3. Pruebas manuales y cierre

- [ ] 3.1 Pruebas manuales con `uv run nimbo` y la API real: "resumen de noviembre" (Lucía, dos monedas), "resumen del mes" o "este mes" (vacío, ofrece noviembre), "el mes pasado", Martín (no llama "saldo" a la diferencia), Ana (sin movimientos), pedir "el total en pesos" de Lucía (no suma monedas). Anotar los resultados en esta tarea
- [ ] 3.2 Cierre: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` sin credenciales y `openspec validate add-monthly-summary --strict` en verde; `DECISIONES.md` (solo agregando: decisiones del explore, límites, resultado de la mutación); `PLAN.md` (feature 6); `CLAUDE.md` (estado actual)
- [ ] 3.3 Revisión del usuario y commit

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
