"""
02_etl_pyspark.py  -  ETL + limpieza con PySpark (arquitectura medallón)
  bronze : lectura de los CSV crudos tal como llegan (PLC/SCADA, MES, CMMS)
  silver : datos limpios a nivel lectura (2 min) y a nivel turno
  gold   : tabla analítica máquina-turno con variables agregadas de sensores + objetivo a predecir
Uso: python src/02_etl_pyspark.py <carpeta_raw> <carpeta_curated>
"""
import sys, json
from pyspark.sql import SparkSession, functions as F, Window as W

RAW, CUR = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("data/raw", "data/curated")
spark = (SparkSession.builder.appName("UTEXA_ETL").master("local[*]")
         .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "16")
         .config("spark.driver.memory", "4g").getOrCreate())
spark.sparkContext.setLogLevel("ERROR")
calidad = {}

SENS = ["temp_calentador_c", "tension_t1_cn", "tension_t2_cn", "velocidad_m_min",
        "vibracion_mm_s", "presion_aire_bar", "consumo_kw", "humedad_rel_pct"]
RANGO = {"temp_calentador_c": (150, 260), "tension_t1_cn": (0, 60), "tension_t2_cn": (0, 50),
         "velocidad_m_min": (0, 1200), "vibracion_mm_s": (0, 25), "presion_aire_bar": (0, 8),
         "consumo_kw": (0, 200), "humedad_rel_pct": (0, 100)}

# ============================ EXTRACT (bronze) ==============================
bronze = (spark.read.option("header", True).csv(f"{RAW}/sensores/*.csv.gz")
          .withColumn("archivo_origen", F.input_file_name()))
calidad["bronze_filas"] = bronze.count()

# ============================ TRANSFORM (silver) ============================
s = bronze
# 1. ID de máquina estandarizado:  'M05', 'm-05', 'M-5 ' -> 'M-05'
num = F.regexp_extract(F.upper(F.trim("maquina_id")), r"M-?0*(\d+)", 1)
calidad["ids_corregidos"] = s.filter(~F.col("maquina_id").rlike(r"^M-\d{2}$")).count()
s = s.withColumn("maquina_id", F.format_string("M-%02d", num.cast("int")))
# 2. fecha-hora con dos formatos de origen
s = s.withColumn("ts", F.coalesce(F.try_to_timestamp("timestamp", F.lit("yyyy-MM-dd HH:mm:ss")),
                                  F.try_to_timestamp("timestamp", F.lit("dd/MM/yyyy HH:mm"))))
calidad["fechas_formato_alterno"] = s.filter(F.try_to_timestamp("timestamp", F.lit("yyyy-MM-dd HH:mm:ss")).isNull()).count()
calidad["fechas_invalidas"] = s.filter(F.col("ts").isNull()).count()
# 3. tipos numéricos
for c in SENS: s = s.withColumn(c, F.col(c).cast("double"))
# 4. duplicados (misma máquina y hora)
s = s.drop("timestamp", "archivo_origen")
antes = s.count(); s = s.dropDuplicates(["maquina_id", "ts"]); calidad["duplicados_eliminados"] = antes - s.count()
# 5. nulos de origen
calidad["nulos_origen"] = {c: s.filter(F.col(c).isNull()).count() for c in SENS}
# 6. valores fuera de rango físico -> nulo
calidad["fuera_de_rango"] = {}
for c, (lo, hi) in RANGO.items():
    calidad["fuera_de_rango"][c] = s.filter((F.col(c) < lo) | (F.col(c) > hi)).count()
    s = s.withColumn(c, F.when(F.col(c).between(lo, hi), F.col(c)))
