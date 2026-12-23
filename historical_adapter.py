"""Adapta el histórico para comparar registros anteriores a 2027 con el presupuesto."""
import re
import unicodedata
import pandas as pd
from bodegas_sources import COMPONENTS, BASE_COLUMNS

HISTORY_URL = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vSuoX_V5rYls-pBu7F3_VP2APS3FL7-eYbn9uDWUGJQZbxNfQTm9gRlyDlE69wWJjsDQpDzi2lt31Ak/pub?gid=1154929321&single=true&output=csv'


def normalize_history(history):
    data = history.copy()
    data.columns = data.columns.astype(str).str.strip()
    data['Fecha'] = pd.to_datetime(data['Fecha'], errors='coerce', dayfirst=True)
    if not pd.api.types.is_numeric_dtype(data['Monto']):
        data['Monto'] = pd.to_numeric(data['Monto'].astype(str).str.replace(r'[^\d.\-]', '', regex=True), errors='coerce')
    year = pd.to_numeric(data.get('Año'), errors='coerce').fillna(data['Fecha'].dt.year)
    month = pd.to_numeric(data['Mes'].astype(str).str.extract(r'(\d{1,2})', expand=False), errors='coerce').fillna(data['Fecha'].dt.month)
    data['Periodo'] = pd.to_datetime(dict(year=year, month=month, day=1), errors='coerce')
    data = data.loc[data['Periodo'].dt.year.lt(2027) & data['Monto'].notna()].copy()
    for col in ['CC','CC1','Sit','Responsable','Obs','Esp']:
        data[col] = data[col].fillna('').astype(str).str.strip()
    data['CC'] = data['CC'].str.upper()
    data = data.loc[data['CC'].isin(['INGRESO','EGRESO'])].copy()
    data['Sit'] = data['Sit'].str.upper()
    data['Esp'] = data['Esp'].str.replace(r'\.0$', '', regex=True).str.upper()
    data['Bodega'] = data['Esp'].map(lambda s: f'E-{s}' if s.isdigit() else s)
    return data


def combine_sources(source, history=None):
    tables = {k:v.copy() for k,v in source.items()}
    for key in ['Cargos','Egresos','caja']:
        tables[key]['Origen'] = 'Presupuesto 2027+' if key != 'caja' else 'Caja 2027+'
    if history is None or history.empty:
        return tables
    data = normalize_history(history)
    charges, expenses, cash = [], [], []
    def norm(text):
        return ''.join(c for c in unicodedata.normalize('NFD',text.lower()) if not unicodedata.combining(c))
    for idx,row in data.iterrows():
        amount = abs(float(row['Monto']))
        date = row['Fecha'] if pd.notna(row['Fecha']) else row['Periodo']
        paid = row['Sit'] == 'PAGADO'
        abono = row['Sit'].startswith('ABONO')
        pending = row['Sit'] == 'NO PAGADO'
        if row['CC'] == 'INGRESO' and not abono and (paid or pending):
            category = norm(row['CC1'])
            concept = 'Otros'
            if category == 'arriendo' and norm(row['Obs']) == 'canon mensual': concept = 'Canon'
            elif category == 'gasto comun': concept = 'Gasto común'
            elif category == 'electricidad': concept = 'Electricidad'
            elif category == 'seguridad': concept = 'Seguridad'
            charge = {'Mes':row['Periodo'],'Vence':date,'Bodega':row['Bodega'],'Arrendatario':row['Responsable'],
                **dict.fromkeys(COMPONENTS,0.0),concept:amount,'Total':amount,'Por cobrar':amount if pending else 0.0,
                'A favor':0.0,'Estado':row['Sit'],'Origen':'Histórico','Referencia':f'H-{idx}'}
            charges.append(charge)
        if row['CC'] == 'EGRESO' and (paid or pending):
            expenses.append({'ID':f'H-{idx}','Período':row['Periodo'],'Vencimiento':date,'Bodega':row['Bodega'],
                'Responsable / concepto':row['Responsable'],'Categoría':row['CC1'],'Monto CLP':amount,
                'Saldo':amount if pending else 0.0,'Estado':row['Sit'],'Detalle':row['Obs'],'Origen':'Histórico'})
        if paid or (abono and row['CC'] == 'INGRESO'):
            item={col:row.get(col,pd.NA) for col in BASE_COLUMNS}
            item.update(Fecha=date,Esp=row['Bodega'].removeprefix('E-'),Monto=amount if row['CC']=='INGRESO' else -amount,
                Fuente='Histórico original',Referencia=f'H-{idx}',Origen='Histórico',Sit=row['Sit'])
            cash.append(item)
    # El histórico no publica la aplicación de abonos por factura. Se conserva
    # el saldo bruto NO PAGADO y se informa el abono aparte, sin asignarlo a ciegas.
    for key, rows in [('Cargos',charges),('Egresos',expenses),('caja',cash)]:
        if rows:
            tables[key] = pd.DataFrame(rows) if tables[key].empty else pd.concat([pd.DataFrame(rows),tables[key]],ignore_index=True)
    return tables
