"""Canon del documento consolidado, con la configuración de superficies existente."""
from html import escape
import pandas as pd
from bodegas_formatting import styled_table
from rental_spaces import RENTAL_SPACES
from bodegas_palette import SPACE_COLORS as COLORS, space_color as color

AREA_M2={'E-1':120,'E-2':72,'E-3':72,'E-4':72,'E-5':180,'E-6':130,'E-7':60}


def canon_model(charges, years=None, months=None, spaces=None):
    frame=charges.copy()
    frame=frame.loc[frame['Bodega'].isin(RENTAL_SPACES)].copy()
    frame['Mes']=pd.to_datetime(frame['Mes']).dt.to_period('M').dt.to_timestamp()
    frame['Canon']=pd.to_numeric(frame['Canon'],errors='coerce')
    if years is not None:frame=frame.loc[frame['Mes'].dt.year.isin(years)]
    if months is not None:frame=frame.loc[frame['Mes'].dt.month.isin(months)]
    if spaces is not None:frame=frame.loc[frame['Bodega'].isin(spaces)]
    monthly=frame.groupby(['Mes','Bodega'],as_index=False)['Canon'].sum(min_count=1).sort_values(['Mes','Bodega'])
    monthly['Año']=monthly['Mes'].dt.year
    annual=monthly.groupby(['Año','Bodega'],as_index=False)['Canon'].sum(min_count=1)
    # El consolidado ya agrega por mes. Un mes con otros cargos y canon cero
    # no es un registro de canon para el promedio unitario.
    unit=monthly.loc[monthly['Canon'].notna() & monthly['Canon'].ne(0)].groupby(['Año','Bodega'],as_index=False).agg(
        **{'Canon mensual promedio':('Canon','mean'),'Meses con canon':('Mes','count')})
    unit['Superficie m²']=unit['Bodega'].map(AREA_M2)
    unit['CLP/m² mensual']=unit['Canon mensual promedio']/unit['Superficie m²']
    unit['CLP/m² diario']=unit['CLP/m² mensual']/30
    return {'monthly':monthly,'annual':annual,'unit':unit,'charges':frame}