# el calentador nunca baja de 150 °C ni en paro: un 0.0 es falla de lectura (ya cubierto por el rango)
# 7. sensor congelado: misma lectura exacta durante >= 60 min (30 lecturas) en máquina operando
w30 = W.partitionBy("maquina_id").orderBy("ts").rowsBetween(-29, 0)
s = s.withColumn("_sd_pres", F.stddev("presion_aire_bar").over(w30))
calidad["lecturas_sensor_congelado"] = s.filter((F.col("_sd_pres") == 0)).count()
s = s.withColumn("presion_aire_bar", F.when(F.col("_sd_pres") == 0, None).otherwise(F.col("presion_aire_bar"))).drop("_sd_pres")
# 8. imputación: último valor válido de la misma máquina (máx. 10 min = 5 lecturas)
wff = W.partitionBy("maquina_id").orderBy("ts").rowsBetween(-5, 0)
nulos_pre = s.select([F.sum(F.col(c).isNull().cast("int")).alias(c) for c in SENS]).first().asDict()
for c in SENS: s = s.withColumn(c, F.last(c, ignorenulls=True).over(wff))
nulos_post = s.select([F.sum(F.col(c).isNull().cast("int")).alias(c) for c in SENS]).first().asDict()
calidad["nulos_antes_imputar"] = nulos_pre; calidad["nulos_despues_imputar"] = nulos_post
# 9. huecos de comunicación (> 10 min sin lecturas)
wl = W.partitionBy("maquina_id").orderBy("ts")
gaps = (s.withColumn("dt", (F.col("ts").cast("long") - F.lag("ts").over(wl).cast("long")) / 60)
          .filter(F.col("dt") > 10).select("maquina_id", F.col("ts").alias("reanuda"), "dt"))
calidad["huecos"] = [r.asDict() for r in gaps.collect()]
# 10. variables de turno
s = (s.withColumn("ts_turno", F.col("ts") - F.expr("INTERVAL 6 HOURS"))
       .withColumn("fecha_turno", F.to_date("ts_turno"))
       .withColumn("turno", (F.floor(F.hour("ts_turno") / 8) + 1).cast("int"))
       .withColumn("operando", (F.col("estado") == "OPERANDO").cast("int"))
       .withColumn("mes", F.date_format("fecha_turno", "yyyy-MM")).drop("ts_turno"))
s.cache(); calidad["silver_filas"] = s.count()
s.write.mode("overwrite").partitionBy("mes").parquet(f"{CUR}/silver_sensores")

# MES (producción por turno) y CMMS (paros)
p = spark.read.option("header", True).option("inferSchema", True).csv(f"{RAW}/mes/produccion_turnos.csv")
calidad["mes_filas"] = p.count()
p = p.dropDuplicates(["Fecha", "MaquinaID", "Turno"]); calidad["mes_duplicados"] = calidad["mes_filas"] - p.count()
calidad["mes_defectuoso_nulo"] = p.filter(F.col("Defectuoso_kg").isNull()).count()
maq = spark.read.option("header", True).option("inferSchema", True).csv(f"{RAW}/mes/maquinas.csv")
paros = (spark.read.option("header", True).csv(f"{RAW}/cmms/bitacora_paros.csv")
         .withColumn("inicio", F.to_timestamp("inicio")).withColumn("fin", F.to_timestamp("fin"))
         .withColumn("ts_turno", F.col("inicio") - F.expr("INTERVAL 6 HOURS"))
         .withColumn("fecha_turno", F.to_date("ts_turno"))
         .withColumn("turno", (F.floor(F.hour("ts_turno") / 8) + 1).cast("int")))
calidad["paros_por_tipo"] = {r[0]: r[1] for r in paros.groupBy("tipo_paro").count().collect()}
paros_turno = (paros.groupBy(F.col("maquina_id"), "fecha_turno", "turno")
               .agg(F.sum((F.col("tipo_paro") == "Correctivo").cast("int")).alias("n_correctivos"),
                    F.sum((F.col("tipo_paro") == "Operativo").cast("int")).alias("n_paros_operativos")))

