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
from dashboard_canon import render_canon_analyzer
from monthly_statement import render_monthly_statement
from dashboard_concentration import render_concentration
from dashboard_charts import aging_figure, cost_concentration_figure
from dashboard_questions import render_board_questions, board_model, board_export_rows
from rental_spaces import RENTAL_SPACES

MONTHS = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
INK, TEAL, RED, GOLD = '#1c1e22', '#444950', '#a76a6a', '#8f949c'
COLORS = [TEAL, '#8a9099', '#b8bdc5', GOLD, '#d8dbe0']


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


def render_dashboard(tables, history=None):
    import streamlit as st
    import plotly.graph_objects as go

    st.markdown('''<style>
    .stApp,[data-testid="stAppViewContainer"]{background:#f7f7f8!important}
    .dashboard-hero{display:none!important}
    /* Mismos márgenes compartidos que Overview; se conserva el ajuste del panel. */
    /* Quitar las filas vacías de CSS/hero anteriores y reducir la separación superior. */
    [data-testid="element-container"]:has(.dashboard-hero),[data-testid="stElementContainer"]:has(.dashboard-hero){display:none!important}
    [data-testid="element-container"]:has(style):not(:has(.d27-hero)):not(:has(.d27-kpis)):not(:has(.d27-strip)),[data-testid="stElementContainer"]:has(style):not(:has(.d27-hero)):not(:has(.d27-kpis)):not(:has(.d27-strip)){display:none!important}
    [data-testid="stSelectbox"] [data-baseweb="select"]>div{min-height:30px!important;height:30px!important}
    [data-testid="stSelectbox"] [data-baseweb="select"]>div>div:first-child{padding-top:0!important;padding-bottom:0!important;min-height:0!important;height:28px!important;align-items:center!important}
    [data-testid="stSelectbox"] [data-baseweb="select"] [value]{line-height:24px!important;margin-top:0!important;margin-bottom:0!important}
    [data-testid="stDateInput"] [data-baseweb="input"]{min-height:30px!important;height:30px!important}
    [data-testid="stDateInput"] input{padding-top:3px!important;padding-bottom:3px!important;min-height:28px!important;height:28px!important}
    [data-testid="stSelectbox"] label,[data-testid="stDateInput"] label{margin-bottom:2px!important;font-size:12px!important}
    [data-testid="stExpander"] summary{padding-top:6px!important;padding-bottom:6px!important;min-height:32px!important}
    [data-testid="stHorizontalBlock"]:has(.d27-hero) button{white-space:normal!important}
    [data-testid="stHorizontalBlock"]:has(.d27-hero){align-items:center!important;border-bottom:1px solid #dddfe3;padding-bottom:6px;margin-bottom:2px}
    .d27-hero{border-bottom:0!important;margin-bottom:0!important}
    .d27-badge{display:inline-block;font-size:10px!important;max-width:100%;white-space:normal!important;line-height:1.5}
    [data-testid="stHorizontalBlock"]:has(.d27-hero) [data-testid="stDownloadButton"] button{min-height:33px!important;padding:5px 10px!important;background:#202226!important;color:#fff!important;border:1px solid #202226!important;font-size:12px!important}
    [data-testid="stMultiSelect"] label{font-size:12px!important;margin-bottom:2px!important}
    [data-testid="stMultiSelect"] [data-baseweb="select"]>div{min-height:30px!important;padding-top:0!important;padding-bottom:0!important}
    .canon27-header .d27-section{font-size:18px;margin:0 0 4px}
    .canon27-header .d27-sub{margin-bottom:6px}
    .canon27-legend{display:flex;gap:7px;flex-wrap:wrap;margin:4px 0 8px}
    .canon27-legend span{display:inline-flex;align-items:center;gap:6px;border:1px solid;border-radius:5px;padding:4px 8px;font-size:11px;color:#555d68;background:#fff}
    .canon27-legend i{display:inline-block;width:8px;height:8px;border-radius:50%}
    .bill-identity{display:flex;justify-content:space-between;gap:20px;align-items:center;border:1px solid #dce2ea;border-left:4px solid;padding:20px 24px;border-radius:9px;background:#fff;margin:16px 0}
    .bill-identity h3{font-size:22px!important;font-weight:550!important;margin:8px 0 5px!important;padding:0!important;color:#252a33!important}
    .bill-identity p{font-size:12px;color:#88919f;margin:0}
    .bill-total{text-align:right}.bill-total span{display:block;color:#84909f;font-size:11px;margin-bottom:8px}.bill-total strong{font-size:30px;color:#242932;font-weight:550}
    @media(max-width:850px){.bill-identity{flex-direction:column;align-items:flex-start}.bill-total{text-align:left}}
    .sidebar-bottom-spacer{height:32px!important}
    .d27-hero{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:15px 0 12px;border-bottom:1px solid #dddfe3;margin-bottom:10px}
    .d27-eyebrow{font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:#7a7f87;margin-bottom:6px}
    .d27-hero h1{font-size:clamp(25px,2.5vw,38px)!important;font-weight:550!important;letter-spacing:-.055em!important;line-height:1.08!important;color:#1c1e22!important;margin:0!important;padding:0!important}
    .d27-hero p{font-size:12px;color:#727781;margin:6px 0 0;line-height:1.6}
    .d27-badge{border:1px solid #dcdfe3;border-radius:30px;background:#eff0f2;padding:5px 11px;font-size:11px;color:#626873;white-space:nowrap}
    .d27-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:5px 0 8px}
    .d27-card{background:linear-gradient(145deg,#fff 40%,#f1f4f8);border:1px solid #dce2ea;border-radius:10px;padding:13px 16px 11px;min-width:0;position:relative;box-shadow:0 1px 2px rgba(31,45,64,.025)}
    .d27-card::before{content:"";position:absolute;left:16px;top:0;width:30px;height:2px;background:var(--accent,#667381);border-radius:0 0 2px 2px}.d27-labelrow{display:flex;justify-content:space-between;align-items:center;gap:8px}.d27-metric-icon{color:var(--accent,#667381);opacity:.65;font-size:15px;line-height:1}
    .d27-label{font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:#727781;font-weight:650;line-height:1.5}
    .d27-value{font-size:clamp(20px,1.7vw,27px);font-weight:550;letter-spacing:-.05em;color:#1c1e22;margin:5px 0 3px;line-height:1.2;font-variant-numeric:tabular-nums}
    .d27-note{font-size:11px;line-height:1.6;color:#858a93}
    .d27-card .d27-note{font-size:10.5px;line-height:1.45}.d27-card .d27-label{font-size:9px;letter-spacing:.075em;font-weight:650}.d27-card .d27-value{font-weight:600;margin:7px 0 4px}
    .d27-strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:13px 16px;margin:10px 0 16px;border:1px solid #e0e5ec;border-radius:9px;background:rgba(255,255,255,.5);gap:18px}
    .d27-smallvalue{font-size:19px;letter-spacing:-.035em;font-weight:550;color:#30343b;margin:5px 0}
    .d27-section{font-size:19px;color:#32363d;letter-spacing:-.025em;font-weight:600;margin:8px 0 5px}.d27-sub{font-size:12px;line-height:1.65;color:#858a92;margin:0 0 18px}
    .d27-decision{background:#edeef0;border-left:3px solid #a0a5ae;padding:15px 18px;margin:12px 0;border-radius:0 8px 8px 0}.d27-decision.warn{background:#f1eeee;border-color:#ab9797}
    .d27-decision strong{font-size:12px;color:#30343b;display:block;margin-bottom:6px}.d27-decision p{font-size:12px!important;line-height:1.7!important;color:#7c818a;margin:0!important}
    .d27-caption{font-size:11px;line-height:1.7;color:#858a93;margin:10px 0 22px}.d27-status{font-size:11px;color:#7b818b;margin:3px 0 8px}
    [data-testid="stMain"] [data-baseweb="tab-list"]{gap:22px;border-bottom:1px solid #dddfe3}
    [data-testid="stMain"] [data-baseweb="tab"]{font-size:12px;background:transparent;padding:12px 0}
    [data-baseweb="tab-highlight"]{background-color:#444950!important}
    button[role="tab"][aria-selected="true"]{color:#444950!important}
    [data-baseweb="tag"]{background-color:#e6e8ec!important;color:#444a54!important}
    [data-baseweb="tag"] svg{fill:#6d747e!important}
    @media(max-width:1000px){[data-testid="stHorizontalBlock"]{flex-wrap:wrap!important}[data-testid="column"],[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;min-width:0!important}}
    @media(max-width:900px){.d27-kpis,.d27-strip{grid-template-columns:repeat(2,minmax(0,1fr))}.d27-hero{align-items:flex-start;flex-direction:column}.d27-card{padding:10px 14px}}
    @media(max-width:480px){.d27-kpis{grid-template-columns:1fr}.d27-strip{gap:14px}}
    </style>''', unsafe_allow_html=True)
    header_slot = st.empty()
    def header(presentation=None, filename='balmaceda_presentacion.html', source_label='Fuente única · consolidado'):
        with header_slot.container():
            left, badge, download = st.columns([3.4, 1.45, 1.55])
            left.markdown('<div class="d27-hero"><div><div class="d27-eyebrow">Balmaceda / Centro de decisiones</div><h1>Visión ejecutiva.</h1><p>Presupuesto, cobranza y disciplina de caja.</p></div></div>', unsafe_allow_html=True)
            badge.markdown(f'<div class="d27-badge">● &nbsp; {escape(source_label)}</div>', unsafe_allow_html=True)
            download.download_button('↓ Presentación interactiva', data=presentation or b'', file_name=filename, mime='text/html', disabled=presentation is None, key='d27_presentation')
    if tables is None:
        header()
        st.warning('No fue posible cargar la fuente 2027. Usa Actualizar datos para reintentar.')
        return

    if not tables.get('_consolidated'):
        tables = combine_sources(tables, history)
    years = sorted(set(tables['Cargos']['Mes'].dt.year) | set(tables['Egresos']['Período'].dt.year) | set(pd.to_datetime(tables['caja']['Fecha']).dt.year))
    if not years:
        header()
        st.info('La fuente aún no contiene información desde 2027.')
        return
    with st.expander('Ajustar filtros del dashboard', expanded=False):
        f1, f2, f4 = st.columns([2.3, 1.3, 1.2])
        # Cada año es una opción independiente: quitar 2027 conserva los demás.
        chosen = f1.multiselect('Período · años', years, default=years, key='d27_selected_years')
        selected_years = sorted(chosen)
        if not selected_years:
            header()
            st.info('Selecciona al menos un año en Período.')
            return
        exercise = 'Todos los años' if selected_years == years else ', '.join(map(str, selected_years))
        year = selected_years[0] if len(selected_years) == 1 else None
        spaces = [name for name in RENTAL_SPACES if name in set(tables['Cargos']['Bodega']) | set(tables['Egresos']['Bodega'])]
        if st.session_state.get('d27_space', 'Todos') not in ['Todos'] + spaces:
            st.session_state['d27_space'] = 'Todos'
        space = f2.selectbox('Bodega / centro', ['Todos'] + spaces, key='d27_space')
        reference = f4.date_input('Evaluar vencimientos al', datetime.now(ZoneInfo('America/Santiago')).date(), key='d27_date')
        months = st.multiselect('Meses del presupuesto y de caja', list(range(1, 13)), default=list(range(1, 13)), format_func=lambda n: MONTHS[n-1][:3], key='d27_months')
        criteria_slot = st.empty()
    if not months:
        header()
        st.info('Selecciona al menos un mes para analizar el período.')
        return
    data = analyze(tables, selected_years, months, None if space == 'Todos' else space, reference)
    if data['selected']['Cargos'].empty and data['selected']['Egresos'].empty and data['selected']['caja'].empty:
        header()
        st.info('No hay registros para la selección actual.')
        return
    monthly = data['monthly']
    mixed = any(data['monthly']['Origen'].eq('Histórico'))
    scope = f'{exercise} · {len(months)} meses por año · {space}'
    assumptions = {'collection':st.session_state.get('d27_collection',100), 'costs':st.session_state.get('d27_costs',0), 'opening':st.session_state.get('d27_opening',0)}
    director_model = board_model(data,tables,None if space=='Todos' else space)
    presentation = build_presentation(data, scope, assumptions, director_questions=board_export_rows(director_model), view_options={name: st.session_state[name] for name in ['d27_canon_spaces', 'd27_canon_heat_metric', 'd27_canon_heat_year', 'd27_canon_unit_scale', 'd27_canon_monthly_type', 'd27_concentration_mode', 'd27_concentration_tenant', 'd27_include_future_receivables'] if name in st.session_state}).encode('utf-8')
    source_label = 'Fuente única · consolidado'
    header(presentation, 'balmaceda_presentacion_' + '_'.join(map(str,selected_years)) + '.html', source_label)
    def wording(text):
        if not mixed:
            return text
        return text.replace('Ingresos previstos','Ingresos base').replace('Gastos previstos','Gastos base').replace('Resultado previsto','Resultado base').replace('Ingreso previsto','Ingreso base').replace('Gasto previsto','Gasto base').replace('Meses con déficit previsto','Meses con déficit en la base').replace('Por cobrar publicado','Por cobrar conciliado').replace('Por pagar publicado','Por pagar / saldo vigente').replace('presupuesto seleccionado','base seleccionada').replace('del documento 2027','de las fuentes seleccionadas').replace('ingresos previstos','ingresos base').replace('gasto previsto','gasto base')
    def display_frame(frame):
        return frame.rename(columns={col: wording(str(col)) for col in frame.columns})
    execution = ('Histórico registrado + presupuesto desde 2027' if year is None else 'Registros históricos') if mixed else ('Plan sin ejecución de caja registrada' if data['receipts'] == 0 and data['payments'] == 0 else 'Presupuesto con movimientos de caja registrados')
    st.markdown(f'<div class="d27-status">{escape(scope)} &nbsp; / &nbsp; {execution}</div>', unsafe_allow_html=True)
    with criteria_slot.container():
        st.caption('Espacios arrendables: E-1 a E-7. Los registros A (contabilidad general) y E-10 (histórico sin monto) se conservan en los totales y el detalle de origen; no se presentan como espacios de arriendo.')
        if mixed:
            st.caption('Fuente única consolidada: histórico y presupuesto 2027. Los saldos publicados ya incorporan la aplicación de abonos; no se vuelven a descontar ni se trasladan como nueva deuda a enero.')
        if space != 'Todos':
            st.caption('Los costos mostrados son los asignados expresamente a este centro. No se reparte el gasto de otros centros entre bodegas.')

    def table(frame, **kwargs):
        if 'height' not in kwargs:
            kwargs['height']=min(520,max(170,38+35*len(frame)))
        st.dataframe(styled_table(display_frame(frame)), **kwargs)

    def cards(items, strip=False):
        html = ''
        for i, (label, value, note) in enumerate(items):
            label = wording(label)
            note = wording(note)
            if strip:
                html += f'<div><div class="d27-label">{escape(label)}</div><div class="d27-smallvalue">{escape(value)}</div><div class="d27-note">{escape(note)}</div></div>'
            else:
                lower=label.lower()
                accent,icon=('#497dac','↗') if any(word in lower for word in ['ingreso','cobro']) else ('#ad626d','↘') if any(word in lower for word in ['gasto','pago','vencido']) else ('#687a90','◇') if 'flujo' in lower else ('#424c5b','＝')
                html += f'<div class="d27-card" style="--accent:{accent}"><div class="d27-labelrow"><span class="d27-label">{escape(label)}</span><span class="d27-metric-icon">{icon}</span></div><div class="d27-value">{escape(value)}</div><div class="d27-note">{escape(note)}</div></div>'
        st.markdown(f'<div class="{"d27-strip" if strip else "d27-kpis"}">{html}</div>', unsafe_allow_html=True)

    tabs = st.tabs(['Panorama ejecutivo', 'Cobranza y vencimientos', 'Gastos y compromisos', 'Simular decisiones', 'Analizador de canon por bodega', 'Detalle y reportes', 'Preguntas del directorio'])

    def heading(title, subtitle=''):
        st.markdown(f'<div class="d27-section">{escape(wording(title))}</div><div class="d27-sub">{escape(wording(subtitle))}</div>', unsafe_allow_html=True)

    def decision(title, text, warning=False):
        st.markdown(f'<div class="d27-decision {"warn" if warning else ""}"><strong>{escape(title)}</strong><p>{escape(text)}</p></div>', unsafe_allow_html=True)

    def draw(fig, key, height=310):
        fig.update_layout(height=height, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(family='Arial, sans-serif', color='#7c828c', size=11),
            margin=dict(l=6,r=12,t=18,b=12), legend=dict(orientation='h',y=-.18,x=0),
            hovermode='x unified', separators=',.', bargap=.32)
        fig.update_xaxes(showgrid=False, zeroline=False, tickfont_size=10)
        fig.update_yaxes(gridcolor='#e6e7eb', zerolinecolor='#cbd0d7', tickfont_size=10)
        st.plotly_chart(fig, use_container_width=True, key=key, config={'displayModeBar':False})

    x = monthly['Mes'].dt.month.map(lambda n: MONTHS[n-1][:3]) + (' ' + monthly['Mes'].dt.year.astype(str) if year is None else '')
    with tabs[0]:
        cards([
            ('Ingresos previstos', money(data['income']), f"Canon: {money(monthly['Canon'].sum())}"),
            ('Gastos previstos', money(data['costs']), f"{len(data['selected']['Egresos'])} obligaciones en el período"),
            ('Resultado previsto', money(data['result']), f"Margen sobre ingresos: {percent(data['margin'])}"),
            ('Flujo de caja registrado', money(data['receipts'] - data['payments']), f"Cobros {money(data['receipts'], True)} · pagos {money(data['payments'], True)}"),
        ])
        cards([
            ('Por cobrar publicado', money(data['receivables']), 'Incluye cargos de meses futuros'),
            ('Por pagar publicado', money(data['payables']), 'Incluye obligaciones futuras'),
            ('Cobranza de equilibrio', percent(data['breakeven']), 'Ingresos previstos necesarios para cubrir gastos'),
            ('Meses con déficit previsto', str(data['negative_months']), f"De {len(monthly)} períodos mensuales"),
        ], strip=True)
        left, right = st.columns([2.1, 1], gap='large')
        with left:
            heading('Ingresos y gastos por ejercicio' if year is None else 'Ingresos y gastos, mes a mes', 'CLP · Histórico registrado antes de 2027 y presupuesto desde 2027. Los cobros y pagos se muestran aparte.')
            fig = go.Figure()
            if year is None:
                annual = monthly.groupby(monthly['Mes'].dt.year)[['Ingreso previsto','Gasto previsto']].sum()
                chart_x = [str(yr) + (' · P' if yr >= 2027 else ' · H') for yr in annual.index]
                fig.add_bar(x=chart_x, y=annual['Ingreso previsto'], name='Ingresos base', marker=dict(color='#497dac',line=dict(color='#91aec9',width=1.1)))
                fig.add_bar(x=chart_x, y=annual['Gasto previsto'], name='Gastos base', marker=dict(color='#b35d68',line=dict(color='#d5a0a7',width=1.1)))
                st.caption('Comparación anual · H: histórico registrado · P: presupuesto. Los filtros de meses se aplican a cada año.')
            else:
                fig.add_bar(x=x, y=monthly['Ingreso previsto'], name=wording('Ingreso previsto'), marker=dict(color='#497dac',line=dict(color='#91aec9',width=1.1)))
                fig.add_bar(x=x, y=monthly['Gasto previsto'], name=wording('Gasto previsto'), marker=dict(color='#b35d68',line=dict(color='#d5a0a7',width=1.1)))
            draw(fig, 'd27_plan')
        with right:
            heading('Prioridades del período', 'Señales calculadas directamente desde la fuente.')
            priority = monthly.loc[monthly['Origen'].ne('Histórico')]
            priority = monthly if priority.empty else priority
            worst = priority.loc[priority['Resultado previsto'].idxmin()]
            if worst['Resultado previsto'] < 0:
                decision(f"01 / Revisar {MONTHS[worst['Mes'].month-1].lower()} {worst['Mes'].year}", f"Mayor déficit mensual de la base: {money(-worst['Resultado previsto'])}. Revisar calendario de cobros y compromisos de ese mes.", True)
            else:
                decision('01 / Proteger el resultado', 'Todos los meses seleccionados presentan un resultado previsto no negativo.')
            decision('02 / Margen de seguridad', f"El equilibrio requiere cobrar el {percent(data['breakeven'])} de los ingresos previstos." if data['breakeven'] is not None else 'No hay ingresos previstos para calcular el equilibrio.', data['result'] < 0)
            priority_costs = data['selected']['Egresos']
            planned_costs = priority_costs.loc[priority_costs['Período'].dt.year.ge(2027)]
            priority_costs = priority_costs if planned_costs.empty else planned_costs
            priority_categories = priority_costs.groupby('Categoría')['Monto CLP'].sum().sort_values(ascending=False)
            if not priority_categories.empty:
                first = {'Categoría':priority_categories.index[0],'Monto CLP':priority_categories.iloc[0]}
                priority_total = float(priority_categories.sum())
                decision('03 / Revisar el principal gasto', f"{first['Categoría']}: {money(first['Monto CLP'])}, {percent(first['Monto CLP']/priority_total if priority_total else None)} del gasto del presupuesto seleccionado.")
        a, b = st.columns([1.5,1], gap='large')
        with a:
            heading('Resultado y reserva modelada', 'Acumulación de la base al cierre de mes. Saldo inicial cero; no representa el saldo bancario.')
            fig = go.Figure()
            fig.add_bar(x=x, y=monthly['Resultado previsto'], name='Resultado mensual', marker_color=[TEAL if v>=0 else RED for v in monthly['Resultado previsto']])
            fig.add_scatter(x=x, y=monthly['Acumulado previsto'], name='Resultado acumulado', mode='lines+markers', line=dict(color=INK,width=2), marker_size=5)
            draw(fig, 'd27_cumulative')
            st.caption(f"Reserva mínima en este modelo: {money(data['reserve'])}. Se calcula sobre los meses seleccionados y no contempla desfases dentro de cada mes.")
        with b:
            heading('Qué compone los ingresos', 'Canon y recuperaciones de servicios se muestran por separado.')
            mix = monthly[COMPONENTS].sum().sort_values()
            fig = go.Figure(go.Bar(x=mix.values,y=mix.index,orientation='h',marker_color=[COLORS[COMPONENTS.index(i)] for i in mix.index],text=[money(v,True) for v in mix.values],textposition='auto',name=wording('Ingreso previsto')))
            draw(fig, 'd27_mix', 310)
        st.caption('Lectura de tablas: intensidad azul = mayor importe dentro de cada columna; tonos cálidos = pendientes o vencidos; los negativos se distinguen en rojo. Fechas e importes se mantienen ordenables.')
        render_concentration(data['selected']['Cargos'])

    with tabs[1]:
        heading('Cobranza sin perder de vista el calendario', 'Saldos conciliados vigentes de la fuente. La fecha seleccionada clasifica las fechas publicadas; no reconstruye saldos a una fecha pasada.')
        cards([
            ('Saldo vencido por cobrar', money(data['overdue_in']), f"Vence antes de {reference:%d-%m-%Y}"),
            ('Vence en próximos 30 días', money(data['due_30_in']), 'Desde la fecha de evaluación, inclusive'),
            ('Cobros registrados', money(data['receipts']), 'Según fecha efectiva en Ingresos'),
            ('Saldo a favor publicado', money(data['selected']['Cargos']['A favor'].sum()), 'Crédito según distribución de la planilla'),
        ])
        include_future=st.checkbox('Incluir cargos futuros del presupuesto',value=False,key='d27_include_future_receivables')
        st.caption('La vista predeterminada muestra saldos con vencimiento hasta la fecha de evaluación. Los cargos futuros se consultan activando la opción; no son deuda exigible hoy. Se respetan los años, meses y bodega seleccionados.')
        charges = receivable_view(data['selected']['Cargos'],data['cutoff'],include_future)
        charges['Días desde vencimiento'] = (data['cutoff'] - pd.to_datetime(charges['Vence'])).dt.days
        charges['Tramo'] = pd.cut(charges['Días desde vencimiento'], [-np.inf,0,30,60,90,np.inf], labels=['Por vencer','1–30 días','31–60 días','61–90 días','Más de 90 días'])
        aging = charges.groupby('Tramo', observed=False)['Por cobrar'].sum()
        l,r = st.columns([1,1.7], gap='large')
        with l:
            heading('Antigüedad del saldo', 'Incluye cargos futuros por selección expresa.' if include_future else 'Solo saldos con vencimiento hasta la fecha de evaluación; los de hoy no se consideran vencidos.')
            st.plotly_chart(aging_figure(aging),use_container_width=True,key='d27_aging',config={'displayModeBar':False})
        with r:
            heading('Deuda pendiente por arrendatario', 'Saldo publicado al corte; incluye presupuesto futuro solo si se activa la opción.')
            show_zero=st.checkbox('Mostrar arrendatarios con saldo cero',value=False,key='d27_zero_balances')
            visible_debtor=debtor_summary(charges,data['cutoff'],show_zero)
            total_row=pd.DataFrame([{'Arrendatario':'Total consolidado','Bodega':'—','Saldo pendiente':visible_debtor['Saldo pendiente'].sum(),'Vencido':visible_debtor['Vencido'].sum()}])
            table(pd.concat([visible_debtor,total_row],ignore_index=True),hide_index=True,use_container_width=True)
        if data.get('consolidated') and any(yr < 2027 for yr in selected_years):
            with st.expander('Conciliación histórica de abonos · publicada'):
                reconciled = data['reconciliation']
                if space != 'Todos' and not reconciled.empty:
                    reconciled = reconciled.loc[reconciled['Bodega'].eq(space)]
                st.caption('Conciliación global del histórico hasta diciembre de 2026; se filtra por bodega, sin reasignar abonos entre arrendatarios o años. El detalle de cargos de la selección conserva su saldo publicado.')
                table(reconciled, hide_index=True, use_container_width=True)
        heading('Mapa de saldos por mes y arrendatario', 'Importes publicados de la vista de cobranza. Los meses futuros se incluyen solo al activar la opción superior.')
        pending=charges.loc[charges['Por cobrar'].gt(0)].copy()
        if not pending.empty:
            pending['Cuenta']=pending['Bodega']+' / '+pending['Arrendatario']
            heat=pending.pivot_table(index='Cuenta',columns='Mes',values='Por cobrar',aggfunc='sum',fill_value=0).sort_index(axis=1)
            fig=go.Figure(go.Heatmap(x=[f'{MONTHS[date.month-1][:3]} {date.year}' for date in heat.columns],y=heat.index,z=heat.values,
                colorscale=[[0,'#f6f8fb'],[.25,'#e9d5b2'],[.6,'#dba56a'],[1,'#b65c52']],
                hovertemplate='%{y}<br>%{x}<br>Saldo: $%{z:,.0f}<extra></extra>',colorbar=dict(title='CLP',thickness=10),xgap=3,ygap=3))
            fig.update_yaxes(automargin=True,tickfont_size=10)
            draw(fig,'d27_receivable_map',max(280,min(560,70+30*len(heat))))
        heading('Calendario de cargos pendientes', 'La vista predeterminada excluye cargos con vencimiento posterior al corte.')
        table(charges.loc[charges['Por cobrar'].gt(0),['Mes','Vence','Bodega','Arrendatario',*COMPONENTS,'Por cobrar','Tramo']].sort_values('Vence'),hide_index=True,use_container_width=True)
        if not data['overdue_in']:
            st.caption('No hay saldo vencido a la fecha de evaluación dentro de la selección. Esto no implica que el presupuesto haya sido cobrado.')
        st.divider()
        render_monthly_statement(tables)

    with tabs[2]:
        heading('Compromisos y presión de gasto', 'Obligaciones de la hoja Egresos y pagos efectivos de la hoja Pagos.')
        cards([
            ('Gasto previsto',money(data['costs']),'Obligaciones del período seleccionado'),
            ('Saldo por pagar',money(data['payables']),'Saldo vigente publicado'),
            ('Saldo vencido',money(data['overdue_out']),f"Antes de {reference:%d-%m-%Y}"),
            ('Vence en próximos 30 días',money(data['due_30_out']),'Desde la fecha de evaluación'),
        ])
        l,r = st.columns([1.2,1],gap='large')
        with l:
            heading('Dónde se concentra el gasto', 'Categorías de mayor a menor importe · monto exacto y participación sobre el gasto neto.')
            st.plotly_chart(cost_concentration_figure(data['categories']),use_container_width=True,key='d27_categories',config={'displayModeBar':False})
        with r:
            heading('Gasto y saldo por categoría')
            display_cat = data['categories'].rename(columns={'Monto CLP':'Gasto previsto','Saldo':'Por pagar'}).copy()
            display_cat['Peso'] = 100*display_cat['Gasto previsto']/data['costs'] if data['costs'] else 0
            table(display_cat,hide_index=True,use_container_width=True)
        expenses = data['selected']['Egresos']
        if not expenses.empty:
            heading('Mayores compromisos pendientes', 'Hasta 15 obligaciones con mayor saldo, sin excluir meses futuros.')
            table(expenses.nlargest(15,'Saldo')[['ID','Vencimiento','Bodega','Responsable / concepto','Categoría','Monto CLP','Saldo']],hide_index=True,use_container_width=True)
        decision('Revisión del presupuesto', 'La planilla replica gastos de 2026, incluidos convenios y partidas puntuales. Validar su vigencia antes de tomar el total como compromiso definitivo.', True)

    with tabs[3]:
        heading('Medir el impacto antes de decidir', 'Sensibilidad derivada del presupuesto seleccionado. Los supuestos no modifican la fuente ni representan caja bancaria disponible.')
        a,b,c = st.columns(3)
        collection = a.slider('Realización de ingresos previstos (%)',0,120,100,1,key='d27_collection')
        change = b.slider('Variación del gasto previsto (%)',-30,30,0,1,key='d27_costs')
        opening = c.number_input('Reserva inicial del escenario (CLP)',min_value=0,value=0,step=100000,key='d27_opening')
        if mixed:
            st.caption('Los supuestos se aplican únicamente al presupuesto desde 2027; los registros históricos permanecen fijos en el modelo.')
        model = scenario(monthly,collection/100,change/100,opening)
        model_net = float(model['Resultado modelado'].sum())
        min_cash = float(model['Caja modelada'].min())
        cards([
            ('Cobro modelado',money(model['Cobro modelado'].sum()),f'{collection}% del ingreso previsto'),
            ('Gasto modelado',money(model['Gasto modelado'].sum()),f'Variación: {change:+d}%'),
            ('Resultado modelado',money(model_net),f"Cambio frente al plan: {money(model_net-data['result'])}"),
            ('Reserva adicional requerida',money(max(0,-min_cash)),'Para evitar cierres mensuales negativos en el modelo'),
        ])
        fig = go.Figure()
        fig.add_scatter(x=x,y=monthly['Acumulado previsto'],name='Plan base / saldo inicial cero',line=dict(color='#bac0c8',dash='dot'))
        fig.add_scatter(x=x,y=model['Caja modelada'],name='Caja del escenario',fill='tozeroy',fillcolor='rgba(60,66,76,.06)',line=dict(color=TEAL,width=2.5))
        fig.add_hline(y=0,line_color=RED,line_width=1)
        draw(fig,'d27_scenario',350)
        st.caption('Supone que los ingresos realizados y los gastos modelados ocurren al cierre de cada mes. No simula desfases intramensuales, impuestos adicionales ni recuperación posterior de cobros no realizados. Un porcentaje de realización menor puede reflejar retrasos o menor ingreso; no implica automáticamente incobrabilidad.')
        table(model,hide_index=True,use_container_width=True)

    with tabs[4]:
        render_canon_analyzer(data['selected']['Cargos'], selected_years, months)

    with tabs[5]:
        heading('Trazabilidad y reportes', 'Datos del documento 2027 filtrados por ejercicio, mes y centro.')
        a,b = st.columns([1,2])
        a.download_button('Descargar resumen mensual',display_frame(monthly).to_csv(index=False).encode('utf-8-sig'),f'bodegas_{year if year is not None else "todos_los_anos"}_mensual.csv','text/csv',key='d27_export_month')
        b.download_button('Descargar informe completo · HTML',export_report(data,year,scope).encode('utf-8'),f'bodegas_{year if year is not None else "todos_los_anos"}_informe.html','text/html',key='d27_report')
        for key,label in [('Cargos','Cargos y distribución de cobros'),('Egresos','Obligaciones por proveedor'),('caja','Movimientos de caja registrados')]:
            with st.expander(label):
                detail = data['selected'][key]
                table(detail,hide_index=True,use_container_width=True)
                st.download_button(f'Descargar {key}',detail.to_csv(index=False).encode('utf-8-sig'),f'bodegas_{year if year is not None else "todos_los_anos"}_{key}.csv','text/csv',key=f'd27_export_{key}')
        with st.expander('Fuente, definiciones y criterios de cálculo'):
            st.markdown(f'[Abrir documento consolidado]({SOURCE_URL})')
            st.write('Esta pestaña consulta únicamente el nuevo documento consolidado. El CSV publica Resumen; se lee la exportación XLSX de ese mismo documento para acceder a Cargos, Ingresos, Egresos, Pagos y Conciliación. No consulta ni suma los documentos anteriores.')
            st.write('Actualización: cinco minutos de caché o el botón Actualizar datos. Ingreso previsto = Canon + Gasto común + Electricidad + Seguridad + Otros. Resultado previsto = ingresos previstos − gastos previstos. Margen = resultado / ingresos. Cobranza de equilibrio = gasto / ingresos; puede superar 100%.')
            st.write('Por cobrar, por pagar y saldo a favor son los valores calculados publicados. No equivalen únicamente a deuda vencida. La fecha de evaluación clasifica esos saldos vigentes y no reconstruye una situación pasada. La caja conserva los importes registrados distintos de cero en Ingresos y Pagos, incluidos reversos con su signo original. Los importes sin monto numérico no afectan las sumas y conservan su control en el detalle.')
            st.write('Otros incluye intereses y garantías. Los abonos ya aplicados se leen de Cargos y Conciliación, sin volver a aplicarlos. La fecha Vence del histórico corresponde a la primera operación del mes según el documento; no se inventan fechas contractuales. No se trasladan saldos históricos como nuevos cargos de enero de 2027. Las referencias TR son internas y no constituyen comprobantes bancarios. No hay saldo bancario inicial en la fuente.')
    with tabs[6]:
        render_board_questions(data,tables,None if space=='Todos' else space,model=director_model)
    st.markdown(f'<div class="d27-caption">Balmaceda · {exercise} · CLP · Presupuesto y caja se presentan por separado. Los importes mostrados se redondean al peso; los cálculos conservan la precisión de la fuente.</div>',unsafe_allow_html=True)
