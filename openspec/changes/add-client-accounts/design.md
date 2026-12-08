# Design

## Context

Ver `proposal.md` (Why). Estado actual: existe `nimbo.config.data_dir()`, que resuelve la carpeta de datos (`NIMBO_DATA_DIR`, por defecto `data/`, relativa a la raíz del repo). `data/clientes.json` tiene 3 clientes con claves en español (`nombre`, `cuentas`, `saldo`, `movimientos`…), montos como números JSON con decimales (`254300.50`), fechas como texto ISO (`"2026-11-28"`) y tipos de cuenta `caja_ahorro` y `cuenta_corriente`. Los requisitos están en `specs/client-accounts/spec.md`.

## Goals / Non-Goals

**Goals:**
- Un único módulo `src/nimbo/clients.py`, chico y legible, con datos inmutables y funciones simples.
- Montos exactos de punta a punta: nunca pasan por `float`.
- Una interfaz que las tools de `add-assistant-agent` puedan usar sin conocer el formato del JSON.

**Non-Goals:**
- Cache, base de datos o recarga en caliente: el JSON se lee al cargar y no cambia.
- Decidir qué datos ve el LLM y con qué forma: eso se resuelve en las tools.

## Decisions

### 1. Representación: dataclasses `frozen` ✅
- **Elegida: dataclasses `frozen` + función de parseo propia.** Biblioteca estándar; el mapeo de claves en español a nombres en inglés se lee línea por línea; inmutables, así que nadie modifica los datos de un cliente por accidente. Contra: el error ante un JSON mal formado es menos descriptivo (un `KeyError`).
- Pydantic: validación declarativa con errores claros y aliases para las claves. Contra: más conceptos para explicar, y para 3 clientes fijos la validación aporta poco. Que el SDK de Anthropic ya dependa de Pydantic le quita el contra de sumar una dependencia, pero no el de la complejidad.
- Dicts sueltos: cero código, pero sin tipos; cada `cliente["saldo"]` es un error de tipeo posible.

Modelos (todos `@dataclass(frozen=True)`):

```python
Account:  type: str, currency: str, balance: Decimal      # + propiedad label ("Caja de ahorro")
Movement: date: date, currency: str, description: str, amount: Decimal
Client:   id: str, name: str, document: str, phone: str,
          accounts: tuple[Account, ...], movements: tuple[Movement, ...]
```

Se usan tuplas y no listas para que la inmutabilidad alcance también a las colecciones.

### 2. Montos: `Decimal` con `parse_float=Decimal` ✅
- **Elegida: `Decimal`.** `json.load(f, parse_float=Decimal)` convierte cada número con decimales directamente desde el texto, sin pasar por `float`. Es exacto y es la respuesta esperable en un banco. Contra: no se puede mezclar con `float` en operaciones.
- `float`: lo que da `json.load` por defecto, pero `0.1 + 0.2 != 0.3`; no es defendible para dinero.
- Centavos como `int`: exacto, pero obliga a convertir al cargar y al mostrar, y es menos legible.

Nota: `parse_float` solo afecta a los números con punto decimal; un saldo `0` llega como `int`. La función de parseo envuelve cada monto con `Decimal(str(valor))` para que todos queden como `Decimal`.

### 3. Formato de montos: función propia `format_amount(amount, currency)` ✅
- **Elegida: función propia.** Cuantiza a 2 decimales (`ROUND_HALF_UP`), formatea el valor absoluto con `f"{x:,.2f}"`, intercambia `,` y `.`, antepone `$` (ARS) o `USD ` (USD) y, si es negativo, pone el `-` delante del símbolo. El cero nunca lleva signo (también cubre `Decimal("-0.00")`). Otra moneda se formatea como `<CÓDIGO> 1.234,00`.
- `locale`: depende de la configuración regional de la máquina; en Windows no es confiable.
- Babel: correcto, pero es otra dependencia para una sola función.

