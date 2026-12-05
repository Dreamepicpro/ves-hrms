"""Dump the HR Portal requirements doc + Bonus-2025 sheet contents to console
so we know exactly what's been asked. No assumptions — just raw extraction."""
import re
import zipfile
import xml.etree.ElementTree as ET

import openpyxl


def read_docx_text(path):
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out_paragraphs = []
    with zipfile.ZipFile(path) as z:
        with z.open("word/document.xml") as f:
            tree = ET.parse(f)
            body = tree.getroot().find(f"{ns}body")
            for p in body.iter(f"{ns}p"):
                runs = []
                for t in p.iter(f"{ns}t"):
                    if t.text:
                        runs.append(t.text)
                text = "".join(runs).strip()
                # Check if it's part of a numbered list / heading
                pPr = p.find(f"{ns}pPr")
                style = None
                if pPr is not None:
                    pStyle = pPr.find(f"{ns}pStyle")
                    if pStyle is not None:
                        style = pStyle.get(f"{ns}val")
                if text or style:
                    out_paragraphs.append((style, text))
    return out_paragraphs


def dump_docx(path):
    print("=" * 80)
    print(f"DOCX: {path}")
    print("=" * 80)
    for i, (style, text) in enumerate(read_docx_text(path), 1):
        prefix = f"[{style}] " if style else ""
        print(f"{i:3}. {prefix}{text}")


def dump_xlsx(path):
    print("\n" + "=" * 80)
    print(f"XLSX: {path}")
    print("=" * 80)
    wb = openpyxl.load_workbook(path, data_only=False)
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        print(f"\n--- Sheet: {sheet_name!r}  ({ws.max_row} rows x {ws.max_column} cols) ---")
        for row in ws.iter_rows(values_only=False):
            cells = []
            for c in row:
                if c.value is None and not c.coordinate:
                    continue
                v = c.value
                # Show formula AND computed value if both available
                wb_data = openpyxl.load_workbook(path, data_only=True)
                ws_data = wb_data[sheet_name]
                cv = ws_data.cell(c.row, c.column).value
                if isinstance(v, str) and v.startswith("="):
                    cells.append(f"{c.coordinate}: {v}  -> {cv!r}")
                elif v is not None:
                    cells.append(f"{c.coordinate}: {v!r}")
            if cells:
                print("  " + " | ".join(cells))


if __name__ == "__main__":
    dump_docx(r"D:\HRApplicaiton\GLA_HR_Applications\HR Portal documents.docx")
    # Use the simpler value-only dump for xlsx — re-opening per-cell is too slow
    print("\n" + "=" * 80)
    print("XLSX: Bonus-2025.xlsx")
    print("=" * 80)
    wb = openpyxl.load_workbook(r"D:\HRApplicaiton\GLA_HR_Applications\Bonus-2025.xlsx", data_only=False)
    wb_v = openpyxl.load_workbook(r"D:\HRApplicaiton\GLA_HR_Applications\Bonus-2025.xlsx", data_only=True)
    for name in wb.sheetnames:
        ws = wb[name]; wsv = wb_v[name]
        print(f"\n--- Sheet: {name!r}  ({ws.max_row} rows x {ws.max_column} cols) ---")
        for r in range(1, ws.max_row + 1):
            row_cells = []
            for col in range(1, ws.max_column + 1):
                cell = ws.cell(r, col)
                cellv = wsv.cell(r, col)
                if cell.value is None:
                    continue
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    row_cells.append(f"{cell.coordinate}={cell.value} -> {cellv.value}")
                else:
                    row_cells.append(f"{cell.coordinate}={cell.value!r}")
            if row_cells:
                print("  " + " | ".join(row_cells))
