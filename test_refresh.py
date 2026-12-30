import json,tempfile,unittest
from datetime import datetime
from unittest.mock import patch,MagicMock
import pandas as pd
from app.data import DataStore,content_revision,read_url
from app.server import make_handler

class SourceRefreshTests(unittest.TestCase):
 def store(self,folder):
  now=datetime(2026,12,30,10)
  s=DataStore(folder,now=lambda:now);s.uf={'reference':{'value':40000}};s.meta['uf']={'captured':now.isoformat()}
  return s
 def test_content_changes_are_distinguished_from_new_downloads(self):
  with tempfile.TemporaryDirectory() as folder:
   s=self.store(folder);values={'financial':{'Cargos':pd.DataFrame({'Canon':[100]})},'capex':pd.DataFrame({'Monto':[10]}),'energy':{'ENE-2027':{'liquidacion':pd.DataFrame({'Total':[20]})}}}
   with patch.object(s,'_load',side_effect=lambda key:(values[key],b'first')),patch.object(s,'_years',return_value=[2027]),patch.object(s,'_payload',side_effect=lambda _:dict(sources=s.meta,warnings=s.warnings,cutoff='2026-12-30')):
    s.refresh();self.assertEqual(s.meta['financial']['status'],'updated')
   with patch.object(s,'_load',side_effect=lambda key:(values[key],b'different-compressed-file')),patch.object(s,'_years',return_value=[2027]),patch.object(s,'_payload',side_effect=lambda _:dict(sources=s.meta,warnings=s.warnings,cutoff='2026-12-30')):
    s.refresh();self.assertTrue(all(s.meta[k]['status']=='unchanged' for k in values))
    values['financial']={'Cargos':pd.DataFrame({'Canon':[105]})};s.refresh();self.assertEqual(s.meta['financial']['status'],'updated');self.assertEqual(s.meta['energy']['status'],'unchanged')
 def test_failed_refresh_retains_data_and_last_successful_capture(self):
  with tempfile.TemporaryDirectory() as folder:
   s=self.store(folder);s.tables={'previous':100};s.capex={'previous':10};s.energy={'previous':20};s.meta['financial']={'captured':'2026-12-29T10:00:00','revision':'old'}
   def load(k):
    if k=='financial':raise ValueError('Hay fechas inválidas en Cargos.')
    return ({'fresh':10},b'new')
   with patch.object(s,'_load',side_effect=load),patch.object(s,'_years',return_value=[2027]),patch.object(s,'_payload',side_effect=lambda _:dict(sources=s.meta,warnings=s.warnings,cutoff='2026-12-30')):s.refresh()
   self.assertEqual(s.tables,{'previous':100});self.assertEqual(s.meta['financial']['captured'],'2026-12-29T10:00:00');self.assertEqual(s.meta['financial']['status'],'failed');self.assertIn('fechas inválidas',s.warnings[0]['message'])
 def test_download_asks_google_to_revalidate_and_keeps_source_selection(self):
  response=MagicMock();response.__enter__.return_value.read.return_value=b'file'
  with patch('app.data.urlopen',return_value=response) as fetch:
   self.assertEqual(read_url('https://docs.google.com/spreadsheets/d/e/id/pub?output=xlsx&gid=123'),b'file')
  request=fetch.call_args.args[0];self.assertIn('output=xlsx',request.full_url);self.assertIn('gid=123',request.full_url);self.assertIn('_balmaceda_refresh=',request.full_url);self.assertIn('no-cache',request.get_header('Cache-control'))
 def test_refresh_api_returns_the_same_payload_for_immediate_render(self):
  payload={'warnings':[],'sources':{'financial':{'status':'unchanged'}},'charges':[{'Bodega':'E-1','Total':1137728}]};store=MagicMock();store.refresh.return_value=payload
  handler=object.__new__(make_handler(store));handler.path='/api/refresh';handler.headers={'Host':'localhost:8502','Origin':'http://localhost:8502'};handler.send=MagicMock();handler.do_POST();body=json.loads(handler.send.call_args.args[0]);self.assertEqual(body['data'],payload);self.assertEqual(body['sources'],payload['sources'])
 def test_revision_is_stable_for_equal_values_with_missing_entries(self):
  a={'Cargos':pd.DataFrame({'Canon':[100,None]})};b={'Cargos':pd.DataFrame({'Canon':[100.,None]})};self.assertEqual(content_revision(a),content_revision(b));b['Cargos'].loc[0,'Canon']=101;self.assertNotEqual(content_revision(a),content_revision(b))

if __name__=='__main__':unittest.main()
