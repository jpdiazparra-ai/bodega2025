"""Colores estables compartidos por gráficos, tablas y estados mensuales."""
import colorsys
import re

SPACE_COLORS={'E-1':'#0071e3','E-2':'#5e5ce6','E-3':'#30a499','E-4':'#a16b44','E-5':'#9c63b4','E-6':'#477487','E-7':'#8e8e93','E-8':'#6e94b2','E-9':'#6a6cdf','E-10':'#9299a4'}


def space_color(space):
    if space in SPACE_COLORS:return SPACE_COLORS[space]
    digits=re.search(r'\d+',str(space))
    if not digits:return '#8b929d'
    rgb=colorsys.hls_to_rgb((int(digits.group())*137.508%360)/360,.44,.52)
    return '#' + ''.join(f'{round(channel*255):02x}' for channel in rgb)
