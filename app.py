# -*- coding: utf-8 -*-
"""
マンセル値 → CIELAB 一括変換アプリ
Munsell renotation data (Newhall et al., 1943) + ASTM D1535 に基づく変換
計算エンジン: Colour (colour-science)
"""

import io

import numpy as np
import pandas as pd
import streamlit as st
import colour

# ---------------------------------------------------------------
# 変換ロジック
# ---------------------------------------------------------------
ILL = colour.CCS_ILLUMINANTS["CIE 1931 2 Degree Standard Observer"]

# 列名のゆれを吸収(日本語ヘッダーにも対応)
HUE_ALIASES = {"hue", "h", "色相"}
VALUE_ALIASES = {"value", "v", "明度"}
CHROMA_ALIASES = {"chroma", "c", "彩度"}


def find_column(columns, aliases):
    for col in columns:
        if str(col).strip().lower() in aliases:
            return col
    return None


def to_munsell_str(hue, value, chroma):
    """H/V/C の3値から colour-science 用のマンセル表記文字列を組み立てる"""
    h = str(hue).strip().upper().replace("　", "").replace(" ", "")
    v = float(value)
    if h == "N":
        return f"N{v:g}"
    c = float(chroma)
    if c == 0:
        return f"N{v:g}"
    return f"{h} {v:g}/{c:g}"


def munsell_to_xyz(munsell_str):
    xyY = colour.munsell_colour_to_xyY(munsell_str)
    return colour.xyY_to_XYZ(xyY)


def xyz_to_lab(XYZ, target_illuminant):
    if target_illuminant == "C":
        return colour.XYZ_to_Lab(XYZ, illuminant=ILL["C"])
    # D65: Bradford 変換で色順応してから Lab 化
    XYZ_d65 = colour.adaptation.chromatic_adaptation(
        XYZ,
        colour.xy_to_XYZ(ILL["C"]),
        colour.xy_to_XYZ(ILL["D65"]),
        transform="Bradford",
    )
    return colour.XYZ_to_Lab(XYZ_d65, illuminant=ILL["D65"])


def xyz_to_hex(XYZ):
    """画面表示用のスウォッチ色(sRGB近似)"""
    rgb = np.clip(colour.XYZ_to_sRGB(XYZ, illuminant=ILL["C"]), 0, 1)
    r, g, b = (rgb * 255).astype(int)
    return f"#{r:02X}{g:02X}{b:02X}"


def convert_dataframe(df, hue_col, value_col, chroma_col, target_illuminant):
    records = []
    for _, row in df.iterrows():
        rec = {"munsell": "", "L*": np.nan, "a*": np.nan, "b*": np.nan,
               "swatch": "", "status": ""}
        try:
            m = to_munsell_str(row[hue_col], row[value_col], row[chroma_col])
            rec["munsell"] = m
            XYZ = munsell_to_xyz(m)
            L, a, b = xyz_to_lab(XYZ, target_illuminant)
            rec.update({"L*": round(L, 2), "a*": round(a, 2),
                        "b*": round(b, 2), "swatch": xyz_to_hex(XYZ),
                        "status": "OK"})
        except Exception as e:
            rec["status"] = f"エラー: {e}"
        records.append(rec)
    return pd.DataFrame(records)


# ---------------------------------------------------------------
# 画面
# ---------------------------------------------------------------
st.set_page_config(page_title="マンセル→CIELAB 変換", page_icon="🎨",
                   layout="centered")

st.title("🎨 マンセル値 → CIELAB 一括変換")
st.caption(
    "マンセル再規定データ(Newhall et al., 1943)と ASTM D1535 に基づき、"
    "マンセル表色系の値を CIELAB 座標に変換します。"
    "計算には Colour (colour-science) を使用しています。"
)

