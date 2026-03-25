from __future__ import annotations

from io import BytesIO
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
from logic import line_type_from_line_no

THIN = Side(style="thin", color="AEB7C6")
DARK = "163B6C"
LIGHT_GREEN = "D9EAD3"
LIGHT_BLUE = "DDEBF7"
LIGHT_ORANGE = "FCE4D6"
LIGHT_RED = "F4CCCC"
LIGHT_YELLOW = "FFF2CC"


def _border():
    return Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _auto_width(ws, min_width=8, max_width=40, extra=2):
    from openpyxl.utils import get_column_letter
    for col in range(1, ws.max_column + 1):
        letter = get_column_letter(col)
        max_len = 0
        for row in range(1, ws.max_row + 1):
            val = ws.cell(row, col).value
            val = "" if val is None else str(val)
            for part in val.split("\n"):
                max_len = max(max_len, len(part))
        ws.column_dimensions[letter].width = min(max(max_len + extra, min_width), max_width)


def _style_title(cell):
    cell.font = Font(bold=True, color="FFFFFF", size=14)
    cell.fill = PatternFill(fill_type="solid", fgColor=DARK)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    cell.border = _border()


def _style_header(cell, fill=LIGHT_GREEN):
    cell.font = Font(bold=True, color="000000", size=11)
    cell.fill = PatternFill(fill_type="solid", fgColor=fill)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = _border()


def _style_data(cell, center=False):
    cell.font = Font(size=10)
    cell.alignment = Alignment(horizontal="center" if center else "left", vertical="center", wrap_text=True)
    cell.border = _border()


def build_workbook_bytes(headers_df: pd.DataFrame, raw_lines_df: pd.DataFrame, review_df: pd.DataFrame) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    build_asn_sheet(wb.create_sheet("ASN No"), headers_df, raw_lines_df)
    build_header_sheet(wb.create_sheet("HEADER"), headers_df, review_df)
    build_lines_sheet(wb.create_sheet("LINES"), headers_df, review_df)
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()


def build_asn_sheet(ws, headers_df, raw_lines_df):
    ws.merge_cells("A1:K2")
    ws["A1"] = "ASN SCANER"
    _style_title(ws["A1"])

    for c, label in zip(["M1","M2","M3","M4"], ["Total ASN", "CPT", "OP", "GP"]):
        ws[c] = label
        _style_header(ws[c], LIGHT_BLUE)
    total_asn = headers_df["ASN No"].nunique() if headers_df is not None and not headers_df.empty else 0
    cpt = op = gp = 0
    if raw_lines_df is not None and not raw_lines_df.empty:
        for _, g in raw_lines_df.groupby("ASN No", sort=False):
            types = set(g["Line No"].fillna("").map(line_type_from_line_no).tolist())
            if "CPT" in types: cpt += 1
            if "OP" in types: op += 1
            if "GP" in types: gp += 1
    for c, v in zip(["N1","N2","N3","N4"], [total_asn, cpt, op, gp]):
        ws[c] = v
        _style_data(ws[c], center=True)

    row = 5
    by_asn = {a:g.sort_values("Seq") for a,g in raw_lines_df.groupby("ASN No", sort=False)} if raw_lines_df is not None and not raw_lines_df.empty else {}
    if headers_df is not None and not headers_df.empty:
        for _, h in headers_df.sort_values(["ASN No"]).iterrows():
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=11)
            ws.cell(row,1).value = f'ASN: {h["ASN No"]}'
            _style_title(ws.cell(row,1))
            ws.cell(row+1,1).value = "DATE"; _style_header(ws.cell(row+1,1), LIGHT_BLUE)
            ws.cell(row+1,2).value = h.get("ETA Date",""); _style_data(ws.cell(row+1,2), center=True)
            ws.cell(row+2,1).value = "TIME"; _style_header(ws.cell(row+2,1), LIGHT_BLUE)
            ws.cell(row+2,2).value = h.get("ETA Time",""); _style_data(ws.cell(row+2,2), center=True)

            headers = ["Seq","PO No","Item No","Rev","Quantity","Uom","Net Weight (KG)","SO No","Invoice No","Line No"]
            for c, v in enumerate(headers, 1):
                ws.cell(row+3,c).value = v
                _style_header(ws.cell(row+3,c))
            rr = row + 4
            for _, line in by_asn.get(h["ASN No"], pd.DataFrame()).iterrows():
                vals = [line.get("Seq"), line.get("PO No"), line.get("Item No"), line.get("Rev"), line.get("Quantity"),
                        line.get("Uom"), line.get("Net Weight (KG)"), line.get("SO No"), line.get("Invoice No"), line.get("Line No")]
                for c, v in enumerate(vals, 1):
                    ws.cell(rr,c).value = v
                    _style_data(ws.cell(rr,c), center=c in [1,4,5,6,7,10])
                rr += 1
            row = rr + 1
    _auto_width(ws)


