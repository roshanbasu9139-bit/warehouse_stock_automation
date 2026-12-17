"""Weekly warehouse stock validation and reorder reporting.

Run from the project folder: python process_stock.py
"""
import csv
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = {"product_id", "product_name", "quantity", "unit_price", "status"}
REORDER_COLUMNS = ["product_id", "product_name", "quantity", "reorder_level", "unit_price", "stock_value"]


def load_rules(path):
    """Read and validate reorder rules before processing anything."""
    try:
        rules = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read rules file: {exc}") from exc
    if not isinstance(rules, dict) or not isinstance(rules.get("default_reorder_level"), int) or isinstance(rules["default_reorder_level"], bool) or rules["default_reorder_level"] < 0:
        raise ValueError("default_reorder_level must be a non-negative whole number")
    overrides = rules.get("product_reorder_levels", {})
    if not isinstance(overrides, dict) or any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in overrides.values()):
        raise ValueError("product_reorder_levels must map IDs to non-negative whole numbers")
    return rules


def parse_row(raw, rules):
    """Return (clean record, error). Invalid rows never enter calculations."""
    product_id = (raw.get("product_id") or "").strip()
    name = (raw.get("product_name") or "").strip()
    status = (raw.get("status") or "").strip().lower()
    if not product_id: return None, "Missing product ID"
    if not name: return None, "Missing product name"
    if status not in ("active", "discontinued"): return None, "Status must be active or discontinued"
    quantity_text = (raw.get("quantity") or "").strip()
    if not quantity_text: return None, "Blank quantity"
    try:
        quantity = int(quantity_text)
    except ValueError:
        return None, "Quantity must be a whole number"
    if quantity < 0: return None, "Negative quantity"
    try:
        price = Decimal((raw.get("unit_price") or "").strip())
    except InvalidOperation:
        return None, "Invalid unit price"
    if not price.is_finite() or price < 0: return None, "Unit price must be finite and non-negative"
    threshold = rules.get("product_reorder_levels", {}).get(product_id, rules["default_reorder_level"])
    return {"product_id": product_id, "product_name": name, "quantity": quantity,
            "unit_price": price, "status": status, "reorder_level": threshold,
            "stock_value": price * quantity}, None


def write_csv(path, fields, rows):
    with Path(path).open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def process_stock(inventory_path="data/inventory.csv", rules_path="config/rules.json", output_dir="outputs"):
    """Process a CSV without modifying it; return a summary dictionary."""
    rules = load_rules(rules_path)
    try:
        with Path(inventory_path).open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            headers = reader.fieldnames or []
            if len(headers) != len(set(headers)) or not REQUIRED_COLUMNS.issubset(headers):
                raise ValueError(f"Invalid CSV headers; required: {', '.join(sorted(REQUIRED_COLUMNS))}")
            # Load before writing reports so a bad source file cannot produce partial output.
            source_rows = list(reader)
    except OSError as exc:
        raise ValueError(f"Cannot read inventory file: {exc}") from exc

    valid, rejected, reorder = [], [], []
    discontinued = 0
    for line_no, raw in enumerate(source_rows, start=2):
        record, error = parse_row(raw, rules)
        if None in raw: error = "Extra CSV fields in row"
        if error:
            rejected.append({"source_row": line_no, **{key: raw.get(key, "") for key in headers}, "reason": error})
            continue
        if record["status"] == "discontinued":
            discontinued += 1
            continue
        valid.append(record)
        if record["quantity"] <= record["reorder_level"]:
            reorder.append(record)

    total_value = sum((r["stock_value"] for r in valid), Decimal("0"))
    summary = {
        "processed_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_input_rows": len(source_rows),
        "valid_active_rows": len(valid),
        "discontinued_rows": discontinued,
        "rejected_rows": len(rejected),
        "reorder_rows": len(reorder),
        "total_stock_value_gbp": str(total_value.quantize(Decimal("0.01"))),
        "manager_approval_required": True,
    }
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "reorder_list.csv", REORDER_COLUMNS,
              [{**r, "unit_price": str(r["unit_price"]), "stock_value": str(r["stock_value"])} for r in reorder])
    write_csv(out / "rejected_items.csv", ["source_row", *headers, "reason"], rejected)
    (out / "stock_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    logging.basicConfig(filename=out / "stock_audit.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", force=True)
    logging.info("Input %s; %s", inventory_path, summary)
    for row in rejected:
        logging.warning("Rejected source row %s: %s", row["source_row"], row["reason"])
    return summary


if __name__ == "__main__":
    try:
        print(json.dumps(process_stock(), indent=2))
    except ValueError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(1)
