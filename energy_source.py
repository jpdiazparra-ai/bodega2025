"""Lectura del libro eléctrico original, sin recalcular sus fórmulas."""
import pandas as pd
from io import BytesIO
ENERGY_SOURCE_URL='https://docs.google.com/spreadsheets/d/e/2PACX-1vSm1GzFOATXqiYiGSKUZWZ5C2dE9nXv7bTtR3XmchtWhC9ZRMRK5OGDQfZhb624dA/pub?output=xlsx'

def _clean_header_list(row_vals: list) -> list[str]:
    out = []
    for v in row_vals:
        if pd.isna(v):
            break
        out.append(str(v).strip())
    return out

def _dedupe_cols(cols: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for c in cols:
        if c in seen:
            seen[c] += 1
            out.append(f'{c}.{seen[c]}')
        else:
            seen[c] = 0
            out.append(c)
    return out

def _parse_mes_sheet(df_raw: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if df_raw is None or df_raw.empty or df_raw.shape[1] == 0:
        empty_ig = pd.DataFrame(columns=['Parámetro', 'Valor', 'Unidad'])
        empty_bc = pd.DataFrame(columns=['Concepto', 'Monto $'])
        return {'inputs_generales': empty_ig, 'boleta_cge': empty_bc, 'inputs_bodega': pd.DataFrame(), 'liquidacion': pd.DataFrame()}

    def _slice_cols(start: int, stop: int) -> pd.DataFrame:
        start = max(0, start)
        stop = min(df_raw.shape[1], stop)
        if start >= stop:
            return pd.DataFrame()
        return df_raw.iloc[:, start:stop].copy()

    def _pad_or_trim_columns(df_in: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
        df_out = df_in.copy()
        target = len(cols)
        if df_out.shape[1] < target:
            for i in range(target - df_out.shape[1]):
                df_out[f'__pad_{i}'] = pd.NA
        df_out = df_out.iloc[:, :target]
        df_out.columns = cols
        return df_out

    def _find_row_any(label: str) -> int | None:
        txt = df_raw.astype(str).apply(lambda s: s.str.strip())
        hits = txt.apply(lambda row: row.str.contains(label, case=False, na=False).any(), axis=1)
        if hits.any():
            return int(hits.idxmax())
        return None

    def _slice_until_blank(start_row: int, col_idx: int, col_slice: slice) -> pd.DataFrame:
        end = len(df_raw)
        for i in range(start_row, len(df_raw)):
            v = df_raw.iloc[i, col_idx] if col_idx < df_raw.shape[1] else None
            if pd.isna(v) or str(v).strip() == '':
                end = i
                break
            txt = str(v).upper()
            if 'INPUTS POR BODEGA' in txt or 'LIQUIDACIÓN POR BODEGA' in txt:
                end = i
                break
        return df_raw.iloc[start_row:end, col_slice].copy()
    row_ig = _find_row_any('INPUTS GENERALES')
    if row_ig is not None:
        ig = _slice_until_blank(row_ig + 1, 0, slice(0, 3))
    else:
        ig = _slice_cols(0, 3).iloc[3:8].copy()
    ig = _pad_or_trim_columns(ig, ['Parámetro', 'Valor', 'Unidad'])
    ig = ig.dropna(how='all')
    row_bc = _find_row_any('BOLETA CGE')
    if row_bc is not None:
        bc = _slice_until_blank(row_bc + 2, 5, slice(5, 7))
    else:
        bc = _slice_cols(5, 7).iloc[4:9].copy()
    bc = _pad_or_trim_columns(bc, ['Concepto', 'Monto $'])
    bc = bc.dropna(how='all')

    def _find_row(label: str) -> int | None:
        col0 = df_raw.iloc[:, 0].astype(str)
        hits = col0.str.contains(label, case=False, na=False)
        if hits.any():
            return int(hits.idxmax())
        return None

    def _slice_section(start_row: int) -> pd.DataFrame:
        end = len(df_raw)
        col0 = df_raw.iloc[:, 0]
        for i in range(start_row, len(df_raw)):
            v = col0.iloc[i]
            if pd.isna(v):
                end = i
                break
            if isinstance(v, str) and ('LIQUIDACIÓN POR BODEGA' in v.upper() or 'INPUTS POR BODEGA' in v.upper()):
                if i != start_row:
                    end = i
                    break
        return df_raw.iloc[start_row:end]
    row_inputs = _find_row('INPUTS POR BODEGA')
    if row_inputs is not None:
        hdr_row = row_inputs + 1
        data_row = row_inputs + 2
        hdr_in = _clean_header_list(df_raw.iloc[hdr_row, 0:15].tolist())
        hdr_in = _dedupe_cols(hdr_in)
        if hdr_in:
            data_in = _slice_section(data_row).iloc[:, 0:len(hdr_in)].copy()
            data_in.columns = hdr_in
        else:
            data_in = pd.DataFrame()
    else:
        hdr_in = _clean_header_list(df_raw.iloc[11, 0:9].tolist()) if len(df_raw) > 11 else []
        hdr_in = _dedupe_cols(hdr_in)
        if hdr_in:
            data_in = df_raw.iloc[12:20, 0:len(hdr_in)].copy()
            data_in.columns = hdr_in
        else:
            data_in = pd.DataFrame()
    row_liq = _find_row('LIQUIDACIÓN POR BODEGA')
    if row_liq is not None:
        hdr_row = row_liq + 1
        data_row = row_liq + 2
        hdr_liq = _clean_header_list(df_raw.iloc[hdr_row, 0:20].tolist())
        hdr_liq = _dedupe_cols(hdr_liq)
        if hdr_liq:
            data_liq = _slice_section(data_row).iloc[:, 0:len(hdr_liq)].copy()
            data_liq.columns = hdr_liq
        else:
            data_liq = pd.DataFrame()
    else:
        hdr_liq = _clean_header_list(df_raw.iloc[22, 0:15].tolist()) if len(df_raw) > 22 else []
        hdr_liq = _dedupe_cols(hdr_liq)
        if hdr_liq:
            data_liq = df_raw.iloc[23:31, 0:len(hdr_liq)].copy()
            data_liq.columns = hdr_liq
        else:
            data_liq = pd.DataFrame()
    return {'inputs_generales': ig, 'boleta_cge': bc, 'inputs_bodega': data_in, 'liquidacion': data_liq}

def parse_energy(content):
    sheets=pd.read_excel(BytesIO(content),sheet_name=None)
    parsed={}
    for name,raw in sheets.items():
        raw=raw.copy();raw.columns=[str(c).strip() for c in raw.columns]
        frame=_parse_mes_sheet(raw)
        if not frame['inputs_bodega'].empty or not frame['liquidacion'].empty:parsed[name]=frame
    if not parsed:raise ValueError('El libro no contiene liquidaciones eléctricas válidas.')
    return parsed
