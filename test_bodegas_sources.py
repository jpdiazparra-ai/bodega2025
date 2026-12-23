import unittest
import pandas as pd
from bodegas_sources import clp, merge_cash, cash_transactions, monthly_summary, COMPONENTS


class SourceTests(unittest.TestCase):
    def tables(self):
        date = pd.Timestamp('2027-01-04')
        return {
            'Cargos': pd.DataFrame([{'Mes': date.replace(day=1), 'Bodega': 'E-1',
                **dict.fromkeys(COMPONENTS, 0), 'Canon': 1000, 'Gasto común': 100,
                'Por cobrar': 700, 'A favor': 0}]),
            'Egresos': pd.DataFrame([{'ID': 'E1', 'Período': date.replace(day=1),
                'Bodega': 'E-1', 'Categoría': 'Aseo', 'Responsable / concepto': 'Proveedor',
                'Monto CLP': 800, 'Saldo': 600}]),
            'Ingresos': pd.DataFrame([{'Fecha': date, 'Bodega': 'E-1', 'Arrendatario': 'Cliente',
                'Abono CLP': 400, 'Ref. transferencia': 'R1'},
                {'Fecha': date, 'Bodega': 'E-2', 'Arrendatario': 'Otro',
                'Abono CLP': 0, 'Ref. transferencia': 'R2'}]),
            'Pagos': pd.DataFrame([{'Fecha': date, 'ID origen': 'E1', 'Bodega': 'E-1',
                'Responsable': 'Proveedor', 'Pago CLP': 200, 'Ref. transferencia': 'P1'}]),
        }

    def test_clp_preserves_xlsx_decimals_and_chilean_text(self):
        self.assertEqual(clp(1234.56), 1234.56)
        self.assertEqual(clp('$1.234,56'), 1234.56)
        self.assertEqual(clp('-'), 0)
        self.assertEqual(clp('(1.234)'), -1234)

    def test_partial_payments_do_not_turn_budget_into_cash(self):
        tables = self.tables()
        tables['caja'] = cash_transactions(tables)
        self.assertEqual(len(tables['caja']), 2)
        self.assertEqual(tables['caja']['Monto'].tolist(), [400, -200])
        summary = monthly_summary(tables, 2027).iloc[0]
        self.assertEqual(summary['Ingreso previsto'], 1100)
        self.assertEqual(summary['Resultado previsto'], 300)
        self.assertEqual(summary['Flujo real'], 200)
        self.assertEqual(summary['Por cobrar'], 700)
        self.assertEqual(summary['Por pagar'], 600)
        self.assertEqual(monthly_summary(tables, 2028)['Flujo real'].sum(), 0)
        self.assertEqual(monthly_summary(tables, 2027, 'E-2')['Ingreso previsto'].sum(), 0)

    def test_split_historical_receipts_require_reconciliation(self):
        cash = cash_transactions(self.tables())
        history = cash.iloc[[0]].copy()
        history['Monto'] = 300  # otro desglose del mismo mes/espacio
        merged, conflicts = merge_cash(history, cash)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts.iloc[0]['Monto'], 400)
        self.assertEqual(merged['Monto'].tolist(), [300, -200])
        pd.testing.assert_frame_equal(history, merged.iloc[:1].reset_index(drop=True))

    def test_distinct_spaces_and_months_can_extend_history(self):
        cash = cash_transactions(self.tables())
        history = cash.iloc[[0]].copy()
        history['Fecha'] = pd.Timestamp('2026-01-04')
        merged, conflicts = merge_cash(history, cash)
        self.assertTrue(conflicts.empty)
        self.assertEqual(len(merged), 3)


if __name__ == '__main__':
    unittest.main()
