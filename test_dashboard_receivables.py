import unittest
from datetime import date
import pandas as pd
import test_bodegas_dashboard2027 as fixtures
from bodegas_dashboard2027 import receivable_view,debtor_summary

class ReceivableTests(unittest.TestCase):
    def test_future_budget_is_separate_by_default(self):
        charges=fixtures.DashboardTests().fixture()['Cargos']
        view=receivable_view(charges,date(2027,1,5))
        self.assertEqual(view['Por cobrar'].sum(),50)
        summary=debtor_summary(view,date(2027,1,5))
        self.assertEqual(summary.iloc[0]['Saldo pendiente'],50)
        self.assertEqual(summary.iloc[0]['Vencido'],50)
        self.assertEqual(receivable_view(charges,date(2027,1,5),True)['Por cobrar'].sum(),130)

    def test_due_today_is_pending_but_not_overdue(self):
        charges=fixtures.DashboardTests().fixture()['Cargos']
        summary=debtor_summary(receivable_view(charges,date(2027,1,4)),date(2027,1,4))
        self.assertEqual(summary.iloc[0]['Saldo pendiente'],50)
        self.assertEqual(summary.iloc[0]['Vencido'],0)

    def test_published_balance_is_not_discounted_or_redistributed(self):
        charges=fixtures.DashboardTests().fixture()['Cargos']
        charges['Aplicado']=999999
        original=charges.copy(deep=True)
        view=receivable_view(charges,date(2027,1,5))
        self.assertEqual(debtor_summary(view,date(2027,1,5))['Saldo pendiente'].sum(),50)
        pd.testing.assert_frame_equal(charges,original)

    def test_zero_balances_remain_optional(self):
        charges=fixtures.DashboardTests().fixture()['Cargos'];charges['Por cobrar']=0
        view=receivable_view(charges,date(2027,3,1))
        self.assertTrue(debtor_summary(view,date(2027,3,1)).empty)
        self.assertEqual(len(debtor_summary(view,date(2027,3,1),True)),1)

if __name__=='__main__':unittest.main()
