# Weekly Warehouse Stock & Reorder Automation

Python 3.9+; no external libraries needed to run. Tests require `pytest`.

## Run
Open a terminal in this folder and run:

```bash
python process_stock.py
```

The script reads `data/inventory.csv` and `config/rules.json` and writes four files to `outputs/`:
- `stock_summary.json`: totals and GBP stock value
- `reorder_list.csv`: active products at or below the reorder level
- `rejected_items.csv`: invalid rows and correction reasons
- `stock_audit.log`: processing history and rejected rows

The input file is never edited. The Warehouse Manager must still approve purchases.

## Test
Install pytest with `python -m pip install pytest`, then run `python -m pytest -q`.

## Expected CSV headers
`product_id,product_name,quantity,unit_price,status` where status is `active` or `discontinued`. Quantities are non-negative whole numbers; prices are non-negative GBP amounts.

The 12-row CSV is **illustrative sample data**, created from the cases described in the report, not the original inventory file. The repository history/commit IDs mentioned in the report are not included in this generated package. Outputs overwrite previous outputs when rerun.
