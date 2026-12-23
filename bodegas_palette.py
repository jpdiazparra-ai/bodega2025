"""Colores estables compartidos por gráficos, tablas y estados mensuales."""
import colorsys
import re

SPACE_COLORS={'E-1':'#4e79a7','E-2':'#e39747','E-3':'#5b9d9a','E-4':'#a57aa5','E-5':'#a1a954','E-6':'#c87373','E-7':'#68758a','E-8':'#b07c43','E-9':'#638ab1','E-10':'#b35786'}


def space_color(space):
    if space in SPACE_COLORS:return SPACE_COLORS[space]
    digits=re.search(r'\d+',str(space))
    if not digits:return '#8b929d'
    rgb=colorsys.hls_to_rgb((int(digits.group())*137.508%360)/360,.44,.52)
    return '#' + ''.join(f'{round(channel*255):02x}' for channel in rgb)
