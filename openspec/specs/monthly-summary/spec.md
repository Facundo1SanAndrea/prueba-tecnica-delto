# monthly-summary Specification

## Purpose

Resumen de un mes de las cuentas del cliente identificado, calculado por el sistema y por moneda, para que el modelo nunca sume dinero.

## Requirements

### Requirement: Resumen por moneda
Con un cliente identificado, `get_monthly_summary(month)` SHALL devolver, por cada moneda con movimientos en el mes y sin mezclarlas: ingresos, egresos en valor absoluto, diferencia del mes (ingresos menos egresos, con signo), cantidad de movimientos y mayor gasto. Los calcula el sistema sumando los montos exactos; los montos llegan formateados como en `client-accounts`.

#### Scenario: Lucía en noviembre
- **WHEN** Lucía pide el resumen de `2026-11`
- **THEN** en ARS: ingresos $120.000,00, egresos $45.200,00, diferencia $74.800,00 y 2 movimientos; en USD: ingresos USD 0,00, egresos USD 35,90, diferencia -USD 35,90 y 1 movimiento

#### Scenario: Diferencia positiva con saldo negativo
- **WHEN** Martín, con saldo -$18.500,00, pide el resumen de `2026-11`
- **THEN** la diferencia del mes es $818.000,00 y el resultado no trae el saldo de la cuenta

### Requirement: Mayor gasto
El mayor gasto de cada moneda SHALL ser el movimiento negativo de mayor valor absoluto del mes, con su fecha, descripción y monto. En un empate gana el más reciente y, con la misma fecha, el que aparece primero en los datos. Si en el mes no hubo gastos en esa moneda, no hay mayor gasto.

#### Scenario: Moneda solo con ingresos
- **WHEN** en un mes una moneda tiene solo movimientos positivos
- **THEN** esa moneda no trae mayor gasto

### Requirement: Redondeo único
Los totales SHALL sumarse con los montos exactos y redondearse una sola vez, al formatearlos.

#### Scenario: Centavos que se juntan
- **WHEN** un cliente tiene en el mes dos gastos de 0,005
- **THEN** los egresos son $0,01, no $0,02

### Requirement: Mes pedido
`month` SHALL aceptar `actual` (el mes de la fecha del sistema), `anterior` (el mes previo) o `AAAA-MM`, sin distinguir mayúsculas en los relativos. El sistema resuelve los relativos con su fecha; el modelo no calcula fechas. La respuesta SHALL traer siempre el mes resumido y los meses con movimientos del cliente, cada uno con su código `AAAA-MM` y su nombre ("noviembre de 2026"), del más reciente al más viejo.

#### Scenario: El mes pasado en enero
- **WHEN** la fecha del sistema es 15/01/2027 y el modelo pide `anterior`
- **THEN** el resumen es de `2026-12`, "diciembre de 2026"

#### Scenario: Este mes sin movimientos
- **WHEN** la fecha del sistema es 09/12/2026 y Lucía pide `actual`
- **THEN** la respuesta dice que no hay movimientos en diciembre de 2026 y ofrece `2026-11`, "noviembre de 2026"

### Requirement: Sin movimientos no es un error
Un mes sin movimientos, un mes futuro o un cliente sin movimientos SHALL dar una respuesta vacía con el mes pedido y los meses disponibles, no un error.

#### Scenario: Ana
- **WHEN** Ana, que no tiene movimientos, pide cualquier mes
- **THEN** la respuesta no trae monedas y la lista de meses disponibles está vacía

### Requirement: Validación del mes
Un `month` que no sea `actual`, `anterior` ni `AAAA-MM` con dígitos ASCII y mes del 01 al 12 SHALL dar un resultado de error claro, sin calcular nada. Falta el parámetro: error.

#### Scenario: Meses inválidos
- **WHEN** el modelo pide `2026-13`, `2026-1`, `noviembre`, `２０２６-11` o el número 202611
- **THEN** cada llamada da error y no devuelve montos

### Requirement: Reglas del prompt para el resumen
El prompt SHALL indicar: usar `get_monthly_summary` para un resumen del mes y copiar sus cifras sin sumar movimientos; decir de qué mes es el resumen; llamar "diferencia del mes" a la diferencia y nunca "saldo"; no sumar monedas distintas; si el mes no tiene movimientos, ofrecer los meses disponibles.

#### Scenario: Reglas presentes
- **WHEN** se arma el prompt del sistema
- **THEN** contiene cada una de esas reglas

### Requirement: Métricas del resumen
`get_monthly_summary` SHALL registrarse en las métricas con su nombre (no como tool desconocida), con etiqueta `ok` si hubo movimientos, `sin_resultados` si no y `error` con un mes inválido; el turno queda `con_datos` o `sin_informacion`.

#### Scenario: Resumen vacío
- **WHEN** Lucía pide `actual` en diciembre y el modelo responde
- **THEN** el turno queda `sin_informacion` con el evento `get_monthly_summary`, `sin_resultados`
