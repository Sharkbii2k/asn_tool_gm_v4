from __future__ import annotations

import os
import re
from io import BytesIO
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(exist_ok=True)

SINGLE_PATH = DATA_DIR / "packing_master.xlsx"
PAIR_PATH = DATA_DIR / "pair_master.xlsx"

SINGLE_COLS = ["Item", "Rev", "Qty"]
PAIR_COLS = ["Item A", "Rev A", "Item B", "Rev B", "Qty"]


def normalize_rev(v):
    if v in (None, ""):
        return ""
    s = str(v).strip()
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f)).zfill(2)
    except Exception:
        pass
    m = re.fullmatch(r"0?(\d)", s)
    return m.group(1).zfill(2) if m else s


def _read_upload(upload_bytes: bytes, filename: str) -> pd.DataFrame:
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".csv":
        return pd.read_csv(BytesIO(upload_bytes))
    return pd.read_excel(BytesIO(upload_bytes))


def _ensure_single(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy() if df is not None else pd.DataFrame()
    for c in SINGLE_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[SINGLE_COLS].fillna("")
    df["Rev"] = df["Rev"].map(normalize_rev)
    return df


def _ensure_pair(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy() if df is not None else pd.DataFrame()
    for c in PAIR_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[PAIR_COLS].fillna("")
    df["Rev A"] = df["Rev A"].map(normalize_rev)
    df["Rev B"] = df["Rev B"].map(normalize_rev)
    return df


def ensure_files():
    if not SINGLE_PATH.exists():
        pd.DataFrame(columns=SINGLE_COLS).to_excel(SINGLE_PATH, index=False)
    if not PAIR_PATH.exists():
        pd.DataFrame(columns=PAIR_COLS).to_excel(PAIR_PATH, index=False)


def load_single_df() -> pd.DataFrame:
    ensure_files()
    try:
        df = pd.read_excel(SINGLE_PATH)
    except Exception:
        df = pd.DataFrame(columns=SINGLE_COLS)
    return _ensure_single(df)


def save_single_df(df: pd.DataFrame):
    ensure_files()
    out = _ensure_single(df)
    out = out[out["Item"].astype(str).str.strip() != ""]
    out = out.drop_duplicates(subset=["Item", "Rev"], keep="last").sort_values(["Item", "Rev"]).reset_index(drop=True)
    out.to_excel(SINGLE_PATH, index=False)


def load_pair_df() -> pd.DataFrame:
    ensure_files()
    try:
        df = pd.read_excel(PAIR_PATH)
    except Exception:
        df = pd.DataFrame(columns=PAIR_COLS)
    return _ensure_pair(df)


def save_pair_df(df: pd.DataFrame):
    ensure_files()
    out = _ensure_pair(df)
    out = out[(out["Item A"].astype(str).str.strip() != "") & (out["Item B"].astype(str).str.strip() != "")]
    out = out.drop_duplicates(subset=["Item A", "Rev A", "Item B", "Rev B"], keep="last").sort_values(
        ["Item A", "Rev A", "Item B", "Rev B"]
    ).reset_index(drop=True)
    out.to_excel(PAIR_PATH, index=False)


def import_single(upload_bytes: bytes, filename: str, mode: str = "append") -> pd.DataFrame:
    df = _read_upload(upload_bytes, filename).fillna("")
    cols = {str(c).strip().lower(): c for c in df.columns}
    out = pd.DataFrame({
        "Item": df[cols["item"]] if "item" in cols else "",
        "Rev": df[cols["rev"]] if "rev" in cols else "",
        "Qty": df[cols["qty"]] if "qty" in cols else df[cols["quantity"]] if "quantity" in cols else "",
    }).fillna("")
    merged = out if mode == "replace" else pd.concat([load_single_df(), out], ignore_index=True)
    save_single_df(merged)
    return load_single_df()


def import_pair(upload_bytes: bytes, filename: str, mode: str = "append") -> pd.DataFrame:
    df = _read_upload(upload_bytes, filename).fillna("")
    cols = {str(c).strip().lower(): c for c in df.columns}
    out = pd.DataFrame({
        "Item A": df[cols["item a"]] if "item a" in cols else "",
        "Rev A": df[cols["rev a"]] if "rev a" in cols else "",
        "Item B": df[cols["item b"]] if "item b" in cols else "",
        "Rev B": df[cols["rev b"]] if "rev b" in cols else "",
        "Qty": df[cols["qty"]] if "qty" in cols else df[cols["quantity"]] if "quantity" in cols else "",
    }).fillna("")
    merged = out if mode == "replace" else pd.concat([load_pair_df(), out], ignore_index=True)
    save_pair_df(merged)
    return load_pair_df()
