"""Lector exclusivo del documento consolidado, con saldos conciliados publicados."""
from io import BytesIO
from urllib.request import urlopen
import re
import pandas as pd
from bodegas_sources import COMPONENTS, BASE_COLUMNS, REQUIRED, workbook_url, clp

SOURCE_URL='https://docs.google.com/spreadsheets/d/e/2PACX-1vRUlp_Ln7kok_FHAFCvQnWeQodtWFjMEgDOE_8iVr48e5BQPICRFDRkFklGM8ynUA/pub?output=csv'


def read_table(raw, required):
    header=next((i for i,row in raw.iterrows() if set(required).issubset({str(v).strip() for v in row if pd.notna(v)})),None)
    if header is None:
        raise ValueError(f'No se encontró el encabezado esperado: {required}.')
    seen={};names=[]
    for value in raw.iloc[header]:
        name=str(value).strip() if pd.notna(value) else '_vacia'
        count=seen.get(name,0);seen[name]=count+1
        names.append(name if not count else f'{name} (origen {count})')
    table=raw.iloc[header+1:].copy()
    table.columns=names
    return table.loc[:,~table.columns.str.startswith('_vacia')].dropna(how='all').copy()


def parse_consolidated(content):
    tables={}
    with pd.ExcelFile(content) as book:
        for name,required in REQUIRED.items():
            if name not in book.sheet_names:
                raise ValueError(f'Falta la hoja {name} en el documento consolidado.')
            table=read_table(pd.read_excel(book,name,header=None),required)
            period={'Cargos':'Mes','Egresos':'Período'}.get(name,'Fecha')
            table=table.loc[table[period].notna()].copy() # omitir filas reservadas vacías
            date=pd.to_datetime(table[period],errors='coerce')
            if date.isna().any():
                raise ValueError(f'Hay fechas inválidas en {name}.')
            table[period]=date
            for col in ['Vence','Vencimiento']:
                if col in table:
                    table[col]=pd.to_datetime(table[col],errors='coerce')
                    if table[col].isna().any(): raise ValueError(f'Hay vencimientos inválidos en {name}.')
            money={'Cargos':[*COMPONENTS,'Total','Aplicado','Por cobrar','A favor','Deuda inicial','Abonos aplicados','Abono inicial','Pago Canon','Pago Gasto común','Pago Electricidad','Pago Seguridad','Pago Otros'],
                'Ingresos':['Abono CLP'],'Egresos':['Monto CLP','Aplicado','Saldo'],'Pagos':['Pago CLP']}[name]
            for col in money:
                if col in table:
                    table[col]=table[col].map(lambda v:float('nan') if pd.isna(v) else clp(v))
            for col in ['Bodega','Arrendatario','Responsable','Responsable / concepto','Categoría']:
                if col in table: table[col]=table[col].fillna('').astype(str).str.strip()
            for col in ['ID','ID movimiento','ID origen','Ref. transferencia','Fila de origen','Fila OK-DTA','Filas OK-DTA V2','Clave']:
                if col in table:
                    table[col]=table[col].map(lambda v:'' if pd.isna(v) else str(v).removesuffix('.0') if isinstance(v,(int,float)) else str(v))
            if 'Estado / control' in table:
                table['Estado']=table['Estado / control']
            keys={'Cargos':['Mes','Bodega','Arrendatario'],'Ingresos':['Ref. transferencia'],'Egresos':['ID'],'Pagos':['ID movimiento']}[name]
            if table.duplicated(keys).any(): raise ValueError(f'Referencias repetidas en {name}.')
            table['Origen']=date.map(lambda d:'Histórico' if d.year<2027 else 'Presupuesto 2027+')
            tables[name]=table.reset_index(drop=True)
        if not set(tables['Pagos']['ID origen']).issubset(set(tables['Egresos']['ID'])):
            raise ValueError('Hay pagos sin obligación asociada en Egresos.')
        raw_summary=pd.read_excel(book,'Resumen',header=None)
        reconciliation=read_table(raw_summary.replace({'Abonos asignados':'Abonos'}),['Bodega','Arrendatario','Sin pagar inicial','Abonos','Aplicado','Pendiente','A favor'])
        reconciliation=reconciliation.loc[reconciliation['Bodega'].astype(str).str.match(r'^E-\d+$') & reconciliation['Arrendatario'].notna()].copy()
        # El bloque termina con Total; los bloques posteriores no son conciliación.
        reconciliation=reconciliation.loc[reconciliation['Sin pagar inicial'].map(lambda v:isinstance(v,(int,float)))].copy()
        for col in ['Sin pagar inicial','Abonos','Aplicado','Pendiente','A favor']:
            reconciliation[col]=pd.to_numeric(reconciliation[col],errors='coerce')
        tables['Conciliación']=reconciliation.reset_index(drop=True)
    tables['caja']=consolidated_cash(tables)
    tables['_consolidated']=True
    tables['_source_url']=SOURCE_URL
    return tables


