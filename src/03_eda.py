"""03_eda.py - Análisis exploratorio sobre las capas silver y gold. Genera figuras (figs/) y eda_resumen.json"""
import sys, json, glob, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
RAW, CUR, FIG = (sys.argv[1:4] if len(sys.argv) > 3 else ("data/raw", "data/curated", "figs"))
AZ, NAR, GR, TX, TX2 = "#257de0", "#f47230", "#b8c4d0", "#191919", "#666666"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#999999", "axes.labelcolor": TX2, "xtick.color": TX2, "ytick.color": TX2, "axes.grid": True,
    "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.titlecolor": TX, "axes.titlelocation": "left", "figure.dpi": 200, "savefig.bbox": "tight"})
R = {}
g = pd.read_parquet(f"{CUR}/gold_maquina_turno")
g["fecha_turno"] = pd.to_datetime(g.fecha_turno)
s = pd.read_parquet(f"{CUR}/silver_sensores"); s["ts"] = pd.to_datetime(s.ts)
paros = pd.read_csv(f"{RAW}/cmms/bitacora_paros.csv", parse_dates=["inicio", "fin"])
R["gold_filas"] = len(g); R["gold_cols"] = g.shape[1]; R["silver_filas"] = len(s)
R["positivos_pct"] = round(g.evento_critico_sig.mean() * 100, 1)

# --- 1. tasa de defecto por máquina
d = g.groupby("maquina_id")[["Defectuoso_kg", "Produccion_kg"]].sum(); d = (d.Defectuoso_kg / d.Produccion_kg * 100).round(2)
R["defecto_maquina"] = d.to_dict(); R["defecto_otras"] = round(g[g.maquina_id != "M-05"].Defectuoso_kg.sum() / g[g.maquina_id != "M-05"].Produccion_kg.sum() * 100, 2)
fig, ax = plt.subplots(figsize=(6.2, 2.6))
ax.bar(d.index, d.values, color=[NAR if m == "M-05" else AZ for m in d.index], width=0.6)
for x, v in zip(d.index, d.values): ax.text(x, v + 0.08, f"{v:.1f}%", ha="center", fontsize=8, color=TX)
ax.axhline(R["defecto_otras"], color=TX2, lw=1, ls="--"); ax.text(-0.45, R["defecto_otras"] + 0.9, f"promedio de las otras 7: {R['defecto_otras']:.1f}%", ha="left", fontsize=7.5, color=TX2)
ax.set_ylim(0, d.max() * 1.18); ax.set_ylabel("% de kg defectuosos"); ax.set_title("Tasa de defecto por máquina (ene–jun 2026)"); ax.grid(axis="x", visible=False)
fig.savefig(f"{FIG}/fig1_defecto_maquina.png"); plt.close()

