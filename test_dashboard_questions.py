import unittest
from datetime import date
import pandas as pd
import test_bodegas_dashboard2027 as fixtures
from bodegas_dashboard2027 import analyze
from bodegas_sources import COMPONENTS, BASE_COLUMNS
from dashboard_questions import CATALOG,board_model,aging_table,tenant_exposure,service_table,board_export_rows

class BoardTests(unittest.TestCase):
    def fixture(self):return fixtures.DashboardTests().fixture()

    def test_all_questions_have_an_honest_answer(self):
        tables=self.fixture();model=board_model(analyze(tables,2027),tables)
        self.assertEqual([q['number'] for q in CATALOG],list(range(1,79)))
        self.assertEqual(set(model['answers']),set(range(1,79)))
        for number in [8,9,14,21,22,24,45,46,49,54,57,60,61,65,71,75]:
            self.assertEqual(model['answers'][number]['status'],'Falta información',number)
            self.assertTrue(model['answers'][number]['needs'])
        self.assertTrue(model['answers'][1]['answer'])

    def test_same_tenant_is_aggregated_across_spaces(self):
        rows=[]
        for space,tenant,canon in [('E-1','Matricería J Y M',100),('E-2','MATRICERIA J Y M',200),('E-10','Otro',999),('A','General',100)]:
            rows.append({'Bodega':space,'Arrendatario':tenant,**dict.fromkeys(COMPONENTS,0),'Canon':canon,'Por cobrar':0})
        result=tenant_exposure(pd.DataFrame(rows),400)
        self.assertEqual(len(result),1)
        self.assertEqual(result.iloc[0]['Ingreso base'],300)
        self.assertEqual(result.iloc[0]['Espacios'],'E-1, E-2')
        self.assertEqual(result.iloc[0]['Participación'],75)

    def test_aging_boundaries_and_totals(self):
        cutoff=pd.Timestamp('2027-06-01')
        frame=pd.DataFrame([{'Bodega':'E-1','Vence':cutoff-pd.Timedelta(days=days),'Por cobrar':10} for days in [-1,0,1,30,31,60,61,90,91]])
        result=aging_table(frame,cutoff).set_index('Bodega')
        self.assertEqual(result.loc['E-1','Por vencer'],20)
        for col in ['1–30 días','31–60 días','61–90 días']:self.assertEqual(result.loc['E-1',col],20)
        self.assertEqual(result.loc['E-1','Más de 90 días'],10)
        self.assertEqual(result.loc['Total','Total'],90)

    def test_services_do_not_treat_applications_as_period_cash(self):
        charges=pd.DataFrame([{'Electricidad':100,'Pago Electricidad':90,'Seguridad':0,'Gasto común':0}])
        expenses=pd.DataFrame([{'Categoría':'Electricidad','Monto CLP':80}])
        cash=pd.DataFrame([{'CC':'EGRESO','CC1':'Electricidad','Monto':-70},{'CC':'INGRESO','CC1':'Electricidad','Monto':90}])
        result=service_table(charges,expenses,cash).set_index('Servicio')
        self.assertEqual(result.loc['Electricidad','Aplicado publicado · sin fecha'],90)
        self.assertEqual(result.loc['Electricidad','Pagado en período'],70)
        self.assertTrue(result['Recaudado en período'].isna().all())
        self.assertTrue(result['Diferencia de caja'].isna().all())
        self.assertEqual(result.loc['Total identificado','Costo base'],80)

    def test_global_filters_and_empty_expenses(self):
        tables=self.fixture();data=analyze(tables,2027,[2],'E-1',date(2027,3,1))
        model=board_model(data,tables,'E-1')
        self.assertIn('$100',model['answers'][1]['answer'])
        self.assertEqual(model['aging'].iloc[-1]['Total'],80)
        self.assertEqual(model['aging']['Bodega'].tolist(),['E-1','Total'])
        self.assertEqual(model['answers'][8]['status'],'Falta información')

    def test_presentation_exports_all_answers_within_ten_pages(self):
        import json,re
        from bodegas_interactive import build_presentation
        tables=self.fixture();data=analyze(tables,2027)
        rows=board_export_rows(board_model(data,tables))
        html=build_presentation(data,'2027',director_questions=rows)
        payload=json.loads(re.search(r'<script id="presentation-data" type="application/json">(.*?)</script>',html,re.S)[1])
        self.assertEqual(len(payload['tables']['Directorio']),78)
        self.assertEqual(html.count('data-title='),10)
        self.assertEqual(payload['tables']['Directorio'][7]['Estado'],'Falta información')

    def test_model_does_not_mutate_source_or_selected_data(self):
        tables=self.fixture();source={k:v.copy(deep=True) for k,v in tables.items()}
        data=analyze(tables,2027);selected={k:v.copy(deep=True) for k,v in data['selected'].items()}
        board_model(data,tables)
        for key in source:pd.testing.assert_frame_equal(tables[key],source[key])
        for key in selected:pd.testing.assert_frame_equal(data['selected'][key],selected[key])

if __name__=='__main__':unittest.main()
