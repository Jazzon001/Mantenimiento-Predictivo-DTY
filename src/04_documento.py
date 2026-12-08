"""04_documento.py - arma el documento de la primera entrega sobre la portada original (docx) y lo exporta a PDF."""
import json, sys, copy, re, subprocess
import docx, pandas as pd
from docx.shared import Pt, Cm, RGBColor, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

PORTADA, CUR, FIG, OUT = sys.argv[1:5]
Q = json.load(open(f"{CUR}/reporte_calidad.json")); R = json.load(open(f"{CUR}/eda_resumen.json"))
AZUL = RGBColor(0, 0, 0); GRIS = RGBColor(0x59, 0x59, 0x59)
d = docx.Document(PORTADA)
st = d.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(11)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
for name, size in [("Heading 1", 15), ("Heading 2", 12.5)]:
    h = d.styles[name]; h.font.name = "Calibri"; h.font.size = Pt(size); h.font.color.rgb = AZUL; h.font.bold = True
    h.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10); h.paragraph_format.space_after = Pt(4)
    h.paragraph_format.keep_with_next = True

# ---------- portada: solo se cambia la fecha de entrega -----------------------------
ps = d.paragraphs
for i, p in enumerate(ps):
    if p.text.strip().startswith("06-11-2026"):
        for r in p.runs[1:]: r.text = ""
        p.runs[0].text = "29-11-2026"
        g = ps[i + 1]                 # párrafo con una 'g' suelta (error de tipeo en el original)
        for r in g.runs: r.text = ""
        g.runs[0].add_break(WD_BREAK.PAGE) if g.runs else g.add_run().add_break(WD_BREAK.PAGE)
        break
else:
    raise SystemExit("no se encontró la fecha en la portada")

# ---------- utilidades ----------------------------------------------------------------
def par(texto="", bold_all=False, size=None, italic=False, align=None, after=6, color=None, indent=None):
    p = d.add_paragraph(); p.paragraph_format.space_after = Pt(after); p.paragraph_format.line_spacing = 1.12
    if align: p.alignment = align
    if indent is not None: p.paragraph_format.left_indent = Cm(indent)
    for k, seg in enumerate(re.split(r"\*\*", texto)):     # **negrita**
        if not seg: continue
        r = p.add_run(seg); r.bold = bold_all or (k % 2 == 1); r.italic = italic
        if size: r.font.size = Pt(size)
        if color: r.font.color.rgb = color
    return p
def vinetas(items, after=2):
    for it in items:
        p = par("", after=after); p.paragraph_format.left_indent = Cm(0.9); p.paragraph_format.first_line_indent = Cm(-0.45)
        p.add_run("•  ")
        for k, seg in enumerate(re.split(r"\*\*", it)):
            if seg: p.add_run(seg).bold = (k % 2 == 1)
    d.paragraphs[-1].paragraph_format.space_after = Pt(8)
def h1(t): d.add_heading(t, level=1)
def h2(t): d.add_heading(t, level=2)
def borde(cell, color="BFBFBF"):
    tcPr = cell._tc.get_or_add_tcPr(); b = OxmlElement("w:tcBorders")
    for e in ("top", "left", "bottom", "right"):
        x = OxmlElement(f"w:{e}"); x.set(qn("w:val"), "single"); x.set(qn("w:sz"), "4"); x.set(qn("w:color"), color); b.append(x)
    tcPr.append(b)
def sombra(cell, color):
    tcPr = cell._tc.get_or_add_tcPr(); s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:fill"), color); tcPr.append(s)
def tabla(filas, anchos, size=9, num_cols=()):
    t = d.add_table(rows=len(filas), cols=len(filas[0])); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    for i, fila in enumerate(filas):
        for j, val in enumerate(fila):
            c = t.cell(i, j); c.width = Cm(anchos[j]); borde(c)
            p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(1); p.paragraph_format.space_before = Pt(1)
            if j in num_cols and i > 0: p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r = p.add_run(str(val)); r.font.size = Pt(size)
            if i == 0: r.bold = True; r.font.color.rgb = RGBColor(255, 255, 255); sombra(c, "000000")
            elif i % 2 == 0: sombra(c, "F2F5F9")
    for j, w in enumerate(anchos): t.columns[j].width = Cm(w)
    tblPr = t._tbl.tblPr; lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    for row in t.rows:
        cs = OxmlElement("w:cantSplit"); row._tr.get_or_add_trPr().append(cs)
    # repetir encabezado
    trPr = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)
    d.add_paragraph().paragraph_format.space_after = Pt(2)
    return t
