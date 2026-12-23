import json
import re
import unittest
import pandas as pd
from bodegas_dashboard2027 import analyze
from bodegas_interactive import build_presentation
from bodegas_formatting import styled_table, formatters, number
from historical_adapter import combine_sources
import test_bodegas_dashboard2027 as base_tests
import test_bodegas_history as history_tests


class PresentationTests(unittest.TestCase):
    def test_export_contains_only_selected_years_and_same_totals(self):
        tables=combine_sources(base_tests.DashboardTests().fixture(),history_tests.HistoryTests().history())
        data=analyze(tables,[2027],[1],'E-1')
        html=build_presentation(data,'2027 · Enero · E-1')
        payload=json.loads(re.search(r'<script id="presentation-data" type="application/json">(.*?)</script>',html,re.S).group(1))
        self.assertEqual(payload['summary']['income'],100)
        self.assertEqual(payload['summary']['costs'],0)
        self.assertEqual({r['Mes'][:7] for r in payload['monthly']},{'2027-01'})
        self.assertTrue(all(r['Bodega']=='E-1' for r in payload['tables']['Cargos']))
        self.assertNotIn('<script src=',html)
        self.assertEqual(payload['years'],[2027])
        self.assertEqual(payload['months'],[1])
        self.assertTrue(all(row['Bodega']=='E-1' for row in payload['canon']['monthly']))
        self.assertIn('Contenido y resumen ejecutivo',html)
        self.assertIn('Analizador de canon',html)
        self.assertEqual(html.count('data-title='),10)

    def test_json_escape_preserves_source_text_without_script_injection(self):
        data=analyze(base_tests.DashboardTests().fixture(),[2027])
        data['selected']['Cargos'].loc[0,'Arrendatario']='</script><script>alert(1)</script> & Cliente'
        html=build_presentation(data,'<scope>')
        payload=json.loads(re.search(r'<script id="presentation-data" type="application/json">(.*?)</script>',html,re.S).group(1))
        self.assertEqual(payload['tables']['Cargos'][0]['Arrendatario'],'</script><script>alert(1)</script> & Cliente')
        self.assertNotIn('</script><script>alert(1)</script>',html)

    def test_multi_year_filter_is_additive_and_does_not_include_unselected_years(self):
        tables=combine_sources(base_tests.DashboardTests().fixture(),history_tests.HistoryTests().history())
        full=analyze(tables,[2026,2027])
        self.assertEqual(full['income'],320)
        one=analyze(tables,[2027])
        self.assertEqual(one['income'],200)
        self.assertEqual(set(one['monthly']['Mes'].dt.year),{2027})

    def test_visual_formats_keep_original_numeric_precision(self):
        frame=pd.DataFrame({'Monto':[89308220.58,-1234.4], 'Peso':[23.65,12.25], 'Año':[2026,2027]})
        self.assertEqual(number(89308220.58),'89.308.221')
        mapping=formatters(frame)
        self.assertEqual(mapping['Monto'](frame.iloc[0]['Monto']),'89.308.221')
        self.assertEqual(mapping['Peso'](23.65),'24%')
        self.assertEqual(mapping['Año'](2027),'2027')
        self.assertIs(styled_table(frame).data,frame)
        self.assertEqual(frame.iloc[0]['Monto'],89308220.58)


if __name__=='__main__': unittest.main()
