import unittest
import pandas as pd
from historical_adapter import combine_sources, normalize_history
from bodegas_dashboard2027 import analyze, scenario
import test_bodegas_dashboard2027 as dashboard_tests


class HistoryTests(unittest.TestCase):
    def history(self):
        rows=[]
        for cc,sit,amount,category,obs in [('INGRESO','PAGADO',100,'Arriendo','Canon mensual'),('INGRESO','NO PAGADO',20,'Gasto Común','GC'),('INGRESO','ABONO',5,'Abono__','Abono'),('EGRESO','PAGADO',-30,'Honorarios','Sueldo'),('EGRESO','NO PAGADO',-20,'Gvs','Impuesto')]:
            rows.append(dict(Fecha='04-01-2026',Año=2026,Mes='1-enero',Esp='1',Responsable='Cliente',Monto=amount,CC=cc,Sit=sit,CC1=category,Obs=obs))
        return pd.DataFrame(rows)

    def test_history_reconciles_charges_cash_and_unallocated_abonos(self):
        tables=combine_sources(dashboard_tests.DashboardTests().fixture(),self.history())
        data=analyze(tables,2026)
        self.assertEqual(data['income'],120)
        self.assertEqual(data['costs'],50)
        self.assertEqual(data['receipts'],105)
        self.assertEqual(data['payments'],30)
        self.assertEqual(data['receivables'],20) # bruto, abono no se inventa aplicado
        self.assertEqual(data['payables'],20)
        self.assertEqual(set(data['by_space']['Bodega']),{'E-1'})

    def test_all_years_equals_sum_of_individual_years(self):
        tables=combine_sources(dashboard_tests.DashboardTests().fixture(),self.history())
        all_data=analyze(tables,None)
        for key in ['income','costs','receipts','payments','receivables','payables']:
            self.assertEqual(all_data[key],analyze(tables,2026)[key]+analyze(tables,2027)[key])
        self.assertEqual(len(all_data['monthly']),24)
        self.assertEqual(analyze(tables,None,[1])['income'],220)

    def test_new_source_owns_2027_and_history_does_not_duplicate_it(self):
        old=self.history()
        duplicate=old.copy()
        duplicate['Año']=2027
        duplicate['Fecha']='04-01-2027'
        tables=combine_sources(dashboard_tests.DashboardTests().fixture(),pd.concat([old,duplicate]))
        self.assertEqual(analyze(tables,2027)['income'],200)

    def test_sensitivity_preserves_historical_amounts(self):
        data=analyze(combine_sources(dashboard_tests.DashboardTests().fixture(),self.history()),None)
        model=scenario(data['monthly'],.5,.1)
        previous=model['Origen'].eq('Histórico')
        self.assertEqual(model.loc[previous,'Cobro modelado'].sum(),120)
        self.assertEqual(model.loc[previous,'Gasto modelado'].sum(),50)
        self.assertEqual(model.loc[~previous,'Cobro modelado'].sum(),100)


if __name__=='__main__': unittest.main()
