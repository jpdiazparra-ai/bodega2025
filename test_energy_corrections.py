import unittest
from copy import deepcopy
from app.energy_corrections import apply_energy_correction,APPROVED,PREVIOUS,PERIOD,BILLS,EXITS,FLAGS

class EnergyCorrectionTests(unittest.TestCase):
 def source(self):
  inputs=[{'Bodega':sp,'Giro':'Taller','kWh Remarcador':kw,'Hora salida (Input)':EXITS[sp],'Carga inductiva (SI/NO)':FLAGS[sp][0],'Pago con atraso (SI/NO)':FLAGS[sp][1],'% post-18 (calc)':0,'kWh post-18 (calc)':0,'kWh día (calc)':kw} for sp,kw in PREVIOUS.items()]+[{'Bodega':'TOTAL','kWh Remarcador':1881}]
  liquid=[{'Bodega':sp,'kWh':kw,'TOTAL c/IVA $':152670.3137 if sp=='E-1' else 0} for sp,kw in PREVIOUS.items()]+[{'Bodega':'TOTAL','kWh':1881,'TOTAL c/IVA $':857503.29}]
  def table(rows):return {'rows':rows,'columns':list(rows[0])}
  sheet={'inputs_bodega':table(inputs),'liquidacion':table(liquid),'boleta_cge':table([{'Concepto':k,'Monto $':v} for k,v in BILLS.items()]),'inputs_generales':table([{'Parámetro':k,'Valor':v,'Unidad':''} for k,v in {'IVA':.19,'Hora inicio jornada (Input)':'08:00','Hora inicio horario especial':'18:00','Factor horario especial (>18:00)':1}.items()])}
  return {'source':'original','captured':'2026-12-30','sheet_order':['DIC-2026',PERIOD],'sheets':{'DIC-2026':deepcopy(sheet),PERIOD:sheet}}
 def test_all_seven_approved_totals_and_readings(self):
  x=apply_energy_correction(self.source());self.assertEqual(x['corrections'][0]['status'],'active')
  rows=x['sheets'][PERIOD]['liquidacion']['rows'];expected=[142684,47714,133942,90513,142563,169018,131068]
  self.assertEqual([round(r['TOTAL c/IVA $']) for r in rows[:-1]],expected)
  self.assertEqual([r['kWh'] for r in rows[:-1]],list(APPROVED.values()))
  self.assertEqual(round(rows[0]['$ Energía']),93467);self.assertEqual(rows[-1]['kWh'],2079)
  self.assertAlmostEqual(sum(r['TOTAL c/IVA $'] for r in rows[:-1]),857503.29,places=6)
  for row in rows[:-1]:self.assertAlmostEqual(row['TOTAL NETO $']+row['IVA'],row['TOTAL c/IVA $'],places=7)
 def test_source_and_other_month_remain_unchanged(self):
  data=self.source();before=deepcopy(data);result=apply_energy_correction(data)
  self.assertEqual(data,before);self.assertEqual(result['sheets']['DIC-2026'],before['sheets']['DIC-2026']);self.assertEqual(result['source'],'original')
 def test_published_source_retires_correction(self):
  corrected=apply_energy_correction(self.source());source=deepcopy(corrected);source.pop('corrections');x=apply_energy_correction(source)
  self.assertEqual(x['corrections'][0]['status'],'published');self.assertEqual(x['sheets'],source['sheets'])
 def test_unexpected_readings_are_not_overridden(self):
  source=self.source();source['sheets'][PERIOD]['inputs_bodega']['rows'][0]['kWh Remarcador']=600;x=apply_energy_correction(source)
  self.assertEqual(x['corrections'][0]['status'],'review');self.assertEqual(x['sheets'],source['sheets'])
 def test_new_bill_or_schedule_require_review(self):
  for change in ['bill','time','tax']:
   source=self.source();s=source['sheets'][PERIOD]
   if change=='bill':s['boleta_cge']['rows'][0]['Monto $']=400000
   elif change=='time':s['inputs_bodega']['rows'][0]['Hora salida (Input)']='20:00'
   else:s['inputs_generales']['rows'][0]['Valor']=.2
   x=apply_energy_correction(source);self.assertEqual(x['corrections'][0]['status'],'review');self.assertEqual(x['sheets'],source['sheets'])
 def test_missing_month_does_not_add_anything(self):
  source=self.source();source['sheets'].pop(PERIOD);self.assertEqual(apply_energy_correction(source),source)

if __name__=='__main__':unittest.main()
