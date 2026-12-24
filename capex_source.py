"""Fuente Capex compartida; misma normalización que la pestaña existente."""
from io import BytesIO
from urllib.request import urlopen
import pandas as pd
CAPEX_SOURCE_URL='https://docs.google.com/spreadsheets/d/e/2PACX-1vSuoX_V5rYls-pBu7F3_VP2APS3FL7-eYbn9uDWUGJQZbxNfQTm9gRlyDlE69wWJjsDQpDzi2lt31Ak/pub?gid=1467494223&single=true&output=csv'


def parse_capex(raw):
    df_capex = raw.copy()
    df_capex.columns = [str(c).strip() for c in df_capex.columns]
    df_capex = df_capex.dropna(axis=1, how="all")

    expected_cols = ["Año", "Periodo", "Situación", "CCCC", "Estado", "Monto"]
    for col in expected_cols:
        if col not in df_capex.columns:
            df_capex[col] = pd.NA
    df_capex = df_capex[expected_cols].copy()

    month_map = {
        "enero": 1,
        "febrero": 2,
        "marzo": 3,
        "abril": 4,
        "mayo": 5,
        "junio": 6,
        "julio": 7,
        "agosto": 8,
        "septiembre": 9,
        "setiembre": 9,
        "octubre": 10,
        "noviembre": 11,
        "diciembre": 12,
    }
    df_capex["Año"] = pd.to_numeric(df_capex["Año"], errors="coerce").astype("Int64")
    df_capex["Periodo"] = df_capex["Periodo"].astype(str).str.strip()
    df_capex["Mes_num"] = df_capex["Periodo"].str.lower().map(month_map)
    df_capex["Periodo_ref"] = pd.to_datetime(
        dict(
            year=df_capex["Año"].fillna(1900).astype(int),
            month=df_capex["Mes_num"].fillna(1).astype(int),
            day=1,
        ),
        errors="coerce",
    )
    df_capex.loc[df_capex["Año"].isna() | df_capex["Mes_num"].isna(), "Periodo_ref"] = pd.NaT
    df_capex["Monto"] = pd.to_numeric(
        df_capex["Monto"].astype(str).str.replace(r"[^\d\.-]", "", regex=True),
        errors="coerce",
    )
    for col in ["Situación", "CCCC", "Estado"]:
        df_capex[col] = df_capex[col].astype(str).str.strip()
    df_capex["Estado_norm"] = df_capex["Estado"].str.upper()
    df_capex["CCCC_norm"] = df_capex["CCCC"].str.upper()
    df_capex = df_capex.dropna(subset=["Año", "Periodo_ref", "Monto"])
    return df_capex



def load_capex(url=CAPEX_SOURCE_URL):
    with urlopen(url,timeout=40) as response:
        frame=parse_capex(pd.read_csv(BytesIO(response.read())))
    frame.attrs['source_url']=url
    return frame