# --- 2. tiempo muerto por turno y tipo de paro
tm = g.groupby("turno").TiempoMuerto_min.mean().round(1); R["tm_turno"] = tm.to_dict()
paros["dur"] = (paros.fin - paros.inicio).dt.total_seconds() / 60
paros["turno"] = (((paros.inicio - pd.Timedelta(hours=6)).dt.hour // 8) + 1)
R["dur_correctivo_turno"] = paros[paros.tipo_paro == "Correctivo"].groupby("turno").dur.mean().round(1).to_dict()
R["dur_operativo_turno"] = paros[paros.tipo_paro == "Operativo"].groupby("turno").dur.mean().round(1).to_dict()
comp = paros.groupby(["turno", "tipo_paro"]).dur.sum().unstack(fill_value=0) / (181 * 8)
fig, ax = plt.subplots(figsize=(6.2, 2.5)); left = np.zeros(3)
cols = {"Operativo": AZ, "Correctivo": NAR, "Preventivo": "#00b894"}
for k in ["Operativo", "Correctivo", "Preventivo"]:
    v = comp[k].values; ax.barh([f"Turno {i}" for i in comp.index], v, left=left, color=cols[k], height=0.55, label=k, edgecolor="white", linewidth=1.5); left += v
for i, v in enumerate(left): ax.text(v + 0.6, i, f"{v:.1f} min", va="center", fontsize=8, color=TX)
ax.invert_yaxis(); ax.set_xlabel("minutos de paro promedio por máquina-turno"); ax.set_title("Tiempo muerto por turno y tipo de paro")
ax.legend(frameon=False, ncol=3, loc="upper center", fontsize=8, bbox_to_anchor=(0.5, -0.28)); ax.grid(axis="y", visible=False); ax.set_xlim(0, left.max() * 1.15)
fig.savefig(f"{FIG}/fig2_tiempo_muerto_turno.png"); plt.close()

# --- 3. producción por día de la semana
dias = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
g["dow"] = g.fecha_turno.dt.day_of_week
pdw = g.groupby("dow").Produccion_kg.mean()
R["prod_semana"] = round(g[g.fin_de_semana == 0].Produccion_kg.mean(), 0); R["prod_finde"] = round(g[g.fin_de_semana == 1].Produccion_kg.mean(), 0)
R["dif_finde_pct"] = round((R["prod_finde"] / R["prod_semana"] - 1) * 100, 1)
fig, ax = plt.subplots(figsize=(6.2, 2.4))
ax.bar(dias, pdw.values, color=[NAR if i >= 5 else AZ for i in range(7)], width=0.6)
for i, v in enumerate(pdw.values): ax.text(i, v + 8, f"{v:.0f}", ha="center", fontsize=8, color=TX)
ax.set_ylabel("kg por máquina-turno"); ax.set_title("Producción promedio por día de la semana"); ax.set_ylim(0, pdw.max() * 1.15); ax.grid(axis="x", visible=False)
fig.savefig(f"{FIG}/fig3_produccion_dia.png"); plt.close()

# --- 4. firma de los sensores antes de una falla (correctivo), por tipo de falla
corr = paros[paros.tipo_paro == "Correctivo"].reset_index(drop=True)
sens_tipo = {"Calentador": ("temp_calentador_c", "|desvío| temperatura (°C)"), "Tensión": ("tension_t1_cn", "desv. estándar tensión T1 (cN)"),
             "Rodamiento": ("vibracion_mm_s", "vibración (mm/s)"), "Aire/Entrelazado": ("presion_aire_bar", "presión de aire (bar)")}
s_op = s[s.operando == 1].set_index("ts").sort_index()
fig, axs = plt.subplots(1, 4, figsize=(7.2, 2.2))
R["n_correctivos_tipo"] = corr.causa.value_counts().to_dict()
for ax, (tipo, (c, lab)) in zip(axs, sens_tipo.items()):
    curvas = []
    for _, r in corr[corr.causa == tipo].iterrows():
        x = s_op[s_op.maquina_id == r.maquina_id].loc[r.inicio - pd.Timedelta(hours=48): r.inicio - pd.Timedelta(minutes=2), c]
        if len(x) < 100: continue
        hrs = ((x.index - r.inicio).total_seconds() / 3600).astype(int)
        if tipo == "Calentador": v = (x - 210).abs().groupby(hrs).mean()
        elif tipo == "Tensión": v = x.groupby(hrs).std()
        else: v = x.groupby(hrs).mean()
        curvas.append(v.reindex(range(-47, 0)))
    m = pd.concat(curvas, axis=1).mean(axis=1)
    ax.plot(m.index, m.values, color=AZ, lw=2); ax.set_title(tipo, fontsize=8.5); ax.set_xlabel("horas antes de la falla", fontsize=7.5)
    ax.set_ylabel(lab, fontsize=7); ax.tick_params(labelsize=7); ax.set_xticks([-48, -24, 0])
    R[f"firma_{tipo}"] = {"h-47": round(m.iloc[0], 3), "h-1": round(m.iloc[-1], 3), "n": len(curvas)}
fig.suptitle("Comportamiento promedio de sensores en las 48 h previas a un paro correctivo", x=0.01, ha="left", fontsize=10, fontweight="bold", color=TX)
fig.tight_layout(); fig.savefig(f"{FIG}/fig4_firma_falla.png"); plt.close()

# --- 5. variables por clase objetivo
feats = ["vibracion_mm_s_media", "vibracion_mm_s_max", "vibracion_pendiente_h", "temp_desvio_max", "temp_calentador_c_std",
         "tension_t1_cn_std", "presion_aire_bar_media", "presion_aire_bar_std", "velocidad_m_min_media", "consumo_kw_media",
         "humedad_rel_pct_media", "tasa_defecto", "TiempoMuerto_min", "n_paros_operativos", "fin_de_semana", "turno"]
cor = g[feats + ["evento_critico_sig"]].corr()["evento_critico_sig"].drop("evento_critico_sig").sort_values()
R["corr_objetivo"] = cor.round(3).to_dict()
fig, ax = plt.subplots(figsize=(6.2, 3.6))
ax.barh(cor.index, cor.values, color=[NAR if v < 0 else AZ for v in cor.values], height=0.6)
for i, v in enumerate(cor.values): ax.text(v + (0.008 if v >= 0 else -0.008), i, f"{v:.2f}", va="center", ha="left" if v >= 0 else "right", fontsize=7.5, color=TX)
ax.axvline(0, color="#999999", lw=0.8); ax.set_xlabel("correlación con evento crítico en el siguiente turno"); ax.set_title("Relación de cada variable del turno con el objetivo")
ax.tick_params(axis="y", labelsize=7.5); ax.grid(axis="y", visible=False); ax.set_xlim(cor.min() - 0.08, cor.max() + 0.1)
fig.savefig(f"{FIG}/fig5_correlacion_objetivo.png"); plt.close()

fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.3))
for ax, (c, lab) in zip(axs, [("vibracion_mm_s_max", "vibración máx. (mm/s)"), ("tension_t1_cn_std", "desv. est. tensión T1 (cN)"), ("tasa_defecto", "tasa de defecto actual")]):
    data = [g.loc[g.evento_critico_sig == k, c].dropna() for k in (0, 1)]
    bp = ax.boxplot(data, tick_labels=["Normal", "Evento crítico"], widths=0.5, patch_artist=True, showfliers=False, medianprops=dict(color=TX, lw=1.5))
    for p, col in zip(bp["boxes"], [AZ, NAR]): p.set_facecolor(col); p.set_alpha(0.85); p.set_edgecolor("white")
    ax.set_title(lab, fontsize=8.5); ax.tick_params(labelsize=7.5); ax.grid(axis="x", visible=False)
    R[f"mediana_{c}"] = [round(x.median(), 4) for x in data]
