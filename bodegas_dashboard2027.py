"""Dashboard compacto: histórico anterior a 2027 y presupuesto 2027+ trazables."""
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from bodegas_sources import COMPONENTS
from consolidated_sources import SOURCE_URL, monthly_summary
from historical_adapter import combine_sources
from bodegas_formatting import styled_table, formatters
from bodegas_interactive import build_presentation
from dashboard_charts import aging_figure, cost_concentration_figure
from rental_spaces import RENTAL_SPACES

MONTHS = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
INK, TEAL, RED, GOLD = '#0C3025', '#174B35', '#EE4129', '#A18B57'
COLORS = [TEAL, '#437555', '#6D9873', GOLD, '#BBC4A3']


def money(value, compact=False):
    if compact and abs(value) >= 1_000_000:
        return ('$' + f'{value / 1_000_000:.2f}'.replace('.', ',') + ' M')
    return '$' + f'{value:,.0f}'.replace(',', '.')


def percent(value):
    return '—' if value is None else f'{value:.1%}'.replace('.', ',')


def analyze(tables, year, months=None, space=None, reference=None):
    """Presupuesto por período y caja por fecha real; saldos son la foto publicada."""
    months = list(range(1, 13)) if months is None else months
    target_years = None if year is None else sorted(set(year if isinstance(year, (list, tuple, set)) else [year]))
    selected = {}
    for key, date_col in [('Cargos', 'Mes'), ('Egresos', 'Período'), ('caja', 'Fecha')]:
        frame = tables[key].copy()
        dates = pd.to_datetime(frame[date_col])
        mask = dates.dt.month.isin(months)
        if target_years is not None:
            mask &= dates.dt.year.isin(target_years)
        if space:
            col, value = ('Esp', space.removeprefix('E-')) if key == 'caja' else ('Bodega', space)
            mask &= frame[col].eq(value)
        selected[key] = frame.loc[mask].copy()
    charges, expenses, cash = (selected[k] for k in ['Cargos', 'Egresos', 'caja'])
    years = sorted(set(tables['Cargos']['Mes'].dt.year) | set(tables['Egresos']['Período'].dt.year) | set(pd.to_datetime(tables['caja']['Fecha']).dt.year)) if target_years is None else target_years
    monthly = pd.concat([monthly_summary(tables, yr, space).assign(Origen='Histórico' if yr < 2027 else 'Presupuesto 2027+') for yr in years], ignore_index=True)
    monthly = monthly.loc[monthly['Mes'].dt.month.isin(months)].copy()
    monthly['Acumulado previsto'] = monthly['Resultado previsto'].cumsum()
    monthly['Caja acumulada registrada'] = monthly['Flujo real'].cumsum()
    income = float(monthly['Ingreso previsto'].sum())
    costs = float(monthly['Gasto previsto'].sum())
    cutoff = pd.Timestamp(reference if reference is not None else datetime.now(ZoneInfo('America/Santiago')).date())
    cutoff = cutoff.normalize()
    receivables = charges['Por cobrar'].clip(lower=0)
    payables = expenses['Saldo'].clip(lower=0)
    overdue_in = pd.to_datetime(charges['Vence']).lt(cutoff)
    overdue_out = pd.to_datetime(expenses['Vencimiento']).lt(cutoff)
    due_30_in = pd.to_datetime(charges['Vence']).between(cutoff, cutoff + pd.Timedelta(days=30))
    due_30_out = pd.to_datetime(expenses['Vencimiento']).between(cutoff, cutoff + pd.Timedelta(days=30))
    by_space = charges.loc[charges['Bodega'].isin(RENTAL_SPACES)].groupby(['Bodega', 'Arrendatario'], as_index=False)[COMPONENTS + ['Por cobrar', 'A favor']].sum()
    by_space['Ingreso previsto'] = by_space[COMPONENTS].sum(axis=1)
    by_space['Participación'] = by_space['Ingreso previsto'] / income if income else 0.0
    by_space = by_space.sort_values('Ingreso previsto', ascending=False)
    categories = expenses.groupby('Categoría', as_index=False)[['Monto CLP', 'Saldo']].sum().sort_values('Monto CLP', ascending=False)
    result = income - costs
    reconciliation = tables.get('Conciliación',pd.DataFrame()).copy()
    if not reconciliation.empty:
        if space:
            reconciliation = reconciliation.loc[reconciliation['Bodega'].eq(space)]
        if not any(yr < 2027 for yr in years):
            reconciliation = reconciliation.iloc[:0]
    return dict(selected=selected, monthly=monthly, income=income, costs=costs, result=result,
        margin=result / income if income else None, coverage=income / costs if costs else None,
        breakeven=costs / income if income else None, receivables=float(receivables.sum()),
        payables=float(payables.sum()), overdue_in=float(receivables.loc[overdue_in].sum()),
        overdue_out=float(payables.loc[overdue_out].sum()), due_30_in=float(receivables.loc[due_30_in].sum()),
        due_30_out=float(payables.loc[due_30_out].sum()), by_space=by_space, categories=categories,
        negative_months=int(monthly['Resultado previsto'].lt(0).sum()),
        reserve=max(0.0, -float(monthly['Acumulado previsto'].min())) if not monthly.empty else 0.0,
        receipts=float(monthly['Cobros reales'].sum()), payments=float(monthly['Pagos reales'].sum()), cutoff=cutoff,
        consolidated=bool(tables.get('_consolidated')), source_url=tables.get('_source_url',SOURCE_URL),
        reconciliation=reconciliation)