def render_canon_analyzer(charges, years, months):
    import streamlit as st
    import plotly.graph_objects as go

    available=sorted(charges.loc[charges['Bodega'].isin(RENTAL_SPACES),'Bodega'].unique(),key=lambda value:int(value.split('-')[-1]))
    st.markdown('<div class="canon27-header"><div class="d27-section">Analizador de canon por bodega</div><div class="d27-sub">Colores estables por espacio, comparaciones por año y mapas con importes visibles. Los filtros generales también se aplican aquí.</div></div>',unsafe_allow_html=True)
    if 'd27_canon_spaces' in st.session_state:
        st.session_state['d27_canon_spaces'] = [name for name in st.session_state['d27_canon_spaces'] if name in available]
    with st.expander('Ajustar bodegas del analizador',expanded=False):
        selected=st.multiselect('Bodegas del analizador',available,default=available,key='d27_canon_spaces')
    if not selected:
        st.info('Selecciona al menos una bodega para analizar el canon.');return
    model=canon_model(charges,years,months,selected)
    series,annual,unit=(model[key] for key in ['monthly','annual','unit'])
    if series.empty:
        st.info('No hay registros de canon para esta selección.');return
    legend=''.join(f'<span style="border-color:{color(space)}55"><i style="background:{color(space)}"></i>{escape(space)}</span>' for space in selected)
    st.markdown(f'<div class="canon27-legend">{legend}</div>',unsafe_allow_html=True)
    periods=pd.DatetimeIndex([pd.Timestamp(year=int(year),month=int(month),day=1) for year in sorted(years) for month in sorted(months)])
    monthly_matrix=series.pivot(index='Mes',columns='Bodega',values='Canon').reindex(index=periods,columns=selected)
    annual_matrix=annual.pivot(index='Bodega',columns='Año',values='Canon').reindex(index=selected,columns=sorted(years))
    valid=unit.loc[unit['Superficie m²'].notna()].copy()
    unit_matrix=valid.pivot(index='Bodega',columns='Año',values='CLP/m² mensual').reindex(index=selected,columns=sorted(years))
    tabs=st.tabs(['Canon mensual','Canon anual','Canon por m²','Mapas de calor'])

    def draw(fig,key,ytitle,height=350,heat=False):
        fig.update_layout(height=height,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
            font=dict(family='Arial, sans-serif',size=11,color='#7a8491'),
            margin=dict(l=10,r=16,t=38,b=25),legend=dict(orientation='h',y=1.06,x=0,font_size=10),
            hovermode='closest' if heat else 'x unified',separators=',.',yaxis_title=ytitle,
            hoverlabel=dict(bgcolor='#fff',font_size=11,bordercolor='#d7dce2'))
        fig.update_xaxes(showgrid=False,zeroline=False)
        fig.update_yaxes(automargin=True,gridcolor='#e7ebf0',zeroline=False,separatethousands=True)
        if not heat:fig.update_yaxes(tickformat=',.0f')
        st.plotly_chart(fig,use_container_width=True,key=key,config={'displaylogo':False,'scrollZoom':False,'modeBarButtonsToRemove':['lasso2d','select2d']})

    def comparison_table(matrix,extra=None):
        table=matrix.copy();table.columns=[str(value) for value in table.columns]
        if extra=='total':table['Total del período']=table.sum(axis=1,min_count=1)
        if extra=='surface':table.insert(0,'Superficie m²',[AREA_M2.get(space) for space in table.index])
        table=table.rename_axis('Bodega').reset_index()
        st.dataframe(styled_table(table),hide_index=True,use_container_width=True,height=min(480,38+35*len(table)))
        return table

    with tabs[0]:
        kind=st.radio('Vista del canon mensual',['Apilado','Líneas por bodega'],horizontal=True,key='d27_canon_monthly_type')
        fig=go.Figure()
        for space in selected:
            values=monthly_matrix[space]
            custom=values.map(lambda v:'Sin registro' if pd.isna(v) else 'Histórico / presupuesto publicado')
            hover=f'<b>{escape(space)}</b><br>%{{x|%b %Y}}<br>$%{{y:,.0f}}<br>%{{customdata}}<extra></extra>'
            if kind=='Apilado':
                fig.add_bar(x=periods,y=values.fillna(0),name=space,marker=dict(color=color(space),line=dict(color=color(space),width=.4)),opacity=.8,customdata=custom,hovertemplate=hover)
            else:
                fig.add_scatter(x=periods,y=values,name=space,mode='lines+markers',line=dict(color=color(space),width=2),marker_size=3,connectgaps=False,customdata=custom,hovertemplate=hover)
        total=monthly_matrix.sum(axis=1,min_count=1)
        fig.add_scatter(x=periods,y=total,name='Total canon',mode='lines',line=dict(color='#263444',width=3),connectgaps=False,hovertemplate='<b>Total canon</b><br>%{x|%b %Y}<br>$%{y:,.0f}<extra></extra>')
        fig.update_layout(barmode='stack',bargap=.22)
        fig.update_xaxes(tickformat='%b %Y',nticks=14,rangeslider_visible=False,range=[periods.min()-pd.Timedelta(days=15),periods.max()+pd.Timedelta(days=15)])
        if any(year>=2027 for year in years):
            fig.add_vrect(x0=max(pd.Timestamp('2027-01-01'),periods.min()),x1=periods.max()+pd.Timedelta(days=15),fillcolor='#dce6f2',opacity=.22,line_width=0,layer='below')
        draw(fig,'d27_canon_monthly','Canon mensual · CLP',370)
        st.caption('El bloque sombreado corresponde al presupuesto desde 2027. El canon no incluye servicios ni equivale a cobros. Puedes ocultar series desde la leyenda y ampliar un tramo.')
    with tabs[1]:
        fig=go.Figure()
        for space in selected:
            own=annual.loc[annual['Bodega'].eq(space)]
            fig.add_bar(x=own['Año'].astype(str),y=own['Canon'],name=space,marker=dict(color=color(space),line=dict(color=color(space),width=.5),pattern=dict(shape=['/' if year>=2027 else '' for year in own['Año']],solidity=.1)),hovertemplate=f'<b>{escape(space)}</b><br>Año %{{x}}<br>Canon: $%{{y:,.0f}}<extra></extra>')
        fig.update_layout(barmode='group')
        draw(fig,'d27_canon_annual','Canon acumulado · CLP')
        st.caption('Las barras rayadas identifican presupuesto. La tabla consolida cada bodega y permite comparar sus ejercicios en una sola fila.')
        comparison_table(annual_matrix,'total')
    with tabs[2]:
        scale=st.radio('Escala del canon por m²',['Mensual','Diario'],horizontal=True,key='d27_canon_unit_scale')
        col='CLP/m² mensual' if scale=='Mensual' else 'CLP/m² diario'
        fig=go.Figure()
        for space in selected:
            own=valid.loc[valid['Bodega'].eq(space)].set_index('Año')[col].reindex(sorted(years))
            fig.add_scatter(x=[str(year) for year in own.index],y=own.values,name=space,mode='lines+markers',connectgaps=False,line=dict(color=color(space),width=2.3),marker=dict(size=6,color=color(space),line=dict(color='#fff',width=1)),hovertemplate=f'<b>{escape(space)}</b><br>Año %{{x}}<br>%{{y:,.0f}} CLP/m² · {scale.lower()}<extra></extra>')
        average=valid.groupby('Año')[col].mean().reindex(sorted(years))
        fig.add_scatter(x=average.index.astype(str),y=average.values,name='Promedio entre bodegas',mode='lines+markers',connectgaps=False,line=dict(color='#263444',width=3,dash='dash'))
        draw(fig,'d27_canon_unit',f'CLP/m² · {scale.lower()}')
        st.caption('Promedio de meses con canon registrado, dividido por las superficies existentes en Canon & Contratos. La escala diaria utiliza 30 días. Un guion indica ausencia de registros o superficie no definida; no se inventan valores.')
        comparison_table(unit_matrix if scale=='Mensual' else unit_matrix/30,'surface')
        unknown=[space for space in selected if space not in AREA_M2]
        if unknown:st.caption('Sin superficie definida: '+', '.join(unknown)+'. Se omiten del cálculo por m².')
    with tabs[3]:
        metric=st.selectbox('Métrica del mapa',['Canon anual','Canon mensual','CLP/m² mensual'],key='d27_canon_heat_metric')
        if metric=='Canon mensual':
            heat_year=st.selectbox('Año del mapa mensual',sorted(years),index=len(years)-1,key='d27_canon_heat_year')
            matrix=monthly_matrix.loc[monthly_matrix.index.year==heat_year].T
            matrix.columns=[['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'][date.month-1] for date in matrix.columns]
        else:matrix=(annual_matrix if metric=='Canon anual' else unit_matrix).copy()
        labels=[]
        for row in matrix.values:
            labels.append(['—' if pd.isna(value) else f'{value/1000000:.1f} M'.replace('.',',') if abs(value)>=1000000 else f'{value:,.0f}'.replace(',','.') for value in row])
        heat=go.Figure(go.Heatmap(x=[str(value) for value in matrix.columns],y=matrix.index,z=matrix.values,text=labels,texttemplate='%{text}',textfont=dict(size=11,color='#203247'),hoverongaps=False,
            colorscale=[[0,'#f6f9fc'],[.35,'#d9e7f3'],[.7,'#acc8e1'],[1,'#7fa4c7']],xgap=4,ygap=4,colorbar=dict(title='CLP/m²' if metric=='CLP/m² mensual' else 'CLP',thickness=9),
            hovertemplate='%{y}<br>%{x}<br>Valor: %{z:,.0f}<extra></extra>'))
        heat.update_yaxes(autorange='reversed');heat.update_xaxes(type='category',side='top')
        draw(heat,'d27_canon_heat','',max(280,90+35*len(matrix)),True)
        st.caption('Más intensidad indica mayor valor en esta vista. Los importes exactos se ven al pasar el cursor. El mapa mantiene los años, meses y bodegas seleccionados; el presupuesto no representa caja.')
        table=comparison_table(matrix)
        st.download_button('Descargar comparación del mapa',table.to_csv(index=False).encode('utf-8-sig'),'bodegas_canon_mapa.csv','text/csv',key='d27_canon_heat_csv')
    with st.expander('Detalle y descarga del analizador',expanded=False):
        detail=model['charges'][['Mes','Bodega','Arrendatario','Canon','Origen']].sort_values(['Mes','Bodega'])
        st.dataframe(styled_table(detail),hide_index=True,use_container_width=True)
        st.download_button('Descargar canon mensual por bodega',series.to_csv(index=False).encode('utf-8-sig'),'bodegas_canon_mensual.csv','text/csv',key='d27_canon_csv')
