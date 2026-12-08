"""
01_simular_datos.py
Genera los datos SIMULADOS del proyecto (UTEXA, 8 máquinas Barmag DTY, ene-jun 2026).
Simula lo que exportarían tres sistemas de la planta:
  * PLC/SCADA  -> lecturas de sensores cada 2 minutos (capa raw, CSV por mes, con errores típicos)
  * MES        -> producción por máquina y turno (misma estructura que el proyecto de CD1)
  * CMMS       -> bitácora de paros (correctivos, preventivos y operativos)
Todos los parámetros son SUPUESTOS del autor; ver sección 5 del documento.
"""
import numpy as np, pandas as pd, os, sys

SEED = 62021040
rng = np.random.default_rng(SEED)
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/raw"

MAQ = [f"M-{i:02d}" for i in range(1, 9)]
INICIO = pd.Timestamp("2026-01-01 06:00")          # T1 06-14, T2 14-22, T3 22-06
DIAS = 181
PASO_MIN = 2
N = DIAS * 24 * 60 // PASO_MIN                       # 130,320 lecturas por máquina
ts = INICIO + pd.to_timedelta(np.arange(N) * PASO_MIN, unit="min")
minuto_dia = (ts.hour * 60 + ts.minute).values
turno = np.where((minuto_dia >= 360) & (minuto_dia < 840), 1, np.where((minuto_dia >= 840) & (minuto_dia < 1320), 2, 3))
fecha_turno = (ts - pd.Timedelta(hours=6)).normalize()  # T3 pertenece al día en que inicia
idx_turno = np.arange(N) // 240                       # 240 lecturas de 2 min = 8 h
finde = pd.DatetimeIndex(fecha_turno).day_of_week.values >= 5

# --- supuestos por máquina -------------------------------------------------------
dias_entre_fallas = {m: 11.0 for m in MAQ}; dias_entre_fallas["M-05"] = 4.5; dias_entre_fallas["M-02"] = 9.0
defecto_base = {m: 0.024 for m in MAQ}; defecto_base["M-05"] = 0.040
nave = {m: ("Nave A" if i < 4 else "Nave B") for i, m in enumerate(MAQ)}
TIPOS = ["Calentador", "Tensión", "Rodamiento", "Aire/Entrelazado"]

