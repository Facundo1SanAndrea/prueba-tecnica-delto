# Proposal

## Why

La consigna pide que un cliente pueda consultar su saldo y sus últimos movimientos con los datos de `clientes.json`. Antes de construir el agente (change `add-assistant-agent`) hace falta una capa de datos confiable y testeada que cargue los clientes, los identifique por teléfono y entregue saldos y movimientos con montos exactos y formateados al estilo argentino.

## What Changes

- Cargar `clientes.json` desde la carpeta de datos configurable (`NIMBO_DATA_DIR`), con los montos como decimales exactos y las fechas como fechas.
- Identificar a un cliente por su teléfono, tolerando espacios, guiones y paréntesis.
- Exponer los saldos de un cliente, uno por cuenta y sin sumar monedas, con una etiqueta legible del tipo de cuenta.
- Exponer los últimos movimientos: 5 por defecto, de 1 a 20 a pedido, con filtro opcional por moneda y ordenados del más reciente al más viejo.
- Formatear montos al estilo argentino: `$254.300,50`, `USD 1.200,00`, `-$18.500,00`.
- Cargar el DNI de cada cliente sin incluirlo en los datos de cuentas y movimientos que después van a consumir las tools.
- Tests con pytest para los tres clientes del material: saldo negativo, sin movimientos y multimoneda.

## Capabilities

### New Capabilities
- `client-accounts`: datos de los clientes del banco: identificación por teléfono, saldos por cuenta, movimientos recientes y formato de montos.

### Modified Capabilities
<!-- Ninguna: no hay specs existentes. -->

## Fuera de alcance

- Las tools del agente y cómo se presentan estos datos al LLM, incluida la conversión del error de límite en un mensaje (change `add-assistant-agent`).
- El comando `/login` y la sesión (también en `add-assistant-agent`).
- Autenticación real: el teléfono solo identifica, no autentica.
- Validación exhaustiva del JSON y escritura o modificación de datos: los datos son fijos y de solo lectura.
- Otras monedas además de ARS y USD, y conversión entre monedas.

## Impact

- Nuevo módulo `src/nimbo/clients.py` y tests en `tests/test_clients.py`.
- Usa `nimbo.config.data_dir()` (ya existente). Sin dependencias nuevas: solo la biblioteca estándar (`dataclasses`, `decimal`, `datetime`, `json`).
