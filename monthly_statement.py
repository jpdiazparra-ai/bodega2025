"""Detalle mensual de cobro: un arrendatario, una bodega y un mes publicado."""
from rental_spaces import RENTAL_SPACES
from datetime import datetime
from html import escape
from io import BytesIO
from zoneinfo import ZoneInfo
import math
import pandas as pd
from bodegas_sources import COMPONENTS
from consolidated_sources import SOURCE_URL
from bodegas_palette import space_color
from bodegas_formatting import styled_table

MONTHS=['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre']
CONCEPT_COLORS=['#4e79a7','#91a8c4','#d1a968','#a994bc','#9aa3ad','#b18b72']


def clp(value):
    return ('-$' if value<0 else '$')+f'{abs(value):,.0f}'.replace(',','.')


def build_statement(charges,period,space,tenant,include_previous=False):
    period=pd.Timestamp(period).to_period('M').to_timestamp()
    dates=pd.to_datetime(charges['Mes']).dt.to_period('M').dt.to_timestamp()
    same=charges['Bodega'].eq(space)&charges['Arrendatario'].eq(tenant)
    rows=charges.loc[same & dates.eq(period)].copy()
    if rows.empty:raise ValueError('No hay cargos para este mes, bodega y arrendatario.')
    previous=charges.loc[same & dates.lt(period) & charges['Por cobrar'].gt(0)].copy()
    concepts=[(col,float(pd.to_numeric(rows[col],errors='coerce').sum())) for col in COMPONENTS]
    opening=float(pd.to_numeric(rows.get('Deuda inicial',pd.Series(0,index=rows.index)),errors='coerce').sum())
    if opening:concepts.append(('Deuda inicial publicada',opening))
    total=float(pd.to_numeric(rows['Total'],errors='coerce').sum()) if 'Total' in rows and rows['Total'].notna().all() else sum(value for _,value in concepts)
    pending=float(rows['Por cobrar'].sum())
    applied=float(pd.to_numeric(rows['Aplicado'],errors='coerce').sum()) if 'Aplicado' in rows and rows['Aplicado'].notna().any() else None
    credit=float(rows['A favor'].sum())
    old=float(previous['Por cobrar'].sum())
    can_include=not (opening and old>0)
    if include_previous and not can_include:
        raise ValueError('La deuda inicial puede incluir saldos anteriores; revisa la conciliación antes de sumarlos.')
    return dict(period=period,space=space,tenant=tenant,label=f'{MONTHS[period.month-1]} {period.year}',
        rows=rows,previous=previous,concepts=concepts,opening=opening,total=total,pending=pending,
        applied=applied,credit=credit,previous_total=old,include_previous=include_previous,
        can_include_previous=can_include,amount_due=pending+(old if include_previous else 0),
        source_date=pd.to_datetime(rows['Vence']).min(),color=space_color(space),
        generated=datetime.now(ZoneInfo('America/Santiago')).strftime('%d-%m-%Y'),
        source_url=SOURCE_URL)


def email_text(statement):
    s=statement
    lines=[f"Asunto: Bodegas Balmaceda | {s['space']} | Detalle de cobro {s['label']}",'',f"Estimado/a {s['tenant']}:",'',
        f"Adjunto el detalle publicado correspondiente a {s['label'].lower()} de la bodega {s['space']}.",'']
    lines += [f'{label}: {clp(value)}' for label,value in s['concepts']]
    lines += ['',f"Total de cargos del mes: {clp(s['total'])}"]
    if s['applied'] is not None:lines.append(f"Aplicaciones registradas al mes: {clp(s['applied'])}")
    lines += [f"Saldo pendiente del mes: {clp(s['pending'])}",f"Saldos anteriores publicados: {clp(s['previous_total'])}",
        f"Saldo a favor publicado: {clp(s['credit'])}",f"Total de este detalle: {clp(s['amount_due'])}",
        'Incluye saldos anteriores.' if s['include_previous'] else 'El total de este detalle no incluye los saldos anteriores.',
        '',f"Los saldos corresponden a la información publicada al preparar el detalle el {s['generated']}. El saldo a favor no se compensa nuevamente.",
        '', 'Saludos cordiales,','Bodegas Balmaceda']
    return '\n'.join(lines)


