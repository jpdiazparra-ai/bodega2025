"""Canon del documento consolidado, con la configuración de superficies existente."""
from html import escape
import pandas as pd
from bodegas_formatting import styled_table
from rental_spaces import RENTAL_SPACES
from bodegas_palette import SPACE_COLORS as COLORS, space_color as color

AREA_M2={'E-1':120,'E-2':72,'E-3':72,'E-4':72,'E-5':180,'E-6':130,'E-7':60}


def canon_model(charges, years=None, months=None, spaces=None):
    frame=charges.copy()
    frame=frame.loc[frame['Bodega'].isin(RENTAL_SPACES)].copy()
    frame['Mes']=pd.to_datetime(frame['Mes']).dt.to_period('M').dt.to_timestamp()
    frame['Canon']=pd.to_numeric(frame['Canon'],errors='coerce')
    if years is not None:frame=frame.loc[frame['Mes'].dt.year.isin(years)]
    if months is not None:frame=frame.loc[frame['Mes'].dt.month.isin(months)]
    if spaces is not None:frame=frame.loc[frame['Bodega'].isin(spaces)]
    monthly=frame.groupby(['Mes','Bodega'],as_index=False)['Canon'].sum(min_count=1).sort_values(['Mes','Bodega'])
    monthly['Año']=monthly['Mes'].dt.year
    annual=monthly.groupby(['Año','Bodega'],as_index=False)['Canon'].sum(min_count=1)
    # El consolidado ya agrega por mes. Un mes con otros cargos y canon cero
    # no es un registro de canon para el promedio unitario.
    unit=monthly.loc[monthly['Canon'].notna() & monthly['Canon'].ne(0)].groupby(['Año','Bodega'],as_index=False).agg(
        **{'Canon mensual promedio':('Canon','mean'),'Meses con canon':('Mes','count')})
    unit['Superficie m²']=unit['Bodega'].map(AREA_M2)
    unit['CLP/m² mensual']=unit['Canon mensual promedio']/unit['Superficie m²']
    unit['CLP/m² diario']=unit['CLP/m² mensual']/30
    return {'monthly':monthly,'annual':annual,'unit':unit,'charges':frame}
