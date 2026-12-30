import unittest
from unittest.mock import patch
import pandas as pd
from consolidated_sources import parse_consolidated,monthly_summary,SOURCE_URL
from bodegas_sources import COMPONENTS
from bodegas_dashboard2027 import analyze
from bodegas_interactive import build_presentation


class ConsolidatedTests(unittest.TestCase):
    def workbook(self, assigned_header=False):
        def raw(columns,rows):
            return pd.DataFrame([[None]*len(columns),columns,*rows])
        date=pd.Timestamp('2024-01-04');future=pd.Timestamp('2027-01-04')
        charges=['Mes','Bodega','Arrendatario','Vence',*COMPONENTS,'Por cobrar','A favor']
        self.sheets={
            'Cargos':raw(charges,[[date,'E-1','Cliente',date,20,0,0,0,0,2,3],[future,'E-1','Cliente',future,100,0,0,0,0,100,0]]),
            'Ingresos':raw(['Fecha','Bodega','Arrendatario','Abono CLP','Ref. transferencia','Fecha'],[[date,'E-1','Cliente',-10,'R1',pd.Timestamp('1999-01-01')],[future,'E-1','Cliente',0,'R2',None],[None]*6]),
            'Egresos':raw(['ID','Período','Vencimiento','Bodega','Responsable / concepto','Categoría','Monto CLP','Saldo'],[['E1',date,date,'E-1','Reverso','Otro',-20,0],['E2',future,future,'E-1','Plan','Otro',80,80]]),
            'Pagos':raw(['ID movimiento','Fecha','ID origen','Pago CLP','Ref. transferencia','Responsable','Bodega'],[['P1',date,'E1',-20,'RP1','Reverso','E-1'],['P2',future,'E2',0,'RP2','Plan','E-1']]),
            'Resumen':raw(['Bodega','Arrendatario','Sin pagar inicial','Abonos asignados' if assigned_header else 'Abonos','Aplicado','Pendiente','A favor'],[['E-1','Cliente',60,61,58,2,3]])}
        class Book:
            sheet_names=list(self.sheets)
            def __enter__(self):return self
            def __exit__(self,*args):pass
        with patch('consolidated_sources.pd.ExcelFile',return_value=Book()),patch('consolidated_sources.pd.read_excel',side_effect=lambda book,name,**kw:self.sheets[name].copy()):
            return parse_consolidated('mock.xlsx')

    def test_all_years_and_duplicate_date_headers_are_preserved(self):
        tables=self.workbook()
        self.assertEqual(set(tables['Cargos']['Mes'].dt.year),{2024,2027})
        self.assertEqual(len(tables['Ingresos']),2)
        self.assertEqual(tables['caja'].iloc[0]['Fecha'].year,2024)
        self.assertTrue(tables['_consolidated'])

    def test_assigned_abonos_header_keeps_published_balances(self):
        tables=self.workbook(assigned_header=True)
        self.assertEqual(tables['Conciliación'].iloc[0]['Abonos'],61)
        self.assertEqual(analyze(tables,2024)['receivables'],2)

    def test_negative_reversals_keep_signed_effect(self):
        summary=monthly_summary(self.workbook(),2024)
        self.assertEqual(summary['Cobros reales'].sum(),-10)
        self.assertEqual(summary['Pagos reales'].sum(),-20)
        self.assertEqual(summary['Flujo real'].sum(),10)
        self.assertEqual(summary['Gasto previsto'].sum(),-20)

    def test_published_reconciled_balance_is_not_discounted_again(self):
        data=analyze(self.workbook(),2024)
        self.assertEqual(data['receivables'],2)
        self.assertEqual(data['selected']['Cargos']['A favor'].sum(),3)
        self.assertEqual(data['reconciliation']['Aplicado'].sum(),58)
        self.assertEqual(analyze(self.workbook(),2027)['receivables'],100)

    def test_presentation_has_one_source_and_published_reconciliation(self):
        data=analyze(self.workbook(),None)
        html=build_presentation(data,'2024, 2027')
        self.assertIn(SOURCE_URL,html)
        self.assertIn('href="'+SOURCE_URL+'"',html)
        self.assertNotIn('2PACX-1vRUlp_',html)
        self.assertNotIn('2PACX-1vSuoX_',html)
        self.assertNotIn('2PACX-1vSZ6',html)
        self.assertIn('Conciliación histórica',html)
        self.assertTrue(data['consolidated'])


if __name__=='__main__':unittest.main()