def consolidated_cash(tables):
    rows=[]
    expenses=tables['Egresos'].set_index('ID')
    for sheet,col,direction in [('Ingresos','Abono CLP','INGRESO'),('Pagos','Pago CLP','EGRESO')]:
        # Los reversos negativos conservan el signo de la fuente. Cero no mueve caja.
        for _,row in tables[sheet].loc[tables[sheet][col].notna() & tables[sheet][col].ne(0)].iterrows():
            expense=expenses.loc[row['ID origen']] if sheet=='Pagos' else None
            date=row['Fecha']
            account=expense['Período'] if expense is not None else date
            rows.append(dict(Fecha=date,Mes=str(date.month),Año=date.year,Esp=re.sub('^E-','',row['Bodega']),
                Responsable=row.get('Arrendatario',row.get('Responsable','')),Monto=row[col]*(1 if direction=='INGRESO' else -1),
                Obs=expense.get('Detalle','') if expense is not None else row.get('Obs','Cobro registrado'),
                CC1=expense['Categoría'] if expense is not None else row.get('CC1','Cobro'),Sit='PAGADO',CC=direction,
                **{'FECHA CONTABLE':account,'Mes CONTABLE':str(account.month),'AÑO CONTABLE':account.year},
                Fuente='Documento consolidado',Referencia=row['Ref. transferencia'],Origen='Histórico' if date.year<2027 else 'Caja 2027+'))
    return pd.DataFrame(rows,columns=BASE_COLUMNS+['Origen'])


def load_consolidated(url=SOURCE_URL):
    with urlopen(workbook_url(url),timeout=40) as response:
        return parse_consolidated(BytesIO(response.read()))


def monthly_summary(tables,year,bodega=None):
    charges,expenses,cash=(tables[k].copy() for k in ['Cargos','Egresos','caja'])
    charges=charges.loc[charges['Mes'].dt.year.eq(year)]
    expenses=expenses.loc[expenses['Período'].dt.year.eq(year)]
    cash=cash.loc[pd.to_datetime(cash['Fecha']).dt.year.eq(year)]
    if bodega:
        charges=charges.loc[charges['Bodega'].eq(bodega)]
        expenses=expenses.loc[expenses['Bodega'].eq(bodega)]
        cash=cash.loc[cash['Esp'].eq(re.sub('^E-','',bodega))]
    summary=pd.DataFrame(index=pd.date_range(f'{year}-01-01',periods=12,freq='MS'))
    for col in COMPONENTS+['Por cobrar','A favor']:
        summary[col]=charges.groupby(charges['Mes'].dt.to_period('M').dt.to_timestamp())[col].sum()
    for col,label in [('Monto CLP','Gasto previsto'),('Saldo','Por pagar')]:
        summary[label]=expenses.groupby(expenses['Período'].dt.to_period('M').dt.to_timestamp())[col].sum()
    for direction,label in [('INGRESO','Cobros reales'),('EGRESO','Pagos reales')]:
        subset=cash.loc[cash['CC'].eq(direction)]
        summary[label]=subset.groupby(pd.to_datetime(subset['Fecha']).dt.to_period('M').dt.to_timestamp())['Monto'].sum()*(1 if direction=='INGRESO' else -1)
    summary=summary.astype(float).fillna(0)
    summary['Ingreso previsto']=summary[COMPONENTS].sum(axis=1)
    summary['Resultado previsto']=summary['Ingreso previsto']-summary['Gasto previsto']
    summary['Flujo real']=summary['Cobros reales']-summary['Pagos reales']
    return summary.rename_axis('Mes').reset_index()
