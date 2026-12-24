import unittest
from datetime import date
import pandas as pd
import test_bodegas_dashboard2027 as fixtures
from bodegas_dashboard2027 import analyze
from capex_source import parse_capex
from dashboard_overview import overview_model

class OverviewTests(unittest.TestCase):
    def capex(self):
        return parse_capex(pd.DataFrame({'Año':[2018,2027,2028],'Periodo':['Enero']*3,'Situación':['Inversión inicial','Mejora','Plan'],'CCCC':['Terreno','Obra','Futuro'],'Estado':['Costo','Gasto','Costo'],'Monto':['$1,000','$200','$9,000']}))

    def data(self,space=None):
        return analyze(fixtures.DashboardTests().fixture(),2027,[1,2],space,date(2027,2,15))

    def test_capex_uses_historical_stock_not_only_selected_years(self):
        model=overview_model(self.data(),self.capex())
        self.assertEqual(model['capex']['total'],1200)
        self.assertEqual(model['capex']['selected_total'],200)
        self.assertEqual(model['capex']['records'],2)
        self.assertEqual(model['capex']['cost'],1000)
        self.assertEqual(model['capex']['expense'],200)

    def test_published_amounts_and_periods_parse_without_residual_columns(self):
        frame=self.capex()
        self.assertEqual(frame['Monto'].tolist(),[1000,200,9000])
        self.assertEqual(frame['Mes_num'].tolist(),[1,1,1])
        self.assertEqual(frame['Estado_norm'].tolist(),['COSTO','GASTO','COSTO'])

    def test_cash_is_not_reduced_again_by_capex(self):
        data=self.data();data['receipts']=500;data['payments']=300
        model=overview_model(data,self.capex())
        self.assertEqual(model['cash_net'],200)
        self.assertAlmostEqual(model['cash_capex'],200/1200)
        self.assertEqual(model['result'],30)
        self.assertAlmostEqual(model['coverage'],200/170)
        self.assertAlmostEqual(model['margin'],30/200)

    def test_no_capex_allocation_is_invented_for_a_single_space(self):
        model=overview_model(self.data('E-1'),self.capex(),'E-1')
        self.assertEqual(model['capex']['total'],1200)
        self.assertIsNone(model['cash_capex'])
        self.assertIsNone(model['coverage'])

    def test_missing_denominators_are_not_presented_as_zero_ratios(self):
        data=self.data();data['income']=0;data['costs']=0;data['payments']=0
        model=overview_model(data)
        for name in ['cash_capex','margin','coverage','cash_coverage','delinquency']:self.assertIsNone(model[name])
        self.assertFalse(model['capex']['available'])

    def test_capex_and_financial_inputs_are_unchanged(self):
        data=self.data();monthly=data['monthly'].copy(deep=True);capex=self.capex();original=capex.copy(deep=True)
        overview_model(data,capex)
        pd.testing.assert_frame_equal(capex,original)
        pd.testing.assert_frame_equal(data['monthly'],monthly)

if __name__=='__main__':unittest.main()
