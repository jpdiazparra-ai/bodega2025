"""Reporte PDF de energía: conserva los datos leídos por el parser original."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import math,reportlab
from .energy_corrections import active_corrections
from reportlab.graphics.shapes import Drawing,Rect,Line,Circle,String,PolyLine
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak,KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
COSTS=['$ Energía','$ Punta','$ Reactiva','$ Cargos Fijos','$ Interés']
PALETTE=['#0071e3','#6a6cdf','#79a8bd','#b8c2d0','#d6dce4']
font_dir=Path(reportlab.__file__).parent/'fonts'
for name,filename in [('Balmaceda','Vera.ttf'),('Balmaceda-Bold','VeraBd.ttf')]:
 if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(font_dir/filename)))
def numeric(value):
 try:return float(value) if value is not None and math.isfinite(float(value)) else 0.
 except (ValueError,TypeError):return 0.
def number(value,digits=0):
 if value is None:return '—'
 return f'{numeric(value):,.{digits}f}'.replace(',','_').replace('.',',').replace('_','.')
def clp(value):return '—' if value is None else '$'+number(value)
def amount(rows,key):return sum(numeric(r.get(key)) for r in rows)
def selection(data,months,space):
 months=[m for m in data['sheet_order'] if m in months]
 if not months:raise ValueError('Selecciona al menos un mes válido.')
 available={str(r.get(s['inputs_bodega']['columns'][0],'')) for m in months for s in [data['sheets'][m]] for r in s['inputs_bodega']['rows']}
 if space!='Todas' and (space not in available or space.upper()=='TOTAL'):raise ValueError('Bodega no disponible en la selección.')
 def section(key,include_total=True):
  out=[]
  for month in months:
   table=data['sheets'][month][key];col=table['columns'][0]
   out.extend({'Mes':month,**r} for r in table['rows'] if (space=='Todas' or str(r.get(col))==space) and (include_total or str(r.get(col)).upper()!='TOTAL'))
  return out
 liq=section('liquidacion');inputs=section('inputs_bodega');detail=[r for r in liq if str(r.get('Bodega')).upper()!='TOTAL'];meters=[r for r in inputs if str(r.get('Bodega')).upper()!='TOTAL']
 concepts=[];bills={}
 for month in months:
  for r in data['sheets'][month]['boleta_cge']['rows']:
   c=r['Concepto']
   if c not in bills:bills[c]=[];concepts.append(c)
   if r.get('Monto $') is not None:bills[c].append(numeric(r['Monto $']))
 averages=[{'Concepto':c,'Monto $':sum(bills[c])/len(bills[c]) if bills[c] else None} for c in concepts]
 return {'months':months,'space':space,'liquidacion':liq,'inputs':inputs,'detail':detail,'meters':meters,'boleta':averages,'total':amount(detail,'TOTAL c/IVA $'),'net':amount(detail,'TOTAL NETO $'),'iva':amount(detail,'IVA'),'kwh':amount(detail,'kWh')}
def build_energy_pdf(data,months,space):
 s=selection(data,months,space)
 if space!='Todas':
  from .energy_statement import build_space_pdf
  return build_space_pdf(data,s)
 buf=BytesIO();doc=SimpleDocTemplate(buf,pagesize=landscape(A4),leftMargin=35,rightMargin=35,topMargin=34,bottomMargin=32,title='Energía · Liquidación por bodega',author='Bodegas Balmaceda')
 ink=colors.HexColor('#1d1d1f');muted=colors.HexColor('#86868b');blue=colors.HexColor('#0071e3');line=colors.HexColor('#e9e9ed');surface=colors.HexColor('#f5f5f7')
 styles={
  'title':ParagraphStyle('title',fontName='Balmaceda-Bold',fontSize=25,leading=29,textColor=ink,spaceAfter=9),
  'head':ParagraphStyle('head',fontName='Balmaceda-Bold',fontSize=14,leading=19,textColor=ink,spaceAfter=8),
  'body':ParagraphStyle('body',fontName='Balmaceda',fontSize=8,leading=12,textColor=muted,spaceAfter=8),
  'cell':ParagraphStyle('cell',fontName='Balmaceda',fontSize=6.6,leading=9.4,textColor=ink),
  'th':ParagraphStyle('th',fontName='Balmaceda-Bold',fontSize=6.5,leading=8.8,textColor=muted),
 }
 story=[]
 def para(text,style='body'):return Paragraph(escape(str(text)).replace('\n','<br/>'),styles[style])
 def table(columns,rows,widths=None):
  head=[para(c,'th') for c in columns];cells=[head];totals=[]
  for i,r in enumerate(rows,1):
   values=[]
   for c in columns:
    v=r.get(c)
    if v is None:text='—'
    elif isinstance(v,(int,float)):
     if '%' in c or c=='Valor' and r.get('Unidad')=='%':text=number(v*100,2)+'%'
     elif '$' in c or c=='IVA' or c=='Valor' and 'CLP' in str(r.get('Unidad')):text=clp(v)
     else:text=number(v)
    else:text=str(v)
    values.append(para(text,'cell'))
   cells.append(values)
   if str(r.get('Bodega','')).upper()=='TOTAL':totals.append(i)
  if len(cells)==1:cells.append([para('Sin registros','cell')]+[para('','cell') for _ in columns[1:]])
  t=Table(cells,colWidths=widths or [doc.width/len(columns)]*len(columns),repeatRows=1,hAlign='LEFT')
  commands=[('BACKGROUND',(0,0),(-1,0),surface),('LINEBELOW',(0,0),(-1,0),.6,line),('LINEBELOW',(0,1),(-1,-1),.3,line),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]
  for row in totals:commands.extend([('BACKGROUND',(0,row),(-1,row),surface),('LINEABOVE',(0,row),(-1,row),.5,line)])
  t.setStyle(TableStyle(commands));return t
 def section(title,description=''):
  story.append(para(title,'head'))
  if description:story.append(para(description))
 def chart(rows,key,title='',width=doc.width,height=225):
  labels=([m for m in s['months'] if any(r.get('Mes')==m for r in rows)] if key=='Mes' else list(dict.fromkeys(r.get(key,'') for r in rows)))
  drawing=Drawing(width,height);left=49;right=16;bottom=26;top=height-(46 if title else 30);chart_w=width-left-right;chart_h=top-bottom
  series=[[amount([r for r in rows if r.get(key)==label],c) for label in labels] for c in COSTS]
  gross=[amount([r for r in rows if r.get(key)==label],'TOTAL c/IVA $') for label in labels]
  lo=min([0]+gross+[sum(min(0,col[i]) for col in series) for i in range(len(labels))]);hi=max([1]+gross+[sum(max(0,col[i]) for col in series) for i in range(len(labels))])*1.1
  yy=lambda value:bottom+(value-lo)/(hi-lo)*chart_h
  for i in range(5):
   value=lo+(hi-lo)*i/4;y=yy(value);drawing.add(Line(left,y,width-right,y,strokeColor=line,strokeWidth=.35));drawing.add(String(left-8,y-2,number(value/1000)+'k',fontName='Balmaceda',fontSize=6.5,fillColor=muted,textAnchor='end'))
  step=chart_w/max(1,len(labels));bar_w=min(38,step*.5);points=[]
  for index,label in enumerate(labels):
   x=left+step*(index+.5);pos=0;neg=0
   for component,values in enumerate(series):
    value=values[index];start=pos if value>=0 else neg;end=start+value
    if value>=0:pos=end
    else:neg=end
    drawing.add(Rect(x-bar_w/2,min(yy(start),yy(end)),bar_w,abs(yy(end)-yy(start)),fillColor=colors.HexColor(PALETTE[component]),strokeColor=None))
   points.extend([x,yy(gross[index])]);drawing.add(Circle(x,yy(gross[index]),1.5,fillColor=ink,strokeColor=None));drawing.add(String(x,bottom-14,str(label),fontName='Balmaceda',fontSize=6.5 if len(labels)<10 else 5.6,fillColor=muted,textAnchor='middle'))
  if len(points)>=4:drawing.add(PolyLine(points,strokeColor=ink,strokeWidth=1.1))
  if title:drawing.add(String(0,height-10,title,fontName='Balmaceda-Bold',fontSize=10,fillColor=ink))
  legend_y=height-(28 if title else 12);offset=0
  for label,color in zip(['Energía','Punta','Reactiva','Cargos fijos','Intereses','Total con IVA'],PALETTE+['#1d1d1f']):
   drawing.add(Rect(offset,legend_y,6,6,fillColor=colors.HexColor(color),strokeColor=None));drawing.add(String(offset+10,legend_y+.2,label,fontName='Balmaceda',fontSize=6.8,fillColor=muted));offset+=max(76,pdfmetrics.stringWidth(label,'Balmaceda',6.8)+28)
  return drawing
 story.extend([para('BALMACEDA  /  CONSUMOS ENERGÉTICOS'),para('Energía, con claridad.','title'),para('Liquidación eléctrica por bodega · '+', '.join(s['months'])+' · '+s['space'])])
 if active_corrections(data,s['months']):story.append(para('ENE-2027 incluye lecturas corregidas según tabla y autorización del usuario del 30-12-2026. Reparto recalculado con las fórmulas del archivo; demás períodos sin cambios.'))
 kpis=[('TOTAL CON IVA',clp(s['total'])),('CONSUMO',number(s['kwh'])+' kWh'),('TOTAL NETO',clp(s['net'])),('IVA PUBLICADO',clp(s['iva']))]
 cards=Table([[Paragraph('<font color="#86868b" size="7">'+label+'</font><br/><font color="#1d1d1f" size="18">'+value+'</font>',ParagraphStyle('kpi',fontName='Balmaceda',leading=26)) for label,value in kpis]],colWidths=[doc.width/4]*4)
 cards.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),15),('LINEBELOW',(0,0),(-1,0),.5,line)]));story.extend([cards,Spacer(1,19)])
 section('La distribución de los costos.','Barras: cargos netos. Línea: total con IVA. Misma escala CLP; se aplica la corrección de enero si está indicada en el resumen.')
 story.append(chart(s['detail'],'Bodega' if len(s['months'])==1 else 'Mes',height=225));story.append(para('Los indicadores excluyen las filas TOTAL para evitar duplicar importes. La selección se aplica al detalle por bodega; la boleta CGE es general.'))
 story.append(PageBreak());section('Los parámetros y la boleta.','Se conservan las condiciones del archivo original y el promedio por concepto de los meses seleccionados.')
 # Group identical parameter values across selected months without losing a changed value.
 grouped={}
 for month in s['months']:
  for r in data['sheets'][month]['inputs_generales']['rows']:
   key=(r.get('Parámetro'),str(r.get('Valor')),r.get('Unidad'))
   if key not in grouped:grouped[key]={'Meses':[] ,**r}
   grouped[key]['Meses'].append(month)
 params=[{**r,'Meses':', '.join(r['Meses'])} for r in grouped.values()]
 story.append(table(['Parámetro','Valor','Unidad','Meses'],params,[doc.width*.36,doc.width*.13,doc.width*.13,doc.width*.38]));story.append(Spacer(1,18));section('Boleta CGE · promedio de la selección','Promedio aritmético por concepto; no se presenta como boleta individual de una bodega ni como suma de facturas.')
 story.append(table(['Concepto','Monto $'],s['boleta'],[doc.width*.68,doc.width*.32]));story.append(Spacer(1,10));story.append(para('Fuente: '+data['source']+'\nConsulta: '+data['captured']+'. Los nombres de los períodos mantienen la denominación de las hojas originales.'))
 story.append(PageBreak());section('Remarcadores y horario efectivo.','Inputs por bodega: todos los campos de la hoja original. Se conservan las filas TOTAL.')
 inputcols=['Mes',*data['sheets'][s['months'][0]]['inputs_bodega']['columns']];weights=[.09,.055,.17,.085,.085,.105,.105,.10,.10,.105];scale=sum(weights);story.append(table(inputcols,s['inputs'],[doc.width*w/scale for w in weights]))
 story.append(PageBreak());section('Liquidación por bodega · importes.','Asignación original de energía, punta, reactiva, cargos fijos, intereses, neto e IVA. Valores monetarios sin decimales.')
 cols=['Mes','Bodega','kWh',*COSTS,'TOTAL NETO $','IVA','TOTAL c/IVA $'];story.append(table(cols,s['liquidacion']))
 story.append(PageBreak());section('Liquidación por bodega · criterios de reparto.','Porcentajes originales y consumo post-18. Estos criterios complementan la tabla de importes anterior.')
 cols=['Mes','Bodega','kWh','% Energía','kWh post-18','% Punta (calc)','% Reactiva','% Interés'];story.append(table(cols,s['liquidacion']))
 if len(s['months'])>1 and space=='Todas':
  story.append(PageBreak());section('La evolución de cada bodega.','Comparación de cargos netos y total con IVA, por mes de la selección.')
  spaces=list(dict.fromkeys(r['Bodega'] for r in s['detail']))
  for index,sp in enumerate(spaces):
   if index and index%2==0:story.append(PageBreak())
   story.append(chart([r for r in s['detail'] if r['Bodega']==sp],'Mes',sp,height=208));story.append(Spacer(1,9))
 def footer(canvas,document):
  canvas.saveState();canvas.setFillColor(colors.white);canvas.rect(0,0,landscape(A4)[0],landscape(A4)[1],fill=1,stroke=0);canvas.setStrokeColor(line);canvas.line(35,25,landscape(A4)[0]-35,25);canvas.setFont('Balmaceda',6.5);canvas.setFillColor(muted);canvas.drawString(35,14,'Balmaceda · Energía · '+s['space']+' · '+data['captured']);canvas.drawRightString(landscape(A4)[0]-35,14,str(document.page));canvas.restoreState()
 doc.build(story,onFirstPage=footer,onLaterPages=footer);return buf.getvalue()
