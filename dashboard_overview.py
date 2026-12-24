"""Overview financiero: ratios trazables, caja registrada y referencia Capex separada."""
from html import escape
import math
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dashboard_canon import AREA_M2


def clp(value):return '—' if value is None else ('−$' if value<0 else '$')+f'{abs(value):,.0f}'.replace(',','.')
def percent(value):return '—' if value is None else f'{value:.1%}'.replace('.',',')
def multiple(value):return '—' if value is None else f'{value:.2f}x'.replace('.',',')
def ratio(num,den):return float(num/den) if den>0 else None


def overview_model(data,capex=None,space=None):
    monthly=data['monthly'];charges=data['selected']['Cargos'];cutoff=data['cutoff']
    income=float(data['income']);costs=float(data['costs']);cash=float(data['receipts']-data['payments'])
    due=pd.to_datetime(charges['Vence']).lt(cutoff)
    original=float(charges.loc[due,'Total'].clip(lower=0).sum()) if 'Total' in charges else 0.0
    base={'available':False,'total':None,'selected_total':None,'cost':None,'expense':None,'records':0,'first':None,'last':None,'source_url':None}
    if capex is not None and not capex.empty:
        stock=capex.loc[pd.to_datetime(capex['Periodo_ref']).le(cutoff.to_period('M').to_timestamp())].copy()
        if not stock.empty:
            selected=stock.loc[stock['Año'].isin(monthly['Mes'].dt.year.unique()) & stock['Mes_num'].isin(monthly['Mes'].dt.month.unique())]
            base.update(available=True,total=float(stock['Monto'].sum()),selected_total=float(selected['Monto'].sum()),
                cost=float(stock.loc[stock['Estado_norm'].eq('COSTO'),'Monto'].sum()),expense=float(stock.loc[stock['Estado_norm'].eq('GASTO'),'Monto'].sum()),
                records=int(len(stock)),first=stock['Periodo_ref'].min().strftime('%m-%Y'),last=stock['Periodo_ref'].max().strftime('%m-%Y'),source_url=capex.attrs.get('source_url'))
    cash_capex=ratio(cash,base['total']) if base['available'] and space is None else None
    return {'income':income,'costs':costs,'result':float(data['result']),'cash_net':cash,'margin':ratio(float(data['result']),income),
        'coverage':ratio(income,costs),'cash_coverage':ratio(float(data['receipts']),float(data['payments'])),
        'delinquency':ratio(float(data['overdue_in']),original),'cash_capex':cash_capex,'capex':base,
        'space':space,'days_reference':cutoff.strftime('%d-%m-%Y'),
        'due30_in':float(data['due_30_in']),'due30_out':float(data['due_30_out']),
        'gap30':float(data['due_30_in']-data['due_30_out']),
        'current_debt':float(charges.loc[pd.to_datetime(charges['Vence']).le(cutoff),'Por cobrar'].clip(lower=0).sum()),
        'overdue_out':float(data['overdue_out']),'has_budget':bool(monthly['Origen'].ne('Histórico').any())}


