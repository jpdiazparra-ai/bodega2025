# Bodegas Balmaceda

Una única aplicación web para el análisis financiero, la inversión y los consumos energéticos del activo. La interfaz vigente usa el diseño blanco y grafito aprobado, con color reservado para datos y alertas.

## Ejecutar

```sh
python3 -m pip install -r requirements.txt
python3 bodegas2025.py
```

Abrir http://localhost:8502. En un servidor, configurar `PORT` o ejecutar `python3 bodegas2025.py --host 0.0.0.0 --port 8502`. La aplicación ya no se inicia con Streamlit. Render usa el comando de `render.yaml`; los servicios configurados manualmente deben usar ese mismo comando.

## Información y controles

- **Overview:** composición de ingresos, gastos y resultado sin KPI duplicados, caja efectiva, próximos vencimientos y prioridades.
- **Panorama:** medianas mensuales, déficit, mapa de resultado/margen/cobertura y dispersión por ejercicio.
- **Cobranza:** deuda exigible separada del presupuesto futuro y detalle mensual para cada arrendatario, sin descarga en ese detalle.
- **Gastos, simulación, canon y directorio:** filtros financieros comunes, escenarios identificados, CLP/m² y UF/m², y preguntas con respuestas calculadas para la selección.
- **Inversión · Capex:** fuente original, clasificación Costo/Gasto, evolución, categorías y movimientos con búsqueda.
- **Energía:** libro original, parámetros, boleta CGE, remarcadores, horarios, criterios y liquidación. El PDF se genera con los meses y la bodega seleccionados.

Los filtros de Capex y Energía son independientes de los financieros. Los saldos son la fotografía publicada: no se vuelven a descontar abonos ni se reconstruye un cierre histórico. El flujo registrado no se interpreta como saldo bancario ni los ratios de base como NOI, DSCR o recuperación de la inversión.

## Fuentes y actualización

La fuente financiera está definida en `consolidated_sources.py`, Capex en `capex_source.py`, Energía en `energy_source.py` y la UF oficial del SII en `app/uf.py`. No se incorporan otros documentos financieros a Dashboard.

La aplicación consulta las fuentes al iniciar la primera vista y mantiene una caché de cinco minutos. **Actualizar fuentes** vuelve a leer las tres fuentes originales solicitando revalidación de caché; la UF se consulta diariamente. El resultado distingue datos nuevos, consulta sin cambios y fallo de lectura para cada fuente, con fecha y hora. La comparación usa el contenido de las tablas, no la fecha o los bytes del archivo Excel. La pantalla incorpora inmediatamente la respuesta y mantiene el mes, la bodega y el arrendatario seleccionados en el detalle mensual. Cuando una fuente falla se conserva la consulta local disponible y se informa en pantalla. La carpeta `.cache/` está excluida de Git: no se publica una copia fija de datos financieros como si fuera una fuente actualizada.

Los componentes de cálculo y sus pruebas se conservan; las antiguas pantallas Streamlit se retiraron. Git mantiene el historial de cambios, sin servir versiones anteriores de la interfaz.

## Verificación

```sh
python3 -m unittest discover -v
```

`/healthz` comprueba que el servicio está activo. Los reportes eléctricos y la presentación interactiva usan las mismas fuentes y filtros del análisis.

## Corrección autorizada de Energía · ENE-2027

El 30-12-2026 el usuario confirmó la tabla adjunta como corrección de enero: E-1 529, E-2 114, E-3 324, E-4 188, E-5 351, E-6 258 y E-7 315 kWh (2.079 kWh en total). `app/energy_corrections.py` aplica estas lecturas únicamente sobre el payload de ENE-2027 y recalcula los cargos con las fórmulas verificadas del libro: reparto de energía por consumo, punta por consumo post-18, reactiva entre cargas inductivas, cargos fijos mitad uniforme y mitad por consumo, intereses a responsables con atraso e IVA del 19%. El archivo publicado descargado y su caché se conservan intactos.

La pantalla, los indicadores grupales, los cuadros de respaldo y el PDF comparten esta misma corrección y muestran su procedencia. Totales con IVA: E-1 $142.684; E-2 $47.714; E-3 $133.942; E-4 $90.513; E-5 $142.563; E-6 $169.018; E-7 $131.068. Se conserva la precisión completa y el total mensual de $857.503,29; las sumas de importes redondeados pueden diferir en $1.

La corrección se retira cuando la publicación incorpora las lecturas y los cargos correspondientes. Si la fuente cambia a lecturas distintas, o cambia la boleta, el horario o los responsables, se conservan sus datos nuevos y se indica que requiere revisión en lugar de sobrescribirlos. Los otros meses y el análisis financiero no se modifican.
