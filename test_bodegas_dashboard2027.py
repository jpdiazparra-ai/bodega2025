import unittest
from datetime import date
import pandas as pd
from bodegas_sources import COMPONENTS, BASE_COLUMNS
from bodegas_dashboard2027 import analyze, scenario, export_report


class DashboardTests(unittest.TestCase):
    def fixture(self):
        charges=pd.DataFrame([dict(Mes=pd.Timestamp(f'2027-{m:02}-01'),Vence=pd.Timestamp(f'2027-{m:02}-04'),Bodega='E-1',Arrendatario='<Cliente>',
            **dict.fromkeys(COMPONENTS,0), **{'Por cobrar':v,'A favor':0}) for m,v in [(1,50),(2,80)]])
        charges['Canon']=100
        expenses=pd.DataFrame([dict(ID=f'E{m}',Período=pd.Timestamp(f'2027-{m:02}-01'),Vencimiento=pd.Timestamp(f'2027-{m:02}-04'),Bodega='BCI',Categoría='Otro',**{'Monto CLP':v,'Saldo':v}) for m,v in [(1,150),(2,20)]])
        return {'Cargos':charges,'Egresos':expenses,'caja':pd.DataFrame(columns=BASE_COLUMNS)}

    def test_positive_annual_result_still_requires_reserve(self):
        data=analyze(self.fixture(),2027,[1,2],reference=date(2026,12,23))
        self.assertEqual(data['result'],30)
        self.assertEqual(data['reserve'],50)
        self.assertEqual(data['negative_months'],1)
        self.assertEqual(data['overdue_in'],0)
        self.assertEqual(data['overdue_out'],0)
        self.assertEqual(data['receivables'],130)
        self.assertEqual(data['breakeven'],.85)

    def test_published_balances_are_aged_without_treating_future_as_overdue(self):
        data=analyze(self.fixture(),2027,[1,2],reference=date(2027,1,5))
        self.assertEqual(data['overdue_in'],50)
        self.assertEqual(data['due_30_in'],80)
        self.assertEqual(data['overdue_out'],150)
        self.assertEqual(data['due_30_out'],20)

    def test_global_filters_apply_to_budget_costs_and_cash(self):
        data=analyze(self.fixture(),2027,[2],'E-1',date(2027,1,5))
        self.assertEqual(data['income'],100)
        self.assertEqual(data['costs'],0) # No inventar prorrateo de costos BCI.
        self.assertEqual(data['receivables'],80)
        self.assertEqual(len(data['monthly']),1)
        empty=analyze(self.fixture(),2027,[])
        self.assertEqual(empty['income'],0)
        self.assertEqual(empty['reserve'],0)

    def test_scenario_and_report_do_not_change_source(self):
        tables=self.fixture()
        data=analyze(tables,2027,[1,2])
        original=data['monthly'].copy(deep=True)
        model=scenario(data['monthly'],.9,0,40)
        self.assertEqual(model['Resultado modelado'].sum(),10)
        self.assertEqual(model['Caja modelada'].min(),-20)
        pd.testing.assert_frame_equal(original,data['monthly'])
        report=export_report(data,2027,'<Todos>')
        self.assertIn('&lt;Cliente&gt;',report)
        self.assertIn('&lt;Todos&gt;',report)
        self.assertNotIn('<Cliente>',report)


if __name__=='__main__':
    unittest.main()