def overview_figure(monthly):
    fig=go.Figure();x=monthly['Mes'];cash=monthly['Cobros reales'].sub(monthly['Pagos reales']).cumsum()
    fig.add_bar(x=x,y=monthly['Ingreso previsto'],name='Ingresos base',marker=dict(color='#668eaf',line=dict(color='#497dac',width=.6)),opacity=.72)
    fig.add_bar(x=x,y=-monthly['Gasto previsto'],name='Gastos base · signo de salida',customdata=monthly['Gasto previsto'],marker=dict(color='#d597a0',line=dict(color='#b35d68',width=.6)),opacity=.72,hovertemplate='%{x|%m-%Y}<br>Gastos base: $%{customdata:,.0f}<extra></extra>')
    fig.add_scatter(x=x,y=monthly['Resultado previsto'],name='Resultado base mensual',mode='lines+markers',line=dict(color='#293a50',width=2),marker=dict(size=4))
    fig.add_scatter(x=x,y=cash,name='Flujo acumulado registrado',mode='lines',line=dict(color='#497dac',width=2.5,dash='dot'))
    if x.min()<pd.Timestamp('2027-01-01')<=x.max():
        fig.add_vrect(x0='2027-01-01',x1=x.max()+pd.Timedelta(days=20),line_width=0,fillcolor='#dce6f1',opacity=.3,layer='below')
        fig.add_annotation(x=pd.Timestamp('2027-01-01'),y=1.03,xref='x',yref='paper',text='PRESUPUESTO 2027+',showarrow=False,xanchor='left',font=dict(size=9,color='#6a86a6'))
    step=max(1,math.ceil(len(x)/9));ticks=x.iloc[::step]
    months=['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic']
    ticks=list(ticks)
    if ticks and ticks[-1]!=x.iloc[-1]:ticks.append(x.iloc[-1])
    fig.update_layout(height=415,barmode='relative',bargap=.27,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=54,r=14,t=45,b=32),font=dict(family='Arial, sans-serif',size=11,color='#768296'),
        separators=',.',hovermode='x unified',legend=dict(orientation='h',y=1.16,x=0,font_size=10,bgcolor='rgba(0,0,0,0)'),
        hoverlabel=dict(bgcolor='#fff',font_size=11),xaxis=dict(type='date',showgrid=False,tickvals=ticks,ticktext=[f'{months[d.month-1]} {d.year}' for d in ticks]),
        yaxis=dict(title='CLP',automargin=True,gridcolor='#e7ebf1',zerolinecolor='#aeb9c7',zerolinewidth=1,separatethousands=True))
    return fig


def coverage_figure(coverage):
    value=coverage if coverage is not None else 0
    upper=max(1.5,math.ceil(value*2)/2)
    fig=go.Figure(go.Indicator(mode='gauge+number',value=value,number=dict(suffix='x',valueformat='.2f',font=dict(size=37,color='#26394f')),
        gauge=dict(axis=dict(range=[0,upper],tickvals=[0,1,upper],ticktext=['0','1,00',str(upper).replace('.',',')],tickfont_size=9),
            bgcolor='#edf1f6',borderwidth=0,bar=dict(color='#497dac' if value>=1 else '#b35d68',thickness=.25),
            steps=[dict(range=[0,min(1,upper)],color='#f0e5e8'),dict(range=[1,upper],color='#e2eaf3')],
            threshold=dict(line=dict(color='#45566d',width=2),thickness=.45,value=1))))
    fig.update_layout(height=175,margin=dict(l=22,r=22,t=16,b=18),paper_bgcolor='rgba(0,0,0,0)',font_color='#7c8899',separators=',.')
    return fig