# ============================ GOLD: máquina-turno ===========================
op = s.filter("operando = 1")
# pendiente (tendencia) de la vibración y temperatura dentro del turno: cov(x,t)/var(t) por hora
op = op.withColumn("t_h", F.col("ts").cast("long") / 3600.0)
agg = op.groupBy("maquina_id", "fecha_turno", "turno").agg(
    *[F.round(F.avg(c), 3).alias(f"{c}_media") for c in SENS],
    *[F.round(F.stddev(c), 3).alias(f"{c}_std") for c in ["temp_calentador_c", "tension_t1_cn", "vibracion_mm_s", "presion_aire_bar"]],
    F.round(F.max("vibracion_mm_s"), 3).alias("vibracion_mm_s_max"),
    F.round(F.percentile_approx("vibracion_mm_s", 0.95), 3).alias("vibracion_mm_s_p95"),
    F.round(F.max(F.abs(F.col("temp_calentador_c") - 210)), 3).alias("temp_desvio_max"),
    F.round(F.covar_samp("vibracion_mm_s", "t_h") / F.var_samp("t_h"), 4).alias("vibracion_pendiente_h"),
    F.round(F.covar_samp("temp_calentador_c", "t_h") / F.var_samp("t_h"), 4).alias("temp_pendiente_h"),
    F.count("*").alias("lecturas_operando"))
estado = s.groupBy("maquina_id", "fecha_turno", "turno").agg(F.count("*").alias("lecturas_total"))
g = (p.select(F.col("MaquinaID").alias("maquina_id"), F.col("Fecha").cast("date").alias("fecha_turno"),
              F.col("Turno").alias("turno"), "OperadorID", "Produccion_kg", "Defectuoso_kg", "TiempoMuerto_min")
     .join(agg, ["maquina_id", "fecha_turno", "turno"], "left")
     .join(estado, ["maquina_id", "fecha_turno", "turno"], "left")
     .join(paros_turno, ["maquina_id", "fecha_turno", "turno"], "left")
     .join(maq.select(F.col("MaquinaID").alias("maquina_id"), "Nave", "AnioInstalacion"), "maquina_id", "left")
     .fillna(0, ["n_correctivos", "n_paros_operativos"])
     .withColumn("tasa_defecto", F.round(F.col("Defectuoso_kg") / F.col("Produccion_kg"), 4))
     .withColumn("dia_semana", F.dayofweek("fecha_turno"))
     .withColumn("fin_de_semana", F.col("dia_semana").isin(1, 7).cast("int")))
# imputar Defectuoso_kg faltante con la tasa mediana de la máquina
med = g.groupBy("maquina_id").agg(F.percentile_approx("tasa_defecto", 0.5).alias("_med"))
g = (g.join(med, "maquina_id").withColumn("imputado_defecto", F.col("tasa_defecto").isNull().cast("int"))
       .withColumn("tasa_defecto", F.coalesce("tasa_defecto", "_med"))
       .withColumn("Defectuoso_kg", F.coalesce("Defectuoso_kg", F.round(F.col("Produccion_kg") * F.col("_med"), 1))).drop("_med"))
# OBJETIVO: evento crítico en el SIGUIENTE turno de la misma máquina
UMBRAL = 0.05
wn = W.partitionBy("maquina_id").orderBy("fecha_turno", "turno")
g = (g.withColumn("tasa_defecto_sig", F.lead("tasa_defecto").over(wn))
       .withColumn("correctivo_sig", F.lead("n_correctivos").over(wn))
       .withColumn("evento_critico_sig", ((F.col("tasa_defecto_sig") > UMBRAL) | (F.col("correctivo_sig") > 0)).cast("int"))
       .withColumn("tasa_defecto_lag1", F.lag("tasa_defecto").over(wn))
       .withColumn("vibracion_media_lag1", F.lag("vibracion_mm_s_media").over(wn))
       .filter(F.col("tasa_defecto_sig").isNotNull()))      # el último turno no tiene "siguiente"
calidad["gold_filas"] = g.count()
calidad["gold_positivos"] = g.filter("evento_critico_sig = 1").count()
(g.orderBy("maquina_id", "fecha_turno", "turno").coalesce(1)
   .write.mode("overwrite").option("header", True).csv(f"{CUR}/gold_maquina_turno_csv"))
g.write.mode("overwrite").parquet(f"{CUR}/gold_maquina_turno")
json.dump(calidad, open(f"{CUR}/reporte_calidad.json", "w"), indent=2, default=str, ensure_ascii=False)
print(json.dumps(calidad, indent=2, default=str, ensure_ascii=False))
spark.stop()
