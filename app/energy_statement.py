"""Liquidación individual: resumen editorial y respaldo completo por período."""
from io import BytesIO
from xml.sax.saxutils import escape,quoteattr
from reportlab.graphics.shapes import Drawing,Rect,Line,Circle,String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
from .energy_report import numeric,number,clp,amount,COSTS
from .energy_corrections import active_corrections

INK='#1d1d1f';MUTED='#86868b';BLUE='#0071e3';LINE='#e9e9ed'
PALETTE=['#0071e3','#687c98','#94a5b9','#bcc8d6','#d5dde6']
LABELS=['Energía','Punta horaria','Energía reactiva','Cargos fijos','Intereses']

def field_value(value,key='',row=None):
    row=row or {}
    if value is None:return '—'
    if isinstance(value,(int,float)):
        if '%' in key or key=='Valor' and row.get('Unidad')=='%':return number(value*100,2)+'%'
        if '$' in key or key=='IVA' or key=='Valor' and 'CLP' in str(row.get('Unidad')):return clp(value)
        return number(value)
    return str(value)

def build_space_pdf(data,s):
    buf=BytesIO();doc=SimpleDocTemplate(buf,pagesize=A4,leftMargin=36,rightMargin=36,topMargin=31,bottomMargin=36,title='Liquidación eléctrica · '+s['space'],author='Bodegas Balmaceda')
    width=doc.width;story=[];corrections=active_corrections(data,s['months']);corrected=bool(corrections)
    styles={
        'title':ParagraphStyle('space-title',fontName='Balmaceda-Bold',fontSize=25,leading=30,textColor=colors.HexColor(INK),spaceAfter=10),
        'head':ParagraphStyle('space-head',fontName='Balmaceda-Bold',fontSize=10,leading=14,textColor=colors.HexColor(INK),spaceBefore=10,spaceAfter=9),
        'body':ParagraphStyle('space-body',fontName='Balmaceda',fontSize=8,leading=12,textColor=colors.HexColor(MUTED),spaceAfter=9),
        'label':ParagraphStyle('space-label',fontName='Balmaceda',fontSize=7,leading=10,textColor=colors.HexColor(MUTED)),
        'value':ParagraphStyle('space-value',fontName='Balmaceda',fontSize=7.5,leading=10.5,textColor=colors.HexColor(INK),alignment=2),
    }
    def para(text,style='body'):return Paragraph(escape(str(text)),styles[style])
    def summary():
        d=Drawing(width,735)
        def text(x,y,value,size=9,color=INK,bold=False,anchor='start'):
            d.add(String(x,y,str(value),fontName='Balmaceda-Bold' if bold else 'Balmaceda',fontSize=size,fillColor=colors.HexColor(color),textAnchor=anchor))
        def line(y):d.add(Line(0,y,width,y,strokeColor=colors.HexColor(LINE),strokeWidth=.6))
        text(0,716,'BALMACEDA',9,bold=True);text(width,716,'CONSUMOS ENERGÉTICOS',7,MUTED,anchor='end');line(701)
        text(0,663,'Liquidación eléctrica.',27,bold=True)
        period=s['months'][0] if len(s['months'])==1 else str(len(s['months']))+' períodos seleccionados'
        text(0,639,s['space']+'  /  '+period,10,MUTED)
        if corrected:text(0,624,'Incluye corrección de lecturas ENE-2027 · autorizada el 30-12-2026',6.8,'#527596')
        d.add(Rect(0,518,width,96,rx=12,ry=12,fillColor=colors.HexColor('#f1f7fe'),strokeColor=None))
        text(18,590,'TOTAL A LIQUIDAR · IVA INCLUIDO',7,'#527596')
        text(18,549,clp(s['total']),33,BLUE,bold=True)
        text(18,532,'Liquidación corregida según tabla autorizada' if corrected else 'Importe publicado en la fuente',6.5,'#527596')
        x=width*.62;text(x,590,'Consumo registrado',7,MUTED);text(x,568,number(s['kwh'])+' kWh',16)
        text(x,548,'Costo efectivo con IVA',7,MUTED);text(x,530,clp(s['total']/s['kwh'])+'/kWh' if s['kwh']>0 else '—',13)
        text(0,484,'El detalle del cobro.',13,bold=True);text(width,484,'Cargos netos · CLP',7,MUTED,anchor='end')
        values=[amount(s['detail'],key) for key in COSTS];maximum=max([0]+[abs(v) for v in values])
        for index,(label,value) in enumerate(zip(LABELS,values)):
            y=450-index*43;text(0,y,label,9);text(width,y,clp(value),12,anchor='end')
            d.add(Rect(0,y-15,width,3,rx=1.5,ry=1.5,fillColor=colors.HexColor('#f3f4f6'),strokeColor=None))
            if maximum and value:d.add(Rect(0,y-15,width*abs(value)/maximum,3,rx=1.5,ry=1.5,fillColor=colors.HexColor(PALETTE[index]),strokeColor=None))
        line(245);text(0,224,'Total neto',8,MUTED);text(0,201,clp(s['net']),18)
        text(width*.52,224,'IVA publicado',8,MUTED);text(width*.52,201,clp(s['iva']),18)
        text(0,178,'Los importes se redondean solo al mostrarse; las cifras visibles pueden diferir en $1.',6.7,MUTED)
        day=amount(s['meters'],'kWh día (calc)');post=amount(s['meters'],'kWh post-18 (calc)')
        d.add(Rect(0,64,width,91,rx=10,ry=10,fillColor=colors.HexColor('#f5f5f7'),strokeColor=None))
        text(15,136,'CONSUMO POR HORARIO',7,MUTED)
        text(15,114,'Día',8,MUTED);text(15,88,number(day)+' kWh',18)
        text(width*.52,114,'Después de las 18:00',8,MUTED);text(width*.52,88,number(post)+' kWh',18)
        text(0,42,'Lecturas de enero corregidas; reparto según fórmulas del archivo.' if corrected else 'Consumos y cargos originales. El costo efectivo no corresponde a la tarifa base.',7,MUTED)
        text(0,28,'El respaldo por período incluye remarcador, criterios, parámetros y boleta CGE general.',7,MUTED)
        return d
    story.append(summary())
    if len(s['months'])>1:
        story.extend([PageBreak(),para('La liquidación, mes a mes.','title'),para(s['space']+' · Total con IVA y consumo de cada período seleccionado.')])
        rows=[[para('Período','label'),para('Total con IVA','label'),para('Consumo','label')]]
        for month in s['months']:
            group=[r for r in s['detail'] if r['Mes']==month]
            rows.append([para(month,'label'),para(clp(amount(group,'TOTAL c/IVA $')) if group else '—','value'),para(number(amount(group,'kWh'))+' kWh' if group else 'Sin registros','value')])
        t=Table(rows,colWidths=[width*.35,width*.35,width*.3],repeatRows=1)
        t.setStyle(TableStyle([('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor(LINE)),('TOPPADDING',(0,0),(-1,-1),12),('BOTTOMPADDING',(0,0),(-1,-1),12),('VALIGN',(0,0),(-1,-1),'MIDDLE')]))
        story.extend([t,Spacer(1,16),para('Los nombres de los períodos conservan la denominación de las hojas originales. Un guion indica que no hay liquidación registrada; no equivale a un cargo cero.')])
    col_width=(width-24)/2
    def field_table(fields):
        rows=[[para(label,'label'),para(value,'value')] for label,value in fields]
        if not rows:rows=[[para('Sin registros','label'),para('—','value')]]
        t=Table(rows,colWidths=[col_width*.64,col_width*.36],hAlign='LEFT')
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.35,colors.HexColor(LINE)),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),3),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
        return t
    def original_fields(section,rows):
        content=[]
        if not rows:return [para('Sin registros publicados para esta bodega y período.')]
        for index,row in enumerate(rows):
            if len(rows)>1:content.append(para('Registro '+str(index+1),'head'))
            content.append(field_table([(key,field_value(row.get(key),key,row)) for key in section['columns']]))
        return content
    for month in s['months']:
        sheet=data['sheets'][month];meter_rows=[r for r in s['inputs'] if r['Mes']==month];liq_rows=[r for r in s['liquidacion'] if r['Mes']==month]
        story.extend([PageBreak(),para('El respaldo, a la vista.','title'),para(s['space']+'  /  '+month+(' · Lecturas corregidas y reparto recalculado' if any(r['period']==month for r in corrections) else ' · Datos originales del período'))])
        left=[para('Remarcador y jornada.','head'),*original_fields(sheet['inputs_bodega'],meter_rows),Spacer(1,13),para('Parámetros generales.','head'),field_table([(str(r.get('Parámetro','')),field_value(r.get('Valor'),'Valor',r)+(' '+str(r['Unidad']).replace('CLP/','/') if r.get('Unidad') and r['Unidad'] not in ['%','CLP','hh:mm','-','–'] else '')) for r in sheet['inputs_generales']['rows']])]
        right=[para('Asignación por bodega.','head'),*original_fields(sheet['liquidacion'],liq_rows),Spacer(1,13),para('Boleta CGE · general.','head'),para('Corresponde al conjunto de bodegas, no al cobro individual.'),field_table([(str(r.get('Concepto','')),clp(r.get('Monto $'))) for r in sheet['boleta_cge']['rows']])]
        layout=Table([[left,'',right]],colWidths=[col_width,24,col_width],hAlign='LEFT')
        layout.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),0)]))
        story.append(layout)
    story.extend([Spacer(1,12),para(('ENE-2027: corrección confirmada por el usuario el 30-12-2026. ' if corrected else '')+'Consulta de la fuente base: '+data['captured']+'. Las filas TOTAL no se suman a la bodega. Importes monetarios sin decimales; porcentajes con dos decimales.'),Paragraph('<link href='+quoteattr(data['source'])+' color="#0071e3">Consultar archivo eléctrico original</link>',styles['body'])])
    def footer(canvas,document):
        canvas.saveState();canvas.setStrokeColor(colors.HexColor(LINE));canvas.line(36,27,A4[0]-36,27);canvas.setFont('Balmaceda',6.5);canvas.setFillColor(colors.HexColor(MUTED));canvas.drawString(36,15,'Balmaceda · '+s['space']+' · Liquidación eléctrica');canvas.drawRightString(A4[0]-36,15,str(document.page));canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
