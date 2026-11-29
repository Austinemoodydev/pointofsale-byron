import csv
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO, TextIOWrapper
from zipfile import ZipFile
from xml.etree import ElementTree

from django.db import transaction

from inventory.models import Warehouse
from inventory.services import record_stock_transaction

from .models import Category, Product, Unit


IMPORT_COLUMNS = [
    "name", "sku", "barcode", "category", "unit", "cost_price",
    "selling_price", "tax_rate", "reorder_level", "opening_stock", "warehouse_code",
]


def read_product_import(upload):
    filename = upload.name.lower()
    if filename.endswith(".csv"):
        text = TextIOWrapper(upload.file, encoding="utf-8-sig")
        return list(csv.DictReader(text))
    if filename.endswith(".xlsx"):
        namespace = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with ZipFile(BytesIO(upload.read())) as archive:
            shared = []
            if "xl/sharedStrings.xml" in archive.namelist():
                root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                shared = ["".join(node.text or "" for node in item.findall(".//x:t", namespace)) for item in root.findall("x:si", namespace)]
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            values = []
            for row in sheet.findall(".//x:row", namespace):
                cells = []
                for cell in row.findall("x:c", namespace):
                    reference = cell.attrib.get("r", "A1")
                    letters = "".join(char for char in reference if char.isalpha())
                    column_index = 0
                    for letter in letters:
                        column_index = column_index * 26 + (ord(letter.upper()) - 64)
                    while len(cells) < column_index - 1:
                        cells.append("")
                    value = cell.find("x:v", namespace)
                    raw = value.text if value is not None else ""
                    if cell.attrib.get("t") == "s" and raw:
                        raw = shared[int(raw)]
                    elif cell.attrib.get("t") == "inlineStr":
                        raw = "".join(node.text or "" for node in cell.findall(".//x:t", namespace))
                    cells.append(raw)
                values.append(cells)
        if not values:
            return []
        headers = [str(value).strip() for value in values[0]]
        return [dict(zip(headers, row)) for row in values[1:]]
    raise ValueError("Upload a CSV or XLSX file.")


def _decimal(value, field, errors, *, required=False):
    if value in (None, ""):
        if required:
            errors.append(f"{field} is required.")
        return Decimal("0")
    try:
        result = Decimal(str(value))
        if result < 0 and field != "opening_stock":
            errors.append(f"{field} cannot be negative.")
        return result
    except InvalidOperation:
        errors.append(f"{field} must be a number.")
        return Decimal("0")


def validate_product_import(*, business, rows, duplicate_mode="error"):
    if duplicate_mode not in {"error", "skip", "update"}:
        raise ValueError("duplicate_mode must be error, skip or update.")
    results = []
    seen_skus = set()
    for index, source in enumerate(rows, start=2):
        row = {column: str(source.get(column, "") or "").strip() for column in IMPORT_COLUMNS}
        errors = []
        for required in ["name", "sku", "category", "unit", "selling_price"]:
            if not row[required]:
                errors.append(f"{required} is required.")
        sku_key = row["sku"].lower()
        if sku_key in seen_skus:
            errors.append("SKU is duplicated in this file.")
        seen_skus.add(sku_key)
        category = Category.objects.filter(business=business, name__iexact=row["category"], is_active=True).first()
        unit = Unit.objects.filter(business=business, name__iexact=row["unit"], is_active=True).first()
        if row["category"] and not category:
            errors.append("Category does not exist or is inactive.")
        if row["unit"] and not unit:
            errors.append("Unit does not exist or is inactive.")
        existing = Product.objects.filter(business=business, sku__iexact=row["sku"]).first() if row["sku"] else None
        action = "create"
        if existing:
            action = duplicate_mode
            if duplicate_mode == "error":
                errors.append("SKU already exists.")
        warehouse = None
        opening_stock = _decimal(row["opening_stock"], "opening_stock", errors)
        if opening_stock:
            warehouse = Warehouse.objects.filter(business=business, code__iexact=row["warehouse_code"], is_active=True).first()
            if not warehouse:
                errors.append("A valid active warehouse_code is required for opening stock.")
        parsed = {
            "name": row["name"], "sku": row["sku"], "barcode": row["barcode"] or None,
            "category": category, "unit": unit,
            "cost_price": _decimal(row["cost_price"], "cost_price", errors),
            "selling_price": _decimal(row["selling_price"], "selling_price", errors, required=True),
            "tax_rate": _decimal(row["tax_rate"], "tax_rate", errors),
            "reorder_level": _decimal(row["reorder_level"], "reorder_level", errors),
            "opening_stock": opening_stock, "warehouse": warehouse, "existing": existing,
        }
        results.append({"row": index, "data": row, "action": action, "errors": errors, "parsed": parsed})
    return results


@transaction.atomic
def commit_product_import(*, business, user, rows, duplicate_mode="error"):
    validated = validate_product_import(business=business, rows=rows, duplicate_mode=duplicate_mode)
    if any(item["errors"] for item in validated):
        return validated, 0
    count = 0
    for item in validated:
        parsed = item["parsed"]
        if item["action"] == "skip":
            continue
        values = {key: parsed[key] for key in ["name", "barcode", "category", "unit", "cost_price", "selling_price", "tax_rate", "reorder_level"]}
        if item["action"] == "update":
            product = parsed["existing"]
            for key, value in values.items():
                setattr(product, key, value)
            product.save()
        else:
            product = Product.objects.create(business=business, sku=parsed["sku"], **values)
        if parsed["opening_stock"]:
            record_stock_transaction(
                business=business, branch=parsed["warehouse"].branch, warehouse=parsed["warehouse"],
                product=product, transaction_type="opening", quantity=parsed["opening_stock"],
                created_by=user, reference="PRODUCT-IMPORT", notes=f"Opening stock imported from row {item['row']}",
            )
        count += 1
    return validated, count


def public_import_rows(validated):
    return [{"row": item["row"], "data": item["data"], "action": item["action"], "errors": item["errors"]} for item in validated]