def build_header_sheet(ws, headers_df, review_df):
    headers = ["No","ASN No","Batch","Sold To","Bill To","Ship To","Location","ETA","ETD","Line No"]
    for c, h in enumerate(headers, 1):
        ws.cell(1,c).value = h
        _style_header(ws.cell(1,c))
    line_map = review_df.groupby("ASN No", sort=False)["Line No"].first().to_dict() if review_df is not None and not review_df.empty else {}
    row = 2
    if headers_df is not None and not headers_df.empty:
        for i, (_, h) in enumerate(headers_df.sort_values(["ASN No"]).iterrows(), start=1):
            vals = [i, h["ASN No"], h["Batch"], h["Sold To"], h["Bill To"], h["Ship To"], h["Location"], h["ETA"], h["ETD"], line_map.get(h["ASN No"], "")]
            for c, v in enumerate(vals, 1):
                ws.cell(row,c).value = v
                _style_data(ws.cell(row,c), center=c in [1,2,8,9,10])
            row += 1
    _auto_width(ws)


def build_lines_sheet(ws, headers_df, review_df):
    row_cursor = 1
    if headers_df is None or headers_df.empty:
        return

    type_totals = {"CPT": 0, "OP": 0, "GP": 0}
    if review_df is not None and not review_df.empty:
        for _, rr in review_df.iterrows():
            line_no = str(rr.get("Line No","") or "").upper().strip()
            try:
                total = float(rr.get("Total Cartons") or 0)
            except Exception:
                total = 0
            if line_no.startswith("C2"): type_totals["CPT"] += total
            elif line_no.startswith("C1"): type_totals["OP"] += total
            elif line_no.startswith("GP") or "GP JOB" in line_no: type_totals["GP"] += total

    ws.merge_cells(start_row=1, start_column=12, end_row=1, end_column=13)
    ws.cell(1,12).value = "Total Cartons"
    _style_title(ws.cell(1,12))
    summary_rows = [
        ("CPT", type_totals["CPT"], LIGHT_BLUE),
        ("OP", type_totals["OP"], LIGHT_ORANGE),
        ("GP", type_totals["GP"], LIGHT_RED),
        ("TOTAL", sum(type_totals.values()), LIGHT_GREEN),
    ]
    r = 2
    for label, value, fill in summary_rows:
        ws.cell(r,12).value = label
        ws.cell(r,13).value = int(value) if abs(value-round(value)) < 1e-9 else round(value,4)
        _style_header(ws.cell(r,12), fill)
        _style_data(ws.cell(r,13), center=True)
        ws.cell(r,13).fill = PatternFill(fill_type="solid", fgColor=fill)
        r += 1

    for _, h in headers_df.sort_values(["ASN No"]).iterrows():
        rows = review_df[review_df["ASN No"] == h["ASN No"]].copy() if review_df is not None and not review_df.empty else pd.DataFrame()
        ws.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=10)
        ws.cell(row_cursor,1).value = f'ASN: {h["ASN No"]}'
        _style_title(ws.cell(row_cursor,1))
        ws.cell(row_cursor+1,1).value = "ETA"
        _style_header(ws.cell(row_cursor+1,1), LIGHT_BLUE)
        ws.cell(row_cursor+1,2).value = h.get("ETA","")
        _style_data(ws.cell(row_cursor+1,2), center=True)

        headers = ["No","Item No","Rev","Quantity","Packing Size","Full Cartons","Loose Qty","Total Cartons","Line No","Note"]
        for c, v in enumerate(headers, 1):
            ws.cell(row_cursor+3,c).value = v
            _style_header(ws.cell(row_cursor+3,c))

        rr = row_cursor + 4
        for j, row in enumerate(rows.to_dict("records"), start=1):
            vals = [j,row.get("Item No"),row.get("Rev"),row.get("Quantity"),row.get("Packing Size"),row.get("Full Cartons"),
                    row.get("Loose Qty"),row.get("Total Cartons"),row.get("Line No"),row.get("Note")]
            for c, v in enumerate(vals, 1):
                ws.cell(rr,c).value = v
                _style_data(ws.cell(rr,c), center=c in [1,3,4,5,6,7,8,9])
            note = str(row.get("Note","") or "")
            if note == "No Packing":
                ws.cell(rr,10).fill = PatternFill(fill_type="solid", fgColor=LIGHT_RED)
            elif note == "Packing Conflict":
                ws.cell(rr,10).fill = PatternFill(fill_type="solid", fgColor=LIGHT_YELLOW)
            rr += 1
        row_cursor = rr + 1

    _auto_width(ws)