sens, paros, prod = [], [], []
for mi, m in enumerate(MAQ):
    salud = np.zeros(N)                  # 0 = sana ... 1 = a punto de fallar
    tipo_deg = np.full(N, -1)
    parado = np.zeros(N, bool)
    # 1) fallas (correctivos) precedidas por degradación de 12-48 h
    t = rng.exponential(dias_entre_fallas[m] * 720)
    while t < N - 1:
        f = int(t); d = int(rng.uniform(12, 48) * 30); k = rng.integers(0, 4)
        a = max(0, f - d)
        salud[a:f] = np.maximum(salud[a:f], np.linspace(0, 1, f - a) ** 1.5)
        tipo_deg[a:f] = k
        dur = rng.gamma(3, 30)                               # min
        if turno[f] == 3: dur *= 1.8                          # respuesta nocturna más lenta
        n = int(np.ceil(dur / PASO_MIN)); parado[f:f + n] = True
        paros.append([m, ts[f], ts[min(f + n, N - 1)], "Correctivo", TIPOS[k]])
        t = f + n + rng.exponential(dias_entre_fallas[m] * 720)
    # 2) preventivo mensual de 4 h (primer martes, turno 1)
    for mes in range(1, 7):
        d0 = pd.Timestamp(2026, mes, 1); d0 += pd.Timedelta(days=(1 - d0.day_of_week) % 7 + 7 * (mi % 2))
        s = int((d0 + pd.Timedelta(hours=7) - INICIO) / pd.Timedelta(minutes=PASO_MIN))
        parado[s:s + 120] = True
        paros.append([m, ts[s], ts[s + 120], "Preventivo", "Mantenimiento programado"])
    # 3) paros operativos cortos (cambio de lote, roturas de hilo)
    p_op = np.where(turno == 3, 1/95, 1/135) * np.where(finde, 1.3, 1.0)
    inicios = np.where(rng.random(N) < p_op)[0]
    for s in inicios:
        dur = rng.gamma(2, 6) * (1.6 if turno[s] == 3 else 1.0)
        n = max(1, int(round(dur / PASO_MIN)))
        if not parado[s]:
            parado[s:s + n] = True
            paros.append([m, ts[s], ts[min(s + n, N - 1)], "Operativo", rng.choice(["Cambio de lote", "Rotura de hilo", "Limpieza"])])
    # 4) sensores
    hum = 60 + 8 * np.sin(2 * np.pi * (minuto_dia - 840) / 1440) + rng.normal(0, 1.5, N) + 5 * np.sin(2*np.pi*np.arange(N)/(N/1.2))
    h = salud
    temp = 210 + rng.normal(0, 0.7, N) + np.where(tipo_deg == 0, 9 * h * np.sign(mi - 3.5) + rng.normal(0, 1, N) * 2.5 * h, 0) + 0.8 * h
    t1 = 28 + rng.normal(0, 0.5, N) + np.where(tipo_deg == 1, rng.normal(0, 1, N) * 3.5 * h + 2 * h, 0) + 0.4 * h
    t2 = 22 + 0.25 * (t1 - 28) + rng.normal(0, 0.4, N) + np.where(tipo_deg == 1, 1.5 * h, 0)
    vib = 1.8 + 0.1 * (mi == 4) + np.abs(rng.normal(0, 0.18, N)) + np.where(tipo_deg == 2, 4.5 * h ** 1.3, 0.4 * h)
    pres = 3.5 + rng.normal(0, 0.04, N) - np.where(tipo_deg == 3, 0.6 * h, 0.05 * h)
    lote = np.repeat(rng.choice([-40, -20, 0, 20, 40], N // 1080 + 1), 1080)[:N]   # velocidad de consigna según el lote (cambia c/36 h)
    vel = 900 + lote + rng.normal(0, 6, N) - 8 * h
    kw = 40 + 0.05 * vel + rng.normal(0, 1.5, N) + 2.5 * h
    # máquina parada
    vel[parado] = 0; t1[parado] = 0; t2[parado] = 0; kw[parado] = 7 + rng.normal(0, 0.5, parado.sum())
    vib[parado] = np.abs(rng.normal(0.1, 0.05, parado.sum()))
    est = np.where(parado, "PARO", "OPERANDO")
    sens.append(pd.DataFrame({"timestamp": ts, "maquina_id": m, "estado": est,
        "temp_calentador_c": temp.round(2), "tension_t1_cn": t1.round(2), "tension_t2_cn": t2.round(2),
        "velocidad_m_min": vel.round(1), "vibracion_mm_s": vib.round(3), "presion_aire_bar": pres.round(3),
        "consumo_kw": kw.round(2), "humedad_rel_pct": hum.round(1)}))
    # 5) producción por turno (MES)
    df = pd.DataFrame({"idx": idx_turno, "run": ~parado, "vel": vel, "h": h, "hum": hum})
    g = df.groupby("idx").agg(run=("run", "sum"), vel=("vel", "mean"), h=("h", "mean"), hmax=("h", "max"), hum=("hum", "mean"))
    nt = len(g)
    f_t = pd.DatetimeIndex(fecha_turno[::240]); tt = turno[::240]; fe = finde[::240]
    posiciones = np.where(fe, 0.88, 1.0)                              # cuadrilla reducida fin de semana
    min_op = g.run.values * PASO_MIN
    kg = 0.98 * min_op * (g.vel.values / 900).clip(0.9, 1.0) * posiciones * rng.normal(1, 0.03, nt) * 1.4
    tasa = defecto_base[m] + 0.09 * g.h.values + 0.06 * g.hmax.values ** 2 + 0.0008 * (g.hum.values - 60) + rng.normal(0, 0.006, nt)
    tasa = tasa.clip(0.005, 0.35)
    prod.append(pd.DataFrame({"Fecha": f_t.date, "MaquinaID": m, "Turno": tt,
        "Produccion_kg": kg.round(1), "Defectuoso_kg": (kg * tasa).round(1), "TiempoMuerto_min": (480 - min_op).astype(int)}))

S = pd.concat(sens, ignore_index=True)
P = pd.concat(prod, ignore_index=True)
E = pd.DataFrame(paros, columns=["maquina_id", "inicio", "fin", "tipo_paro", "causa"]).sort_values("inicio")

# operadores (como en CD1: un operador por máquina y turno, rotación semanal)
ops = pd.DataFrame({"OperadorID": [f"OP-{i:02d}" for i in range(1, 25)]})
semana = pd.to_datetime(P.Fecha).dt.isocalendar().week.astype(int)
P["OperadorID"] = [f"OP-{((t-1)*8 + (int(m[-2:])-1 + w) % 8) + 1:02d}" for t, m, w in zip(P.Turno, P.MaquinaID, semana)]

# ---------------- ensuciar la capa raw (errores típicos de exportación) ------------
n = len(S)
cols = ["temp_calentador_c", "tension_t1_cn", "tension_t2_cn", "velocidad_m_min", "vibracion_mm_s", "presion_aire_bar", "consumo_kw", "humedad_rel_pct"]
for c in cols:                                                   # 0.6 % nulos por sensor
    S.loc[rng.random(n) < 0.006, c] = np.nan
spk = rng.random(n) < 0.0012                                      # picos fuera de rango físico
S.loc[spk, "temp_calentador_c"] = rng.choice([999.9, -40.0, 0.0], spk.sum())
spk = rng.random(n) < 0.0008
S.loc[spk, "vibracion_mm_s"] = -1.0
# hueco de comunicación: M-03 sin datos 6 h el 2026-03-14
gap = (S.maquina_id == "M-03") & S.timestamp.between(pd.Timestamp("2026-03-14 08:00"), pd.Timestamp("2026-03-14 13:58"))
S = S[~gap].reset_index(drop=True); n = len(S)
# sensor congelado: presión de M-07 fija durante 24 h (2026-04-20)
fz = (S.maquina_id == "M-07") & S.timestamp.between(pd.Timestamp("2026-04-20 06:00"), pd.Timestamp("2026-04-21 05:58"))
S.loc[fz, "presion_aire_bar"] = 3.412
S["timestamp"] = S.timestamp.dt.strftime("%Y-%m-%d %H:%M:%S")      # formato de fecha mixto (1 %)
mix = rng.random(n) < 0.01
S.loc[mix, "timestamp"] = pd.to_datetime(S.loc[mix, "timestamp"]).dt.strftime("%d/%m/%Y %H:%M")
mid = rng.random(n) < 0.02                                         # IDs de máquina inconsistentes (2 %)
S.loc[mid, "maquina_id"] = [rng.choice([x.replace("-", ""), x.lower(), "M-" + str(int(x[-2:])) + " "]) for x in S.loc[mid, "maquina_id"]]
# duplicados por reenvío (0.3 %)
dup = S.sample(frac=0.003, random_state=SEED)
S = pd.concat([S, dup]).sort_index(kind="stable").reset_index(drop=True)

# MES: pocos problemas (como reporte digitado)
P.loc[rng.choice(len(P), 7, replace=False), "Defectuoso_kg"] = np.nan
P = pd.concat([P, P.sample(4, random_state=1)]).reset_index(drop=True)

os.makedirs(f"{OUT}/sensores", exist_ok=True); os.makedirs(f"{OUT}/mes", exist_ok=True); os.makedirs(f"{OUT}/cmms", exist_ok=True)
mes_col = S.timestamp.str.extract(r"^(\d{4}-\d{2})|^\d{2}/(\d{2})/(\d{4})")
S["_mes"] = mes_col[0].fillna(mes_col[2] + "-" + mes_col[1])
for k, d in S.groupby("_mes"):
    d.drop(columns="_mes").to_csv(f"{OUT}/sensores/sensores_{k}.csv.gz", index=False, compression="gzip")
P.to_csv(f"{OUT}/mes/produccion_turnos.csv", index=False)
E.to_csv(f"{OUT}/cmms/bitacora_paros.csv", index=False, date_format="%Y-%m-%d %H:%M:%S")
pd.DataFrame({"MaquinaID": MAQ, "Modelo": "Barmag eFK", "Nave": [nave[m] for m in MAQ],
              "Posiciones": 216, "AnioInstalacion": [2012, 2012, 2014, 2014, 2009, 2016, 2016, 2018]}).to_csv(f"{OUT}/mes/maquinas.csv", index=False)
print("sensores:", len(S), "| produccion:", len(P), "| paros:", len(E))
print(E.groupby(["tipo_paro"]).size())
