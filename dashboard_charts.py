"""Gráficos compartidos por dashboard y presentación; importes de origen intactos."""
import pandas as pd
import plotly.graph_objects as go

AGE_ORDER=['Más de 90 días','61–90 días','31–60 días','1–30 días','Por vencer']
AGE_COLORS=['#c75149','#d9958e','#D98765','#B19760','#0071e3']

def clp(value):
    return ('−$' if value<0 else '$')+f'{abs(value):,.0f}'.replace(',','.')

def share(value,total):return f'{100*value/total:.1f}%'.replace('.',',') if total>0 else ''

def base_layout(height,left):
    return dict(height=height,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family='Arial, sans-serif',size=11,color='#6C795D'),margin=dict(l=left,r=14,t=34,b=18),
        showlegend=False,barmode='overlay',bargap=.48,separators=',.',hovermode='closest',
        hoverlabel=dict(bgcolor='#fff',font=dict(size=12,color='#1d1d1f'),bordercolor='#DCE4DE'),
        xaxis=dict(showgrid=False,zeroline=False,showticklabels=False,fixedrange=True),
        yaxis=dict(type='category',autorange='reversed',showgrid=False,zeroline=False,ticks='',automargin=True,fixedrange=True))

def aging_figure(aging):
    values=pd.to_numeric(aging.reindex(AGE_ORDER),errors='coerce').fillna(0).astype(float)
    total=float(values.sum());peak=max(1,float(values.abs().max()))
    fig=go.Figure()
    if values.abs().sum()>0:fig.add_bar(x=[peak]*len(values),y=AGE_ORDER,orientation='h',marker=dict(color='#FFFFFF',cornerradius=5),hoverinfo='skip',showlegend=False)
    fig.add_bar(x=values.tolist(),y=AGE_ORDER,orientation='h',marker=dict(color=AGE_COLORS,cornerradius=5),
        customdata=[[clp(value),share(value,total)] for value in values],
        hovertemplate='<b>%{y}</b><br>Saldo: %{customdata[0]}<br>Participación: %{customdata[1]}<extra></extra>')
    fig.update_layout(**base_layout(305,112))
    fig.update_xaxes(range=[min(0,float(values.min())*1.8),peak*1.8])
    fig.update_yaxes(categoryorder='array',categoryarray=AGE_ORDER)
    for i,(label,value) in enumerate(values.items()):
        text=clp(value)+(f' · {share(value,total)}' if value and total>0 else '')
        fig.add_annotation(x=float(value),y=label,text=text,showarrow=False,xanchor='left' if value>=0 else 'right',xshift=9 if value>=0 else -9,
            font=dict(size=11,color=AGE_COLORS[i] if value else '#899174'))
    fig.add_annotation(x=0,y=1.13,xref='paper',yref='paper',text='SALDO ANALIZADO  '+clp(total),showarrow=False,xanchor='left',font=dict(size=10,color='#6C795D'))
    return fig


def cost_concentration_figure(categories):
    frame=categories[['Categoría','Monto CLP']].copy()
    frame['Monto CLP']=pd.to_numeric(frame['Monto CLP'],errors='coerce').fillna(0)
    frame=frame.sort_values('Monto CLP',ascending=False,kind='stable')
    labels=frame['Categoría'].astype(str).tolist();values=frame['Monto CLP'].astype(float).tolist()
    total=sum(values);peak=max([1]+[abs(value) for value in values])
    palette=['#c75149','#0071e3','#a5bcd7']+['#B8C3A0']*max(0,len(values)-3)
    colors=[palette[i] if value>=0 else '#85b1e1' for i,value in enumerate(values)]
    fig=go.Figure(go.Bar(x=values,y=labels,orientation='h',marker=dict(color=colors,cornerradius=4),
        customdata=[[clp(value),share(value,total)] for value in values],
        hovertemplate='<b>%{y}</b><br>Gasto neto: %{customdata[0]}<br>Participación: %{customdata[1]}<extra></extra>'))
    fig.update_layout(**base_layout(max(320,min(560,60+29*len(values))),116))
    fig.update_xaxes(range=[min([0]+values)*1.85,max([1]+values)*1.8])
    fig.update_yaxes(categoryorder='array',categoryarray=labels)
    for i,(label,value) in enumerate(zip(labels,values)):
        text=clp(value)+(f' · {share(value,total)}' if total>0 else '')
        fig.add_annotation(x=value,y=label,text=text,showarrow=False,xanchor='left' if value>=0 else 'right',xshift=9 if value>=0 else -9,
            font=dict(size=11,color=colors[i] if i<3 or value<0 else '#6C795D'))
    summary='TRES MAYORES CATEGORÍAS  '+share(sum(values[:3]),total)+' DEL GASTO NETO' if values and total>0 else 'IMPORTES NETOS DEL PERÍODO'
    fig.add_annotation(x=0,y=1.08,xref='paper',yref='paper',text=summary,showarrow=False,xanchor='left',font=dict(size=10,color='#6C795D'))
    if not values:fig.add_annotation(x=.5,y=.5,xref='paper',yref='paper',text='Sin gastos para la selección',showarrow=False,font=dict(color='#899174'))
    return fig