def receivable_view(charges, cutoff, include_future=False):
    """Saldo publicado; separar exigible de futuro sin volver a aplicar abonos."""
    frame=charges.copy()
    if not include_future:
        frame=frame.loc[pd.to_datetime(frame['Vence']).le(pd.Timestamp(cutoff).normalize())].copy()
    return frame


def debtor_summary(charges, cutoff, show_zero=False):
    frame=charges.copy()
    frame['Saldo pendiente']=frame['Por cobrar'].clip(lower=0)
    frame['Vencido']=frame['Saldo pendiente'].where(pd.to_datetime(frame['Vence']).lt(pd.Timestamp(cutoff).normalize()),0)
    result=frame.groupby(['Arrendatario','Bodega'],as_index=False)[['Saldo pendiente','Vencido']].sum()
    if not show_zero:result=result.loc[result['Saldo pendiente'].gt(0)]
    return result.sort_values(['Vencido','Saldo pendiente'],ascending=False).reset_index(drop=True)


def scenario(monthly, collection=1.0, cost_change=0.0, opening=0.0):
    model = monthly[['Mes', 'Ingreso previsto', 'Gasto previsto']].copy()
    future = monthly.get('Origen', pd.Series('Presupuesto 2027+', index=monthly.index)).ne('Histórico')
    model['Origen'] = monthly.get('Origen', 'Presupuesto 2027+')
    model['Cobro modelado'] = model['Ingreso previsto'] * np.where(future, collection, 1.0)
    model['Gasto modelado'] = model['Gasto previsto'] * np.where(future, 1 + cost_change, 1.0)
    model['Resultado modelado'] = model['Cobro modelado'] - model['Gasto modelado']
    model['Caja modelada'] = opening + model['Resultado modelado'].cumsum()
    return model


def export_report(data, year, scope):
    mixed = data['monthly'].get('Origen', pd.Series(dtype=str)).eq('Histórico').any()
    income_label, cost_label, result_label = ('Ingresos base', 'Gastos base', 'Resultado base') if mixed else ('Ingresos previstos','Gastos previstos','Resultado previsto')
    summary = data['monthly'].rename(columns={'Ingreso previsto':'Ingreso base','Gasto previsto':'Gasto base','Resultado previsto':'Resultado base','Acumulado previsto':'Acumulado base'}) if mixed else data['monthly']
    tables = [('<h2>Resumen mensual</h2>', summary)]
    for title, key in [('Cargos por bodega', 'Cargos'), ('Egresos por proveedor', 'Egresos'), ('Movimientos de caja', 'caja')]:
        tables.append((f'<h2>{title}</h2>', data['selected'][key]))
    content = ''.join(title + styled_table(table).format(formatters(table),na_rep='—',escape='html').hide(axis='index').to_html() for title, table in tables)
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><title>Balmaceda · {year}</title>
<style>body{{font:13px system-ui;color:#1c1e22;max-width:1400px;margin:40px auto;padding:20px}}h1{{font-size:38px}}h2{{margin-top:32px}}table{{border-collapse:collapse;width:100%;font-size:10px}}th,td{{padding:7px;text-align:left;border-bottom:1px solid #e0e8e3}}th{{background:#eef3ef}}.kpi{{padding:20px;background:#f0f4f0;font-size:18px}}@media print{{body{{margin:0}}table{{font-size:8px}}h2{{break-after:avoid}}}}</style>
<h1>Balmaceda / {year if year is not None else 'Todos los años'}</h1><p>{escape(scope)} · Fuente única: documento consolidado de todos los años. Valores en CLP.</p>
<div class="kpi">{income_label}: {money(data['income'])} · {cost_label}: {money(data['costs'])} · {result_label}: {money(data['result'])} · Margen: {percent(data['margin'])}</div>
<p>Cobros registrados: {money(data['receipts'])} · Pagos registrados: {money(data['payments'])}. Los saldos incluyen meses futuros. La reserva modelada supone cobros y pagos al cierre de cada mes, con saldo inicial cero. No equivale al saldo bancario.</p>
<p>Vencimientos evaluados al {data['cutoff']:%d-%m-%Y}; saldos según la foto publicada, sin reconstrucción retrospectiva.</p>
<p>El saldo histórico publicado ya incorpora los abonos aplicados. No se vuelve a descontar la caja ni se incorpora el histórico como deuda nueva de 2027. Los registros anteriores a 2027 y las proyecciones desde 2027 se identifican por origen.</p><p><a href="{escape(SOURCE_URL)}">Documento consolidado</a></p>{content}</html>'''
