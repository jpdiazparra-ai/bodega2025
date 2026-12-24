"""UF oficial: promedio diario de meses completos y referencia vigente publicada."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.request import urlopen
import calendar,html,re

def annual_uf(year,fetch=None):
    url=f'https://www.sii.cl/valores_y_fechas/uf/uf{year}.htm'
    raw=(fetch or (lambda u:urlopen(u,timeout=25).read()))(url)
    text=raw.decode('latin1') if isinstance(raw,bytes) else raw
    table=re.search(r'<table\b[^>]*id=[\"\x27]table_export[\"\x27][^>]*>(.*?)</table>',text,re.S|re.I)
    if not table:raise ValueError('Tabla UF oficial no disponible.')
    daily={}
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',table[1],re.S|re.I):
        cells=[html.unescape(re.sub('<[^>]+>','',x)).strip() for x in re.findall(r'<t[hd]\b[^>]*>(.*?)</t[hd]>',row,re.S|re.I)]
        if len(cells)!=13 or not cells[0].isdigit():continue
        day=int(cells[0])
        for month,value in enumerate(cells[1:],1):
            if not value or day>calendar.monthrange(year,month)[1]:continue
            try:number=float(value.replace('.','').replace(',','.'))
            except ValueError:continue
            if number>0:daily[date(year,month,day).isoformat()]=number
    monthly={}
    for month in range(1,13):
        prefix=f'{year}-{month:02d}';values=[v for dt,v in daily.items() if dt.startswith(prefix)]
        if len(values)==calendar.monthrange(year,month)[1]:monthly[prefix]=sum(values)/len(values)
    return dict(monthly=monthly,daily=daily,source=url)

def load_uf(years,today=None):
    today=today or date.today();wanted=sorted({int(y) for y in years if int(y)<=today.year}|{today.year})
    results=[];errors=[]
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures={year:executor.submit(annual_uf,year) for year in wanted}
        for year,future in futures.items():
            try:results.append(future.result())
            except Exception:errors.append(f'UF {year} no disponible')
    monthly={k:v for r in results for k,v in r['monthly'].items()}
    daily={k:v for r in results for k,v in r['daily'].items() if k<=today.isoformat()}
    latest=max(daily) if daily else None
    return {'monthly':monthly,'reference':{'date':latest,'value':daily.get(latest),'source':f'https://www.sii.cl/valores_y_fechas/uf/uf{int(latest[:4]) if latest else today.year}.htm'},'sources':[r['source'] for r in results],'errors':errors,'method':'Promedio aritmético diario oficial de cada mes completo publicado.'}