# --- 使い方 ---
with st.expander("📋 使い方(はじめての方はこちら)", expanded=False):
    st.markdown(
        """
1. 下の **テンプレート** をダウンロードし、Excel で開いて値を入力します
2. 列は3つ: **hue**(色相)・**value**(明度)・**chroma**(彩度)
   - 例: `5R` / `4` / `14` 、 `2.5YR` / `6` / `8`
   - 無彩色は hue に `N` 、chroma に `0` を入れてください
3. 保存したファイルを下にドラッグ&ドロップすると自動で変換されます
4. 結果を CSV または Excel でダウンロードできます
        """
    )
    template = pd.DataFrame(
        {"hue": ["5R", "10YR", "2.5PB", "N"],
         "value": [4, 8, 3, 5],
         "chroma": [14, 2, 6, 0]}
    )
    buf = io.BytesIO()
    template.to_excel(buf, index=False)
    st.download_button("⬇️ 入力テンプレート (Excel) をダウンロード",
                       data=buf.getvalue(),
                       file_name="munsell_template.xlsx",
                       mime="application/vnd.openxmlformats-officedocument"
                            ".spreadsheetml.sheet")

# --- 変換条件 ---
illum_label = st.radio(
    "出力する CIELAB の基準光源",
    ["C光源・2°視野(マンセル再規定データの標準条件)",
     "D65・2°視野(Bradford 色順応変換を適用)"],
    index=0,
)
target_illuminant = "C" if illum_label.startswith("C") else "D65"

# --- ファイルアップロード ---
uploaded = st.file_uploader(
    "Excel (.xlsx) または CSV ファイルをここにドラッグ&ドロップ",
    type=["xlsx", "xls", "csv"],
)

if uploaded is not None:
    try:
        if uploaded.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded)
        else:
            df = pd.read_excel(uploaded)
    except Exception as e:
        st.error(f"ファイルを読み込めませんでした: {e}")
        st.stop()

    hue_col = find_column(df.columns, HUE_ALIASES)
    value_col = find_column(df.columns, VALUE_ALIASES)
    chroma_col = find_column(df.columns, CHROMA_ALIASES)

    if not all([hue_col, value_col, chroma_col]):
        st.error(
            "列が見つかりません。1行目の見出しを "
            "**hue / value / chroma**(または 色相 / 明度 / 彩度)"
            "にしてください。"
        )
        st.dataframe(df.head())
        st.stop()

    df = df.dropna(subset=[hue_col, value_col], how="all")
    with st.spinner(f"{len(df)} 件を変換中..."):
        result = convert_dataframe(df, hue_col, value_col, chroma_col,
                                   target_illuminant)

    out = pd.concat(
        [df[[hue_col, value_col, chroma_col]].reset_index(drop=True),
         result[["munsell", "L*", "a*", "b*", "status"]]], axis=1)

    n_ok = (result["status"] == "OK").sum()
    n_ng = len(result) - n_ok
    if n_ng == 0:
        st.success(f"✅ {n_ok} 件すべて変換しました")
    else:
        st.warning(f"⚠️ {n_ok} 件を変換、{n_ng} 件はエラーです"
                   "(status 列を確認してください)")

    # --- プレビュー(色見本つき) ---
    def style_swatch(row_idx):
        hexv = result.loc[row_idx, "swatch"]
        return hexv if hexv else "#FFFFFF"

    preview = out.copy()
    preview.insert(0, "色", ["" for _ in range(len(preview))])
    styled = preview.style.apply(
        lambda s: [f"background-color: {style_swatch(i)}"
                   if s.name == "色" else "" for i in s.index],
        axis=0,
    )
    st.dataframe(styled, use_container_width=True)

    # --- ダウンロード ---
    col1, col2 = st.columns(2)
    csv_bytes = out.to_csv(index=False).encode("utf-8-sig")
    col1.download_button("⬇️ 結果を CSV でダウンロード", data=csv_bytes,
                         file_name="munsell_to_lab.csv", mime="text/csv")
    xbuf = io.BytesIO()
    out.to_excel(xbuf, index=False)
    col2.download_button("⬇️ 結果を Excel でダウンロード",
                         data=xbuf.getvalue(),
                         file_name="munsell_to_lab.xlsx",
                         mime="application/vnd.openxmlformats-officedocument"
                              ".spreadsheetml.sheet")

    st.caption(
        f"変換条件: マンセル再規定データ + ASTM D1535 補間 / "
        f"{'C光源・2°視野' if target_illuminant == 'C' else 'D65・2°視野(Bradford色順応)'} / "
        f"Colour v{colour.__version__}"
    )
