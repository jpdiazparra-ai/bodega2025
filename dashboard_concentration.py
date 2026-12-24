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


def concentration_figure(matrix):
    import plotly.graph_objects as go
    import numpy as np
    values=matrix.astype(float)
    peak=float(values.max().max()) if not values.empty else 0
    chart=go.Figure(go.Heatmap(x=[str(y) for y in values.columns],y=values.index,z=(values/1_000_000).values,customdata=values.values,
        colorscale=[[0,'#f7f9fc'],[.3,'#c7d9eb'],[.65,'#7399be'],[1,'#335d86']],zmin=0,
        hovertemplate='%{y}<br>Año %{x}<br>Ingreso base: $%{customdata:,.0f}<br>%{z:.2f} millones CLP<extra></extra>',hoverongaps=False,xgap=4,ygap=4,
        colorbar=dict(title='Millones<br>CLP',thickness=9,tickformat=',.0f')))
    for row,label in enumerate(values.index):
        for col,year in enumerate(values.columns):
            value=values.iloc[row,col]
            text='—' if pd.isna(value) else f'{value/1_000_000:.1f}'.replace('.',',')
            chart.add_annotation(x=col,y=row,text='<b>'+text+'</b>',showarrow=False,font=dict(size=11,color='#ffffff' if pd.notna(value) and value>peak*.8 else '#2b4259'))
    chart.update_layout(height=max(300,min(600,110+35*len(values))),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=15,r=20,t=30,b=25),font=dict(size=11,color='#7a8491'),separators=',.',yaxis=dict(type='category',categoryorder='array',categoryarray=list(values.index),range=[max(len(values),1)-.5,-.5],tickmode='array',tickvals=list(range(len(values))),ticktext=list(values.index),automargin=True),xaxis=dict(type='category',categoryorder='array',categoryarray=[str(y) for y in values.columns],range=[-.5,max(len(values.columns),1)-.5],tickmode='array',tickvals=list(range(len(values.columns))),ticktext=[str(y) for y in values.columns],side='top',showgrid=False))
    return chart


def render_concentration(charges):
    import streamlit as st
    import plotly.graph_objects as go
    st.markdown('<div class="d27-section">Concentración por espacio y año</div><div class="d27-sub">Por defecto se consolida cada espacio, reuniendo a sus arrendatarios históricos. El selector permite abrir el desglose por arrendatario.</div>',unsafe_allow_html=True)
    c1,c2=st.columns([1,2])
    mode=c1.selectbox('Ver concentración',['Por espacio','Por arrendatario'],key='d27_concentration_mode')
    tenant=None
    if mode=='Por arrendatario':
        names=sorted(name for name in charges.loc[charges['Bodega'].isin(RENTAL_SPACES), 'Arrendatario'].dropna().unique() if str(name).strip())
        selected=c2.selectbox('Arrendatario de la concentración',['Todos']+names,key='d27_concentration_tenant')
        if selected!='Todos':tenant=selected
    data=concentration_model(charges,mode=='Por arrendatario',tenant)
    totals,matrix=data['totals'],data['matrix']
    if totals.empty:
        st.info('No hay ingresos para esta selección de concentración.');return
    top=totals.iloc[0]
    top_share=f"{top['Participación']:.1%}".replace('.',',')
    top3_share=f"{totals.head(3)['Participación'].sum():.1%}".replace('.',',')
    st.caption(f"Mayor participación: {top['Cuenta']} · {top_share}. Las tres cuentas principales reúnen {top3_share} del ingreso base. No mide ocupación ni rentabilidad por superficie.")
    st.plotly_chart(concentration_figure(matrix),use_container_width=True,key='d27_concentration_heat',config={'displayModeBar':False})
    st.caption('Valores en millones de CLP (MM). Un guion indica ausencia de registros; 0,0 es un importe registrado igual a cero. El cursor muestra el monto exacto en pesos. La participación usa el total de los filtros generales.')
    with st.expander('Detalle por concepto de la concentración',expanded=False):
        detail=totals[data['dimensions']+COMPONENTS+['Ingreso base','Participación','Por cobrar']].copy()
        detail['Participación']*=100
        st.dataframe(detail.style.format(formatters(detail),na_rep='—'),hide_index=True,use_container_width=True)
