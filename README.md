# UTEXA – Mantenimiento predictivo con big data (Ciencia de Datos II)

Primera entrega del proyecto final. Jasson Enrique Reyes Lemus (62021040).
Todos los datos son **simulados** (semilla 62021040); los supuestos están en la sección 5.2 del PDF.

## Estructura
- `src/01_simular_datos.py` – genera la capa raw: sensores cada 2 min (CSV.gz por mes), producción por turno (MES), bitácora de paros (CMMS) y catálogo de máquinas.
- `src/02_etl_pyspark.py` – ETL y limpieza con PySpark: bronze → silver (Parquet por mes) → gold máquina-turno + `reporte_calidad.json`.
- `src/03_eda.py` – EDA con pandas/matplotlib: figuras en `figs/` y `eda_resumen.json`.
- `src/04_documento.py` – arma el documento (DOCX/PDF) sobre la portada original.
- `data/raw/` – datos crudos simulados (con errores a propósito).
- `data/curated/` – capas silver y gold, reporte de calidad y descriptivos.

## Cómo ejecutar
```bash
pip install -r requirements.txt        # requiere Java 17+ para PySpark
python src/01_simular_datos.py data/raw
python src/02_etl_pyspark.py data/raw data/curated
python src/03_eda.py data/raw data/curated figs
```
En Google Colab funciona igual (`!pip install pyspark`).
