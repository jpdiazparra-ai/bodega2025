# Bodegas Balmaceda

Una única aplicación web para el análisis financiero, la inversión y los consumos energéticos del activo. La interfaz vigente usa el diseño blanco y grafito aprobado, con color reservado para datos y alertas.

## Ejecutar

```sh
python3 -m pip install -r requirements.txt
python3 bodegas2025.py
```

Abrir http://localhost:8502. En un servidor, configurar `PORT` o ejecutar `python3 bodegas2025.py --host 0.0.0.0 --port 8502`. La aplicación ya no se inicia con Streamlit. Render usa el comando de `render.yaml`; los servicios configurados manualmente deben usar ese mismo comando.

## Información y controles

- **Overview:** puente de ingresos a resultado, caja efectiva, próximos vencimientos y prioridades.
- **Panorama:** medianas mensuales, déficit, mapa de resultado/margen/cobertura y dispersión por ejercicio.
- **Cobranza:** deuda exigible separada del presupuesto futuro y detalle mensual para cada arrendatario, sin descarga en ese detalle.
- **Gastos, simulación, canon y directorio:** filtros financieros comunes, escenarios identificados, CLP/m² y UF/m², y preguntas con respuestas calculadas para la selección.
- **Inversión · Capex:** fuente original, clasificación Costo/Gasto, evolución, categorías y movimientos con búsqueda.
- **Energía:** libro original, parámetros, boleta CGE, remarcadores, horarios, criterios y liquidación. El PDF se genera con los meses y la bodega seleccionados.

Los filtros de Capex y Energía son independientes de los financieros. Los saldos son la fotografía publicada: no se vuelven a descontar abonos ni se reconstruye un cierre histórico. El flujo registrado no se interpreta como saldo bancario ni los ratios de base como NOI, DSCR o recuperación de la inversión.

## Fuentes y actualización

La fuente financiera está definida en `consolidated_sources.py`, Capex en `capex_source.py`, Energía en `energy_source.py` y la UF oficial del SII en `app/uf.py`. No se incorporan otros documentos financieros a Dashboard.

La aplicación consulta las fuentes al iniciar la primera vista y mantiene una caché de cinco minutos. **Actualizar fuentes** vuelve a leer las tres fuentes originales; la UF se consulta diariamente. Cuando una fuente falla se conserva la consulta local disponible y se informa en pantalla. La carpeta `.cache/` está excluida de Git: no se publica una copia fija de datos financieros como si fuera una fuente actualizada.

Los componentes de cálculo y sus pruebas se conservan; las antiguas pantallas Streamlit se retiraron. Git mantiene el historial de cambios, sin servir versiones anteriores de la interfaz.

## Verificación

```sh
python3 -m unittest discover -v
```

`/healthz` comprueba que el servicio está activo. Los reportes eléctricos y la presentación interactiva usan las mismas fuentes y filtros del análisis.
