from __future__ import annotations
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
with (HERE / "paired.csv").open(newline="", encoding="utf-8") as f:
    paired = list(csv.DictReader(f))
with (HERE / "worker-rss.csv").open(newline="", encoding="utf-8") as f:
    rss_rows = list(csv.DictReader(f))
summary = json.loads((HERE / "summary.json").read_text(encoding="utf-8"))
assert len(paired) == 7 and len(rss_rows) == 28

fig, axes = plt.subplots(2, 2, figsize=(11.2, 8.0), constrained_layout=False)
fig.patch.set_facecolor("white")
fig.suptitle("SpinFlow reader timing and per-worker RSS", fontsize=15, color="black", y=0.985)
fig.text(0.5, 0.948,
         "One processed 2048 × 4096 F32 plane · n=7 matched pairs per panel · 1 vCPU · 4 GiB VM",
         ha="center", fontsize=9.5, color="#333333")


def draw_box(ax, x, stats, scale=1.0):
    q1 = stats["q1_linear"] * scale
    q3 = stats["q3_linear"] * scale
    med = stats["median"] * scale
    lo = stats["min"] * scale
    hi = stats["max"] * scale
    width = 0.26
    ax.add_patch(plt.Rectangle((x-width/2, q1), width, q3-q1,
                               facecolor="#eeeeee", edgecolor="#222222", linewidth=1.1, zorder=2))
    ax.plot([x-width/2, x+width/2], [med, med], color="black", linewidth=1.5, zorder=3)
    ax.plot([x, x], [lo, q1], color="#222222", linewidth=1.0, zorder=2)
    ax.plot([x, x], [q3, hi], color="#222222", linewidth=1.0, zorder=2)
    cap=width*0.55
    ax.plot([x-cap/2, x+cap/2], [lo,lo], color="#222222", linewidth=1.0, zorder=2)
    ax.plot([x-cap/2, x+cap/2], [hi,hi], color="#222222", linewidth=1.0, zorder=2)


def draw_pairs(ax, pairs, akey, bkey, scale=1.0):
    jitters=[(i-3)*0.014 for i in range(7)]
    for i,row in enumerate(pairs):
        a=float(row[akey])*scale; b=float(row[bkey])*scale; j=jitters[i]
        ax.plot([1+j,2+j],[a,b],color="#9b9b9b",linewidth=0.85,alpha=0.72,zorder=1)
        ax.scatter([1+j],[a],s=36,marker="o",facecolors="white",edgecolors="black",linewidths=1.1,zorder=4)
        ax.scatter([2+j],[b],s=36,marker="o",facecolors="black",edgecolors="black",linewidths=0.8,zorder=4)


def style(ax, title, ylabel):
    ax.set_title(title, loc="left", fontsize=11.5, color="black", pad=8)
    ax.set_ylabel(ylabel, fontsize=9.5, color="black")
    ax.set_xticks([1,2], ["A · 0.4.0b1", "B · private 0.4.0b2"])
    ax.set_xlim(0.68,2.32)
    ax.grid(axis="y", color="#dddddd", linewidth=0.65)
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", labelsize=8.5, colors="#222222")
    for spine in ax.spines.values(): spine.set_color("#555555")

panels=[
 (axes[0,0],"Fresh API read","api_read_elapsed_ms","fresh_api_read_elapsed_ms","read time (ms)",1.0),
 (axes[0,1],"Warm calls 1–5 median per worker","api_read_elapsed_ms","warm_later5_per_worker_median_ms","read time (ms)",1.0),
]
for ax,title,rowkey,pairmetric,ylabel,scale in panels:
    stats=summary["metrics"][pairmetric]["arm_summaries"]
    draw_box(ax,1,stats["A"],scale); draw_box(ax,2,stats["B"],scale)
    draw_pairs(ax,paired,f"A_{pairmetric}",f"B_{pairmetric}",scale)
    style(ax,title,ylabel)

for ax,cohort,title in [(axes[1,0],"fresh","Fresh worker peak RSS"),(axes[1,1],"warm","Warm worker peak RSS")]:
    stats=summary["worker_lifetime_peak_rss_kib"]["cohorts"][cohort]
    draw_box(ax,1,stats["A"],1/1024); draw_box(ax,2,stats["B"],1/1024)
    subset=[r for r in rss_rows if r["cohort"]==cohort]
    values={(int(r["pair"]),r["arm"]):float(r["worker_lifetime_peak_rss_kib"])/1024 for r in subset}
    draw_pairs(ax,[{"A":values[(i,"A")],"B":values[(i,"B")]} for i in range(1,8)],"A","B")
    style(ax,title,"wait4 lifetime peak RSS (MiB)")

handles=[Line2D([0],[0],marker="o",linestyle="none",markerfacecolor="white",markeredgecolor="black",label="A · public 0.4.0b1"),
         Line2D([0],[0],marker="o",linestyle="none",markerfacecolor="black",markeredgecolor="black",label="B · private 0.4.0b2")]
fig.legend(handles=handles,loc="lower center",ncol=2,frameon=False,fontsize=9,bbox_to_anchor=(0.5,0.065))
fig.text(0.5,0.025,
         "Points show all pairs; lines connect matched A/B workers. Boxes show Q1–Q3; whiskers show full min–max. "
         "Warm timing is the within-worker median of calls 1–5. RSS includes each worker’s setup/import/read/oracle lifetime; it is not aggregate application memory.",
         ha="center",va="bottom",fontsize=8,color="#333333",wrap=True)
fig.subplots_adjust(top=0.89,bottom=0.18,hspace=0.34,wspace=0.28)
fig.savefig(HERE/"timing-rss-paired.png",dpi=180,facecolor="white",metadata={"Title":"SpinFlow reader timing and per-worker RSS"})
fig.savefig(HERE/"timing-rss-paired.svg",facecolor="white",metadata={"Title":"SpinFlow reader timing and per-worker RSS"})
print("matplotlib",matplotlib.__version__,"points per panel",7,"files written")
