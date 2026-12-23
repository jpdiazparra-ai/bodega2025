"""Fuente complementaria: presupuesto y caja desde 2027, sin alterar el histórico."""
from io import BytesIO
from urllib.request import urlopen
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import numbers
import re
import pandas as pd

SOURCE_URL = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vSZ6Epf4NI6N1cBM1qeXvrGl3dzYa2DX_pl2mN3JGGL6KY6nK3-Rkon514VKDfrQg/pub?output=csv'
SOURCE_NAME = 'Presupuesto y caja 2027+'
COMPONENTS = ['Canon', 'Gasto común', 'Electricidad', 'Seguridad', 'Otros']
BASE_COLUMNS = ['Fecha', 'Mes', 'Año', 'Esp', 'Responsable', 'Monto', 'Obs', 'CC1', 'Sit', 'CC', 'FECHA CONTABLE', 'Mes CONTABLE', 'AÑO CONTABLE', 'Fuente', 'Referencia']
REQUIRED = {
    'Cargos': ['Mes', 'Bodega', 'Arrendatario', 'Vence', *COMPONENTS, 'Por cobrar', 'A favor'],
    'Egresos': ['ID', 'Período', 'Vencimiento', 'Bodega', 'Responsable / concepto', 'Categoría', 'Monto CLP', 'Saldo'],
    'Ingresos': ['Fecha', 'Bodega', 'Arrendatario', 'Abono CLP', 'Ref. transferencia'],
    'Pagos': ['ID movimiento', 'Fecha', 'ID origen', 'Pago CLP', 'Ref. transferencia', 'Responsable', 'Bodega'],
}


def clp(value):
    """Los números XLSX conservan decimales; los textos CLP usan miles con punto."""
    if pd.isna(value) or str(value).strip() in ('', '-', '—'):
        return 0.0
    if isinstance(value, numbers.Number):
        return float(value)
    value = re.sub(r'[^0-9,().-]', '', str(value))
    negative = value.startswith('(') and value.endswith(')')
    value = value.strip('()').replace('.', '').replace(',', '.')
    return float(value) * (-1 if negative else 1)


def workbook_url(url):
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query.pop('gid', None)
    query.pop('single', None)
    query['output'] = 'xlsx'
    return urlunsplit(parts._replace(query=urlencode(query)))


def parse_workbook(content):
    """Lee valores calculados publicados por Google, sin modificar la planilla."""
    tables = {}
    with pd.ExcelFile(content) as book:
        for name, required in REQUIRED.items():
            if name not in book.sheet_names:
                raise ValueError(f'Falta la hoja {name} en la fuente complementaria.')
            raw = pd.read_excel(book, name, header=None)
            header = next((i for i, row in raw.iterrows()
                           if set(required).issubset({str(v).strip() for v in row})), None)
            if header is None:
                raise ValueError(f'La hoja {name} no contiene las columnas esperadas: {required}.')
            table = raw.iloc[header + 1:].copy()
            table.columns = [str(v).strip() for v in raw.iloc[header]]
            table = table.loc[:, ~table.columns.isin(['nan'])].copy()
            period = {'Cargos': 'Mes', 'Egresos': 'Período'}.get(name, 'Fecha')
            dates = pd.to_datetime(table[period], errors='coerce')
            populated = table[required].notna().any(axis=1)
            if (populated & dates.isna()).any():
                raise ValueError(f'Hay filas con fecha inválida en {name}; revisa la fuente.')
            table[period] = dates
            table = table.loc[dates.dt.year.ge(2027)].copy()
            for col in ['Vence', 'Vencimiento']:
                if col in table:
                    table[col] = pd.to_datetime(table[col], errors='coerce')
            money = {
                'Cargos': [*COMPONENTS, 'Por cobrar', 'A favor', 'Deuda inicial'],
                'Egresos': ['Monto CLP', 'Saldo'],
                'Ingresos': ['Abono CLP'], 'Pagos': ['Pago CLP'],
            }[name]
            for col in money:
                if col in table:
                    table[col] = table[col].map(clp)
            for col in ['Bodega', 'Arrendatario', 'Responsable', 'Responsable / concepto']:
                if col in table:
                    table[col] = table[col].fillna('').astype(str).str.strip()
            key = {'Cargos': ['Mes', 'Bodega', 'Arrendatario'], 'Egresos': ['ID'],
                   'Ingresos': ['Ref. transferencia'], 'Pagos': ['ID movimiento']}[name]
            if table.duplicated(key).any():
                raise ValueError(f'Referencias repetidas en {name}; revisa antes de consolidar.')
            if name in ('Ingresos', 'Pagos'):
                amount_col = 'Abono CLP' if name == 'Ingresos' else 'Pago CLP'
                if table[amount_col].lt(0).any():
                    raise ValueError(f'Hay montos negativos en {name}; requieren conciliación.')
            tables[name] = table.reset_index(drop=True)
    if not set(tables['Pagos']['ID origen']).issubset(set(tables['Egresos']['ID'])):
        raise ValueError('Hay pagos sin obligación asociada en Egresos.')
    tables['caja'] = cash_transactions(tables)
    return tables


