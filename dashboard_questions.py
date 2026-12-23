"""Preguntas del directorio: evidencia del consolidado, sin inventar datos faltantes."""
from pathlib import Path
from html import escape
import json
import re
import unicodedata
import numpy as np
import pandas as pd
from bodegas_sources import COMPONENTS
from rental_spaces import RENTAL_SPACES
from dashboard_canon import canon_model, AREA_M2
from consolidated_sources import monthly_summary
from bodegas_formatting import styled_table

CATALOG=json.loads(Path(__file__).with_name('board_questions.json').read_text())

def norm(value):
    text=unicodedata.normalize('NFKD',str(value)).casefold()
    return re.sub(r'\s+',' ',''.join(c for c in text if not unicodedata.combining(c))).strip()

def money(value):return '$'+f'{value:,.0f}'.replace(',','.')
def pct(value):return '—' if value is None or pd.isna(value) else f'{value:.1%}'.replace('.',',')
def amount(frame,col):return float(pd.to_numeric(frame[col],errors='coerce').sum()) if col in frame else 0.0

def tenant_exposure(charges,base):
    frame=charges.loc[charges['Bodega'].isin(RENTAL_SPACES)].copy()
    frame['Ingreso base']=frame[COMPONENTS].sum(axis=1)
    frame['Identidad']=frame['Arrendatario'].map(norm)
    frame=frame.loc[frame['Identidad'].ne('')]
    result=frame.groupby('Identidad',as_index=False).agg(Arrendatario=('Arrendatario','first'),Espacios=('Bodega',lambda values:', '.join(sorted(set(values)))),**{'Ingreso base':('Ingreso base','sum'),'Canon':('Canon','sum'),'Por cobrar':('Por cobrar','sum')})
    result['Participación']=result['Ingreso base']/base*100 if base else np.nan
    return result.sort_values('Ingreso base',ascending=False).reset_index(drop=True)

def aging_table(charges,cutoff,space=None):
    frame=charges.loc[charges['Bodega'].isin(RENTAL_SPACES)].copy()
    days=(cutoff-pd.to_datetime(frame['Vence'])).dt.days
    frame['Tramo']=np.select([days.le(0),days.le(30),days.le(60),days.le(90)],['Por vencer','1–30 días','31–60 días','61–90 días'],default='Más de 90 días')
    frame['Saldo']=frame['Por cobrar'].clip(lower=0)
    columns=['Por vencer','1–30 días','31–60 días','61–90 días','Más de 90 días']
    index=[space] if space in RENTAL_SPACES else list(RENTAL_SPACES)
    table=frame.pivot_table(index='Bodega',columns='Tramo',values='Saldo',aggfunc='sum',fill_value=0).reindex(index=index,columns=columns).fillna(0)
    table['Total']=table.sum(axis=1);table.loc['Total']=table.sum(axis=0)
    return table.rename_axis('Bodega').reset_index()

def service_table(charges,expenses,cash):
    rows=[]
    # Una categoría se asigna una sola vez. No se reparte Gasto común entre servicios.
    for label,category,charge,payment in [('Electricidad','electricidad','Electricidad','Pago Electricidad'),('Agua','agua',None,None),('Seguridad','seguridad','Seguridad','Pago Seguridad'),('Aseo','aseo',None,None),('Mantención común','mantencion',None,None),('Gastos comunes','gasto comun','Gasto común','Pago Gasto común')]:
        obligations=expenses.loc[expenses['Categoría'].map(norm).eq(category)]
        paid=cash.loc[cash['CC'].eq('EGRESO') & cash['CC1'].map(norm).eq(category)]
        base=amount(obligations,'Monto CLP');billed=amount(charges,charge) if charge else np.nan
        rows.append({'Servicio':label,'Costo base':base,'Pagado en período':-amount(paid,'Monto'),'Cargos publicados':billed,'Aplicado publicado · sin fecha':amount(charges,payment) if payment in charges else np.nan,'Recaudado en período':np.nan,'Diferencia de caja':np.nan,'Cobertura de cargos (%)':100*billed/base if base>0 and charge else np.nan})
    result=pd.DataFrame(rows)
    totals={col:float(result[col].sum(min_count=1)) for col in result.columns if col!='Servicio'}
    totals['Servicio']='Total identificado'
    totals['Cobertura de cargos (%)']=np.nan
    return pd.concat([result,pd.DataFrame([totals])],ignore_index=True)