### 4. API del módulo: funciones simples ✅
- **Elegida:**
  - `load_clients(path: Path | None = None) -> list[Client]`: por defecto lee `data_dir() / "clientes.json"`; el parámetro permite pasar un archivo de test.
  - `find_client_by_phone(clients, phone) -> Client | None`
  - `get_movements(client, limit=5, currency=None) -> list[Movement]`
  - `format_amount(amount, currency) -> str`
  - Los saldos son `client.accounts`: no hace falta una función aparte.
- Una clase `ClientRepository` con estado: patrón heredado de otros stacks, sin beneficio con datos fijos y de solo lectura.

### 5. Teléfono: normalizar espacios, guiones y paréntesis, y comparar exacto ✅
- **Elegida:** se eliminan solo `" "`, `"-"`, `"("` y `")"`, y se compara contra el teléfono del JSON (normalizado igual). Es predecible y fácil de testear.
- Normalización agresiva (agregar `+`, quitar el `9` o el `0` de área): más tolerante, pero adivina formatos y podría identificar al cliente equivocado.
- Comparación exacta sin normalizar: rechazaría un `+54 9 11 …` copiado de WhatsApp.

### 6. Movimientos: orden, filtro y límite ✅
- **Orden:** se ordenan por fecha descendente con `sorted(…, reverse=True)` en cada consulta; no se confía en el orden del archivo. A igual fecha se conserva el orden del archivo (el ordenamiento de Python es estable).
- **Filtro de moneda:** comparación sin distinguir mayúsculas (`"usd"` equivale a `"USD"`). Una moneda que el cliente no tiene da lista vacía, no error.
- **Límite: `ValueError` fuera de 1..20 (elegida).** El mensaje indica el rango válido; la capa de tools (otro change) lo convierte en un mensaje para el LLM.
  - Corregir en silencio (`limit=50` se convierte en 20): nunca falla, pero el LLM podría afirmar que muestra 50 movimientos cuando recibió 20.
- Se valida el límite *antes* de filtrar, así un pedido inválido falla aunque el cliente no tenga movimientos.

### 7. DNI: se carga en `Client`, no en `Account` ni en `Movement` ✅
- **Elegida:** `Client.document` existe (puede servir para una verificación futura), pero las funciones que alimentan las tools devuelven `Account` y `Movement`, que no lo tienen. La minimización queda garantizada por la estructura de los datos y no por disciplina al armar cada respuesta.
- No cargarlo: más simple, pero se pierde un dato del material sin necesidad.

### 8. Etiquetas de tipo de cuenta ✅
- **Elegida: diccionario + humanizar los desconocidos.** `{"caja_ahorro": "Caja de ahorro", "cuenta_corriente": "Cuenta corriente"}`; un tipo que no está en el diccionario se humaniza (`plazo_fijo` → `Plazo fijo`: guiones bajos a espacios y primera letra en mayúscula). El cliente nunca ve un identificador interno. Contras: puede ocultar que falta un tipo en el diccionario (se mitiga con un test que verifica que los tipos del material estén ahí) y queda raro con siglas (`cuenta_usd` → `Cuenta usd`).
- Mostrar el valor crudo: deja en evidencia un tipo faltante, pero el cliente vería `plazo_fijo` en el chat, que parece un error.
- Fallar ante un tipo desconocido: estricto, pero un dato nuevo tiraría abajo la consulta de saldo entera.

## Risks / Trade-offs

- [El JSON viene mal formado y el error es un `KeyError` poco claro] → Los datos son fijos y están cubiertos por los tests; la validación exhaustiva queda fuera de alcance.
- [Mezclar `Decimal` con `float` en otro módulo lanza `TypeError`] → `format_amount` acepta solo `Decimal` y los type hints lo documentan.
- [El filtro sin distinguir mayúsculas es una suposición no pedida explícitamente] → Es tolerante y no cambia ningún escenario de la spec; si se prefiere exacto, es una línea.
- [Comparación exacta del teléfono: `5491155550001` sin `+` no encuentra al cliente] → Es la decisión tomada; el mensaje de `/login` (otro change) debe mostrar el formato esperado.
