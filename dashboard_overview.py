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
    fig.add_bar(x=x,y=monthly['Ingreso previsto'],name='Ingresos base',marker=dict(color='#85b1e1',line=dict(color='#0071e3',width=.6)),opacity=.72)
    fig.add_bar(x=x,y=-monthly['Gasto previsto'],name='Gastos base · signo de salida',customdata=monthly['Gasto previsto'],marker=dict(color='#d9958e',line=dict(color='#c75149',width=.6)),opacity=.72,hovertemplate='%{x|%m-%Y}<br>Gastos base: $%{customdata:,.0f}<extra></extra>')
    fig.add_scatter(x=x,y=monthly['Resultado previsto'],name='Resultado base mensual',mode='lines+markers',line=dict(color='#1d1d1f',width=2),marker=dict(size=4))
    fig.add_scatter(x=x,y=cash,name='Flujo acumulado registrado',mode='lines',line=dict(color='#0071e3',width=2.5,dash='dot'))
    if x.min()<pd.Timestamp('2027-01-01')<=x.max():
        fig.add_vrect(x0='2027-01-01',x1=x.max()+pd.Timedelta(days=20),line_width=0,fillcolor='#DDE1C9',opacity=.3,layer='below')
        fig.add_annotation(x=pd.Timestamp('2027-01-01'),y=1.03,xref='x',yref='paper',text='PRESUPUESTO 2027+',showarrow=False,xanchor='left',font=dict(size=9,color='#6C795D'))
    step=max(1,math.ceil(len(x)/9));ticks=x.iloc[::step]
    months=['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic']
    ticks=list(ticks)
    if ticks and ticks[-1]!=x.iloc[-1]:ticks.append(x.iloc[-1])
    fig.update_layout(height=415,barmode='relative',bargap=.27,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=54,r=14,t=45,b=32),font=dict(family='Arial, sans-serif',size=11,color='#6C795D'),
        separators=',.',hovermode='x unified',legend=dict(orientation='h',y=1.16,x=0,font_size=10,bgcolor='rgba(0,0,0,0)'),
        hoverlabel=dict(bgcolor='#fff',font_size=11),xaxis=dict(type='date',showgrid=False,tickvals=ticks,ticktext=[f'{months[d.month-1]} {d.year}' for d in ticks]),
        yaxis=dict(title='CLP',automargin=True,gridcolor='#DCE4DE',zerolinecolor='#A1AB89',zerolinewidth=1,separatethousands=True))
    return fig


def coverage_figure(coverage):
    value=coverage if coverage is not None else 0
    upper=max(1.5,math.ceil(value*2)/2)
    fig=go.Figure(go.Indicator(mode='gauge+number',value=value,number=dict(suffix='x',valueformat='.2f',font=dict(size=37,color='#1d1d1f')),
        gauge=dict(axis=dict(range=[0,upper],tickvals=[0,1,upper],ticktext=['0','1,00',str(upper).replace('.',',')],tickfont_size=9),
            bgcolor='#FFFFFF',borderwidth=0,bar=dict(color='#0071e3' if value>=1 else '#c75149',thickness=.25),
            steps=[dict(range=[0,min(1,upper)],color='#F7E5D6'),dict(range=[1,upper],color='#eef1f6')],
            threshold=dict(line=dict(color='#3D6650',width=2),thickness=.45,value=1))))
    fig.update_layout(height=175,margin=dict(l=22,r=22,t=16,b=18),paper_bgcolor='rgba(0,0,0,0)',font_color='#6C795D',separators=',.')
    return fig


def spark(values,color):
    numbers=[float(v) for v in values if pd.notna(v) and np.isfinite(v)]
    if len(numbers)<2:return '<div class="ov-spark-empty"></div>'
    numbers=numbers[-24:];low,high=min(numbers),max(numbers);span=high-low or 1
    points=' '.join(f'{i*260/(len(numbers)-1):.1f},{29-(v-low)/span*24:.1f}' for i,v in enumerate(numbers))
    return f'<svg class="ov-spark" viewBox="0 0 260 35" preserveAspectRatio="none" aria-hidden="true"><polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
