# Proposal

## Why

Un cliente que quiere saber cuánto entró y cuánto gastó en el mes hoy tiene que pedir los movimientos y sumarlos él, o confiar en que el modelo sume bien, que es justo lo que el proyecto no permite con dinero. Es la feature 6 del cambio de alcance (`DECISIONES.md` 1.11; la 5 salió del alcance, 1.30).

## What Changes

- Tool nueva `get_monthly_summary(month)`, solo con cliente identificado. `month` acepta `actual`, `anterior` o `AAAA-MM`; los relativos los resuelve el código con la fecha del sistema.
- Por cada moneda, nunca mezcladas: ingresos, egresos (en valor absoluto), diferencia del mes (con signo), cantidad de movimientos y mayor gasto. Lo calcula el código con `Decimal`; los montos llegan al modelo ya formateados.
- La respuesta trae siempre el mes resumido y los meses con movimientos (código `AAAA-MM` y nombre, por ejemplo "noviembre de 2026"). Un mes sin movimientos, un mes futuro o un cliente sin movimientos dan una respuesta vacía con esos meses, no un error.
- `month` se valida en código; uno inválido da un error claro y no se calcula nada.
- Prompt: reglas para usar la tool, decir de qué mes es el resumen, no llamar "saldo" a la diferencia del mes y no sumar monedas.
- Métricas: la tool entra en la lista de tools conocidas; un resumen da `con_datos` y uno vacío `sin_informacion`.

## Capabilities

### New Capabilities
- `monthly-summary`: resumen de un mes del cliente identificado, calculado en código y por moneda.

### Modified Capabilities
- `assistant-agent`: la lista de tools ofrecidas con cliente identificado y el esquema de parámetros suman `get_monthly_summary`.

## Fuera de alcance

- Categorías de gasto: las descripciones son texto libre y cualquier agrupación sería inventada.
- Totales entre monedas, cotizaciones, promedios y comparaciones con otros meses.
- Meses relativos más allá de `anterior` ("hace dos meses"): el modelo usa `AAAA-MM` o los meses disponibles.
- Alinear `get_movements` (lista vacía da `ok`, límite b de la 1.29): queda para "con más tiempo".

## Impact

- Código: `clients.py` (cálculo, función pura), `tools.py` (tool, validación del mes, etiquetas, `TOOL_NAMES`; `run_tool` recibe la fecha), `agent.py` (pasa `Assistant.today` a `run_tool`), `prompt.py` (reglas).
- Base y dependencias: sin cambios.