nfig = [0]; ntab = [0]
def figura(archivo, pie, ancho=15.5):
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(f"{FIG}/{archivo}", width=Cm(ancho)); nfig[0] += 1
    par(f"Figura {nfig[0]}. {pie}", italic=True, size=9, color=GRIS, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
def titulo_tabla(t):
    ntab[0] += 1; p = par(f"Tabla {ntab[0]}. {t}", italic=True, size=9, color=GRIS, after=3); p.paragraph_format.keep_with_next = True
def supuesto(t):
    p = par("", after=8, indent=0.4); r = p.add_run("Supuesto: "); r.bold = True; r.font.color.rgb = RGBColor(0xC0, 0x50, 0x10); r.font.size = Pt(10)
    r2 = p.add_run(t); r2.font.size = Pt(10); r2.italic = True
f = lambda x: f"{x:,.0f}"
pct = lambda x: f"{x:.1f}%"

# ======================= CONTENIDO ======================================================
t = par("Mantenimiento predictivo con big data en la línea de texturizado DTY de UTEXA", bold_all=True, size=17, color=AZUL, after=2)
par("Primera entrega del proyecto final · Ciencia de Datos II · Incisos 1 a 6 e identificación del tipo de algoritmo", size=10.5, color=GRIS, after=4)
par("Trabajo individual. Todos los datos de este documento son simulados con Python; las cifras y gráficos provienen de ejecutar el código que se entrega junto con este PDF.", size=9.5, italic=True, color=GRIS, after=10)

# 2 -------------------------------------------------------------------------------------
h1("2. Descripción del proyecto original")
par("El proyecto de Ciencia de Datos I fue un **dashboard interactivo en Power BI** para UTEXA, una planta textil (caso simulado) que opera **8 máquinas Barmag DTY** en dos naves, con **3 turnos diarios**. Las máquinas transforman hilo POY en hilo DTY (texturizado) mediante un proceso continuo de estiraje y texturizado.")
par("El dashboard consolidó seis meses de operación (enero a junio de 2026, 4,344 registros máquina-turno) en un modelo estrella con las tablas Produccion, Maquinas, Operadores, Costos_Mensuales y Calendario. Su propósito era reemplazar los reportes manuales por turno con una vista única de producción, material defectuoso, tiempo muerto y rentabilidad.")
par("Los tres hallazgos principales de ese proyecto fueron:")
vinetas(["La máquina **M-05** tenía una tasa de defecto de **5.8%**, frente a 3.1% del resto.",
         "El **turno 3 (nocturno)** acumulaba casi el doble de tiempo muerto (48.9 min por turno frente a 28.5 y 28.9 min).",
         "La producción de **fin de semana** era **12% menor** que entre semana (508 vs 577 kg por máquina-turno)."])
par("Ese dashboard es **descriptivo**: muestra lo que ya pasó. Este proyecto lo extiende con un componente **predictivo** y con un flujo de datos de mayor volumen (sensores de las máquinas), que es el enfoque de big data del curso.")

# 3 -------------------------------------------------------------------------------------
h1("3. Problema seleccionado")
par("Con el dashboard de CD1 el equipo de mantenimiento sabe **qué máquina falló**, pero se entera **después** de que el paro o el lote defectuoso ya ocurrieron. En el periodo analizado se registraron **{:,} paros correctivos** (fallas no planificadas), con una duración promedio de {:.0f} min en turno 1, {:.0f} min en turno 2 y **{:.0f} min en turno 3**. Además, el **{}** de los turnos de M-05 fueron seguidos por un evento crítico.".format(
    Q["paros_por_tipo"]["Correctivo"], R["dur_correctivo_turno"]["1"], R["dur_correctivo_turno"]["2"], R["dur_correctivo_turno"]["3"], pct(R["positivos_maquina"]["M-05"])))
par("Las máquinas DTY tienen sensores (temperatura del calentador, tensión del hilo, vibración, presión de aire de entrelazado, velocidad y consumo eléctrico) que registran el estado del equipo cada pocos minutos, pero esa información no se usa para anticipar fallas.")
p = par("", after=8); p.paragraph_format.left_indent = Cm(0.6)
r = p.add_run("Pregunta de negocio: "); r.bold = True; r.font.color.rgb = AZUL
p.add_run("con los datos de sensores y de producción del turno actual, ¿se puede predecir si una máquina tendrá un ")
p.add_run("evento crítico en el siguiente turno").bold = True
p.add_run(" para intervenirla antes de que falle?")
par("Se define **evento crítico** como un turno en el que la máquina tiene una **tasa de defecto mayor a 5%** o sufre **al menos un paro correctivo**. Con esa definición, el {} de los {:,} turnos analizables son eventos críticos.".format(pct(R["positivos_pct"]), Q["gold_filas"]))
supuesto("el umbral de 5% de defecto es un criterio propuesto por el autor (cerca del doble del promedio de planta); se puede ajustar con el jefe de calidad.")
par("**Usuarios y decisiones que habilita:** el área de mantenimiento recibe una alerta por máquina al cierre de cada turno y decide si hace una inspección preventiva; el supervisor puede reasignar la carga o bajar la velocidad de una máquina en riesgo; la gerencia puede medir cuántas fallas se evitaron.")

# 4 -------------------------------------------------------------------------------------
h1("4. Objetivos")
h2("Objetivo general")
par("Desarrollar un componente de ciencia de datos que, a partir de los datos de sensores y producción de las 8 máquinas Barmag DTY de UTEXA, procese grandes volúmenes de lecturas con un ETL en PySpark y prediga por máquina el riesgo de un evento crítico en el siguiente turno, para pasar de un mantenimiento reactivo a uno predictivo.")
h2("Objetivos específicos")
vinetas(["Simular un conjunto de datos realista de sensores (más de 1 millón de lecturas), producción por turno y bitácora de paros, documentando cada supuesto.",
         "Construir un ETL en PySpark con arquitectura por capas (bronze, silver, gold) que limpie, valide e integre las tres fuentes.",
         "Realizar un análisis exploratorio que identifique qué variables de sensores cambian antes de una falla.",
         "Entrenar y comparar modelos de clasificación binaria, priorizando la sensibilidad (recall) para no dejar pasar fallas.",
         "Integrar las predicciones al dashboard del proyecto original como un semáforo de riesgo por máquina y turno."])

# 5 -------------------------------------------------------------------------------------
h1("5. Dataset")
h2("5.1 Fuente")
par("Los datos son **simulados** con Python (NumPy y pandas, semilla fija 62021040 para que sean reproducibles) y representan **181 días de operación, del 1 de enero al 30 de junio de 2026**, de las mismas 8 máquinas y 3 turnos del proyecto de CD1. Se simulan las exportaciones de tres sistemas típicos de una planta:")
vinetas(["**PLC / SCADA:** una lectura de sensores por máquina **cada 2 minutos**, entregada en un archivo CSV comprimido por mes. Es la fuente de big data del proyecto.",
         "**MES (sistema de ejecución de manufactura):** producción y defectos por máquina y turno, con la misma estructura del proyecto de CD1.",
         "**CMMS (sistema de mantenimiento):** bitácora de paros correctivos, preventivos y operativos con su causa."])
par("Para que la limpieza sea realista, el simulador introduce a propósito los errores que suelen aparecer en exportaciones industriales: nulos por caída de sensor, picos fuera de rango físico, IDs de máquina escritos de distintas formas, dos formatos de fecha, registros duplicados por reenvío, un hueco de comunicación y un sensor congelado.")
h2("5.2 Supuestos de la simulación")
titulo_tabla("Supuestos principales (definidos por el autor, no son datos reales de UTEXA)")
tabla([["Aspecto", "Supuesto"],
       ["Turnos", "T1 06:00–14:00, T2 14:00–22:00, T3 22:00–06:00 (T3 se asigna al día en que inicia)"],
       ["Velocidad de consigna", "900 m/min ± 40 según el lote, que cambia cada 36 h"],
       ["Fallas", "Ocurren en promedio cada 11 días por máquina; M-05 cada 4.5 días y M-02 cada 9 días"],
       ["Degradación previa", "Cada falla va precedida de 12 a 48 h de deterioro en un sensor según la causa: calentador (deriva de temperatura), tensión (variabilidad), rodamiento (vibración) o aire (caída de presión)"],
       ["Duración de paros", "Correctivos con distribución gamma (media ≈ 90 min), 1.8 veces más largos en T3 por respuesta nocturna más lenta"],
       ["Preventivo", "Un mantenimiento programado de 4 h al mes por máquina, en turno 1"],
       ["Fin de semana", "Cuadrilla reducida: 88% de las posiciones activas"],
       ["Defecto", "Tasa base 2.4% (M-05: 4.0%) más un efecto proporcional al deterioro de la máquina y a la humedad"]],
      [4.0, 12.0], size=9)
h2("5.3 Estructura")
titulo_tabla("Tablas del proyecto por capa")
tabla([["Capa", "Tabla / archivo", "Filas", "Columnas", "Grano"],
       ["Raw", "sensores_2026-01 … 2026-06.csv.gz (6 archivos)", f(Q["bronze_filas"]), "11", "máquina × 2 minutos"],
       ["Raw", "produccion_turnos.csv (MES)", f(Q["mes_filas"]), "7", "máquina × turno"],
       ["Raw", "bitacora_paros.csv (CMMS)", f(sum(Q["paros_por_tipo"].values())), "5", "un paro"],
       ["Raw", "maquinas.csv", "8", "5", "máquina"],
       ["Silver", "silver_sensores (Parquet, partición por mes)", f(Q["silver_filas"]), "14", "máquina × 2 minutos"],
       ["Gold", "gold_maquina_turno (Parquet y CSV)", f(Q["gold_filas"]), str(R["gold_cols"]), "máquina × turno"]],
      [1.5, 7.2, 2.0, 1.8, 3.5], size=9, num_cols=(2, 3))
par("La tabla **gold** es la que usará el modelo: una fila por máquina y turno con la producción, los indicadores agregados de los sensores durante ese turno y la variable objetivo del turno siguiente. Tiene {:,} filas porque el último turno de cada máquina no tiene un turno siguiente para etiquetar (4,344 − 8).".format(Q["gold_filas"]))
h2("5.4 Diccionario de datos")
titulo_tabla("Lecturas de sensores (PLC/SCADA)")
tabla([["Variable", "Tipo", "Unidad", "Descripción", "Rango válido"],
       ["timestamp", "fecha-hora", "—", "Momento de la lectura (cada 2 min)", "ene–jun 2026"],
       ["maquina_id", "texto", "—", "Identificador de la máquina (M-01 … M-08)", "8 valores"],
       ["estado", "texto", "—", "OPERANDO o PARO", "2 valores"],
       ["temp_calentador_c", "decimal", "°C", "Temperatura del calentador primario (consigna 210 °C)", "150–260"],
       ["tension_t1_cn", "decimal", "cN", "Tensión del hilo antes del texturizado", "0–60"],
       ["tension_t2_cn", "decimal", "cN", "Tensión del hilo después del texturizado", "0–50"],
       ["velocidad_m_min", "decimal", "m/min", "Velocidad de proceso", "0–1,200"],
       ["vibracion_mm_s", "decimal", "mm/s", "Vibración RMS del conjunto de fricción", "0–25"],
       ["presion_aire_bar", "decimal", "bar", "Presión de aire de los jets de entrelazado", "0–8"],
       ["consumo_kw", "decimal", "kW", "Consumo eléctrico de la máquina", "0–200"],
       ["humedad_rel_pct", "decimal", "%", "Humedad relativa de la nave", "0–100"]],
      [3.3, 1.7, 1.3, 7.0, 2.5], size=8.5)
titulo_tabla("Producción por turno (MES) y bitácora de paros (CMMS)")
tabla([["Variable", "Tipo", "Descripción"],
       ["Fecha, MaquinaID, Turno", "fecha, texto, entero", "Llave del registro máquina-turno"],
       ["OperadorID", "texto", "Operador asignado (24 operadores, rotación semanal)"],
       ["Produccion_kg", "decimal", "Kilogramos de hilo DTY producidos en el turno"],
       ["Defectuoso_kg", "decimal", "Kilogramos clasificados como defectuosos"],
       ["TiempoMuerto_min", "entero", "Minutos del turno con la máquina detenida"],
       ["maquina_id, inicio, fin", "texto, fecha-hora", "Máquina y periodo del paro (CMMS)"],
       ["tipo_paro", "texto", "Correctivo, Preventivo u Operativo"],
       ["causa", "texto", "Calentador, Tensión, Rodamiento, Aire/Entrelazado, Cambio de lote, Rotura de hilo, Limpieza, Mantenimiento programado"]],
      [4.2, 3.0, 8.6], size=8.5)
titulo_tabla("Variables derivadas en la tabla gold (máquina-turno)")
tabla([["Variable", "Cálculo"],
       ["<sensor>_media", "Promedio de cada sensor con la máquina operando"],
       ["<sensor>_std", "Desviación estándar de temperatura, tensión T1, vibración y presión"],
       ["vibracion_mm_s_max, _p95", "Máximo y percentil 95 de vibración en el turno"],
       ["temp_desvio_max", "Mayor desvío absoluto de la temperatura respecto a 210 °C"],
       ["vibracion_pendiente_h, temp_pendiente_h", "Tendencia dentro del turno (pendiente por hora, covarianza / varianza)"],
       ["tasa_defecto", "Defectuoso_kg / Produccion_kg"],
       ["n_correctivos, n_paros_operativos", "Paros del turno según la bitácora"],
       ["fin_de_semana, dia_semana, Nave, AnioInstalacion", "Variables de calendario y de la máquina"],
       ["tasa_defecto_lag1, vibracion_media_lag1", "Valor del turno anterior de la misma máquina"],
       ["evento_critico_sig (objetivo)", "1 si en el siguiente turno la tasa de defecto > 5% o hay un paro correctivo; 0 en otro caso"]],
      [5.6, 10.2], size=8.5)

# 6 -------------------------------------------------------------------------------------
h1("6. Proceso de ciencia de datos")
h2("6.1 Herramientas y arquitectura")
par("El curso no exige herramientas específicas (las tecnologías de la guía son sugeridas y no limitantes). Para este proyecto se eligieron:")
vinetas(["**Python 3** con **PySpark 4.x** para el ETL y la limpieza, porque el volumen de lecturas de sensores (más de un millón de filas en seis meses y 8 máquinas) es el caso de uso de big data del curso, y el mismo código escala a un clúster o a Databricks sin cambios.",
         "**pandas y matplotlib** para el EDA sobre la tabla gold, que ya es pequeña (4,336 filas).",
         "**Parquet** particionado por mes como formato de almacenamiento de las capas silver y gold.",
         "**scikit-learn o Spark MLlib** para el modelo (siguiente entrega) y **Power BI** para integrar el resultado al dashboard original."])
par("El flujo sigue la arquitectura por capas (medallón): **bronze** guarda los archivos tal como llegan; **silver** contiene las lecturas limpias y estandarizadas; **gold** contiene la tabla analítica lista para el modelo y el dashboard.")
p = par("PLC/SCADA (CSV.gz)  +  MES (CSV)  +  CMMS (CSV)   →   Bronze   →   Silver (Parquet)   →   Gold máquina-turno   →   Modelo  →  Dashboard", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, color=AZUL, after=10)
p.runs[0].bold = True
h2("6.2 ETL")
par("**Extracción.** Spark lee en paralelo los 6 archivos mensuales comprimidos de sensores ({:,} filas), la producción del MES ({:,} filas), la bitácora del CMMS y el catálogo de máquinas.".format(Q["bronze_filas"], Q["mes_filas"]))
par("**Transformación.** Se estandarizan IDs y fechas, se convierten tipos, se depuran errores (sección 6.3), se asigna a cada lectura su fecha de turno y su turno, y se agregan las lecturas de cada máquina-turno con funciones de agregación y de ventana de Spark (promedios, desviaciones, máximos, percentiles y pendientes). Después se unen las tres fuentes por máquina, fecha y turno, y con una función de ventana lead() se construye la variable objetivo a partir del turno siguiente de la misma máquina.")
par("**Carga.** La capa silver se escribe en Parquet particionado por mes ({:,} lecturas) y la capa gold en Parquet y CSV ({:,} filas × {} columnas). El ETL guarda además un reporte de calidad en JSON con los conteos de cada regla de limpieza. La ejecución completa tarda alrededor de 1.5 minutos en modo local con 4 núcleos.".format(Q["silver_filas"], Q["gold_filas"], R["gold_cols"]))
h2("6.3 Limpieza")
nul = sum(Q["nulos_origen"].values()); fr = sum(Q["fuera_de_rango"].values())
titulo_tabla("Problemas de calidad detectados y tratamiento aplicado (cifras del reporte del ETL)")
tabla([["Problema", "Registros", "Tratamiento"],
       ["IDs de máquina inconsistentes (M05, m-05, \"M-5 \")", f(Q["ids_corregidos"]), "Expresión regular y formato estándar M-NN"],
       ["Fecha en formato alterno (dd/MM/yyyy HH:mm)", f(Q["fechas_formato_alterno"]), "Lectura con dos formatos y coalesce; 0 fechas inválidas"],
       ["Lecturas duplicadas por reenvío", f(Q["duplicados_eliminados"]), "Eliminadas por llave máquina + fecha-hora"],
       ["Valores nulos de origen (8 sensores)", f(nul), "Último valor válido de la misma máquina, máximo 10 min"],
       ["Valores fuera de rango físico (temp. 999.9, −40, 0; vibración −1)", f(fr), "Convertidos a nulo e imputados igual que los nulos"],
       ["Sensor de presión congelado (M-07, 20-abr)", f(Q["lecturas_sensor_congelado"]), "Detectado con desviación 0 en 60 min; se anula y queda fuera de los promedios"],
       ["Hueco de comunicación (M-03, 14-mar, 6 h)", "1 hueco", "Detectado y documentado; el turno se agrega con las lecturas disponibles"],
       ["MES: registros duplicados", f(Q["mes_duplicados"]), "Eliminados"],
       ["MES: Defectuoso_kg vacío", f(Q["mes_defectuoso_nulo"]), "Imputado con la tasa mediana de la máquina y marcado en imputado_defecto"]],
      [6.6, 2.0, 7.2], size=8.5, num_cols=(1,))
par("Después de la limpieza quedan **{:,} lecturas** válidas (se eliminaron {:,} duplicados) y **ningún nulo** en siete de los ocho sensores. Los {} nulos restantes de presión corresponden al tramo del sensor congelado, que se dejó vacío a propósito para no inventar valores. La temperatura del calentador pasó de un rango de {:.0f} a {:.1f} °C en bronze a {:.1f}–{:.1f} °C en silver.".format(
    Q["silver_filas"], Q["duplicados_eliminados"], Q["nulos_despues_imputar"]["presion_aire_bar"], R["bronze_temp_min_max"][0], R["bronze_temp_min_max"][1], R["silver_temp_min_max"][0], R["silver_temp_min_max"][1]))
figura("fig8_limpieza_temp.png", "Distribución de la temperatura del calentador antes y después de la limpieza (escala logarítmica).", 15)

h2("6.4 Análisis exploratorio (EDA)")
desc = pd.read_csv(f"{CUR}/descriptivos_gold.csv", index_col=0)
nombres = {"Produccion_kg": "Producción (kg)", "Defectuoso_kg": "Defectuoso (kg)", "tasa_defecto": "Tasa de defecto", "TiempoMuerto_min": "Tiempo muerto (min)",
           "vibracion_mm_s_media": "Vibración media (mm/s)", "temp_calentador_c_media": "Temp. calentador media (°C)", "tension_t1_cn_media": "Tensión T1 media (cN)",
           "presion_aire_bar_media": "Presión de aire media (bar)", "velocidad_m_min_media": "Velocidad media (m/min)", "consumo_kw_media": "Consumo medio (kW)"}
filas = [["Variable (por máquina-turno)", "Media", "Desv. est.", "Mín.", "Mediana", "Máx."]]
for k, n in nombres.items():
    r_ = desc.loc[k]; dec = 3 if k == "tasa_defecto" else 2
    filas.append([n] + [f"{r_[c]:,.{dec}f}" for c in ["mean", "std", "min", "50%", "max"]])
titulo_tabla("Estadística descriptiva de la tabla gold (4,336 turnos)")
tabla(filas, [5.4, 2.0, 2.0, 2.0, 2.0, 2.0], size=8.5, num_cols=(1, 2, 3, 4, 5))

par("**Validación contra el proyecto original.** Los datos nuevos reproducen los tres hallazgos de CD1, con cifras cercanas aunque no idénticas porque la simulación ahora parte de los sensores:")
figura("fig1_defecto_maquina.png", "Tasa de defecto acumulada por máquina.")
par("M-05 tiene una tasa de defecto de **{:.1f}%** frente a **{:.1f}%** del resto (en CD1: 5.8% vs 3.1%). Es también la máquina con más fallas, lo que confirma que el problema es mecánico y no del proceso general.".format(R["defecto_maquina"]["M-05"], R["defecto_otras"]))
figura("fig2_tiempo_muerto_turno.png", "Minutos de paro promedio por máquina-turno según la bitácora, separados por tipo de paro.")
par("Según el MES, el turno 3 tiene **{:.1f} min** de tiempo muerto promedio frente a {:.1f} min del turno 1 y {:.1f} min del turno 2. La bitácora explica la diferencia: en el turno 3 los paros operativos duran {:.1f} min en promedio (12.3 min de día) y los correctivos {:.0f} min (90 a 105 min de día). El turno 1 aparece más alto que el 2 solo porque ahí se programan los preventivos.".format(
    R["tm_turno"]["3"], R["tm_turno"]["1"], R["tm_turno"]["2"], R["dur_operativo_turno"]["3"], R["dur_correctivo_turno"]["3"]))
figura("fig3_produccion_dia.png", "Producción promedio por máquina-turno según el día de la semana.")
par("Entre semana se producen **{:.0f} kg** por máquina-turno y el fin de semana **{:.0f} kg**, una diferencia de **{:.1f}%** (en CD1: −12%).".format(R["prod_semana"], R["prod_finde"], R["dif_finde_pct"]))

par("**Señales que anticipan una falla.** La pregunta clave del EDA es si los sensores cambian antes de un paro correctivo. La figura 5 promedia, para cada tipo de falla, el sensor relacionado durante las 48 horas previas:")
fc, ft, fr_, fa = R["firma_Calentador"], R["firma_Tensión"], R["firma_Rodamiento"], R["firma_Aire/Entrelazado"]
figura("fig4_firma_falla.png", "Promedio del sensor asociado a cada causa en las 48 h anteriores a {:,} paros correctivos.".format(Q["paros_por_tipo"]["Correctivo"]))
vinetas([f"**Calentador:** el desvío de temperatura pasa de {fc['h-47']:.1f} °C a {fc['h-1']:.1f} °C ({fc['n']} fallas).",
         f"**Tensión:** la desviación estándar de la tensión T1 sube de {ft['h-47']:.2f} a {ft['h-1']:.2f} cN ({ft['n']} fallas).",
         f"**Rodamiento:** la vibración sube de {fr_['h-47']:.2f} a {fr_['h-1']:.2f} mm/s ({fr_['n']} fallas).",
         f"**Aire/entrelazado:** la presión baja de {fa['h-47']:.2f} a {fa['h-1']:.2f} bar ({fa['n']} fallas)."])
par("En los cuatro casos la señal empieza a separarse de lo normal entre 12 y 24 horas antes, es decir, **uno a tres turnos antes de la falla**. Eso es lo que hace viable predecir el evento con los datos del turno actual.")
supuesto("este patrón existe porque así se diseñó la simulación (sección 5.2). En datos reales habría que verificarlo; la literatura de mantenimiento predictivo reporta comportamientos similares para vibración y temperatura.")
figura("fig5_correlacion_objetivo.png", "Correlación de cada variable del turno actual con el evento crítico del turno siguiente.", 14.5)
co = R["corr_objetivo"]
par("Las variables más relacionadas con el objetivo son la tasa de defecto del turno actual ({:.2f}), la vibración media ({:.2f}) y máxima ({:.2f}), el desvío máximo de temperatura ({:.2f}), la tendencia de la vibración ({:.2f}) y la variabilidad de la tensión ({:.2f}); la presión media tiene relación negativa ({:.2f}). Las variables de calendario (turno, fin de semana) y la humedad casi no aportan (|r| < 0.06). Ninguna variable por sí sola separa las clases, por lo que conviene un modelo que combine varias.".format(
    co["tasa_defecto"], co["vibracion_mm_s_media"], co["vibracion_mm_s_max"], co["temp_desvio_max"], co["vibracion_pendiente_h"], co["tension_t1_cn_std"], co["presion_aire_bar_media"]))
figura("fig6_boxplot_clases.png", "Distribución de tres variables del turno actual según si el turno siguiente fue normal o tuvo un evento crítico.")
mv, mt = R["mediana_vibracion_mm_s_max"], R["mediana_tasa_defecto"]
par("La mediana de la vibración máxima es {:.2f} mm/s en turnos seguidos de un evento crítico frente a {:.2f} mm/s en los normales, y la tasa de defecto actual es {:.1f}% frente a {:.1f}%. La variabilidad de la tensión solo se separa en una parte de los casos (las fallas de tensión), lo que confirma que cada tipo de falla deja una huella en un sensor distinto.".format(mv[1], mv[0], mt[1] * 100, mt[0] * 100))
figura("fig7_balance_clases.png", "Porcentaje de turnos que fueron seguidos por un evento crítico, por máquina.")
par("**Balance de clases.** Solo el **{}** de los turnos son positivos ({:,} de {:,}), con un rango mensual de {:.1f}% a {:.1f}%. M-05 concentra la mayor proporción ({}). Es un problema **desbalanceado**, lo que se debe considerar al entrenar y al elegir métricas.".format(
    pct(R["positivos_pct"]), Q["gold_positivos"], Q["gold_filas"], min(R["positivos_mes"].values()), max(R["positivos_mes"].values()), pct(R["positivos_maquina"]["M-05"])))
h2("6.5 Hallazgos del EDA")
vinetas(["Los sensores muestran deterioro **entre 12 y 24 horas antes** de una falla, así que hay margen para una alerta por turno.",
         "La vibración, el desvío de temperatura, la variabilidad de la tensión y la presión de aire son las variables candidatas más fuertes; el calendario aporta poco.",
         "La tasa de defecto del turno actual es el mejor predictor individual, lo que indica que el deterioro afecta la calidad antes de provocar el paro.",
         "La clase positiva es del {}, por lo que la exactitud (accuracy) no sirve como métrica principal.".format(pct(R["positivos_pct"])),
         "Los paros en el turno 3 duran más, así que una alerta temprana tiene más valor para la máquina que entra al turno nocturno."])

# 7 -------------------------------------------------------------------------------------
h1("7. Modelos utilizados (tipo de algoritmo)")
par("El problema es de **aprendizaje supervisado de clasificación binaria**: cada fila de la tabla gold (máquina-turno) tiene una etiqueta conocida, evento_critico_sig (1 = evento crítico en el siguiente turno, 0 = normal), y se busca estimar la **probabilidad** de que ocurra.")
titulo_tabla("Algoritmos que se evaluarán en la siguiente entrega")
tabla([["Algoritmo", "Rol", "Por qué"],
       ["Regresión logística", "Línea base", "Simple e interpretable: muestra el peso de cada sensor en el riesgo"],
       ["Random Forest", "Candidato principal", "Captura relaciones no lineales y umbrales (por ejemplo, vibración > 3 mm/s) y es robusto a variables poco útiles"],
       ["Gradient Boosted Trees (GBT)", "Candidato principal", "Suele dar el mejor desempeño en datos tabulares; disponible en Spark MLlib (GBTClassifier) y en scikit-learn"]],
      [4.2, 3.0, 8.6], size=9)
par("**Validación y métricas previstas.** La partición será **temporal** (enero a abril para entrenar, mayo para validar y junio para prueba) para no usar el futuro al predecir el pasado. Por el desbalance ({}) se usarán pesos de clase y se priorizarán **recall**, **precisión**, **F1** y **PR-AUC**, además de la matriz de confusión. Una falla no detectada cuesta más que una inspección innecesaria, por lo que el umbral de decisión se ajustará para favorecer el recall.".format(pct(R["positivos_pct"])))
par("**Conexión con el proyecto original.** La probabilidad de cada máquina se agregará al dashboard de Power BI como un semáforo de riesgo por turno, junto con los indicadores de producción y defecto que ya existen.")

# Referencias ---------------------------------------------------------------------------
h1("Referencias")
for ref in ["Apache Software Foundation. (2025). Apache Spark documentation: PySpark and MLlib. https://spark.apache.org/docs/latest/",
            "Pedregosa, F. et al. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.",
            "Ríos, N. (2026). Proyecto final: Aplicación de ciencia de datos para generación de valor en un desarrollo tecnológico. Ciencia de Datos II, CEUTEC.",
            "Reyes Lemus, J. E. (2026). Primer avance del proyecto: dashboard interactivo en Power BI (UTEXA). Ciencia de Datos I, CEUTEC."]:
    p = par(ref, size=9.5, after=4); p.paragraph_format.left_indent = Cm(0.9); p.paragraph_format.first_line_indent = Cm(-0.9)

d.save(f"{OUT}.docx")
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(__import__('os').path.dirname(OUT) or "."), f"{OUT}.docx"], check=True, capture_output=True)
print("ok", nfig[0], "figuras", ntab[0], "tablas")
