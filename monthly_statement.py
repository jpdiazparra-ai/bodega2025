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
CONCEPT_COLORS=['#174B35','#437555','#A18B57','#6D9873','#BBC4A3','#EE4129']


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
        parts.append(f'<text x="0" y="{y+13}" font-size="12" fill="#6C795D">{escape(label)}</text><rect x="{x:.2f}" y="{y}" width="{width:.2f}" height="20" rx="3" fill="{color}"/><text x="630" y="{y+14}" text-anchor="end" font-size="12" fill="#0C3025">{clp(value)}</text>')
    parts.append('</svg>')
    return ''.join(parts)


def statement_html(s):
    detail=''.join(f'<tr><td>{escape(label)}</td><td class="num">{clp(value)}</td></tr>' for label,value in s['concepts'])
    applied=clp(s['applied']) if s['applied'] is not None else 'No publicado'
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Balmaceda | {escape(s['space'])} | {escape(s['label'])}</title>
<style>*{{box-sizing:border-box}}body{{font:14px Arial,sans-serif;background:#edf0f4;color:#272c34;margin:0;padding:32px}}article{{max-width:850px;margin:auto;background:#fff;padding:42px;border-radius:12px;border-top:5px solid {s['color']}}}header{{display:flex;justify-content:space-between;gap:20px}}.brand{{font-size:11px;letter-spacing:.16em;font-weight:700;color:#737c88}}h1{{font-size:31px;font-weight:500;letter-spacing:-.04em;margin:14px 0 8px}}.muted{{font-size:12px;color:#7c8592;line-height:1.7}}.identity{{margin:26px 0;padding:16px 0;border-top:1px solid #e4e8ed;border-bottom:1px solid #e4e8ed}}.summary{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:24px 0}}.summary label{{font-size:11px;color:#758090;display:block;margin-bottom:8px}}.summary b{{font-size:22px;font-weight:500}}.total{{background:#0C3025;color:#fff;padding:20px 24px;border-radius:8px;display:flex;justify-content:space-between;align-items:center;margin:22px 0}}.total strong{{font-size:30px;font-weight:500}}table{{width:100%;border-collapse:collapse}}td,th{{padding:11px 8px;border-bottom:1px solid #e5e9ee;text-align:left}}th{{background:#f0f3f7;color:#6b7481;font-size:11px}}.num{{text-align:right;font-variant-numeric:tabular-nums}}.foot{{font-size:11px;line-height:1.7;color:#8a929e;border-top:1px solid #e5e9ee;padding-top:18px;margin-top:28px}}a{{color:#5d708a}}svg{{width:100%;height:auto}}@media(max-width:620px){{body{{padding:12px}}article{{padding:24px}}.summary{{grid-template-columns:1fr}}.total{{display:block}}}}@media print{{body{{padding:0;background:white}}article{{border-radius:0;max-width:none;padding:20px}}}}</style>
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
    title=ParagraphStyle('title',fontName='Helvetica',fontSize=23,leading=27,textColor=colors.HexColor('#0C3025'),spaceAfter=8)
    subtitle=ParagraphStyle('subtitle',parent=normal,fontSize=11,leading=16,textColor=colors.HexColor('#333c48'))
    small=ParagraphStyle('small',parent=normal,fontSize=8,leading=12)
    story=[Paragraph('BODEGAS BALMACEDA',normal),Spacer(1,9),Paragraph('Detalle mensual de cobro',title),
        Paragraph(f"{escape(s['label'])} · {escape(s['space'])}",subtitle),Spacer(1,16),
        Paragraph(escape(s['tenant']),subtitle),Paragraph(f"Fecha publicada: {s['source_date']:%d-%m-%Y} · Preparado el {s['generated']}",normal),Spacer(1,18)]
    rows=[['CONCEPTO','CLP']]+[[Paragraph(escape(label),normal),clp(value)] for label,value in s['concepts']]
    table=Table(rows,colWidths=[width*.72,width*.28],repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#FFFFFF')),('TEXTCOLOR',(0,0),(-1,0),colors.HexColor('#657080')),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('ALIGN',(1,0),(1,-1),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8),('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#e3e8ee'))]))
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
    total=Table([['TOTAL PENDIENTE DE ESTE DETALLE',clp(s['amount_due'])]],colWidths=[width*.66,width*.34]);total.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#0C3025')),('TEXTCOLOR',(0,0),(-1,-1),colors.white),('FONTSIZE',(0,0),(0,0),9),('FONTSIZE',(1,0),(1,0),17),('ALIGN',(1,0),(1,0),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),13),('BOTTOMPADDING',(0,0),(-1,-1),13),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12)]))
    story += [KeepTogether([balance,Spacer(1,12),total]),Spacer(1,12),Paragraph('Incluye saldos anteriores del mismo arrendatario y bodega.' if s['include_previous'] else 'El total corresponde solo al saldo pendiente del mes; los saldos anteriores son informativos.',small),
        Paragraph('Los abonos ya aplicados están incorporados en los saldos publicados. El saldo a favor se muestra separado y no se compensa nuevamente. La información es la fotografía vigente de la fuente y no reconstruye saldos al cierre histórico. Este detalle no acredita pago.',small),Spacer(1,8),Paragraph(f'<link href="{escape(s["source_url"])}" color="#657d9a">Fuente: documento consolidado</link>',small)]
    def footer(canvas,document):
        canvas.saveState();canvas.setFillColor(colors.white);canvas.rect(0,0,A4[0],A4[1],fill=1,stroke=0)
        canvas.setStrokeColor(colors.HexColor(s['color']));canvas.setLineWidth(2);canvas.line(40,A4[1]-22,A4[0]-40,A4[1]-22)
        canvas.setFont('Helvetica',7);canvas.setFillColor(colors.HexColor('#8d96a3'));canvas.drawString(40,20,f"Bodegas Balmaceda · {s['space']} · {s['label']}");canvas.drawRightString(A4[0]-40,20,str(document.page));canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return stream.getvalue()
