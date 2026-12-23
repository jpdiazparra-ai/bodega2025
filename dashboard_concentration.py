"""Concentración sobre cargos: espacio físico por defecto, arrendatario opcional."""
import pandas as pd
from bodegas_sources import COMPONENTS
from bodegas_formatting import styled_table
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
    st.caption(f"Mayor participación: {top['Cuenta']} · {top['Participación']:.1%}. Las tres cuentas principales reúnen {totals.head(3)['Participación'].sum():.1%} del ingreso base del dashboard. No mide ocupación ni rentabilidad por superficie.".replace('.',','))
    chart=go.Figure(go.Heatmap(x=[str(y) for y in matrix.columns],y=matrix.index,z=matrix.values,
        colorscale=[[0,'#f7f9fc'],[.3,'#c7d9eb'],[.65,'#7399be'],[1,'#335d86']],
        hovertemplate='%{y}<br>Año %{x}<br>Ingreso base: $%{z:,.0f}<extra></extra>',hoverongaps=False,xgap=4,ygap=4,colorbar=dict(title='CLP',thickness=10)))
    chart.update_layout(height=max(280,min(560,90+30*len(matrix))),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=15,r=20,t=15,b=25),font=dict(size=11,color='#7a8491'),separators=',.',yaxis=dict(autorange='reversed',automargin=True),xaxis=dict(type='category',side='top',showgrid=False))
    st.plotly_chart(chart,use_container_width=True,key='d27_concentration_heat',config={'displayModeBar':False})
    table=matrix.copy();table.columns=[str(col) for col in table.columns]
    table=table.join(totals.set_index('Cuenta')[['Ingreso base','Participación','Por cobrar']])
    table['Participación']*=100
    table=table.rename_axis('Espacio / arrendatario' if mode=='Por arrendatario' else 'Bodega').reset_index()
    st.dataframe(styled_table(table),hide_index=True,use_container_width=True,height=min(520,38+35*len(table)))
    st.caption('Cada columna corresponde a un año seleccionado. Un guion indica ausencia de registros; cero indica importe registrado igual a cero. La participación se calcula sobre todos los ingresos de los filtros generales, incluso al consultar un arrendatario específico.')
    with st.expander('Detalle por concepto de la concentración',expanded=False):
        detail=totals[data['dimensions']+COMPONENTS+['Ingreso base','Participación','Por cobrar']].copy()
        detail['Participación']*=100
        st.dataframe(styled_table(detail),hide_index=True,use_container_width=True)
