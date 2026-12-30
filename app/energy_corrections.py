"""Corrección de lecturas de enero autorizada por el usuario el 30-12-2026.

Se aplica sobre el payload común de pantalla y PDF. El archivo descargado se
conserva intacto. Se retira si la publicación incorpora las mismas lecturas y
liquidación; una publicación diferente se señala para revisión, sin pisarla.
"""
from copy import deepcopy
from datetime import time
import math

PERIOD='ENE-2027'
APPROVED={'E-1':529,'E-2':114,'E-3':324,'E-4':188,'E-5':351,'E-6':258,'E-7':315}
PREVIOUS={'E-1':515,'E-2':109,'E-3':291,'E-4':188,'E-5':188,'E-6':275,'E-7':315}
BILLS={'Electricidad Consumida $':367330.,'Potencia Punta $':106447.,'Multa Reactiva $':80542.,'Cargos Fijos $':133076.,'Intereses/Mora $':33196.}
FLAGS={sp:('SI' if n>=2 else 'NO','SI' if n==5 else 'NO') for n,sp in enumerate(APPROVED)}
EXITS={sp:'18:00' if n==0 else '19:00' if n==5 else '18:30' for n,sp in enumerate(APPROVED)}

def clock_value(value):
    if isinstance(value,time):return (value.hour*3600+value.minute*60+value.second)/86400
    if isinstance(value,(int,float)):return float(value)
    fields=str(value).strip().split(':')
    if len(fields)<2:raise ValueError('Hora no reconocida')
    return (int(fields[0])*3600+int(fields[1])*60+(float(fields[2]) if len(fields)>2 else 0))/86400

def active_corrections(data,months):
    return [r for r in data.get('corrections',[]) if r['period'] in months and r['status']=='active']

def apply_energy_correction(data):
    if PERIOD not in data.get('sheets',{}):return data
    result={**data,'corrections':[]};sheet=data['sheets'][PERIOD]
    info={'period':PERIOD,'approved_on':'2026-12-30','origin':'Tabla adjunta y autorización del usuario','readings':APPROVED.copy()}
    def conflict(reason):
        result['corrections']=[{**info,'status':'review','message':'La fuente de ENE-2027 cambió y requiere revisión. No se aplica la corrección anterior. '+reason}]
        return result
    try:
        source_inputs=sheet['inputs_bodega']['rows'];source_liq=sheet['liquidacion']['rows']
        inp={r['Bodega']:r for r in source_inputs if r.get('Bodega')!='TOTAL'}
        liq={r['Bodega']:r for r in source_liq if r.get('Bodega')!='TOTAL'}
        if len(inp)!=7 or len(liq)!=7 or len(source_inputs) not in [7,8] or len(source_liq) not in [7,8] or set(inp)!=set(APPROVED) or set(liq)!=set(APPROVED):return conflict('Cambió la estructura de bodegas.')
        readings={sp:float(inp[sp]['kWh Remarcador']) for sp in APPROVED}
        if readings not in [PREVIOUS,APPROVED]:return conflict('Las lecturas difieren tanto de la versión anterior como de la tabla autorizada.')
        bills={r['Concepto']:float(r['Monto $']) for r in sheet['boleta_cge']['rows']}
        if any(not math.isclose(bills.get(k,float('nan')),v,abs_tol=.00001) for k,v in BILLS.items()):return conflict('Cambió la boleta general.')
        params={r['Parámetro']:r['Valor'] for r in sheet['inputs_generales']['rows']}
        if float(params['IVA'])!=.19 or clock_value(params['Hora inicio jornada (Input)'])!=8/24 or clock_value(params['Hora inicio horario especial'])!=18/24 or float(params['Factor horario especial (>18:00)'])!=1:return conflict('Cambiaron los parámetros de reparto.')
        if any((str(inp[sp]['Carga inductiva (SI/NO)']).strip().upper(),str(inp[sp]['Pago con atraso (SI/NO)']).strip().upper())!=FLAGS[sp] or clock_value(inp[sp]['Hora salida (Input)'])!=clock_value(EXITS[sp]) for sp in APPROVED):return conflict('Cambiaron los horarios o responsables de cargos.')
        total_kwh=sum(APPROVED.values());ratios={sp:max(0,clock_value(inp[sp]['Hora salida (Input)'])-18/24)/max(.000001,clock_value(inp[sp]['Hora salida (Input)'])-8/24) for sp in APPROVED}
        post={sp:APPROVED[sp]*ratios[sp] for sp in APPROVED};total_post=sum(post.values());computed={}
        for sp,kwh in APPROVED.items():
            share=kwh/total_kwh;peak=post[sp]/total_post if total_post else 0;reactive=.2 if FLAGS[sp][0]=='SI' else 0;interest=1. if FLAGS[sp][1]=='SI' else 0
            values={'kWh':kwh,'% Energía':share,'$ Energía':share*BILLS['Electricidad Consumida $'],'kWh post-18':post[sp],'% Punta (calc)':peak,'$ Punta':peak*BILLS['Potencia Punta $'],'% Reactiva':reactive,'$ Reactiva':reactive*BILLS['Multa Reactiva $'],'$ Cargos Fijos':BILLS['Cargos Fijos $']*.5/7+BILLS['Cargos Fijos $']*.5*share,'% Interés':interest,'$ Interés':interest*BILLS['Intereses/Mora $']}
            net=sum(values[k] for k in ['$ Energía','$ Punta','$ Reactiva','$ Cargos Fijos','$ Interés']);values.update({'TOTAL NETO $':net,'IVA':net*.19,'TOTAL c/IVA $':net*1.19});computed[sp]=values
        if readings==APPROVED and all(math.isclose(float(liq[sp].get(key,float('nan'))),value,rel_tol=0,abs_tol=.01) for sp,values in computed.items() for key,value in values.items()):
            result['corrections']=[{**info,'status':'published','message':'La publicación ya incorpora las lecturas y liquidación autorizadas. Se utilizan sus datos directamente.'}];return result
        corrected=deepcopy(sheet)
        for row in corrected['inputs_bodega']['rows']:
            sp=row.get('Bodega')
            if sp in APPROVED:row.update({'kWh Remarcador':APPROVED[sp],'% post-18 (calc)':ratios[sp],'kWh post-18 (calc)':post[sp],'kWh día (calc)':APPROVED[sp]-post[sp]})
            elif sp=='TOTAL':row.update({'kWh Remarcador':total_kwh,'kWh post-18 (calc)':total_post,'kWh día (calc)':total_kwh-total_post})
        for row in corrected['liquidacion']['rows']:
            sp=row.get('Bodega')
            if sp in computed:row.update(computed[sp])
            elif sp=='TOTAL':
                for key in ['kWh','$ Energía','$ Punta','$ Reactiva','$ Cargos Fijos','$ Interés','TOTAL NETO $','IVA','TOTAL c/IVA $']:row[key]=sum(r[key] for r in computed.values())
        result['sheets']={**data['sheets'],PERIOD:corrected}
        result['corrections']=[{**info,'status':'active','message':'Lecturas de ENE-2027 corregidas según tabla y autorización del usuario del 30-12-2026. Cargos recalculados con las fórmulas de reparto del archivo. Se retira al coincidir la publicación.'}]
        return result
    except (ValueError,TypeError,KeyError,ZeroDivisionError):return conflict('No se pudo validar el formato de los datos publicados.')