fig.suptitle("Turno actual según lo que ocurre en el siguiente turno", x=0.01, ha="left", fontsize=10, fontweight="bold", color=TX)
fig.tight_layout(); fig.savefig(f"{FIG}/fig6_boxplot_clases.png"); plt.close()

# --- 7. balance de clases por máquina
bal = g.groupby("maquina_id").evento_critico_sig.mean() * 100; R["positivos_maquina"] = bal.round(1).to_dict()
R["positivos_mes"] = (g.groupby(g.fecha_turno.dt.strftime("%Y-%m")).evento_critico_sig.mean() * 100).round(1).to_dict()
fig, ax = plt.subplots(figsize=(6.2, 2.3))
ax.bar(bal.index, bal.values, color=[NAR if m == "M-05" else AZ for m in bal.index], width=0.6)
for x, v in zip(bal.index, bal.values): ax.text(x, v + 0.6, f"{v:.1f}%", ha="center", fontsize=8, color=TX)
ax.set_ylabel("% de turnos"); ax.set_title("Turnos seguidos de un evento crítico, por máquina (clase positiva)"); ax.grid(axis="x", visible=False); ax.set_ylim(0, bal.max() * 1.2)
fig.savefig(f"{FIG}/fig7_balance_clases.png"); plt.close()

# --- 8. limpieza: temperatura antes / después
b = pd.concat([pd.read_csv(f, usecols=["temp_calentador_c", "vibracion_mm_s"]) for f in sorted(glob.glob(f"{RAW}/sensores/*.csv.gz"))])
R["bronze_temp_min_max"] = [b.temp_calentador_c.min(), b.temp_calentador_c.max()]; R["silver_temp_min_max"] = [round(s.temp_calentador_c.min(), 2), round(s.temp_calentador_c.max(), 2)]
R["bronze_vib_min"] = b.vibracion_mm_s.min(); R["silver_vib_min"] = round(s.vibracion_mm_s.min(), 3)
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.2))
axs[0].hist(b.temp_calentador_c.dropna(), bins=120, color=GR); axs[0].set_yscale("log"); axs[0].set_title("Antes (bronze)", fontsize=8.5); axs[0].set_xlabel("temp. calentador (°C)")
axs[1].hist(s.temp_calentador_c.dropna(), bins=80, color=AZ); axs[1].set_yscale("log"); axs[1].set_title("Después (silver)", fontsize=8.5); axs[1].set_xlabel("temp. calentador (°C)")
for a in axs: a.set_ylabel("lecturas (escala log)", fontsize=7.5); a.tick_params(labelsize=7.5)
fig.suptitle("Efecto de la limpieza sobre la temperatura del calentador", x=0.01, ha="left", fontsize=10, fontweight="bold", color=TX)
fig.tight_layout(); fig.savefig(f"{FIG}/fig8_limpieza_temp.png"); plt.close()

# --- descriptivos
desc = g[["Produccion_kg", "Defectuoso_kg", "tasa_defecto", "TiempoMuerto_min", "vibracion_mm_s_media", "temp_calentador_c_media",
          "tension_t1_cn_media", "presion_aire_bar_media", "velocidad_m_min_media", "consumo_kw_media"]].describe().T[["mean", "std", "min", "50%", "max"]].round(2)
desc.to_csv(f"{CUR}/descriptivos_gold.csv"); R["descriptivos"] = desc.to_dict(orient="index")
R["corr_vib_defecto"] = round(g[["vibracion_mm_s_media", "tasa_defecto"]].corr().iloc[0, 1], 3)
R["n_operadores"] = g.OperadorID.nunique()
json.dump(R, open(f"{CUR}/eda_resumen.json", "w"), indent=1, ensure_ascii=False, default=float)
print(json.dumps(R, indent=1, ensure_ascii=False, default=float))