def chart_svg(statement):
    concepts=statement['concepts'];maximum=max([abs(v) for _,v in concepts]+[1]);negative=any(v<0 for _,v in concepts)
    origin=320 if negative else 180;length=170 if negative else 330
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 {len(concepts)*42+20}" role="img" aria-label="Composición de cargos del mes">']
    for i,(label,value) in enumerate(concepts):
        y=16+i*42;width=abs(value)/maximum*length
        x=origin-width if value<0 else origin
        color=statement['color'] if i==0 else CONCEPT_COLORS[i%len(CONCEPT_COLORS)]
        parts.append(f'<text x="0" y="{y+13}" font-size="12" fill="#5b6471">{escape(label)}</text><rect x="{x:.2f}" y="{y}" width="{width:.2f}" height="20" rx="3" fill="{color}"/><text x="630" y="{y+14}" text-anchor="end" font-size="12" fill="#242932">{clp(value)}</text>')
    parts.append('</svg>')
    return ''.join(parts)


def statement_html(s):
    detail=''.join(f'<tr><td>{escape(label)}</td><td class="num">{clp(value)}</td></tr>' for label,value in s['concepts'])
    applied=clp(s['applied']) if s['applied'] is not None else 'No publicado'
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Balmaceda | {escape(s['space'])} | {escape(s['label'])}</title>
<style>*{{box-sizing:border-box}}body{{font:14px Arial,sans-serif;background:#edf0f4;color:#272c34;margin:0;padding:32px}}article{{max-width:850px;margin:auto;background:#fff;padding:42px;border-radius:12px;border-top:5px solid {s['color']}}}header{{display:flex;justify-content:space-between;gap:20px}}.brand{{font-size:11px;letter-spacing:.16em;font-weight:700;color:#737c88}}h1{{font-size:31px;font-weight:500;letter-spacing:-.04em;margin:14px 0 8px}}.muted{{font-size:12px;color:#7c8592;line-height:1.7}}.identity{{margin:26px 0;padding:16px 0;border-top:1px solid #e4e8ed;border-bottom:1px solid #e4e8ed}}.summary{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:24px 0}}.summary label{{font-size:11px;color:#758090;display:block;margin-bottom:8px}}.summary b{{font-size:22px;font-weight:500}}.total{{background:#24272d;color:#fff;padding:20px 24px;border-radius:8px;display:flex;justify-content:space-between;align-items:center;margin:22px 0}}.total strong{{font-size:30px;font-weight:500}}table{{width:100%;border-collapse:collapse}}td,th{{padding:11px 8px;border-bottom:1px solid #e5e9ee;text-align:left}}th{{background:#f0f3f7;color:#6b7481;font-size:11px}}.num{{text-align:right;font-variant-numeric:tabular-nums}}.foot{{font-size:11px;line-height:1.7;color:#8a929e;border-top:1px solid #e5e9ee;padding-top:18px;margin-top:28px}}a{{color:#5d708a}}svg{{width:100%;height:auto}}@media(max-width:620px){{body{{padding:12px}}article{{padding:24px}}.summary{{grid-template-columns:1fr}}.total{{display:block}}}}@media print{{body{{padding:0;background:white}}article{{border-radius:0;max-width:none;padding:20px}}}}</style>
<article><header><div><div class="brand">BODEGAS BALMACEDA</div><h1>Detalle mensual de cobro</h1><div class="muted">{escape(s['label'])} · {escape(s['space'])}</div></div><div class="muted">Preparado el<br>{s['generated']}</div></header>
<div class="identity"><b>{escape(s['tenant'])}</b><div class="muted">Bodega {escape(s['space'])} · Fecha publicada: {s['source_date']:%d-%m-%Y}</div></div>
<div class="summary"><div><label>Cargos del mes</label><b>{clp(s['total'])}</b></div><div><label>Aplicaciones registradas</label><b>{applied}</b></div><div><label>Saldo pendiente del mes</label><b>{clp(s['pending'])}</b></div></div>
<table><thead><tr><th>Concepto</th><th class="num">CLP</th></tr></thead><tbody>{detail}</tbody></table><h3>Composición de los cargos</h3>{chart_svg(s)}
<div class="summary"><div><label>Saldos anteriores publicados</label><b>{clp(s['previous_total'])}</b></div><div><label>Saldo a favor publicado</label><b>{clp(s['credit'])}</b></div><div><label>Saldo anterior en este total</label><b>{'Incluido' if s['include_previous'] else 'No incluido'}</b></div></div>
<div class="total"><span>Total pendiente de este detalle</span><strong>{clp(s['amount_due'])}</strong></div>
<p class="muted">Los abonos ya aplicados están incluidos en los saldos de la fuente. El saldo a favor se muestra separado y no se compensa nuevamente. {'El total incluye saldos anteriores del mismo arrendatario y bodega.' if s['include_previous'] else 'El total corresponde solo al saldo del mes.'}</p>
<div class="foot">Fuente: <a href="{escape(s['source_url'])}">documento consolidado</a>. Los saldos son la fotografía publicada al preparar este detalle; no reconstruyen el estado de cuenta al cierre histórico del mes. Las referencias de fecha son las publicadas por la fuente. Este detalle no acredita pago.</div></article></html>'''


def statement_pdf(s):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
    from reportlab.graphics.shapes import Drawing,Rect,String
    stream=BytesIO();width=A4[0]-80
    doc=SimpleDocTemplate(stream,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=35,bottomMargin=35,title=f"Balmaceda | {s['space']} | {s['label']}",author='Bodegas Balmaceda')
    normal=ParagraphStyle('normal',fontName='Helvetica',fontSize=9,leading=14,textColor=colors.HexColor('#697483'))
    title=ParagraphStyle('title',fontName='Helvetica',fontSize=23,leading=27,textColor=colors.HexColor('#24272d'),spaceAfter=8)
    subtitle=ParagraphStyle('subtitle',parent=normal,fontSize=11,leading=16,textColor=colors.HexColor('#333c48'))
    small=ParagraphStyle('small',parent=normal,fontSize=8,leading=12)
    story=[Paragraph('BODEGAS BALMACEDA',normal),Spacer(1,9),Paragraph('Detalle mensual de cobro',title),
        Paragraph(f"{escape(s['label'])} · {escape(s['space'])}",subtitle),Spacer(1,16),
        Paragraph(escape(s['tenant']),subtitle),Paragraph(f"Fecha publicada: {s['source_date']:%d-%m-%Y} · Preparado el {s['generated']}",normal),Spacer(1,18)]
    rows=[['CONCEPTO','CLP']]+[[Paragraph(escape(label),normal),clp(value)] for label,value in s['concepts']]
    table=Table(rows,colWidths=[width*.72,width*.28],repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#edf1f6')),('TEXTCOLOR',(0,0),(-1,0),colors.HexColor('#657080')),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('ALIGN',(1,0),(1,-1),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8),('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#e3e8ee'))]))
    story += [table,Spacer(1,14),Paragraph('Composición de los cargos',subtitle),Spacer(1,6)]
    chart=Drawing(width,len(s['concepts'])*23+8)
    maximum=max([abs(value) for _,value in s['concepts']]+[1]);has_negative=any(v<0 for _,v in s['concepts']);origin=width*.5 if has_negative else 154;length=95 if has_negative else width-245
    for i,(label,value) in enumerate(s['concepts']):
        y=chart.height-(i+1)*23;bar=abs(value)/maximum*length;x=origin-bar if value<0 else origin
        fill=s['color'] if i==0 else CONCEPT_COLORS[i%len(CONCEPT_COLORS)]
        chart.add(String(0,y+3,label,fontName='Helvetica',fontSize=8,fillColor=colors.HexColor('#6a7483')))
        if bar>.01:chart.add(Rect(x,y,bar,12,fillColor=colors.HexColor(fill),strokeColor=None,rx=min(2,bar/2),ry=2))
        chart.add(String(width,y+3,clp(value),fontName='Helvetica',fontSize=8,textAnchor='end',fillColor=colors.HexColor('#303640')))
    story+=[chart,Spacer(1,12)]
    balances=[['Cargos del mes',clp(s['total'])],['Aplicaciones registradas',clp(s['applied']) if s['applied'] is not None else 'No publicado'],['Saldo pendiente del mes',clp(s['pending'])],['Saldos anteriores publicados',clp(s['previous_total'])],['Saldo a favor publicado',clp(s['credit'])]]
    balance=Table(balances,colWidths=[width*.7,width*.3]);balance.setStyle(TableStyle([('FONTSIZE',(0,0),(-1,-1),9),('TEXTCOLOR',(0,0),(-1,-1),colors.HexColor('#596574')),('ALIGN',(1,0),(1,-1),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
    total=Table([['TOTAL PENDIENTE DE ESTE DETALLE',clp(s['amount_due'])]],colWidths=[width*.66,width*.34]);total.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#24272d')),('TEXTCOLOR',(0,0),(-1,-1),colors.white),('FONTSIZE',(0,0),(0,0),9),('FONTSIZE',(1,0),(1,0),17),('ALIGN',(1,0),(1,0),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),13),('BOTTOMPADDING',(0,0),(-1,-1),13),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12)]))
    story += [KeepTogether([balance,Spacer(1,12),total]),Spacer(1,12),Paragraph('Incluye saldos anteriores del mismo arrendatario y bodega.' if s['include_previous'] else 'El total corresponde solo al saldo pendiente del mes; los saldos anteriores son informativos.',small),
        Paragraph('Los abonos ya aplicados están incorporados en los saldos publicados. El saldo a favor se muestra separado y no se compensa nuevamente. La información es la fotografía vigente de la fuente y no reconstruye saldos al cierre histórico. Este detalle no acredita pago.',small),Spacer(1,8),Paragraph(f'<link href="{escape(s["source_url"])}" color="#657d9a">Fuente: documento consolidado</link>',small)]
    def footer(canvas,document):
        canvas.saveState();canvas.setFillColor(colors.white);canvas.rect(0,0,A4[0],A4[1],fill=1,stroke=0)
        canvas.setStrokeColor(colors.HexColor(s['color']));canvas.setLineWidth(2);canvas.line(40,A4[1]-22,A4[0]-40,A4[1]-22)
        canvas.setFont('Helvetica',7);canvas.setFillColor(colors.HexColor('#8d96a3'));canvas.drawString(40,20,f"Bodegas Balmaceda · {s['space']} · {s['label']}");canvas.drawRightString(A4[0]-40,20,str(document.page));canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return stream.getvalue()


def render_monthly_statement(tables):
    import streamlit as st
    import plotly.graph_objects as go
    charges=tables['Cargos'].loc[tables['Cargos']['Bodega'].isin(RENTAL_SPACES)].copy()
    st.markdown('<div class="d27-section">Detalle mensual para el arrendatario</div><div class="d27-sub">Selecciona el mes y la bodega para preparar el detalle y adjuntarlo a tu correo. Este bloque usa su propia selección de mes, independiente de los filtros generales.</div>',unsafe_allow_html=True)
    if charges.empty:
        st.info('No hay cargos publicados para preparar detalles.');return
    periods=sorted(pd.to_datetime(charges['Mes']).dt.to_period('M').dt.to_timestamp().unique(),reverse=True)
    periods=[pd.Timestamp(value) for value in periods]
    today=pd.Timestamp(datetime.now(ZoneInfo('America/Santiago')).date()).to_period('M').to_timestamp()
    if 'd27_bill_period' not in st.session_state:st.session_state['d27_bill_period']=today if today in periods else min(periods,key=lambda value:abs((value-today).days))
    if st.session_state['d27_bill_period'] not in periods:st.session_state['d27_bill_period']=periods[0]
    a,b,c=st.columns([1.4,1,1])
    if c.button('Mes en curso',key='d27_bill_current'):
        if today in periods:st.session_state['d27_bill_period']=today
        else:st.info(f'No hay cargos publicados para {MONTHS[today.month-1].lower()} de {today.year}.')
    period=a.selectbox('Mes del detalle',periods,format_func=lambda v:f'{MONTHS[v.month-1]} {v.year}',key='d27_bill_period')
    rows=charges.loc[pd.to_datetime(charges['Mes']).dt.to_period('M').eq(period.to_period('M'))]
    spaces=sorted(rows['Bodega'].unique(),key=lambda v:int(v.split('-')[-1]) if str(v).startswith('E-') and str(v).split('-')[-1].isdigit() else 999)
    if st.session_state.get('d27_bill_space') not in spaces:st.session_state['d27_bill_space']=spaces[0]
    space=b.selectbox('Bodega del detalle',spaces,key='d27_bill_space')
    tenants=sorted(rows.loc[rows['Bodega'].eq(space),'Arrendatario'].unique())
    if st.session_state.get('d27_bill_tenant') not in tenants:st.session_state['d27_bill_tenant']=tenants[0]
    tenant=st.selectbox('Arrendatario del detalle',tenants,key='d27_bill_tenant')
    if not str(tenant).strip():
        st.info('La fuente no tiene arrendatario definido para esta bodega y mes. Completa ese dato antes de preparar el detalle.');return
    base=build_statement(charges,period,space,tenant)
    include=False
    if base['previous_total']>0:
        include=st.checkbox('Sumar saldos anteriores publicados al total de este detalle',value=False,disabled=not base['can_include_previous'],key='d27_bill_previous')
        if not base['can_include_previous']:
            include=False;st.caption('La fuente ya tiene deuda inicial en el mes; los saldos anteriores se mantienen separados para evitar duplicarlos.')
    s=build_statement(charges,period,space,tenant,include)
    st.markdown(f'''<div class="bill-identity" style="border-left-color:{s['color']}"><div><span class="d27-eyebrow">Detalle de cobro · {escape(s['label'])}</span><h3>{escape(s['tenant'])}</h3><p>{escape(space)} · Fecha publicada {s['source_date']:%d-%m-%Y}</p></div><div class="bill-total"><span>Total pendiente del detalle</span><strong>{clp(s['amount_due'])}</strong></div></div>''',unsafe_allow_html=True)
    left,right=st.columns([1.2,1],gap='large')
    with left:
        detail=pd.DataFrame(s['concepts'],columns=['Concepto','Monto CLP'])
        st.dataframe(styled_table(detail),hide_index=True,use_container_width=True,height=38+35*len(detail))
        balances=pd.DataFrame([['Total cargos del mes',s['total']],['Aplicaciones registradas',s['applied']],['Saldo pendiente del mes',s['pending']],['Saldo anterior publicado',s['previous_total']],['Saldo a favor publicado',s['credit']]],columns=['Resumen','Monto CLP'])
        st.dataframe(styled_table(balances),hide_index=True,use_container_width=True,height=213)
    with right:
        values=[value for _,value in s['concepts']];labels=[label for label,_ in s['concepts']]
        palette=[s['color']]+CONCEPT_COLORS[1:len(values)]
        if all(value>=0 for value in values) and sum(values)>0:
            fig=go.Figure(go.Pie(labels=labels,values=values,hole=.68,sort=False,marker_colors=palette,textinfo='percent',textposition='inside',hovertemplate='%{label}<br>$%{value:,.0f}<extra></extra>'))
            fig.add_annotation(text=f'<b>{clp(s["total"])}</b><br>Cargos del mes',showarrow=False,font_size=14)
        else:fig=go.Figure(go.Bar(y=labels,x=values,orientation='h',marker_color=palette,hovertemplate='%{y}<br>$%{x:,.0f}<extra></extra>'))
        fig.update_layout(height=360,margin=dict(l=15,r=15,t=15,b=15),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(color='#798392',size=11),legend=dict(orientation='h',y=-.08),separators=',.')
        st.plotly_chart(fig,use_container_width=True,key='d27_bill_chart',config={'displayModeBar':False})
    st.caption('Los saldos ya incluyen los abonos aplicados en el consolidado. El saldo a favor es informativo y no se vuelve a compensar. Si eliges un mes pasado, ves los saldos publicados actualmente, no un cierre histórico de ese mes.')
    filename=f'balmaceda_{space}_{period:%Y_%m}'
    d1,d2,d3=st.columns(3)
    d1.download_button('Descargar PDF para adjuntar',statement_pdf(s),filename+'.pdf','application/pdf',key='d27_bill_pdf')
    d2.download_button('Descargar detalle HTML',statement_html(s).encode('utf-8'),filename+'.html','text/html',key='d27_bill_html')
    d3.download_button('Descargar texto del correo',email_text(s).encode('utf-8'),filename+'_correo.txt','text/plain',key='d27_bill_email')
    with st.expander('Texto listo para copiar al correo'):
        st.code(email_text(s),language=None)
    if not s['previous'].empty:
        with st.expander('Ver saldos anteriores del mismo arrendatario y bodega'):
            st.dataframe(styled_table(s['previous'][['Mes','Bodega','Arrendatario','Por cobrar']]),hide_index=True,use_container_width=True)
