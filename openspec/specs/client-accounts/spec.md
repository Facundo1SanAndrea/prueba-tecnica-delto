# client-accounts Specification

## Purpose

Da acceso de solo lectura a los datos de los clientes de Banco Nimbo: identificarlos por teléfono, consultar sus saldos y sus movimientos recientes, y mostrar los montos con formato argentino.

## Requirements

### Requirement: Carga de clientes
El sistema SHALL cargar los clientes desde `clientes.json` en la carpeta de datos configurada, con los montos como decimales exactos (sin pasar por punto flotante) y las fechas como fechas.

#### Scenario: Carga de los datos del material
- **WHEN** se cargan los clientes de la carpeta de datos por defecto
- **THEN** se obtienen 3 clientes: c-001, c-002 y c-003
- **AND** el saldo ARS de c-001 es exactamente 254300.50

#### Scenario: Carpeta de datos alternativa
- **WHEN** `NIMBO_DATA_DIR` apunta a otra carpeta con su propio `clientes.json`
- **THEN** se cargan los clientes de esa carpeta

### Requirement: Identificación por teléfono
El sistema SHALL encontrar a un cliente por su teléfono, ignorando espacios, guiones y paréntesis, y comparando el resto en forma exacta.

#### Scenario: Teléfono exacto
- **WHEN** se busca `+5491155550001`
- **THEN** se obtiene la clienta c-001 (Lucía Ferreyra)

#### Scenario: Teléfono con espacios, guiones y paréntesis
- **WHEN** se busca `+54 9 (11) 5555-0001`
- **THEN** se obtiene la clienta c-001

#### Scenario: Teléfono inexistente
- **WHEN** se busca un teléfono que no pertenece a ningún cliente
- **THEN** no se obtiene ningún cliente, sin error

#### Scenario: Teléfono sin el prefijo internacional
- **WHEN** se busca `5491155550001` (sin `+`)
- **THEN** no se obtiene ningún cliente, porque solo se normalizan espacios, guiones y paréntesis

### Requirement: Saldos por cuenta
El sistema SHALL informar el saldo de cada cuenta del cliente por separado, con su moneda y una etiqueta legible del tipo de cuenta, sin sumar saldos de monedas distintas.

#### Scenario: Cliente con cuentas en ARS y USD
- **WHEN** se consultan los saldos de c-001 (Lucía Ferreyra)
- **THEN** se obtienen dos saldos: Caja de ahorro en ARS por 254300.50 y Caja de ahorro en USD por 1200.00

#### Scenario: Saldo negativo
- **WHEN** se consultan los saldos de c-002 (Martín Sosa)
- **THEN** se obtiene un saldo de Cuenta corriente en ARS por -18500.00

#### Scenario: Saldo cero
- **WHEN** se consultan los saldos de c-003 (Ana Paz)
- **THEN** se obtiene un saldo de Caja de ahorro en ARS por 0

### Requirement: Movimientos recientes
El sistema SHALL devolver los movimientos del cliente del más reciente al más viejo, hasta 5 por defecto o la cantidad pedida, opcionalmente filtrados por moneda.

#### Scenario: Cantidad por defecto
- **WHEN** se piden los movimientos de un cliente sin indicar cantidad
- **THEN** se obtienen como máximo 5 movimientos

#### Scenario: Orden del más reciente al más viejo
- **WHEN** los movimientos del archivo no están ordenados por fecha
- **THEN** se devuelven ordenados del más reciente al más viejo

#### Scenario: Cliente sin movimientos
- **WHEN** se piden los movimientos de c-003 (Ana Paz)
- **THEN** se obtiene una lista vacía, sin error

#### Scenario: Filtro por moneda
- **WHEN** se piden los movimientos en USD de c-001 (Lucía Ferreyra)
- **THEN** se obtiene solo la compra en el exterior por -35.90 USD

#### Scenario: Moneda que el cliente no tiene
- **WHEN** se piden los movimientos en EUR de c-001
- **THEN** se obtiene una lista vacía, sin error

### Requirement: Límite de cantidad de movimientos
El sistema SHALL aceptar una cantidad de movimientos entre 1 y 20, y rechazar cualquier otra con un error que indique el rango válido.

#### Scenario: Cantidad dentro del rango
- **WHEN** se piden 20 movimientos
- **THEN** se devuelven hasta 20 movimientos

#### Scenario: Cantidad fuera del rango
- **WHEN** se piden 0 o 21 movimientos
- **THEN** se produce un error que indica que la cantidad debe estar entre 1 y 20

### Requirement: Formato de montos
El sistema SHALL formatear los montos al estilo argentino: punto como separador de miles, coma decimal, dos decimales, `$` para ARS y `USD ` para dólares, y el signo menos delante del símbolo.

#### Scenario: Pesos
- **WHEN** se formatea 254300.50 en ARS
- **THEN** el resultado es `$254.300,50`

#### Scenario: Dólares
- **WHEN** se formatea 1200 en USD
- **THEN** el resultado es `USD 1.200,00`

#### Scenario: Monto negativo
- **WHEN** se formatea -18500 en ARS
- **THEN** el resultado es `-$18.500,00`

#### Scenario: Cero
- **WHEN** se formatea 0 en ARS
- **THEN** el resultado es `$0,00`, sin signo

### Requirement: Minimización de datos personales
El sistema SHALL cargar el DNI de cada cliente, pero los datos de saldos y movimientos que entrega no SHALL incluirlo.

#### Scenario: Saldos y movimientos sin DNI
- **WHEN** se consultan los saldos o los movimientos de cualquier cliente
- **THEN** el resultado no contiene su número de documento
