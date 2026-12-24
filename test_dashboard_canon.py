import unittest
import pandas as pd
from dashboard_canon import canon_model,color,AREA_M2


class CanonTests(unittest.TestCase):
    def charges(self):
        return pd.DataFrame([
            {'Mes':pd.Timestamp('2026-01-01'),'Bodega':'E-1','Canon':100},
            {'Mes':pd.Timestamp('2026-01-01'),'Bodega':'E-1','Canon':50},
            {'Mes':pd.Timestamp('2026-02-01'),'Bodega':'E-1','Canon':300},
            {'Mes':pd.Timestamp('2026-03-01'),'Bodega':'E-1','Canon':0},
            {'Mes':pd.Timestamp('2026-01-01'),'Bodega':'E-2','Canon':72},
            {'Mes':pd.Timestamp('2027-01-01'),'Bodega':'E-1','Canon':120},
        ])

    def test_monthly_and_annual_totals_reconcile(self):
        data=canon_model(self.charges())
        self.assertEqual(data['monthly']['Canon'].sum(),642)
        self.assertEqual(data['annual']['Canon'].sum(),642)
        own=data['monthly'].loc[data['monthly']['Bodega'].eq('E-1') & data['monthly']['Mes'].eq(pd.Timestamp('2026-01-01'))]
        self.assertEqual(own.iloc[0]['Canon'],150)

    def test_unit_price_uses_monthly_aggregation_and_existing_area(self):
        data=canon_model(self.charges(),[2026],spaces=['E-1'])['unit'].iloc[0]
        self.assertEqual(data['Meses con canon'],2)
        self.assertEqual(data['Canon mensual promedio'],225)
        self.assertEqual(data['CLP/m² mensual'],225/120)
        self.assertEqual(data['CLP/m² diario'],225/120/30)

    def test_year_month_and_space_filters_are_respected(self):
        data=canon_model(self.charges(),[2026],[1],['E-2'])
        self.assertEqual(data['monthly']['Canon'].sum(),72)
        self.assertEqual(set(data['monthly']['Bodega']),{'E-2'})
        self.assertEqual(color('E-2'),'#5e5ce6')
        self.assertNotEqual(color('E-1'),color('E-2'))
        self.assertEqual(len({color(f'E-{n}') for n in [1,2,3,4,5,6,7,10]}),8)

    def test_unknown_area_is_not_fabricated(self):
        charges=self.charges().iloc[:1].copy()
        charges['Bodega']='E-8'
        self.assertTrue(canon_model(charges)['unit']['CLP/m² mensual'].isna().all())
        self.assertEqual(AREA_M2['E-7'],60)


if __name__=='__main__':unittest.main()
