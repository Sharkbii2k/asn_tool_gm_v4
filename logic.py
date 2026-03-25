from __future__ import annotations

from typing import Any
import pandas as pd


def normalize_text(v) -> str:
    return "" if v is None else str(v).strip()


def normalize_rev(v) -> str:
    s = normalize_text(v)
    if s == "":
        return ""
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f)).zfill(2)
    except Exception:
        pass
    m = __import__("re").fullmatch(r"0?(\d)", s)
    return m.group(1).zfill(2) if m else s


def safe_int(v):
    if v in ("", None):
        return None
    try:
        return int(round(float(v)))
    except Exception:
        return None


def safe_float(v):
    if v in ("", None):
        return None
    try:
        return float(v)
    except Exception:
        return None


def line_type_from_line_no(line_no: str) -> str:
    s = (line_no or "").upper().strip()
    if s.startswith("C2"):
        return "CPT"
    if s.startswith("C1"):
        return "OP"
    if s.startswith("GP"):
        return "GP"
    return ""


def docs_to_frames(parsed_docs: list[dict[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    header_rows, line_rows = [], []
    for doc in parsed_docs:
        h = doc["header"]
        header_rows.append({
            "ASN No": h["asn_no"], "File Name": h["file_name"], "Batch": h["batch"],
            "Sold To": h["sold_to"], "Bill To": h["bill_to"], "Ship To": h["ship_to"],
            "Location": h["location"], "ETA": h["eta"], "ETD": h["etd"],
            "ETA Date": h["eta_date"], "ETA Time": h["eta_time"],
        })
        for line in doc["lines"]:
            line_rows.append({
                "ASN No": h["asn_no"], "Seq": line["seq"], "PO No": line["po_no"], "Item No": line["item_no"],
                "Rev": normalize_rev(line["rev"]), "Quantity": line["quantity"], "Uom": line.get("uom") or "",
                "Net Weight (KG)": line.get("net_weight_kg"), "Gross Weight (KG)": line.get("gross_weight_kg"),
                "SO No": line.get("so_no") or "", "Invoice No": line.get("invoice_no") or "", "Line No": line.get("line_no") or "",
            })
    headers_df = pd.DataFrame(header_rows)
    lines_df = pd.DataFrame(line_rows)
    if not headers_df.empty:
        headers_df = headers_df.sort_values(["ASN No"]).reset_index(drop=True)
    if not lines_df.empty:
        lines_df = lines_df.sort_values(["ASN No", "Seq"]).reset_index(drop=True)
    return headers_df, lines_df


def build_single_pack_item_summary(df):
    out = {}
    if df is None or df.empty:
        return out
    tmp = df.copy()
    tmp["Item"] = tmp["Item"].map(normalize_text)
    tmp["Qty"] = tmp["Qty"].map(safe_int)
    tmp = tmp[(tmp["Item"] != "") & tmp["Qty"].notna()]
    for item, g in tmp.groupby("Item", sort=False):
        qtys = sorted({int(q) for q in g["Qty"].tolist() if q})
        out[item] = {"single_qty": qtys[0] if len(qtys) == 1 else None, "conflict": len(qtys) > 1}
    return out


def build_pair_item_summary(df):
    out = {}
    if df is None or df.empty:
        return out
    tmp = df.copy()
    tmp["Item A"] = tmp["Item A"].map(normalize_text)
    tmp["Item B"] = tmp["Item B"].map(normalize_text)
    tmp["Qty"] = tmp["Qty"].map(safe_int)
    tmp = tmp[(tmp["Item A"] != "") & (tmp["Item B"] != "") & tmp["Qty"].notna()]
    tmp["_key"] = tmp.apply(lambda r: frozenset([r["Item A"], r["Item B"]]), axis=1)
    for key, g in tmp.groupby("_key", sort=False):
        qtys = sorted({int(q) for q in g["Qty"].tolist() if q})
        out[key] = {"qty": qtys[0] if len(qtys) == 1 else None, "conflict": len(qtys) > 1}
    return out


def consolidate_for_review(raw_lines_df, single_pack_df, pair_df):
    cols = ["ASN No","PO No","Item No","Rev","Quantity","Uom","Net Weight (KG)","SO No","Invoice No","Line No",
            "Packing Size","Full Cartons","Loose Qty","Total Cartons","Note","_Line Type","_Calc"]
    if raw_lines_df is None or raw_lines_df.empty:
        return pd.DataFrame(columns=cols)

    grouped_rows = []
    grouped = raw_lines_df.groupby(["ASN No", "Item No", "Rev"], dropna=False, sort=False)
    for (asn, item, rev), g in grouped:
        quantity = pd.to_numeric(g["Quantity"], errors="coerce").fillna(0).sum()
        net_weight = pd.to_numeric(g["Net Weight (KG)"], errors="coerce").fillna(0).sum()
        line_nos = [normalize_text(v) for v in g["Line No"].tolist() if normalize_text(v)]
        grouped_rows.append({
            "ASN No": normalize_text(asn),
            "PO No": ", ".join(dict.fromkeys([normalize_text(v) for v in g["PO No"].tolist() if normalize_text(v)])),
            "Item No": normalize_text(item),
            "Rev": normalize_rev(rev),
            "Quantity": int(round(quantity)) if abs(quantity - round(quantity)) < 1e-9 else quantity,
            "Uom": normalize_text(g["Uom"].iloc[0]),
            "Net Weight (KG)": round(net_weight, 5) if net_weight else None,
            "SO No": ", ".join(dict.fromkeys([normalize_text(v) for v in g["SO No"].tolist() if normalize_text(v)])),
            "Invoice No": ", ".join(dict.fromkeys([normalize_text(v) for v in g["Invoice No"].tolist() if normalize_text(v)])),
            "Line No": ", ".join(dict.fromkeys(line_nos)),
            "Packing Size": None, "Full Cartons": None, "Loose Qty": None, "Total Cartons": None, "Note": "",
            "_Line Type": line_type_from_line_no(line_nos[0] if line_nos else ""), "_Calc": "Single",
        })
    return recalc_from_review(pd.DataFrame(grouped_rows), single_pack_df, pair_df)


def _apply_single_calc(df, idx, packing_size):
    qty = safe_float(df.at[idx, "Quantity"]) or 0
    full = int(qty // packing_size)
    loose = qty % packing_size
    loose_display = int(loose) if abs(loose - round(loose)) < 1e-9 else round(loose, 4)
    total = full + (1 if loose > 0 else 0)
    df.at[idx, "Packing Size"] = packing_size
    df.at[idx, "Full Cartons"] = full
    df.at[idx, "Loose Qty"] = loose_display
    df.at[idx, "Total Cartons"] = total
    df.at[idx, "_Calc"] = "Single"


def recalc_from_review(edited_df, single_pack_df, pair_df):
    if edited_df is None or edited_df.empty:
        return edited_df

    df = edited_df.copy()
    single_item = build_single_pack_item_summary(single_pack_df)
    pair_map = build_pair_item_summary(pair_df)

    if "_Line Type" not in df.columns:
        df["_Line Type"] = df["Line No"].fillna("").map(line_type_from_line_no)
    if "_Calc" not in df.columns:
        df["_Calc"] = "Single"

    # Single pass
    for idx in df.index:
        item = normalize_text(df.at[idx, "Item No"])
        df.at[idx, "Rev"] = normalize_rev(df.at[idx, "Rev"])
        manual_pack = safe_int(df.at[idx, "Packing Size"])
        item_meta = single_item.get(item, {})
        conflict = item_meta.get("conflict", False)
        pack = manual_pack if manual_pack and manual_pack > 0 else item_meta.get("single_qty")
        if pack and not conflict:
            _apply_single_calc(df, idx, pack)
            df.at[idx, "Note"] = ""
        else:
            df.at[idx, "Packing Size"] = None
            df.at[idx, "Full Cartons"] = None
            df.at[idx, "Loose Qty"] = None
            df.at[idx, "Total Cartons"] = None
            df.at[idx, "Note"] = "Packing Conflict" if conflict else "No Packing"

    # Pair override - rows are always adjacent pairs per user rule
    for asn, g in df.groupby("ASN No", sort=False):
        rows = list(g.index)
        i = 0
        while i < len(rows) - 1:
            idx_a = rows[i]
            idx_b = rows[i + 1]
            item_a = normalize_text(df.at[idx_a, "Item No"])
            item_b = normalize_text(df.at[idx_b, "Item No"])
            key = frozenset([item_a, item_b])
            meta = pair_map.get(key)
            if meta and not meta.get("conflict") and meta.get("qty"):
                qty_a = safe_float(df.at[idx_a, "Quantity"]) or 0
                qty_b = safe_float(df.at[idx_b, "Quantity"]) or 0
                pair_qty = meta["qty"]
                full = int(min(qty_a, qty_b) // pair_qty)
                rem_a = qty_a % pair_qty
                rem_b = qty_b % pair_qty
                loose_carton = 1 if (rem_a > 0 and rem_b > 0) else 0
                total = full + loose_carton
                loose_display = min(rem_a, rem_b) if loose_carton else 0
                for idx in [idx_a, idx_b]:
                    df.at[idx, "Packing Size"] = pair_qty
                    df.at[idx, "Full Cartons"] = full
                    df.at[idx, "Loose Qty"] = loose_display
                    df.at[idx, "Total Cartons"] = total
                    df.at[idx, "_Calc"] = "Pair"
                    df.at[idx, "Note"] = ""
                i += 2
            else:
                i += 1

    return df


def compute_summary(review_df, headers_df):
    review_df = review_df.copy() if review_df is not None else pd.DataFrame()
    out = {"total_asn": 0, "cpt": 0, "op": 0, "gp": 0, "unique_items": 0, "total_qty": 0, "total_cartons": 0, "missing_packing": 0}
    if headers_df is not None and not headers_df.empty:
        out["total_asn"] = int(headers_df["ASN No"].nunique())
    if review_df is None or review_df.empty:
        return out
    review_df["_Line Type"] = review_df.get("_Line Type", review_df["Line No"].fillna("").map(line_type_from_line_no))
    for asn, g in review_df.groupby("ASN No"):
        types = set(g["_Line Type"].dropna().tolist())
        if "CPT" in types: out["cpt"] += 1
        if "OP" in types: out["op"] += 1
        if "GP" in types: out["gp"] += 1
    out["unique_items"] = review_df[["Item No", "Rev"]].drop_duplicates().shape[0]
    out["total_qty"] = int(pd.to_numeric(review_df["Quantity"], errors="coerce").fillna(0).sum())
    out["total_cartons"] = float(pd.to_numeric(review_df["Total Cartons"], errors="coerce").fillna(0).sum())
    out["missing_packing"] = int((review_df["Note"].fillna("") == "No Packing").sum())
    return out


def earliest_eta(headers_df):
    if headers_df is None or headers_df.empty or "ETA" not in headers_df.columns:
        return ""
    vals = [normalize_text(v) for v in headers_df["ETA"].tolist() if normalize_text(v)]
    return min(vals) if vals else ""
