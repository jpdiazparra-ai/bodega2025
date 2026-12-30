"""Única aplicación web: datos de origen, interfaz vigente y reportes filtrados."""
from functools import lru_cache
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import argparse,json,os,re,threading
from plotly.offline import get_plotlyjs
from .data import DataStore,DataUnavailable
from .energy_report import build_energy_pdf
ROOT=Path(__file__).resolve().parent.parent
PDF_LOCK=threading.Lock()

@lru_cache(maxsize=1)
def plotly_asset():return get_plotlyjs().encode('utf-8')

def json_bytes(value):return json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8')

def make_handler(store,root=ROOT):
    class Handler(BaseHTTPRequestHandler):
        def send(self,body,status=200,content_type='text/html; charset=utf-8',headers=None):
            self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(body)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store')
            for k,v in (headers or {}).items():self.send_header(k,v)
            self.end_headers()
            if self.command!='HEAD':self.wfile.write(body)
        def error(self,message,status):self.send(json_bytes({'error':message}),status,'application/json; charset=utf-8')
        def do_HEAD(self):self.do_GET()
        def do_GET(self):
            url=urlsplit(self.path)
            if url.path=='/healthz':return self.send(b'{"status":"ok"}',content_type='application/json')
            if url.path=='/assets/plotly.min.js':return self.send(plotly_asset(),content_type='text/javascript; charset=utf-8')
            if url.path not in ['/','/index.html','/api/data','/api/questions','/energy-report.pdf','/presentation.html']:return self.error('Recurso no disponible.',404)
            try:
                payload=store.get();query=parse_qs(url.query)
                if url.path in ['/','/index.html']:
                    template=(root/'web/index.html').read_text();encoded=json_bytes(payload).decode().replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
                    return self.send(template.replace('__DATA__',encoded).encode())
                if url.path=='/api/data':return self.send(json_bytes(payload),content_type='application/json; charset=utf-8')
                if url.path=='/api/questions':
                    years,months,space=filters(query,payload)
                    with store.lock:rows=store.questions(years,months,space)
                    return self.send(json_bytes({'rows':rows}),content_type='application/json; charset=utf-8')
                if url.path=='/energy-report.pdf':
                    requested=query.get('months',[]);space=query.get('space',['Todas'])[0]
                    if not requested or len(requested)>len(payload['energy']['sheet_order']) or any(m not in payload['energy']['sheets'] for m in requested):raise ValueError('Selecciona meses válidos del archivo eléctrico.')
                    with PDF_LOCK:pdf=build_energy_pdf(payload['energy'],requested,space)
                    suffix=re.sub(r'[^A-Za-z0-9_-]','_',space)
                    return self.send(pdf,content_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="liquidacion_electrica_{suffix}.pdf"'})
                if url.path=='/presentation.html':
                    from bodegas_dashboard2027 import analyze
                    from bodegas_interactive import build_presentation
                    from dashboard_overview import overview_model
                    years,months,space=filters(query,payload)
                    with store.lock:
                        data=analyze(store.tables,years,months,space,reference=store.now().date());questions=store.questions(years,months,space);ov=overview_model(data,store.capex,space)
                        scope=', '.join(map(str,years))+' · '+str(len(months))+' meses · '+(space or 'Todos')
                        report=build_presentation(data,scope,director_questions=questions,overview=ov)
                    return self.send(report.encode(),headers={'Content-Disposition':'attachment; filename="balmaceda_presentacion_interactiva.html"'})
            except DataUnavailable as ex:
                if url.path in ['/','/index.html']:return self.send(('<!doctype html><html lang="es"><meta charset="utf-8"><title>Balmaceda</title><style>body{font:15px -apple-system,Arial;margin:8vw;max-width:700px;color:#1d1d1f}p{color:#86868b;line-height:1.7}button{padding:12px 18px;border:0;border-radius:8px;background:#1d1d1f;color:white}</style><h1>No se pudo consultar la fuente.</h1><p>El documento consolidado no respondió y esta instancia aún no tiene una consulta guardada. Intenta de nuevo en unos minutos.</p><button onclick="location.reload()">Reintentar</button></html>').encode(),503)
                return self.error(str(ex),503)
            except ValueError as ex:return self.error(str(ex),400)
            except Exception as ex:
                print('Error de aplicación:',type(ex).__name__,flush=True);return self.error('No se pudo completar la solicitud. Reintenta en unos minutos.',500)
        def do_POST(self):
            if urlsplit(self.path).path!='/api/refresh':return self.error('Recurso no disponible.',404)
            origin=self.headers.get('Origin')
            if origin and urlsplit(origin).netloc!=self.headers.get('Host'):return self.error('Origen no permitido.',403)
            try:
                data=store.refresh();return self.send(json_bytes({'ok':True,'warnings':data['warnings'],'sources':data['sources'],'data':data}),content_type='application/json; charset=utf-8')
            except DataUnavailable as ex:return self.error(str(ex),503)
    return Handler

def filters(query,payload):
    try:years=[int(x) for x in query.get('years',payload['years'])];months=[int(x) for x in query.get('months',range(1,13))]
    except (ValueError,TypeError):raise ValueError('El período no es válido.')
    space=query.get('space',['Todos'])[0]
    if not years or not months or any(x not in payload['years'] for x in years) or any(x not in range(1,13) for x in months):raise ValueError('Selecciona años y meses disponibles.')
    if space!='Todos' and space not in payload['areas']:raise ValueError('Selecciona una bodega disponible.')
    return sorted(set(years)),sorted(set(months)),None if space=='Todos' else space

def main():
    parser=argparse.ArgumentParser(description='Balmaceda · aplicación financiera');parser.add_argument('--host',default='0.0.0.0' if os.environ.get('PORT') else '127.0.0.1');parser.add_argument('--port',type=int,default=int(os.environ.get('PORT','8502')));args=parser.parse_args()
    store=DataStore(cache_dir=os.environ.get('BALMACEDA_CACHE_DIR',str(ROOT/'.cache/balmaceda')))
    server=ThreadingHTTPServer((args.host,args.port),make_handler(store));print(f'Balmaceda disponible en http://{args.host}:{args.port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
