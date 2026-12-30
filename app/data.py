"""Fuentes vigentes, caché local y una sola base para interfaz y reportes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,date,time
from io import BytesIO
from pathlib import Path
from threading import RLock
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo
import json,os,time as clock,hashlib
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
import pandas as pd
from consolidated_sources import SOURCE_URL,parse_consolidated,monthly_summary
from bodegas_sources import workbook_url
from capex_source import CAPEX_SOURCE_URL,parse_capex
from energy_source import ENERGY_SOURCE_URL,parse_energy
from dashboard_canon import AREA_M2
from bodegas_dashboard2027 import analyze
from dashboard_questions import board_model,board_export_rows
from rental_spaces import RENTAL_SPACES
from .uf import load_uf
from .energy_corrections import apply_energy_correction
TZ=ZoneInfo('America/Santiago')
LABELS={'financial':'Documento consolidado','capex':'Inversión · Capex','energy':'Consumos energéticos','uf':'UF oficial SII'}

class DataUnavailable(RuntimeError):pass

def records(frame):
    out=frame.copy()
    for c in out.columns:
        if out[c].dtype==object:out[c]=out[c].map(lambda v:v.strftime('%H:%M') if isinstance(v,time) else v)
    return json.loads(out.to_json(orient='records',date_format='iso',force_ascii=False))

def content_revision(value):
    def encode(item):
        if isinstance(item,pd.DataFrame):return records(item)
        if isinstance(item,dict):return {key:encode(v) for key,v in item.items()}
        if isinstance(item,list):return [encode(v) for v in item]
        return item
    serialized=json.dumps(encode(value),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(serialized.encode()).hexdigest()[:16]

def read_url(url):
    parts=urlsplit(url)
    if parts.hostname=='docs.google.com':
        query=dict(parse_qsl(parts.query));query['_balmaceda_refresh']=str(clock.time_ns());url=urlunsplit(parts._replace(query=urlencode(query)))
    with urlopen(Request(url,headers={'User-Agent':'Balmaceda/1.0','Cache-Control':'no-cache, no-store, max-age=0','Pragma':'no-cache'}),timeout=40) as response:return response.read()

class DataStore:
    def __init__(self,cache_dir=None,ttl=300,fetch=read_url,now=None,uf_loader=load_uf):
        self.cache_dir=Path(cache_dir or os.environ.get('BALMACEDA_CACHE_DIR','.cache/balmaceda'))
        self.cache_dir.mkdir(parents=True,exist_ok=True)
        self.ttl=ttl;self.fetch=fetch;self.now=now or (lambda:datetime.now(TZ));self.uf_loader=uf_loader
        self.lock=RLock();self.tables=None;self.capex=None;self.energy=None;self.uf=None;self.meta={};self.warnings=[];self.payload=None;self.last_refresh=0
        self._restore()
    def _restore(self):
        try:self.meta=json.loads((self.cache_dir/'sources.json').read_text())
        except (OSError,ValueError):self.meta={}
        for key,name,parser in [('financial','financial.xlsx',lambda raw:parse_consolidated(BytesIO(raw))),('capex','capex.csv',lambda raw:parse_capex(pd.read_csv(BytesIO(raw)))),('energy','energy.xlsx',parse_energy)]:
            # Una caché de otro documento nunca representa la fuente vigente.
            if key=='financial' and self.meta.get(key,{}).get('source_url')!=SOURCE_URL:continue
            try:
                raw=(self.cache_dir/name).read_bytes();value=parser(raw)
                if key=='financial':self.tables=value
                else:setattr(self,key,value)
            except (OSError,ValueError,KeyError):pass
        try:self.uf=json.loads((self.cache_dir/'uf.json').read_text())
        except (OSError,ValueError):pass
    def _save(self,name,raw):
        temp=self.cache_dir/(name+'.tmp');temp.write_bytes(raw);temp.replace(self.cache_dir/name)
    def _load(self,key):
        url={'financial':workbook_url(SOURCE_URL),'capex':CAPEX_SOURCE_URL,'energy':ENERGY_SOURCE_URL}[key]
        raw=self.fetch(url)
        value=parse_consolidated(BytesIO(raw)) if key=='financial' else parse_capex(pd.read_csv(BytesIO(raw))) if key=='capex' else parse_energy(raw)
        return value,raw
    def get(self):
        with self.lock:
            if self.payload is None or clock.monotonic()-self.last_refresh>=self.ttl or self.payload['cutoff']!=self.now().date().isoformat():return self.refresh()
            return self.payload
    def refresh(self):
        with self.lock:
            self.warnings=[];captured=self.now().isoformat();names={'financial':'financial.xlsx','capex':'capex.csv','energy':'energy.xlsx'}
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures={key:executor.submit(self._load,key) for key in names}
                for key,future in futures.items():
                    try:
                        value,raw=future.result()
                        previous=self.tables if key=='financial' else getattr(self,key)
                        revision=content_revision(value);changed=previous is None or content_revision(previous)!=revision
                        if key=='financial':self.tables=value
                        else:setattr(self,key,value)
                        self._save(names[key],raw);self.meta[key]={'captured':captured,'checked':captured,'stale':False,'revision':revision,'status':'updated' if changed else 'unchanged'}
                        if key=='financial':self.meta[key]['source_url']=SOURCE_URL
                    except Exception as error:
                        reason=str(error) if isinstance(error,ValueError) else 'No se pudo completar la descarga.'
                        self.warnings.append({'source':key,'message':LABELS[key]+': se conserva la última consulta disponible. '+reason})
                        self.meta.setdefault(key,{}).update({'stale':True,'checked':captured,'status':'failed'})
            if self.tables is None:raise DataUnavailable('No se pudo consultar el documento consolidado y no hay una copia local disponible.')
            years=self._years()
            last_uf=self.meta.get('uf',{}).get('captured','')
            if self.uf is None or last_uf[:10]!=captured[:10]:
                try:
                    value=self.uf_loader(years,self.now().date())
                    if not value['reference']['value']:raise ValueError('Sin UF de referencia')
                    self.uf=value;self.meta['uf']={'captured':captured,'stale':False};self._save('uf.json',json.dumps(value,ensure_ascii=False).encode())
                    for error in value.get('errors',[]):self.warnings.append({'source':'uf','message':error+'. Se muestran guiones donde no hay UF suficiente.'})
                except Exception:
                    self.warnings.append({'source':'uf','message':'UF oficial: no se pudo actualizar. La fecha de la referencia disponible permanece visible.'});self.meta.setdefault('uf',{})['stale']=True
            self._save('sources.json',json.dumps(self.meta,ensure_ascii=False).encode())
            self.payload=self._payload(years);self.last_refresh=clock.monotonic();return self.payload
    def _years(self):
        return sorted(set(self.tables['Cargos']['Mes'].dt.year)|set(self.tables['Egresos']['Período'].dt.year)|set(pd.to_datetime(self.tables['caja']['Fecha']).dt.year))
    def _payload(self,years):
        monthly={space or 'Todos':records(pd.concat([monthly_summary(self.tables,year,space) for year in years],ignore_index=True)) for space in [None,*RENTAL_SPACES]}
        capex=self.capex
        capex_data={'source':CAPEX_SOURCE_URL,'captured':self.meta.get('capex',{}).get('captured','')[:10],'records':records(capex) if capex is not None else []}
        energy_data={'source':ENERGY_SOURCE_URL,'captured':self.meta.get('energy',{}).get('captured','')[:10],'sheets':{},'sheet_order':list(self.energy or {})}
        for month,sections in (self.energy or {}).items():energy_data['sheets'][month]={key:{'columns':list(frame.columns),'rows':records(frame)} for key,frame in sections.items()}
        energy_data=apply_energy_correction(energy_data)
        captured=self.meta.get('financial',{}).get('captured','')
        uf=self.uf or {'monthly':{},'reference':{'date':None,'value':None,'source':f'https://www.sii.cl/valores_y_fechas/uf/uf{self.now().year}.htm'},'sources':[]}
        payload={'years':years,'monthly':monthly,'charges':records(self.tables['Cargos']),'expenses':records(self.tables['Egresos']),'cash':records(self.tables['caja']),'source':SOURCE_URL,'snapshot':captured[:10],'cutoff':self.now().date().isoformat(),'areas':AREA_M2,'capex':capex_data,'energy':energy_data,'uf':uf,'sources':self.meta,'warnings':self.warnings,'questions':self.questions(years,list(range(1,13)),None)}
        return payload
    def questions(self,years,months,space):
        data=analyze(self.tables,years,months,space,reference=self.now().date())
        return board_export_rows(board_model(data,self.tables,space))
