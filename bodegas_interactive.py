"""Presentación HTML autónoma: datos filtrados, gráficos y escenarios sin conexión."""
import json
from html import escape
from financial_source import SOURCE_URL
import pandas as pd
from pathlib import Path
from plotly.offline import get_plotlyjs


def build_presentation(data, scope, assumptions=None, view_options=None, director_questions=None, overview=None):
    def records(frame):
        return json.loads(frame.to_json(orient='records', date_format='iso', force_ascii=False))
    from dashboard_canon import canon_model
    from dashboard_concentration import concentration_model, concentration_figure
    from bodegas_palette import SPACE_COLORS
    from rental_spaces import RENTAL_SPACES
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from dashboard_overview import overview_model, overview_figure
    overview = overview if overview is not None else overview_model(data)
    options = view_options or {}
    monthly = data['monthly']
    charges = data['selected']['Cargos']
    years = sorted(monthly['Mes'].dt.year.unique().tolist())
    months = sorted(monthly['Mes'].dt.month.unique().tolist())
    spaces = [space for space in RENTAL_SPACES if space in set(charges['Bodega'])]
    selected_spaces = [space for space in options.get('d27_canon_spaces', spaces) if space in spaces]
    canon = canon_model(charges, years, months, selected_spaces)
    by_tenant = options.get('d27_concentration_mode') == 'Por arrendatario'
    tenant = options.get('d27_concentration_tenant') if by_tenant else None
    concentration = concentration_model(charges, by_tenant, None if tenant == 'Todos' else tenant)
    from dashboard_charts import aging_figure, cost_concentration_figure
    receivables=charges.copy()
    if not options.get('d27_include_future_receivables',False):
        receivables=receivables.loc[pd.to_datetime(receivables['Vence']).le(data['cutoff'])]
    age=pd.cut((data['cutoff']-pd.to_datetime(receivables['Vence'])).dt.days,[-float('inf'),0,30,60,90,float('inf')],labels=['Por vencer','1–30 días','31–60 días','61–90 días','Más de 90 días'])
    aging=receivables.groupby(age,observed=False)['Por cobrar'].sum()
    report_charts={'aging':json.loads(aging_figure(aging).to_json()),'costs':json.loads(cost_concentration_figure(data['categories']).to_json())}
    report_charts['concentration']=json.loads(concentration_figure(concentration['matrix']).to_json())
    report_charts['overview']=json.loads(overview_figure(monthly).to_json())
    from app.report_charts import charts
    report_charts.update(charts(data))
    pack = {'overview':overview, 'scope': scope, 'cutoff': data['cutoff'].strftime('%d-%m-%Y'),
        'source_url':data.get('source_url',''), 'consolidated':data.get('consolidated',False),
        'reconciliation':records(data.get('reconciliation',pd.DataFrame())),
        'summary': {key:data[key] for key in ['income','costs','result','margin','breakeven','receivables','payables','overdue_in','overdue_out','due_30_in','due_30_out','negative_months','reserve','receipts','payments']},
        'monthly':records(monthly), 'spaces':records(concentration['totals'].rename(columns={'Ingreso base':'Ingreso previsto'})),
        'concentration':records(concentration['annual']),
        'canon':{key:records(canon[key]) for key in ['monthly','annual','unit']},
        'report_charts':report_charts, 'space_colors':SPACE_COLORS, 'view_options':options,
        'years':years, 'months':months,
        'generated':datetime.now(ZoneInfo('America/Santiago')).strftime('%d-%m-%Y %H:%M'),
        'categories':records(data['categories']), 'tables':{key:records(frame) for key,frame in data['selected'].items()},
        'assumptions':assumptions or {'collection':100,'costs':0,'opening':0}}
    pack['tables']['Directorio']=director_questions or []
    payload=json.dumps(pack,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    template=Path(__file__).with_name('bodegas_presentation.html').read_text()
    return template.replace('/*__PLOTLY__*/',get_plotlyjs()).replace('/*__DATA__*/',payload).replace('__SOURCE_URL__',escape(data.get('source_url') or SOURCE_URL,quote=True))
