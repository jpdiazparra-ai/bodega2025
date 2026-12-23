import unittest
import pandas as pd
from dashboard_concentration import concentration_model
from bodegas_sources import COMPONENTS


class ConcentrationTests(unittest.TestCase):
    def charges(self):
        rows=[]
        for year,space,tenant,amount in [(2026,'E-1','A',100),(2026,'E-1','B',200),(2027,'E-1','A',300),(2026,'E-2','A',400)]:
            rows.append({'Mes':pd.Timestamp(f'{year}-01-01'),'Bodega':space,'Arrendatario':tenant,**dict.fromkeys(COMPONENTS,0),'Canon':amount,'Por cobrar':amount})
        return pd.DataFrame(rows)

    def test_default_groups_physical_space_across_tenants_and_years(self):
        model=concentration_model(self.charges())
        self.assertEqual(len(model['totals']),2)
        own=model['totals'].set_index('Bodega').loc['E-1']
        self.assertEqual(own['Ingreso base'],600)
        self.assertEqual(own['Participación'],.6)
        self.assertEqual(model['matrix'].loc['E-1',2026],300)
        self.assertEqual(model['matrix'].loc['E-1',2027],300)

    def test_tenant_selection_preserves_dashboard_denominator(self):
        model=concentration_model(self.charges(),True,'A')
        self.assertEqual(set(model['totals']['Arrendatario']),{'A'})
        self.assertEqual(model['totals']['Ingreso base'].sum(),800)
        self.assertAlmostEqual(model['totals']['Participación'].sum(),.8)
        self.assertEqual(model['base'],1000)

    def test_accounting_codes_are_not_rental_spaces_and_keep_total_reference(self):
        frame=self.charges()
        extra=frame.iloc[:2].copy()
        extra['Bodega']=['A','E-10']
        extra['Canon']=[50,0]
        frame=pd.concat([frame,extra],ignore_index=True)
        original=frame.copy(deep=True)
        model=concentration_model(frame)
        self.assertEqual(set(model['totals']['Bodega']),{'E-1','E-2'})
        self.assertEqual(model['base'],1050)
        self.assertAlmostEqual(model['totals']['Participación'].sum(),1000/1050)
        pd.testing.assert_frame_equal(frame,original)

    def test_zero_income_does_not_create_infinite_shares(self):
        frame=self.charges();frame['Canon']=0
        model=concentration_model(frame)
        self.assertTrue(model['totals']['Participación'].eq(0).all())


if __name__=='__main__':unittest.main()
