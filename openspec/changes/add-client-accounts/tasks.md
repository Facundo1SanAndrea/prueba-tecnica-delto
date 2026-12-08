# Tasks

## 1. Modelos y carga de clientes

- [ ] 1.1 Crear `src/nimbo/clients.py` con las dataclasses `frozen` `Account` (con la propiedad `label`), `Movement` y `Client`, y la función `load_clients(path=None)` que lee con `parse_float=Decimal`, convierte cada monto a `Decimal` y cada fecha a `date`, y mapea las claves en español; verificar con `uv run ruff check .`
- [ ] 1.2 Tests en `tests/test_clients.py`: se cargan 3 clientes (c-001, c-002, c-003); el saldo de c-001 es exactamente `Decimal("254300.50")` y un `Decimal`, también el saldo `0` de c-003; las fechas son `date`; las etiquetas son "Caja de ahorro" y "Cuenta corriente"; todos los tipos de cuenta de `data/clientes.json` están en el diccionario de etiquetas (falla si aparece un tipo nuevo sin etiqueta); un tipo desconocido como `plazo_fijo` se muestra como "Plazo fijo"; `NIMBO_DATA_DIR` apuntando a un `tmp_path` con su propio `clientes.json` carga esos datos. Verificar con `uv run pytest`
- [ ] 1.3 Revisión del usuario y commit

## 2. Identificación por teléfono

- [ ] 2.1 Implementar `find_client_by_phone(clients, phone)` normalizando solo espacios, guiones y paréntesis; verificar con `uv run ruff check .`
- [ ] 2.2 Tests: teléfono exacto → c-001; `+54 9 (11) 5555-0001` → c-001; teléfono inexistente → `None`; sin `+` → `None`. Verificar con `uv run pytest`
- [ ] 2.3 Revisión del usuario y commit

## 3. Movimientos recientes

- [ ] 3.1 Implementar `get_movements(client, limit=5, currency=None)`: valida `1 <= limit <= 20` (si no, `ValueError` con el rango), filtra por moneda sin distinguir mayúsculas y ordena por fecha descendente; verificar con `uv run ruff check .`
- [ ] 3.2 Tests: Ana (c-003) → lista vacía; Lucía en USD → solo la compra en el exterior por -35.90; Lucía en EUR → lista vacía; `"usd"` en minúsculas equivale a `"USD"`; un cliente armado en el test con 7 movimientos desordenados → 5 por defecto, del más reciente al más viejo; `limit=20` funciona; `limit=0` y `limit=21` → `ValueError` que menciona 1 y 20 (también para un cliente sin movimientos); `Account` y `Movement` no tienen el DNI. Verificar con `uv run pytest`
- [ ] 3.3 Revisión del usuario y commit

## 4. Formato de montos

- [ ] 4.1 Implementar `format_amount(amount, currency)` (cuantiza a 2 decimales, separadores argentinos, `$` o `USD `, signo delante del símbolo, el cero sin signo); verificar con `uv run ruff check .`
- [ ] 4.2 Tests: `$254.300,50`; `USD 1.200,00`; `-$18.500,00`; `$0,00` para `0` y para `Decimal("-0.00")`; un monto chico sin miles (`-35.90` USD → `-USD 35,90`); redondeo de un tercer decimal. Verificar con `uv run pytest`
- [ ] 4.3 Revisión del usuario y commit

## 5. Cierre

- [ ] 5.1 Correr `uv run ruff format --check .`, `uv run ruff check .` y `uv run pytest` en verde
- [ ] 5.2 Actualizar `PLAN.md` (Paso 2) y `DECISIONES.md` con las decisiones de este change; verificar que coincidan con `design.md`

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
