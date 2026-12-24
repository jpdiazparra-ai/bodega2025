"""Concentración sobre cargos: espacio físico por defecto, arrendatario opcional."""
import pandas as pd
from bodegas_sources import COMPONENTS
from bodegas_formatting import formatters
from rental_spaces import RENTAL_SPACES


def concentration_model(charges,by_tenant=False,tenant=None):
    frame=charges.copy()
    frame['Año']=pd.to_datetime(frame['Mes']).dt.year
    frame['Ingreso base']=frame[COMPONENTS].sum(axis=1,min_count=1)
    base=float(frame['Ingreso base'].sum())
    frame=frame.loc[frame['Bodega'].isin(RENTAL_SPACES)].copy()
    if tenant is not None:frame=frame.loc[frame['Arrendatario'].eq(tenant)].copy()
    dimensions=['Bodega','Arrendatario'] if by_tenant else ['Bodega']
    annual=frame.groupby(dimensions+['Año'],as_index=False)['Ingreso base'].sum()
    totals=frame.groupby(dimensions,as_index=False)[COMPONENTS+['Ingreso base','Por cobrar']].sum().sort_values('Ingreso base',ascending=False)
    totals['Participación']=totals['Ingreso base']/base if base else 0.0
    annual['Cuenta']=annual['Bodega']+' / '+annual['Arrendatario'].replace('','Sin arrendatario') if by_tenant else annual['Bodega']
    totals['Cuenta']=totals['Bodega']+' / '+totals['Arrendatario'].replace('','Sin arrendatario') if by_tenant else totals['Bodega']
    matrix=annual.pivot(index='Cuenta',columns='Año',values='Ingreso base').reindex(totals['Cuenta'])
    return dict(annual=annual,totals=totals,matrix=matrix,base=base,dimensions=dimensions)


def concentration_figure(matrix,theme=None):
    import plotly.graph_objects as go
    import numpy as np
    classic=theme=='classic'
    colors=[[0,'#FFFFFF'],[.3,'#D7DDC0'],[.65,'#7FA482'],[1,'#0C3025']] if classic else [[0,'#f7f9fc'],[.3,'#c7d9eb'],[.65,'#7399be'],[1,'#335d86']]
    values=matrix.astype(float)
    peak=float(values.max().max()) if not values.empty else 0
    chart=go.Figure(go.Heatmap(x=[str(y) for y in values.columns],y=values.index,z=(values/1_000_000).values,customdata=values.values,
        colorscale=colors,zmin=0,
        hovertemplate='%{y}<br>Año %{x}<br>Ingreso base: $%{customdata:,.0f}<br>%{z:.2f} millones CLP<extra></extra>',hoverongaps=False,xgap=4,ygap=4,
        colorbar=dict(title='Millones<br>CLP',thickness=9,tickformat=',.0f')))
    for row,label in enumerate(values.index):
        for col,year in enumerate(values.columns):
            value=values.iloc[row,col]
            text='—' if pd.isna(value) else f'{value/1_000_000:.1f}'.replace('.',',')
            chart.add_annotation(x=col,y=row,text='<b>'+text+'</b>',showarrow=False,font=dict(size=11,color='#ffffff' if pd.notna(value) and value>peak*.8 else '#173D2A' if classic else '#2b4259'))
    chart.update_layout(height=max(300,min(600,110+35*len(values))),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=15,r=20,t=30,b=25),font=dict(size=11,color='#6B7B61' if classic else '#7a8491'),separators=',.',yaxis=dict(type='category',categoryorder='array',categoryarray=list(values.index),range=[max(len(values),1)-.5,-.5],tickmode='array',tickvals=list(range(len(values))),ticktext=list(values.index),automargin=True),xaxis=dict(type='category',categoryorder='array',categoryarray=[str(y) for y in values.columns],range=[-.5,max(len(values.columns),1)-.5],tickmode='array',tickvals=list(range(len(values.columns))),ticktext=[str(y) for y in values.columns],side='top',showgrid=False))
    return chart
