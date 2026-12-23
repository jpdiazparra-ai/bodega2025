import unittest
import pandas as pd
from monthly_statement import build_statement,statement_html,statement_pdf,email_text
from bodegas_formatting import styled_table,formatters


class MonthlyStatementTests(unittest.TestCase):
    def charges(self):
        rows=[]
        for month,tenant,amount,pending,applied,credit in [('2026-11-01','Cliente A',20,20,0,0),('2026-11-01','Cliente B',300,300,0,0),('2026-12-01','Cliente A',120,70,50,10),('2026-12-01','Cliente B',900,900,0,0)]:
            rows.append({'Mes':pd.Timestamp(month),'Vence':pd.Timestamp(month)+pd.Timedelta(days=3),'Bodega':'E-1','Arrendatario':tenant,'Canon':amount-20 if amount>20 else amount,'Electricidad':20 if amount>20 else 0,'Gasto común':0,'Seguridad':0,'Otros':0,'Deuda inicial':0,'Total':amount,'Aplicado':applied,'Por cobrar':pending,'A favor':credit})
        return pd.DataFrame(rows)

    def test_one_tenant_one_month_and_no_double_discount(self):
        s=build_statement(self.charges(),'2026-12-15','E-1','Cliente A')
        self.assertEqual(s['total'],120)
        self.assertEqual(s['applied'],50)
        self.assertEqual(s['pending'],70)
        self.assertEqual(s['credit'],10)
        self.assertEqual(s['amount_due'],70)
        self.assertEqual(s['previous_total'],20)
        self.assertNotIn('Cliente B',statement_html(s))
        self.assertNotIn('Cliente B',email_text(s))

    def test_previous_balances_require_explicit_inclusion(self):
        s=build_statement(self.charges(),'2026-12-01','E-1','Cliente A',True)
        self.assertEqual(s['amount_due'],90)
        source=self.charges()
        source.loc[source['Mes'].eq(pd.Timestamp('2026-12-01')) & source['Arrendatario'].eq('Cliente A'),'Deuda inicial']=20
        with self.assertRaises(ValueError):build_statement(source,'2026-12-01','E-1','Cliente A',True)

    def test_pdf_and_html_are_complete_and_escape_names(self):
        source=self.charges()
        source.loc[source['Arrendatario'].eq('Cliente A'),'Arrendatario']='<Cliente & A>'
        s=build_statement(source,'2026-12-01','E-1','<Cliente & A>')
        html=statement_html(s)
        self.assertIn('&lt;Cliente &amp; A&gt;',html)
        self.assertIn('<svg',html)
        self.assertTrue(statement_pdf(s).startswith(b'%PDF-'))
        self.assertIn('Electricidad',email_text(s))
        self.assertIn('Diciembre 2026',email_text(s))

    def test_missing_applied_is_not_presented_as_zero(self):
        source=self.charges().drop(columns=['Aplicado'])
        self.assertIsNone(build_statement(source,'2026-12-01','E-1','Cliente A')['applied'])

    def test_heatmaps_and_dates_preserve_numeric_data(self):
        frame=pd.DataFrame({'Mes':pd.to_datetime(['2027-01-01','2027-02-01']),'Vence':pd.to_datetime(['2027-01-04','2027-02-04']),'Bodega':['E-1','E-2'],'Saldo':[0.,1145653.25],'Resultado':[-20.,40.]})
        original=frame.copy(deep=True)
        fmt=formatters(frame)
        self.assertEqual(fmt['Mes'](frame.iloc[0]['Mes']),'ene 2027')
        self.assertEqual(fmt['Vence'](frame.iloc[0]['Vence']),'04-01-2027')
        self.assertEqual(fmt['Saldo'](1145653.25),'1.145.653')
        style=styled_table(frame)._compute()
        self.assertNotEqual(dict(style.ctx[(0,3)])['background-color'],dict(style.ctx[(1,3)])['background-color'])
        self.assertNotEqual(dict(style.ctx[(0,2)])['background-color'],dict(style.ctx[(1,2)])['background-color'])
        pd.testing.assert_frame_equal(frame,original)


if __name__=='__main__':unittest.main()
