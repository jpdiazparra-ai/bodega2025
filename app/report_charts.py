"""Gráficos de presentación coherentes con la interfaz vigente."""
import json
import pandas as pd
import plotly.graph_objects as go

def charts(data):
    m=data['monthly'];categories=data['categories'];parts=list(categories[['Categoría','Monto CLP']].itertuples(index=False,name=None));parts=parts[:5]+([('Otros gastos',sum(v for _,v in parts[5:]))] if len(parts)>5 else [])
    bridge=go.Figure(go.Waterfall(x=['Ingresos']+[k for k,_ in parts]+['Resultado'],y=[data['income']]+[-float(v) for _,v in parts]+[0],measure=['absolute']+['relative']*len(parts)+['total'],customdata=[data['income']]+[-float(v) for _,v in parts]+[data['result']],decreasing=dict(marker_color='#d9dfe7'),increasing=dict(marker_color='#91aed2'),totals=dict(marker_color='#0071e3'),connector=dict(line_color='#d7dce3'),hovertemplate='%{x}<br>$%{customdata:,.0f}<extra></extra>'))
    years=sorted(m['Mes'].dt.year.unique());labels=[str(y)+(' · P' if y>=2027 else ' · H') for y in years];months=['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'];keys=set(data['selected']['Cargos']['Mes'].dt.strftime('%Y-%m'))|set(data['selected']['Egresos']['Período'].dt.strftime('%Y-%m'));matrix=[]
    for year in years:
        values=[]
        for month in range(1,13):
            rows=m.loc[m['Mes'].eq(pd.Timestamp(year=year,month=month,day=1))]
            values.append(float(rows['Resultado previsto'].sum())/1e6 if f'{year}-{month:02}' in keys and len(rows) else None)
        matrix.append(values)
    extent=max([.01]+[abs(v) for row in matrix for v in row if v is not None])
    heat=go.Figure(go.Heatmap(x=months,y=labels,z=matrix,text=[[None if v is None else f'{v:.1f}'.replace('.',',') for v in row] for row in matrix],texttemplate='%{text}',colorscale=[[0,'#c75149'],[.5,'#f5f6f8'],[1,'#0071e3']],zmin=-extent,zmax=extent,zmid=0,xgap=4,ygap=4,hoverongaps=False,colorbar=dict(title='MM',thickness=8)))
    heat.update_yaxes(autorange='reversed');heat.update_xaxes(side='top');spread=go.Figure()
    for year,label in zip(years,labels):
        rows=m.loc[m['Mes'].dt.year.eq(year)&m['Ingreso previsto'].gt(0)]
        spread.add_box(x=[label]*len(rows),y=(rows['Resultado previsto']/rows['Ingreso previsto']*100).tolist(),name=label,boxpoints='outliers',line=dict(color='#8a97aa' if year>=2027 else '#0071e3',width=1.2),fillcolor='#eff1f5' if year>=2027 else '#e9f2fc',marker_size=4,showlegend=False)
    spread.update_yaxes(ticksuffix='%')
    for fig in [bridge,heat,spread]:
        fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(family='-apple-system,Arial,sans-serif',color='#86868b',size=10),margin=dict(l=48,r=20,t=28,b=45),separators=',.');fig.update_yaxes(gridcolor='#eeeef2',zerolinecolor='#e0e0e5')
    return {key:json.loads(fig.to_json()) for key,fig in [('overview_bridge',bridge),('panorama_heat',heat),('panorama_spread',spread)]}
