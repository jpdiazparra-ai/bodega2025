import calendar,json,tempfile,unittest
from datetime import date,datetime,time
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from app.data import DataStore,DataUnavailable,records
from app.server import filters
from app.uf import annual_uf
from app.energy_report import selection,build_energy_pdf
from energy_source import parse_energy

class ApplicationTests(unittest.TestCase):
    def test_serialization_preserves_signed_money_time_and_missing_values(self):
        result=records(pd.DataFrame({'Monto':[-20.125,None],'Hora':[time(18,30),None]}))
        self.assertEqual(result,[{'Monto':-20.125,'Hora':'18:30'},{'Monto':None,'Hora':None}])
    def test_uf_requires_complete_month_and_preserves_daily_reference(self):
        rows=[]
        for day in range(1,32):
            vals=['40.000,00' if month==1 else '41.000,00' if month==2 and day<=10 else '' for month in range(1,13)]
            rows.append('<tr><th>'+str(day)+'</th>'+''.join('<td>'+v+'</td>' for v in vals)+'</tr>')
        result=annual_uf(2026,lambda _:('<table id="table_export">'+''.join(rows)+'</table>').encode())
        self.assertEqual(result['monthly'],{'2026-01':40000.0});self.assertEqual(result['daily']['2026-02-10'],41000)
        self.assertNotIn('2026-02',result['monthly'])
    def test_filter_validation_keeps_space_and_selected_years(self):
        p={'years':[2026,2027],'areas':{'E-1':120}}
        self.assertEqual(filters({'years':['2027'],'months':['2'],'space':['E-1']},p),([2027],[2],'E-1'))
        for q in [{'years':['2018']},{'months':['13']},{'space':['A']},{'years':['abc']}]:
            with self.assertRaises(ValueError):filters(q,p)
    def test_unavailable_initial_financial_source_is_not_presented_as_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            store=DataStore(folder,fetch=lambda _:(_ for _ in ()).throw(OSError('offline')))
            with self.assertRaises(DataUnavailable):store.refresh()
    def test_refresh_keeps_last_section_and_reports_stale_source(self):
        now=datetime(2026,12,24,12)
        with tempfile.TemporaryDirectory() as folder:
            store=DataStore(folder,now=lambda:now);store.tables={'previous':'financial'};store.capex=pd.DataFrame({'Monto':[100]});store.uf={'reference':{'value':40000}};store.meta['uf']={'captured':now.isoformat()}
            def load(key):
                if key=='capex':raise OSError('offline')
                return ({'fresh':key},b'new-source')
            with patch.object(store,'_load',side_effect=load),patch.object(store,'_years',return_value=[2027]),patch.object(store,'_payload',side_effect=lambda _:dict(warnings=store.warnings,cutoff='2026-12-24')):
                result=store.refresh()
            self.assertEqual(store.capex.Monto.sum(),100);self.assertEqual(store.tables,{'fresh':'financial'})
            self.assertTrue(store.meta['capex']['stale']);self.assertTrue(any(w['source']=='capex' for w in result['warnings']))
    def energy(self):
        def sheet(value):
            liq={'Bodega':'E-1','kWh':10,'$ Energía':value,'$ Punta':0,'$ Reactiva':0,'$ Cargos Fijos':0,'$ Interés':0,'TOTAL NETO $':value,'IVA':value*.19,'TOTAL c/IVA $':value*1.19,'% Energía':1,'kWh post-18':0,'% Punta (calc)':0,'% Reactiva':0,'% Interés':0}
            inp={'Bodega':'E-1','Giro':'Taller','kWh Remarcador':10,'Hora salida (Input)':'18:00','Carga inductiva (SI/NO)':'NO','Pago con atraso (SI/NO)':'NO','% post-18 (calc)':0,'kWh post-18 (calc)':0,'kWh día (calc)':10}
            rows={'liquidacion':[liq,{**liq,'Bodega':'TOTAL'}],'inputs_bodega':[inp,{**inp,'Bodega':'TOTAL'}],'boleta_cge':[{'Concepto':'Energía','Monto $':value}],'inputs_generales':[{'Parámetro':'IVA','Valor':.19,'Unidad':'%'}]}
            return {k:{'rows':r,'columns':list(r[0])} for k,r in rows.items()}
        return {'sheet_order':['FEB-2026','MAR-2026'],'sheets':{'FEB-2026':sheet(100),'MAR-2026':sheet(200)},'source':'https://example.com/energy.xlsx','captured':'2026-12-24'}
    def test_energy_selection_excludes_total_in_indicators_and_keeps_it_in_tables(self):
        data=selection(self.energy(),['FEB-2026','MAR-2026'],'Todas')
        self.assertEqual(data['total'],357);self.assertEqual(data['kwh'],20);self.assertEqual(len(data['liquidacion']),4)
        self.assertEqual(data['boleta'],[{'Concepto':'Energía','Monto $':150}])
        self.assertEqual(len(selection(self.energy(),['FEB-2026'],'E-1')['liquidacion']),1)
    def test_energy_pdf_is_a_real_document_for_the_selection(self):
        pdf=build_energy_pdf(self.energy(),['FEB-2026'],'E-1')
        self.assertTrue(pdf.startswith(b'%PDF-'));self.assertGreater(len(pdf),10000)
        with self.assertRaises(ValueError):selection(self.energy(),['FEB-2026'],'E-9')
    def test_energy_parser_keeps_original_sections_and_columns(self):
        rows=[[None]*16 for _ in range(19)]
        rows[0][0]='Hoja eléctrica';rows[1][0]='INPUTS GENERALES';rows[2][:3]=['Tarifa',157,'CLP/kWh'];rows[3][:3]=['IVA',.19,'%']
        rows[5][5]='BOLETA CGE';rows[6][5:7]=['Concepto','Monto $'];rows[7][5:7]=['Energía',100]
        inp=self.energy()['sheets']['FEB-2026']['inputs_bodega'];liq=self.energy()['sheets']['FEB-2026']['liquidacion']
        rows[9][0]='INPUTS POR BODEGA';rows[10][:len(inp['columns'])]=inp['columns'];rows[11][:len(inp['columns'])]=list(inp['rows'][0].values())
        rows[13][0]='LIQUIDACIÓN POR BODEGA';rows[14][:len(liq['columns'])]=liq['columns'];rows[15][:len(liq['columns'])]=list(liq['rows'][0].values());rows[16][:len(liq['columns'])]=list(liq['rows'][1].values())
        buf=BytesIO()
        with pd.ExcelWriter(buf,engine='openpyxl') as writer:pd.DataFrame(rows).to_excel(writer,sheet_name='FEB-2026',header=False,index=False)
        result=parse_energy(buf.getvalue())['FEB-2026']
        self.assertEqual(len(result['inputs_generales']),2);self.assertEqual(result['boleta_cge']['Monto $'].tolist(),[100]);self.assertEqual(result['liquidacion']['Bodega'].tolist(),['E-1','TOTAL'])
        self.assertEqual(list(result['liquidacion'].columns),liq['columns'])
    def test_only_current_interface_is_the_entrypoint(self):
        root=Path(__file__).parent;entry=(root/'bodegas2025.py').read_text();template=(root/'web/index.html').read_text()
        self.assertNotIn('streamlit',entry);self.assertNotIn('Propuesta navegable',template);self.assertNotIn('Volver al dashboard actual',template)
        self.assertIn('__DATA__',template);self.assertIn('/assets/plotly.min.js',template)

if __name__=='__main__':unittest.main()