def load_source(url=SOURCE_URL):
    with urlopen(workbook_url(url), timeout=30) as response:
        return parse_workbook(BytesIO(response.read()))


def cash_transactions(tables):
    rows = []
    expense_by_id = tables['Egresos'].set_index('ID')
    for sheet, amount_col, direction in [('Ingresos', 'Abono CLP', 'INGRESO'), ('Pagos', 'Pago CLP', 'EGRESO')]:
        for _, row in tables[sheet].loc[tables[sheet][amount_col].gt(0)].iterrows():
            date = row['Fecha']
            expense = expense_by_id.loc[row['ID origen']] if sheet == 'Pagos' else None
            account_date = expense['Período'] if expense is not None else date
            category = str(expense['Categoría']) if expense is not None else 'Cobros 2027'
            # Conserva las categorías del histórico en los pagos efectivos.
            category = {'Aseo': 'Gasto Común', 'Mantención': 'Gasto Común', 'Agua': 'Gasto Común',
                        'Crédito': 'Credito', 'Contribuciones': 'Gvs', 'Otro': 'Gvs'}.get(category, category)
            rows.append({
                'Fecha': date, 'Mes': str(date.month), 'Año': date.year,
                'Esp': re.sub(r'^E-', '', row['Bodega'], flags=re.I),
                'Responsable': row.get('Arrendatario', row.get('Responsable', '')),
                'Monto': row[amount_col] * (1 if direction == 'INGRESO' else -1),
                'Obs': 'Cobro registrado (distribución por concepto en Cargos)' if expense is None else expense.get('Detalle', expense['Responsable / concepto']),
                'CC1': category, 'Sit': 'PAGADO', 'CC': direction,
                'FECHA CONTABLE': account_date, 'Mes CONTABLE': str(account_date.month),
                'AÑO CONTABLE': account_date.year, 'Fuente': SOURCE_NAME,
                'Referencia': row['Ref. transferencia'],
            })
    return pd.DataFrame(rows, columns=BASE_COLUMNS)


def merge_cash(history, cash):
    """Un mes/espacio con datos de ambas fuentes exige conciliación explícita.

    Evita sumar dos veces recibos que el histórico podría desglosar por concepto.
    No inventa una correspondencia entre transferencias y cargos individuales.
    """
    base = history.copy()
    if 'Fuente' not in base:
        base['Fuente'] = 'Histórico original'
    if cash.empty:
        return base, cash.copy()

    def keys(frame):
        dates = pd.to_datetime(frame['Fecha'], errors='coerce', dayfirst=True)
        space = frame['Esp'].fillna('').astype(str).str.strip().str.upper().str.replace(r'^E-', '', regex=True).str.replace(r'\.0$', '', regex=True)
        direction = frame['CC'].astype(str).str.strip().str.upper()
        return list(zip(dates.dt.to_period('M').astype(str), space, direction))

    occupied = set(keys(base))
    overlap = pd.Series([key in occupied for key in keys(cash)], index=cash.index)
    return pd.concat([base, cash.loc[~overlap]], ignore_index=True), cash.loc[overlap].copy()


def monthly_summary(tables, year, bodega=None):
    charges, expenses, cash = (tables[k].copy() for k in ['Cargos', 'Egresos', 'caja'])
    charges = charges.loc[charges['Mes'].dt.year.eq(year)]
    expenses = expenses.loc[expenses['Período'].dt.year.eq(year)]
    cash = cash.loc[pd.to_datetime(cash['Fecha']).dt.year.eq(year)]
    if bodega:
        charges = charges.loc[charges['Bodega'].eq(bodega)]
        expenses = expenses.loc[expenses['Bodega'].eq(bodega)]
        cash = cash.loc[cash['Esp'].eq(re.sub(r'^E-', '', bodega, flags=re.I))]
    summary = pd.DataFrame(index=pd.date_range(f'{year}-01-01', periods=12, freq='MS'))
    for col in COMPONENTS + ['Por cobrar', 'A favor']:
        summary[col] = charges.groupby(charges['Mes'].dt.to_period('M').dt.to_timestamp())[col].sum()
    for original, label in [('Monto CLP', 'Gasto previsto'), ('Saldo', 'Por pagar')]:
        summary[label] = expenses.groupby(expenses['Período'].dt.to_period('M').dt.to_timestamp())[original].sum()
    for direction, label in [('INGRESO', 'Cobros reales'), ('EGRESO', 'Pagos reales')]:
        subset = cash.loc[cash['CC'].eq(direction)]
        summary[label] = subset.groupby(pd.to_datetime(subset['Fecha']).dt.to_period('M').dt.to_timestamp())['Monto'].sum().abs()
    summary = summary.astype(float).fillna(0)
    summary['Ingreso previsto'] = summary[COMPONENTS].sum(axis=1)
    summary['Resultado previsto'] = summary['Ingreso previsto'] - summary['Gasto previsto']
    summary['Flujo real'] = summary['Cobros reales'] - summary['Pagos reales']
    return summary.rename_axis('Mes').reset_index()


def render_analysis(tables, history=None, conflicts=None):
    """Compatibilidad: el dashboard solo utiliza las tablas de la fuente 2027."""
    from bodegas_dashboard2027 import render_dashboard
    render_dashboard(tables)
