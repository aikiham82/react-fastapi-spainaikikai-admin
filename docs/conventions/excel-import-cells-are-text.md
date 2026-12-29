# 🎯 Excel import cells are read as text

## 💡 Convention

Every text field read from an imported Excel row goes through `_cell_text` before it reaches a use case. SheetJS sends a number cell as a JSON number, and the response DTOs type those fields as `str`. One number stored in MongoDB makes every list that contains that document answer 500.

The exports follow from this. A column the importer reads back (`Fecha Inicio`, `Fecha Fin`, `Fecha Nacimiento`) is exported as `dd/mm/yyyy` **text**: a real Excel date would come back from SheetJS as a serial number (`46384`), which `_parse_date` cannot read. A column that is only for reading (`Fecha Emisión` in insurances, `Fecha Pago` in payments) is exported as a real date through `_madrid_date`, so Excel sorts and filters it.

## 🏆 Benefits

- 2026-10-23: a Shoshin Dojo import stored the postal code `23001` as an int. Pydantic raised `string_type` on `MemberResponse`, and the members page failed for every super admin and for that club.
- A Spanish postal code typed as a number loses its leading zero (`08001` → `8001`). `_postal_code_text` restores it, but only for four digits and only when the country is Spain.

## 👀 Examples

### ✅ Good: the cell becomes text before it is stored

```python
dni = _cell_text(row.get('dni') or row.get('DNI'))
postal_code = _postal_code_text(row.get('postal_code') or row.get('Código Postal'), country)
```

### ❌ Bad: the raw cell is passed through

```python
postal_code = row.get('postal_code') or row.get('Código Postal') or ''
```

## 🧐 Real world examples

- [`import_members`](../../backend/src/infrastructure/web/routers/import_export.py)
- [`test_members_import_text_cells.py`](../../backend/tests/api/test_members_import_text_cells.py)
- The licence, insurance and payment imports still read `dni`, `license_number` and `policy_number` raw (pending).

- [`test_insurances_export.py`](../../backend/tests/api/test_insurances_export.py) and [`test_payments_export.py`](../../backend/tests/api/test_payments_export.py): the read-only date columns

## 🔗 Related agreements

- [`../domain/data-model.md`](../domain/data-model.md)
- [`backend.md`](backend.md)