def spark(values,color):
    numbers=[float(v) for v in values if pd.notna(v) and np.isfinite(v)]
    if len(numbers)<2:return '<div class="ov-spark-empty"></div>'
    numbers=numbers[-24:];low,high=min(numbers),max(numbers);span=high-low or 1
    points=' '.join(f'{i*260/(len(numbers)-1):.1f},{29-(v-low)/span*24:.1f}' for i,v in enumerate(numbers))
    return f'<svg class="ov-spark" viewBox="0 0 260 35" preserveAspectRatio="none" aria-hidden="true"><polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def render_overview(data,model,director):
    import streamlit as st
    monthly=data['monthly'];capex=model['capex'];cash=monthly['Cobros reales'].sub(monthly['Pagos reales']).cumsum()
    st.markdown('''<style>
    .ov-intro{display:flex;align-items:center;justify-content:space-between;gap:18px;margin:6px 0 14px}.ov-intro h2{font-size:24px!important;color:#26364c!important;font-weight:600!important;letter-spacing:-.04em!important;padding:0!important;margin:0!important}.ov-intro p{font-size:12px;color:#7a8799;margin:5px 0 0}.ov-ratios{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:11px;margin:12px 0 20px}.ov-ratio{min-width:0;background:linear-gradient(145deg,#fff,#f1f4f8);border:1px solid #dde4ec;border-radius:12px;padding:15px 16px 9px}.ov-kicker{color:#748296;font-size:9px;text-transform:uppercase;letter-spacing:.07em;font-weight:650}.ov-num{font-size:clamp(21px,2vw,29px);font-weight:600;letter-spacing:-.04em;color:#26364b;line-height:1.25;margin:10px 0 5px;font-variant-numeric:tabular-nums}.ov-note{color:#8792a1;font-size:10px;line-height:1.5;min-height:30px}.ov-spark{width:100%;height:32px;display:block;margin-top:5px}.ov-spark-empty{height:32px}.ov-chart-title{font-size:17px;font-weight:600;letter-spacing:-.025em;color:#344459;margin:3px 0 7px}.ov-rail-title{font-size:13px;font-weight:600;color:#42536b;margin:5px 0 10px}.ov-obligation{display:flex;justify-content:space-between;gap:15px;border-top:1px solid #e0e6ee;padding:11px 0;font-size:11px;color:#7b8797}.ov-obligation strong{color:#35465b;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}.ov-insights{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:14px 0}.ov-insight{background:#fff;border:1px solid #dde4ec;border-radius:11px;padding:17px 19px;min-width:0}.ov-insight strong{display:block;font-size:24px;color:#34465d;font-weight:550;letter-spacing:-.03em;margin:12px 0 7px}.ov-insight p{color:#8390a0;font-size:11px;line-height:1.6;margin:0}.ov-priority{border-left:3px solid #6686a9;background:#eaf0f7;border-radius:0 8px 8px 0;padding:13px 18px;font-size:12px;line-height:1.65;color:#5b6e85;margin:16px 0}
    @media(max-width:1250px){.ov-ratios{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:780px){.ov-ratios{grid-template-columns:repeat(2,minmax(0,1fr))}.ov-insights{grid-template-columns:1fr}}
    </style>''',unsafe_allow_html=True)
    st.markdown('<div class="ov-intro"><div><h2>Overview financiero.</h2><p>Ratios de la selección · base publicada, ejecución de caja y referencia de inversión.</p></div></div>',unsafe_allow_html=True)
    mratio=monthly['Resultado previsto'].div(monthly['Ingreso previsto'].replace(0,np.nan));cratio=monthly['Ingreso previsto'].div(monthly['Gasto previsto'].where(monthly['Gasto previsto'].gt(0)))
    cards=[('Flujo neto registrado',clp(model['cash_net']),'Cobros − pagos · no es saldo bancario',cash,'#497dac'),
        ('Margen de la base',percent(model['margin']),'Resultado base / ingresos base',mratio,'#344a66'),
        ('Cobertura de gastos',multiple(model['coverage']),'Ingresos base / gastos base',cratio,'#708cae'),
        ('Morosidad vencida',percent(model['delinquency']),'Saldo vencido / cargos vencidos',[], '#b35d68'),
        ('Flujo registrado / Capex',percent(model['cash_capex']),'Referencia global; no mide recuperación económica' if model['space'] is None else 'Capex sin distribución por bodega',cash/capex['total'] if capex['available'] and capex['total']>0 and model['space'] is None else [],'#9b7a82')]
    st.markdown('<div class="ov-ratios">'+''.join(f'<div class="ov-ratio"><div class="ov-kicker">{escape(label)}</div><div class="ov-num">{escape(value)}</div><div class="ov-note">{escape(note)}</div>{spark(series,color)}</div>' for label,value,note,series,color in cards)+'</div>',unsafe_allow_html=True)
    left,right=st.columns([3.05,1],gap='large')
    with left:
        st.markdown('<div class="ov-chart-title">Resultado y ejecución, en perspectiva.</div>',unsafe_allow_html=True)
        st.plotly_chart(overview_figure(monthly),use_container_width=True,key='d27_overview_trend',config={'displayModeBar':False})
        st.caption('Barras: ingresos base y egresos con signo de salida. Líneas: resultado mensual y flujo acumulado registrado desde cero. Histórico antes de 2027; presupuesto desde 2027. La línea de caja no incorpora un saldo bancario inicial.')
    with right:
        st.markdown('<div class="ov-rail-title">Cobertura de la base</div>',unsafe_allow_html=True)
        if model['coverage'] is None:st.caption('Sin gastos positivos para calcular cobertura.')
        else:st.plotly_chart(coverage_figure(model['coverage']),use_container_width=True,key='d27_overview_coverage',config={'displayModeBar':False})
        st.markdown('<div class="ov-rail-title">Presión de vencimientos · 30 días</div>'+''.join(f'<div class="ov-obligation"><span>{label}</span><strong>{clp(value)}</strong></div>' for label,value in [('Por cobrar que vence',model['due30_in']),('Por pagar que vence',model['due30_out']),('Diferencia teórica',model['gap30']),('Deuda exigible al corte',model['current_debt'])]),unsafe_allow_html=True)
        st.caption('Ventana desde la fecha de evaluación. No es liquidez disponible: no considera caja inicial ni certeza de cobranza.')
    if model['margin'] is not None and model['margin']<0:priority='La base seleccionada presenta déficit. Revisar los meses negativos y los compromisos antes de asumir nuevas salidas.'
    elif model['current_debt']>0:priority=f"Prioridad de seguimiento: {clp(model['current_debt'])} de deuda exigible. Los cargos futuros permanecen separados en Cobranza y vencimientos."
    else:priority='La selección no publica deuda exigible al corte. Revisar los próximos vencimientos y los supuestos del presupuesto.'
    st.markdown(f'<div class="ov-priority">{escape(priority)}</div>',unsafe_allow_html=True)
    exposure=director['exposure'];top=exposure.iloc[0] if not exposure.empty else None
    concentration=percent(float(top['Participación'])/100) if top is not None and pd.notna(top['Participación']) else '—'
    identity=f"{top['Arrendatario']} · {top['Espacios']}. Acumulado del período, no cartera contractual vigente." if top is not None else 'Sin ingresos por arrendatario identificados en la selección.'
    capex_note=f"Base global de la pestaña Capex · {capex['first']} a {capex['last']} · {capex['records']} movimientos. No se reparte entre bodegas." if capex['available'] else 'La fuente Capex no está disponible; los ratios que la requieren quedan sin cálculo.'
    insights=[('Resultado de la base',clp(model['result']),'Ingresos menos todos los gastos publicados. No equivale a NOI, utilidad neta auditada ni caja distribuible.'),('Concentración por arrendatario',concentration,identity),('Base histórica Capex',clp(capex['total']),capex_note)]
    st.markdown('<div class="ov-insights">'+''.join(f'<div class="ov-insight"><div class="ov-kicker">{escape(label)}</div><strong>{escape(value)}</strong><p>{escape(note)}</p></div>' for label,value,note in insights)+'</div>',unsafe_allow_html=True)
    with st.expander('Ratios, fuentes y alcance del Overview',expanded=False):
        st.write('Los filtros de años, meses y bodega se aplican a ingresos, egresos, saldos y caja. El Capex es una referencia histórica global hasta el mes de evaluación, aunque la selección financiera comience después de la inversión. No se vuelve a descontar de los pagos publicados.')
        if capex['available']:
            st.write(f"Capex en los años y meses seleccionados: {clp(capex['selected_total'])}. Base histórica global: {clp(capex['total'])}; Costo: {clp(capex['cost'])}; Gasto: {clp(capex['expense'])}.")
            if capex['source_url']:st.markdown(f"[Abrir la fuente de la pestaña Capex]({capex['source_url']})")
        st.write('Flujo / Capex = flujo neto registrado de la selección / base Capex global. No es rentabilidad sobre capital propio ni porcentaje de inversión recuperada. Se omite por bodega porque la fuente Capex no aporta reparto por espacio.')
        st.write('Cobertura = ingresos base / gastos base; no es DSCR. Morosidad = saldo vencido / cargos originales con vencimiento anterior al corte. El saldo bancario, NOI, DSCR y LTV no se infieren de otros indicadores. Los guiones indican datos o denominador insuficientes.')
