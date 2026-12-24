"""Formato y mapas de calor; los datos originales permanecen numéricos e intactos."""
from datetime import datetime,date
import numbers
import math
import pandas as pd
from bodegas_palette import space_color

MONTHS=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
YEAR_COLUMNS={'año','year','año caja','año contable','año_sel'}
RISK_COLUMNS={'saldo','vencido','pendiente','por cobrar','por pagar','por cobrar conciliado','por cobrar / saldo bruto','por pagar / saldo vigente','sin pagar inicial','saldo anterior'}


def number(value,percent=False):
    if pd.isna(value):return '—'
    return f'{value:,.0f}'.replace(',','.')+('%' if percent else '')


def numeric_columns(frame):
    return [col for col in frame.columns if pd.api.types.is_numeric_dtype(frame[col]) and not pd.api.types.is_bool_dtype(frame[col]) or
        (frame[col].notna().any() and all(isinstance(v,numbers.Real) and not isinstance(v,bool) for v in frame[col].dropna()))]


def date_value(value,monthly=False):
    if pd.isna(value):return '—'
    if not isinstance(value,(pd.Timestamp,datetime,date)):return str(value)
    value=pd.Timestamp(value)
    return f'{MONTHS[value.month-1]} {value.year}' if monthly else value.strftime('%d-%m-%Y')


def formatters(frame):
    mapping={}
    for col in numeric_columns(frame):
        if str(col).lower() in YEAR_COLUMNS:
            mapping[col]=lambda v:'—' if pd.isna(v) else str(round(v))
        elif col in ('Participación','Peso'):
            mapping[col]=lambda v:number(v,True)
        else:mapping[col]=number
    for col in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[col]):
            monthly=str(col).lower() in ('mes','período','periodo','mes original','mes contable')
            mapping[col]=lambda v,monthly=monthly:date_value(v,monthly)
    return mapping


def blend(base,amount):
    base=base.lstrip('#');rgb=[int(base[i:i+2],16) for i in (0,2,4)]
    return '#'+''.join(f'{round(255*(1-amount)+v*amount):02x}' for v in rgb)


def cell_styles(series,numeric=False):
    name=str(series.name).lower()
    values=pd.to_numeric(series,errors='coerce') if numeric else None
    scale=float(values.abs().max()) if numeric and values.notna().any() else 0.0
    styles=[]
    for position,value in enumerate(series):
        background='#ffffff' if position%2==0 else '#FFFFFF'
        weight='400';color='#0C3025'
        if name=='bodega' and pd.notna(value):
            background=blend(space_color(str(value)),.16);weight='600'
        elif name=='tramo' and pd.notna(value):
            background={'Por vencer':'#E1E5CD','1–30 días':'#F7E5D6','31–60 días':'#F1D1B5','61–90 días':'#F1B49C','Más de 90 días':'#EBA18D'}.get(str(value),background)
            weight='600'
        elif numeric and name not in YEAR_COLUMNS and pd.notna(value):
            magnitude=abs(float(value))
            if magnitude:
                intensity=.12+.44*math.sqrt(magnitude/scale) if scale else .12
                base='#EE4129' if value<0 else '#D98554' if name in RISK_COLUMNS else '#437555'
                background=blend(base,min(intensity,.64));weight='600' if name in RISK_COLUMNS else '400'
            else:color='#899174'
        styles.append(f'background-color:{background};color:{color};font-weight:{weight};border-bottom:1px solid #DCE4DE')
    return styles


def styled_table(frame):
    numeric=set(numeric_columns(frame))
    return (frame.style.format(formatters(frame),na_rep='—')
        .apply(lambda series:cell_styles(series,series.name in numeric),axis=0)
        .set_table_styles([{'selector':'th','props':[('background-color','#FFFFFF'),('color','#3D6650'),('font-weight','600'),('padding','10px')]},
                           {'selector':'td','props':[('padding','9px 10px'),('font-variant-numeric','tabular-nums')]}]))