def board_model(data,tables,space=None):
    charges,expenses,cash=(data['selected'][key].copy() for key in ['Cargos','Egresos','caja'])
    if 'Responsable / concepto' not in expenses:expenses['Responsable / concepto']='Sin concepto identificado'
    cutoff=data['cutoff'];monthly=data['monthly'];income=data['income'];cost=data['costs']
    dates=pd.to_datetime(charges['Vence']);balance=charges['Por cobrar'].clip(lower=0)
    days=(cutoff-dates).dt.days.clip(lower=0)
    due=dates.lt(cutoff);overdue=balance.where(due,0)
    debt=charges.assign(**{'Saldo vencido':overdue,'Días × saldo':days*overdue,'Días de atraso':days})
    debt['Identidad']=debt['Arrendatario'].map(norm)
    by_tenant=debt.groupby('Identidad',as_index=False).agg(Arrendatario=('Arrendatario','first'),**{'Saldo vencido':('Saldo vencido','sum'),'Días × saldo':('Días × saldo','sum')})
    by_tenant=by_tenant.loc[by_tenant['Saldo vencido'].gt(0)].copy()
    by_tenant['Días promedio de atraso']=by_tenant['Días × saldo']/by_tenant['Saldo vencido']
    by_tenant=by_tenant.drop(columns=['Identidad','Días × saldo']).sort_values('Saldo vencido',ascending=False)
    weighted=amount(debt,'Días × saldo')/overdue.sum() if overdue.sum()>0 else 0.0
    due_total=float(charges.loc[due,'Total'].clip(lower=0).sum()) if 'Total' in charges else None
    delinquency=float(overdue.sum())/due_total if due_total and due_total>0 else None
    exposure=tenant_exposure(charges,income);aging=aging_table(charges,cutoff,space);services=service_table(charges,expenses,cash)
    payments=cash.loc[cash['CC'].eq('EGRESO')].copy();payments['Pagado neto']=-payments['Monto']
    grouped=payments.groupby(['Responsable','CC1'],as_index=False)['Pagado neto'].sum().sort_values('Pagado neto',ascending=False)
    etext=pd.Series([norm(' '.join(map(str,row))) for row in expenses[['Responsable / concepto','Categoría']].fillna('').itertuples(index=False,name=None)],index=expenses.index,dtype=str)
    ptext=pd.Series([norm(' '.join(map(str,row))) for row in payments[['Responsable','CC1','Obs']].fillna('').itertuples(index=False,name=None)],index=payments.index,dtype=str)
    finance=etext.str.contains(r'credito|leasing|prestamo|tesoreria|convenio',regex=True)
    taxes=etext.str.contains(r'contribucion|tesoreria|impuesto|tgr',regex=True)
    operating_categories=['electricidad','agua','seguridad','aseo','mantencion','gasto comun']
    operating_paid=payments.loc[payments['CC1'].map(norm).isin(operating_categories)]
    maintenance=etext.str.contains(r'mantencion|mantenimiento|reparacion|reparar',regex=True)
    financial=expenses.loc[finance].copy();tax=expenses.loc[taxes].copy()
    years=sorted(monthly['Mes'].dt.year.unique());months=sorted(monthly['Mes'].dt.month.unique())
    units=canon_model(charges,years,months)['unit']
    answers={}
    def add(n,text,status='Con datos',method='',table=None,needs=''):
        answers[n]=dict(number=n,answer=text,status=status,method=method,table=table,needs=needs)
    def missing(n,text,needs):add(n,text,'Falta información',needs=needs)
    registered_net=data['receipts']-data['payments']
    add(1,f"Los cargos base suman {money(income)} en el período seleccionado; canon: {money(amount(charges,'Canon'))}.",method='Suma Canon + Gasto común + Electricidad + Seguridad + Otros por Mes. Es la base publicada; incluye presupuesto desde 2027 y no certifica devengo contable auditado.')
    add(2,f"Los cobros efectivos registrados suman {money(data['receipts'])}.",method='Ingresos por fecha efectiva, con el signo original de los reversos. No se utilizan aplicaciones de Cargos como si fueran nuevos cobros.')
    add(3,f"Los pagos efectivos netos registrados suman {money(data['payments'])}.",method='Pagos por fecha efectiva, incluidos reversos. No equivale a obligaciones devengadas ni exclusivamente a gasto operacional.')
    add(4,f"El flujo neto registrado es {money(registered_net)}. Incluye todos los cobros y pagos de la selección; no puede certificarse como flujo exclusivamente operacional.",'Parcial','Cobros efectivos − pagos efectivos. Para flujo operacional se necesita separar operación, inversión y financiamiento.')
    missing(5,f"No se puede determinar el flujo de caja libre. El flujo registrado de {money(registered_net)} no permite separar inversión, capital de deuda e intereses.",'Clasificación de operación/inversión/financiamiento, Capex y servicio de deuda desglosado.')
    missing(6,'No hay una comparación real vs. presupuesto del mismo ejercicio y alcance. El histórico anterior a 2027 y el presupuesto 2027 no son dos versiones comparables del mismo año.','Presupuesto aprobado y ejecución por ejercicio, mes y categoría, con versiones identificadas.')
    latest=years[-1];prior=latest-1
    available=set(tables['Cargos']['Mes'].dt.year)|set(tables['Egresos']['Período'].dt.year)
    if prior in available:
        comparisons=[]
        for year in [prior,latest]:
            frame=monthly_summary(tables,year,space);frame=frame.loc[frame['Mes'].dt.month.isin(months)]
            comparisons.append({'Año':year,'Origen':'Histórico' if year<2027 else 'Presupuesto','Ingresos base':amount(frame,'Ingreso previsto'),'Gastos base':amount(frame,'Gasto previsto'),'Resultado base':amount(frame,'Resultado previsto')})
        old,new=comparisons
        variation=(new['Ingresos base']/old['Ingresos base']-1) if old['Ingresos base'] else None
        add(7,f"Para los mismos meses, los ingresos base de {latest} varían {pct(variation)} frente a {prior}. Se distingue histórico y presupuesto; no es crecimiento realizado cuando interviene 2027.",'Parcial','Se consulta el año anterior del mismo documento como contexto, aunque no esté entre los años seleccionados. Se mantienen meses y bodega.',pd.DataFrame(comparisons))
    else:missing(7,'No hay un año anterior comparable en esta fuente.','Registros del año previo para los mismos meses y centro.')
    missing(8,'El saldo bancario disponible no está informado. No se confunde flujo acumulado con saldo en cuentas.','Saldos bancarios conciliados de apertura y cierre, por cuenta y fecha.')
    missing(9,'La fuente no permite medir ocupación física ni económica. Tener canon registrado no confirma un contrato vigente ni todos los días ocupados.','Inventario de superficie disponible, altas/bajas de ocupación, vacancia y renta potencial de cada espacio.')
    missing(10,'El ingreso potencial de ocupación plena no se puede inferir a partir del canon publicado.','Renta contractual o de mercado de cada espacio, superficie disponible, vacancia y servicios recuperables.')
    add(11,'El cuadro muestra el canon mensual promedio por m² de cada bodega y ejercicio, sobre meses con canon distinto de cero.','Con datos','Canon mensual promedio / superficie configurada. La escala diaria usa 30 días; no es una medición de ocupación.',units[['Año','Bodega','Superficie m²','Meses con canon','CLP/m² mensual','CLP/m² diario']])
    if units.empty:missing(11,'No hay meses con canon no nulo y superficie configurada en esta selección.','Canon y superficie para los meses y bodegas a comparar.')
    missing(12,'No se puede concluir si los valores están a mercado con esta fuente.','Comparables actualizados de ubicación, superficie, calidad, moneda y condiciones contractuales.')
    missing(13,'No hay cláusulas ni calendario de reajustes para verificar su aplicación.','Contratos, índices pactados, fechas de reajuste y renta resultante esperada.')
    missing(14,'Las fechas de vencimiento de cargos no son fechas de término de contratos.','Registro de contratos, fecha de término, prórrogas y avisos de renovación.')
    if not exposure.empty and income>0 and exposure.iloc[0]['Ingreso base']>0:
        top=exposure.iloc[0]
        add(15,f"{top['Arrendatario']} concentra {pct(top['Participación']/100)} del ingreso base, considerando conjuntamente sus espacios: {top['Espacios']}.",method='Agrupación por arrendatario, reuniendo bodegas y normalizando solo mayúsculas, acentos y espacios. Es concentración acumulada de los filtros, no cartera contractual vigente.',table=exposure)
        add(16,f"La exposición bruta al principal arrendatario, {top['Arrendatario']}, es {money(top['Ingreso base'])} en toda la selección; de ese monto, {money(top['Canon'])} corresponde a canon.",'Parcial','Escenario de pérdida de todos sus cargos en el período seleccionado. No estima vacancia futura, ahorros de servicios, garantías, reemplazo ni efecto neto sobre rentabilidad.')
    else:
        missing(15,'No hay ingresos identificados por arrendatario en espacios arrendables.','Cargos y arrendatario identificado para E-1 a E-7.')
        missing(16,'No hay un principal arrendatario identificable en esta selección.','Ingresos y contratos por arrendatario.')
    add(17,f"La deuda con vencimiento hasta el corte es {money(float(balance.where(dates.le(cutoff),0).sum()))}. Separadamente, hay {money(float(balance.where(dates.gt(cutoff),0).sum()))} de cargos futuros publicados.",method='Saldos positivos publicados, separados por vencimiento respecto del corte. Los abonos aplicados ya están incluidos; no se descuentan nuevamente ni se confunde presupuesto futuro con deuda exigible.')
    future=float(balance.where(~due,0).sum())
    add(18,f"Vencido: {money(data['overdue_in'])}. Por vencer, incluidos vencimientos de hoy: {money(future)}.",method=f'Fotografía vigente clasificada al {cutoff:%d-%m-%Y}; no reconstruye saldos de una fecha pasada.',table=aging)
    fourth=debt.loc[due & dates.dt.day.eq(4) & balance.gt(0),['Vence','Bodega','Arrendatario','Por cobrar','Días de atraso']].sort_values('Vence')
    add(19,f"Hay {len(fourth)} cargos pendientes con fecha publicada de vencimiento día 04 y saldo total de {money(amount(fourth,'Por cobrar'))}.",'Parcial','Solo se consideran las fechas publicadas anteriores al corte. En el histórico pueden representar la primera operación del mes; no se presume que todos los contratos venzan el día 04.',fourth)
    add(20,'El atraso ponderado por saldo vencido es '+f'{weighted:.1f}'.replace('.',',')+' días.',method='Σ(días de atraso × saldo vencido) / Σ(saldo vencido). No es promedio de todos los arrendatarios ni incluye saldos futuros.',table=by_tenant)
    missing(21,'Los abonos históricos aplicados se conocen acumuladamente, pero no su fecha de aplicación a cada cargo. No se puede atribuir su recuperación a este mes.','Asignaciones de cada cobro a cada cargo, con fecha de aplicación e importe.')
    missing(22,'No se puede medir el aumento de deuda entre cierres a partir de una única fotografía de saldos. Comparar cargos de dos meses no equivale a comparar su saldo al cierre.','Fotografías mensuales conciliadas o un mayor de deuda con cargos y aplicaciones fechadas.')
    add(23,f"La fuente publica {money(amount(charges,'A favor'))} de saldo a favor en los cargos seleccionados. Eso no acredita que existan abonos sin asignar.",'Parcial','El saldo a favor y la conciliación publicada no reemplazan un registro de transferencias pendientes de asignación.',needs='Bandeja de cobros no asignados y estado de conciliación por transferencia.')
    missing(24,'Otros puede incluir garantías e intereses, pero no identifica el saldo de garantías disponibles y ejecutables por contrato.','Registro separado de garantías, titular, saldo vigente, condiciones y deuda garantizada.')
    old_debt=float(balance.where(days.gt(90),0).sum())
    add(25,f"Hay {money(old_debt)} con más de 90 días de atraso. Es exposición envejecida, no una estimación de pérdida o incobrabilidad.",'Parcial','El aging es una señal de seguimiento. No se aplica una probabilidad de pérdida no respaldada.',aging,needs='Historial de recuperación, garantías, acuerdos y política de pérdidas esperadas.')
    missing(26,'El documento no contiene una bitácora de gestiones de cobranza comprometidas y ejecutadas.','Responsable, compromiso, fecha, acción, evidencia y resultado por arrendatario.')
    add(27,'Estos son los cinco principales pagos netos por responsable y categoría del período.',method='Pagos por fecha efectiva, agrupados y netos de reversos; no se confunden con las mayores obligaciones pendientes.',table=grouped.head(5))
    missing(28,'No se puede identificar sobrecosto ni explicar sus causas sin presupuesto y ejecución comparables.','Presupuesto aprobado por partida y período, gasto ejecutado y justificación del desvío.')
    opaid=amount(operating_paid,'Pagado neto')
    add(29,f"Los pagos netos en categorías de servicios y mantenimiento identificadas suman {money(opaid)}.",'Parcial','Incluye Electricidad, Agua, Seguridad, Aseo, Mantención y Gasto común según CC1. Es una agrupación indicativa: no certifica todos los gastos operacionales ni su imputación al inmueble.',operating_paid[['Fecha','Responsable','CC1','Pagado neto']])
    surface=AREA_M2.get(space) if space else sum(AREA_M2.values())
    add(30,f"Esos pagos identificados equivalen a {money(opaid/surface)} por m² en todo el período filtrado, sobre {surface} m² configurados.",'Parcial','Pagos de las categorías indicativas / superficie configurada. No se anualiza ni reparte el gasto general entre espacios; no equivale al costo operacional auditado por m².')
    remuneration=expenses.loc[expenses['Categoría'].map(norm).str.contains('honorario|remuneracion',regex=True)]
    share=amount(remuneration,'Monto CLP')/income if income else None
    add(31,f"Las obligaciones categorizadas como honorarios/remuneraciones suman {money(amount(remuneration,'Monto CLP'))}: {pct(share)} de los ingresos base.",'Parcial','Obligaciones por período / cargos base del mismo período. La categoría no certifica nómina, remuneraciones laborales ni retiros de socios.',remuneration[['Período','Responsable / concepto','Monto CLP']])
    recurrence=expenses.groupby(['Responsable / concepto','Categoría'],as_index=False).agg(**{'Meses publicados':('Período',lambda s:pd.to_datetime(s).dt.to_period('M').nunique()),'Monto CLP':('Monto CLP','sum')}).sort_values(['Meses publicados','Monto CLP'],ascending=False)
    add(32,'Se muestra la repetición de cada responsable/concepto en los meses seleccionados; no prueba que sea un gasto contractual recurrente.','Parcial','Dos o más meses publicados son una señal de repetición, no clasificación definitiva de ordinario/extraordinario.',recurrence.head(20),needs='Naturaleza ordinaria/extraordinaria validada y contratos de proveedores.')
    add(33,'El cuadro permite contrastar servicios cargados con costos publicados y pagos. No identifica qué gastos deben asumir contractualmente los arrendatarios.','Parcial','Gastos comunes no se reparten artificialmente entre agua, aseo y mantención. La distribución contractual requiere respaldo.',services,needs='Reglas de distribución y obligaciones por contrato.')
    add(34,'Los conceptos de mayor importe y repetición pueden priorizarse para revisar contratos; la fuente no demuestra que sean renegociables.','Parcial','Priorización por monto publicado, sin estimar ahorro ni recomendar condiciones no conocidas.',recurrence.nlargest(10,'Monto CLP'),needs='Contratos vigentes, cláusulas de salida, alternativas y niveles de servicio.')
    add(35,f"Se identifican {money(amount(expenses.loc[maintenance],'Monto CLP'))} en obligaciones con referencias a mantención o reparación; no hay separación verificable entre preventivo y correctivo.",'Parcial','Búsqueda en categoría y responsable/concepto; puede omitir o incluir partidas que requieren revisión.',expenses.loc[maintenance,['Período','Bodega','Responsable / concepto','Categoría','Monto CLP']],needs='Clasificación preventiva/correctiva y plan de mantenimiento.')
    missing(36,'Una referencia interna o una fila de origen no acredita respaldo documental. La ausencia de adjuntos en esta exportación tampoco demuestra que el gasto esté sin respaldo.','Facturas, boletas, comprobantes y estado de regularización enlazados a cada obligación.')
    for number,pattern,label,component in [(37,'cge','CGE','Electricidad'),(43,'verisure','Verisure','Seguridad')]:
        paid=amount(payments.loc[ptext.str.contains(pattern,regex=False)],'Pagado neto')
        base=amount(expenses.loc[etext.str.contains(pattern,regex=False)],'Monto CLP')
        billed=amount(charges,component)
        add(number,f"{label}: pagos identificados {money(paid)}, obligaciones base identificadas {money(base)} y cargos de {component.lower()} a arrendatarios {money(billed)}.",'Parcial','Proveedor identificado por texto. Cargos no son recaudación; aplicaciones publicadas no tienen fecha de cobro desglosada por servicio.',services,needs='Asignación fechada de cobros por servicio y validación de facturas atribuibles a arrendatarios.')
    add(38,'Puede compararse la electricidad cargada con el costo base, pero no confirmar recuperación de caja del 100% ni qué proporción del costo es atribuible a arrendatarios.','Parcial','La cobertura por cargos del cuadro es un indicador de facturación, no de recaudación ni de recuperación contractual.',services.loc[services['Servicio'].eq('Electricidad')],needs='Asignación de costo común/arrendatario y cobros por concepto con fecha.')
    missing(39,'Los cargos por potencia y multas no están identificados ni distribuidos en esta fuente.','Facturas eléctricas desglosadas, potencia, multas y regla de imputación por arrendatario.')
    add(40,'No puede confirmarse que gastos comunes cubran administración y aseo: falta una distribución de costos atribuibles y recaudación efectiva del concepto.','Parcial','El cuadro mantiene agua, aseo y mantención separados; no duplica el cobro de Gasto común para simular su recuperación.',services,needs='Costos de administración atribuibles, reglas de distribución y cobros por concepto.')
    missing(41,'Una diferencia entre cargos y costos no demuestra un subsidio de caja. No hay trazabilidad suficiente de recaudación y costo atribuible por arrendatario.','Costos distribuibles, responsabilidades contractuales y cobros fechados por servicio.')
    missing(42,'El documento financiero no contiene lecturas del medidor general ni remarcadores en kWh.','Lecturas sincronizadas, pérdidas técnicas y reglas de reparto. No se consulta otra URL para responder esta pestaña.')
    add(44,f"El saldo publicado de obligaciones identificadas por crédito, leasing, préstamo, convenio o Tesorería es {money(amount(financial,'Saldo'))}. No es el saldo total actualizado de deuda financiera.",'Parcial','Identificación textual provisional; incluye solo obligaciones de los filtros y puede incluir obligaciones tributarias.',financial[['Vencimiento','Responsable / concepto','Monto CLP','Saldo']],needs='Estados de deuda por entidad, capital insoluto, intereses, cuotas y obligaciones fuera de la selección.')
    missing(45,'Los pagos no separan capital amortizado e intereses.','Tabla de amortización y desglose de cada pago financiero.')
    missing(46,'No se puede aislar el interés financiero pagado de cuotas y otros gastos.','Interés, capital, comisiones y seguros separados por pago y entidad.')
    leasing=financial.loc[financial['Responsable / concepto'].map(norm).str.contains('leasing') & financial['Saldo'].gt(0)]
    add(47,f"Hay {len(leasing)} registros pendientes identificados como leasing dentro de los filtros. No equivale al número total de cuotas restantes del contrato.",'Parcial','Se cuentan registros publicados, no un calendario de amortización completo.',leasing[['Vencimiento','Responsable / concepto','Saldo']],needs='Calendario contractual completo y estado de cuotas por número.')
    missing(48,'No se puede calcular un costo financiero efectivo sin saldo de capital y todos los flujos del financiamiento.','Tasas, fechas, capital, comisiones, seguros y calendario de amortización.')
    missing(49,'El DSCR no es calculable de forma fiable. La cobertura ingresos/gastos del dashboard no es DSCR.','Flujo disponible para deuda y capital + intereses del período, con operación e inversión correctamente separados.')
    missing(50,'La fuente no permite confirmar uso de líneas de crédito para financiar gastos corrientes.','Cartolas de líneas, giros, amortizaciones y destino de fondos.')
    fdue=financial.loc[pd.to_datetime(financial['Vencimiento']).between(cutoff,cutoff+pd.Timedelta(days=90)) & financial['Saldo'].gt(0)]
    add(51,f"Las obligaciones financieras identificadas que vencen desde el corte hasta 90 días suman {money(amount(fdue,'Saldo'))}.",'Parcial','Ventana inclusiva por vencimiento, dentro de los filtros y con identificación textual provisional.',fdue[['Vencimiento','Bodega','Responsable / concepto','Saldo']])
    missing(52,'La fuente no permite comparar prepago, refinanciamiento y continuidad con costos equivalentes.','Saldos, tasas actuales y propuestas, comisiones de prepago, plazos y caja disponible.')
    taxover=tax.loc[pd.to_datetime(tax['Vencimiento']).lt(cutoff) & tax['Saldo'].gt(0)]
    add(53,f"Hay {money(amount(taxover,'Saldo'))} de saldo vencido identificado por conceptos tributarios. Esto no certifica estar al día ante Tesorería u otra entidad.",'Parcial','Contribuciones, Tesorería, TGR o impuestos identificados por texto en obligaciones seleccionadas.',tax[['Vencimiento','Responsable / concepto','Saldo']],needs='Certificados y cuentas tributarias conciliadas con las entidades.')
    missing(54,'No se presenta el resultado base como NOI: los egresos mezclan categorías que requieren separar operación inmobiliaria, capital, intereses e inversión.','Clasificación contable validada de ingresos y gastos inmobiliarios operacionales.')
    add(55,f"El margen de la base es {pct(data['margin'])}. No se etiqueta como margen operacional ni margen NOI.",'Parcial','(Ingresos base − todos los gastos base) / ingresos base. El denominador y los egresos son los de los filtros.')
    direct=charges.loc[charges['Bodega'].isin(RENTAL_SPACES)].groupby('Bodega')[COMPONENTS].sum().sum(axis=1).rename('Ingresos base').to_frame()
    direct['Gasto asignado directamente']=expenses.loc[expenses['Bodega'].isin(RENTAL_SPACES)].groupby('Bodega')['Monto CLP'].sum().reindex(direct.index).fillna(0)
    direct['Contribución antes de gastos generales']=direct['Ingresos base']-direct['Gasto asignado directamente']
    add(56,'Se muestra contribución por espacio antes de gastos generales. No es rentabilidad individual ni NOI por bodega.','Parcial','Solo se restan costos expresamente asignados al espacio; no se distribuyen costos de A u otros centros.',direct.reset_index(),needs='Reparto validado de costos comunes y valor de inversión por bodega.')
    for number,text,needs in [(57,'No hay una tasación vigente de los activos.','Tasaciones por inmueble, fecha y metodología.'),(58,'No se puede medir patrimonio creado por amortización sin separar capital, intereses y saldo de deuda.','Capital amortizado, patrimonio inicial y estados de deuda.'),(59,'No se puede calcular rentabilidad sobre capital invertido.','Capital propio aportado y flujos al inversionista del mismo período.'),(60,'No se puede calcular Cap Rate.','NOI anual validado y valor comercial a la misma fecha.'),(61,'No se puede estimar el valor de venta del negocio con esta base de cargos y pagos.','Valor de inmuebles, deuda, caja y otros activos/pasivos actualizados.'),(62,'La fuente no incluye inversiones evaluadas ni aumentos de renta o ahorros atribuibles.','Proyectos, costo, plazo, impacto en ingresos y costos, y valoración incremental.')]:missing(number,text,needs)
    windows=[]
    for horizon in [30,60,90]:
        ins=balance.where(dates.between(cutoff,cutoff+pd.Timedelta(days=horizon)),0).sum()
        outs=expenses.loc[pd.to_datetime(expenses['Vencimiento']).between(cutoff,cutoff+pd.Timedelta(days=horizon)),'Saldo'].clip(lower=0).sum()
        windows.append({'Horizonte':f'{horizon} días','Saldo por cobrar que vence':ins,'Saldo por pagar que vence':outs,'Diferencia teórica':ins-outs})
    add(63,'El cuadro presenta vencimientos acumulados a 30, 60 y 90 días; no dinero disponible en bancos ni una proyección confirmada de caja.','Parcial','Supone cobrar y pagar íntegramente los saldos que vencen dentro de cada ventana. Excluye vencidos anteriores al corte, saldos bancarios de apertura y movimientos fuera de los filtros.',pd.DataFrame(windows),needs='Caja inicial conciliada, fechas probables de cobranza y calendario completo. No hay una proyección semanal validada de 13 semanas.')
    future_months=monthly.loc[monthly['Mes'].ge(cutoff.to_period('M').to_timestamp()) & monthly['Origen'].ne('Histórico')]
    priority=future_months if not future_months.empty else monthly
    worst=priority.loc[priority['Resultado previsto'].idxmin()]
    add(64,f"El menor resultado mensual de {'la proyección seleccionada' if not future_months.empty else 'la base seleccionada'} está en {worst['Mes']:%m-%Y}: {money(worst['Resultado previsto'])}.",'Parcial','Resultado base por mes; no incluye saldo bancario inicial ni desfases diarios. Si no hay meses proyectados, la lectura es histórica.',priority[['Mes','Ingreso previsto','Gasto previsto','Resultado previsto']])
    missing(65,'No puede calcularse autonomía sin ingresos a partir de un flujo acumulado que parte de cero.','Caja bancaria libre y conciliada, gastos inevitables mensuales y compromisos no diferibles.')
    equilibrium=monthly[['Mes','Ingreso previsto','Gasto previsto']].copy().rename(columns={'Ingreso previsto':'Ingresos base','Gasto previsto':'Ingreso requerido para cubrir gastos base'})
    add(66,f"El ingreso requerido para cubrir todos los gastos base de la selección es {money(cost)}; equivale al {pct(data['breakeven'])} de sus ingresos base.",'Parcial','Equilibrio de cobertura, no punto de equilibrio económico con costos fijos/variables separados. La tabla muestra cada mes.',equilibrium)
    last=monthly['Mes'].max();lastc=charges.loc[pd.to_datetime(charges['Mes']).dt.to_period('M').eq(last.to_period('M'))].copy()
    lastc=lastc.loc[lastc['Bodega'].isin(RENTAL_SPACES)];lastc['Ingreso base']=lastc[COMPONENTS].sum(axis=1)
    rents=lastc.groupby('Bodega')['Ingreso base'].sum().sort_values(ascending=False)
    target=float(monthly.loc[monthly['Mes'].eq(last),'Gasto previsto'].sum());cumulative=rents.cumsum()
    reached=cumulative.ge(target)
    needed=int(np.argmax(reached.to_numpy())+1) if target>0 and reached.any() else None
    add(67,(f"No hay gastos base publicados para la selección en {last:%m-%Y}; no se infiere que la operación completa no tenga costos." if target<=0 else f"En un escenario con los ingresos publicados de {last:%m-%Y}, los {needed} espacios de mayor aporte cubrirían {money(target)} de gastos base." if needed or target<=0 else f"Los ingresos publicados de los espacios en {last:%m-%Y} no permiten determinar una cantidad suficiente para cubrir {money(target)} de gastos base."),'Parcial','Se ordenan ingresos por espacio de mayor a menor. No es ocupación necesaria: mezcla canon y servicios, no modela vacancia ni costos variables. No se extrapola a contratos vigentes.',pd.DataFrame({'Bodega':rents.index,'Ingreso mensual de referencia':rents.values,'Ingreso acumulado':cumulative.values}))
    pair=tenant_exposure(lastc,float(lastc['Ingreso base'].sum())).head(2)
    loss=amount(pair,'Ingreso base')*3
    add(68,f"Si los dos mayores arrendatarios de {last:%m-%Y} no pagaran durante tres meses, la caja que dejaría de ingresar bajo esa base repetida sería {money(loss)}.",'Parcial','Se repiten durante tres meses los cargos del último mes seleccionado. No se modelan recuperaciones, garantías, nuevas deudas en la fuente ni ahorro de costos. Es un escenario hipotético de caja, no pérdida contable.',pair)
    if len(pair.loc[pair['Ingreso base'].gt(0)])<2:missing(68,'La selección no identifica dos arrendatarios con ingresos positivos en el mes de referencia. No se supone una segunda pérdida inexistente.','Ampliar los filtros a dos arrendatarios y escoger un mes de referencia comparable.')
    planned=monthly['Origen'].ne('Histórico');increment=float(monthly.loc[planned,'Gasto previsto'].sum())*.15
    add(69,f"Aumentar 15% todos los gastos base desde 2027 agrega {money(increment)} y deja un resultado de {money(data['result']-increment)}.",'Parcial','El histórico permanece fijo, igual que en Simular decisiones. Se aplica a todos los egresos presupuestados, no solo operación, porque la clasificación operacional no está validada.')
    add(70,f"La reserva mínima del modelo mensual desde cero es {money(data['reserve'])}. No es capital de trabajo permanente ni caja libre disponible.",'Parcial','Máximo déficit del resultado acumulado en los meses seleccionados. Falta caja inicial, desfases diarios, impuestos y compromisos fuera de la base.')
    missing(71,'No se puede determinar una distribución de utilidades a partir del resultado base o del flujo registrado.','Caja libre conciliada, restricciones de deuda, impuestos, reservas y acuerdos societarios.')
    add(72,f"Se publican {money(amount(tax,'Saldo'))} de obligaciones tributarias pendientes identificadas. Esa cifra no es una reserva tributaria calculada.",'Parcial','Obligaciones seleccionadas por texto; no incluye impuestos no registrados ni determinación de renta imponible.',tax[['Vencimiento','Responsable / concepto','Saldo']],needs='Liquidación y provisión tributaria validada y calendario completo.')
    missing(73,'El gasto de reparación publicado no permite fijar una reserva suficiente para futuras reparaciones.','Plan de mantenimiento y renovación, costo esperado, plazo y contingencias por activo.')
    missing(74,'No hay información suficiente para comparar distribución y amortización de deuda.','Caja distribuible, costo de deuda y prepago, restricciones y objetivos aprobados por los socios.')
    missing(75,'Un pago a una persona o la categoría Honorarios no acreditan una distribución a socios.','Libro de distribuciones y retiros por socio, aportes y respaldos del acuerdo.')
    missing(76,'No hay cuentas corrientes de socios ni clasificación verificable de préstamos, retiros o cuentas por cobrar a socios.','Mayor contable de cada socio y conciliación de préstamos y retiros.')
    missing(77,'La fuente consolidada no contiene estado de aprobación de proyectos de inversión.','Cartera de inversiones, presupuesto solicitado, responsable y estado de aprobación.')
    missing(78,'No se puede cuantificar rentabilidad adicional de reinvertir sin un proyecto y flujos incrementales.','Costo, calendario, retorno incremental esperado y riesgo de cada proyecto.')
    assert set(answers)==set(range(1,79))
    # Umbrales internos propuestos por el usuario; gris cuando no hay medición válida.
    def signal(value,green,yellow,inverse=False):
        if value is None or pd.isna(value):return 'Sin medición'
        return ('Saludable' if value<=green else 'Atención' if value<=yellow else 'Crítico') if inverse else ('Saludable' if value>=green else 'Atención' if value>=yellow else 'Crítico')
    concentration=float(exposure.iloc[0]['Participación'])/100 if not exposure.empty and income>0 else None
    metrics=[('Ocupación física','—','≥95%','85–<95%','<85%','Sin medición'),('Recaudación mensual por cohorte','—','≥98%','90–<98%','<90%','Sin medición'),('Morosidad sobre cargos vencidos',pct(delinquency),'≤3%','>3–10%','>10%',signal(delinquency,.03,.10,True)),('Atraso ponderado del saldo vencido',f'{weighted:.0f} días','≤5','>5–15','>15',signal(weighted,5,15,True)),('Recuperación de servicios en caja','—','≥100%','95–<100%','<95%','Sin medición'),('Margen NOI','—','≥70%','55–<70%','<55%','Sin medición'),('DSCR','—','≥1,50x','1,20–<1,50x','<1,20x','Sin medición'),('Reserva de caja disponible','—','≥3 meses','1–<3 meses','<1 mes','Sin medición'),('LTV','—','≤50%','>50–70%','>70%','Sin medición'),('Sobrecosto presupuestario','—','≤5%','>5–10%','>10%','Sin medición'),('Concentración por arrendatario',pct(concentration),'≤25%','>25–35%','>35%',signal(concentration,.25,.35,True))]
    return dict(answers=answers,aging=aging,services=services,metrics=pd.DataFrame(metrics,columns=['Indicador','Valor observado','Saludable','Atención','Crítico','Estado']),exposure=exposure)


def board_export_rows(model):
    return [{'N.º':q['number'],'Capítulo':q['chapter'],'Pregunta':q['question'],'Estado':model['answers'][q['number']]['status'],'Respuesta':model['answers'][q['number']]['answer'],'Criterio':model['answers'][q['number']]['method'],'Información faltante':model['answers'][q['number']]['needs']} for q in CATALOG]


def render_board_questions(data,tables,space=None,model=None):
    import streamlit as st
    if model is None:model=board_model(data,tables,space)
    answers=model['answers']
    st.markdown('<div class="d27-section">Preguntas del directorio</div><div class="d27-sub">78 preguntas con respuestas trazables al documento consolidado. “Este mes” se responde para los años, meses y centro de los filtros generales. Los saldos son la fotografía vigente clasificada a la fecha de evaluación.</div>',unsafe_allow_html=True)
    counts={status:sum(row['status']==status for row in answers.values()) for status in ['Con datos','Parcial','Falta información']}
    st.markdown('<div class="board-summary">'+''.join(f'<span><b>{count}</b> {escape(status)}</span>' for status,count in counts.items())+'</div>',unsafe_allow_html=True)
    st.markdown('<style>.board-summary{display:flex;gap:24px;flex-wrap:wrap;font-size:12px;color:#7c8490;margin:8px 0 20px}.board-summary b{font-size:18px;color:#303946;font-weight:600;margin-right:5px}.board-response{background:linear-gradient(135deg,#fff,#f1f4f8);border:1px solid #dce2e9;border-radius:10px;padding:22px 24px;margin:12px 0 18px}.board-response h3{font-size:20px!important;line-height:1.4!important;font-weight:550!important;color:#26313f!important;margin:12px 0!important;padding:0!important}.board-response p{font-size:15px!important;line-height:1.7!important;color:#465364!important;margin:0!important}.board-tag{font-size:10px;letter-spacing:.04em;text-transform:uppercase;padding:4px 8px;border-radius:5px;background:#e5edf5;color:#496580}.board-tag.partial{background:#f3e9d9;color:#987441}.board-tag.missing{background:#e9ecf0;color:#7d8794}</style>',unsafe_allow_html=True)
    st.caption('Con datos: cálculo respaldado en la fuente. Parcial: aproximación, escenario o alcance incompleto. Falta información: no se inventa un resultado. Los umbrales CFO son una propuesta interna de gestión.')
    c1,c2=st.columns([1.15,1.85])
    chapter=c1.selectbox('Capítulo',['Todos los capítulos']+list(dict.fromkeys(q['chapter'] for q in CATALOG)),key='d27_board_chapter')
    query=c2.text_input('Buscar una pregunta',placeholder='Ej.: electricidad, deuda, socio, canon…',key='d27_board_search')
    rows=[q for q in CATALOG if (chapter=='Todos los capítulos' or q['chapter']==chapter) and (not query.strip() or norm(query) in norm(q['question']+' '+q['chapter']))]
    if rows:
        numbers=[q['number'] for q in rows];by_id={q['number']:q for q in rows}
        if st.session_state.get('d27_board_question') not in numbers:st.session_state['d27_board_question']=numbers[0]
        selected=st.selectbox('Pregunta del directorio',numbers,format_func=lambda number:f"{number:02} · {by_id[number]['question']}",key='d27_board_question')
        answer=answers[selected];question=by_id[selected]
        css='partial' if answer['status']=='Parcial' else 'missing' if answer['status']=='Falta información' else ''
        st.markdown(f'<div class="board-response"><span class="board-tag {css}">{escape(answer["status"])}</span><h3>{selected:02} · {escape(question["question"])}</h3><p>{escape(answer["answer"])}</p></div>',unsafe_allow_html=True)
        if answer['method']:st.caption('Criterio de cálculo: '+answer['method'])
        if answer['needs']:st.info('Para completar la respuesta: '+answer['needs'])
        if answer['table'] is not None:
            if answer['table'].empty:st.caption('No hay registros para este detalle dentro de los filtros seleccionados.')
            else:st.dataframe(styled_table(answer['table']),hide_index=True,use_container_width=True,height=min(520,38+35*len(answer['table'])))
    else:st.info('No hay preguntas que coincidan con esta búsqueda.')
    with st.expander('Antigüedad del saldo por bodega · E-1 a E-7',expanded=False):
        st.dataframe(styled_table(model['aging']),hide_index=True,use_container_width=True)
        st.caption('Saldo positivo publicado por vencimiento; hoy se considera por vencer. Los movimientos contables de A y el registro E-10 sin monto no son espacios arrendables. No se trasladan saldos como nueva deuda.')
    with st.expander('Recuperación de gastos comunes y servicios',expanded=False):
        st.dataframe(styled_table(model['services']),hide_index=True,use_container_width=True)
        st.caption('Costo base por período; pagos por fecha efectiva. Aplicado publicado es acumulado sobre los cargos seleccionados y no tiene fecha de cobro por servicio. Un guion en recaudación o diferencia de caja indica información insuficiente, no cero. Gastos comunes no se duplican entre agua, aseo y mantención. Cobertura por cargos no es recuperación de caja.')
    with st.expander('Tablero CFO · objetivos internos propuestos',expanded=False):
        colors={'Saludable':'background-color:#dcebe4;color:#36584b','Atención':'background-color:#f5e9ce;color:#876b35','Crítico':'background-color:#f2dcdc;color:#8a4747','Sin medición':'background-color:#edf0f4;color:#7d8794'}
        styled=styled_table(model['metrics']).map(lambda value:colors.get(value,''),subset=['Estado'])
        st.dataframe(styled,hide_index=True,use_container_width=True)
        st.caption('Umbrales de la propuesta adjunta, no estándares obligatorios. La concentración es acumulada del período y reúne los espacios de cada arrendatario. El atraso es ponderado solo por saldo vencido. No se sustituye NOI, DSCR, LTV, ocupación o liquidez bancaria con otros indicadores.')
    st.download_button('Descargar las 78 respuestas de esta selección',pd.DataFrame(board_export_rows(model)).to_csv(index=False,sep=';').encode('utf-8-sig'),'balmaceda_preguntas_directorio.csv','text/csv',key='d27_board_export')
