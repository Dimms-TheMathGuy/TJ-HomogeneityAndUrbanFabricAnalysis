"""RQ2 figure for the draft paper: urban-fabric gradient and cluster profile (preliminary).

Data: Villyan's final urban-fabric outputs (open data only), copied to data/external/villyan_data_final/.
Run from the project root:  python src/plot_rq2_urban_fabric.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "external" / "villyan_data_final"
OUT = ROOT / "outputs" / "urban_fabric_rq2_preliminary.png"

pca = pd.read_csv(D / "pca_scores.csv").set_index("station")
feat = pd.read_csv(D / "features_used.csv").set_index("station")
lab = pd.read_csv(D / "cluster_labels.csv").set_index("station")
cbd = lab["A-G_5"] == 1          # Villyan README: 1 = Karet, Rasuna Said, Senayan Bank DKI
jpo = feat.has_jpo == 1

F = ["road_density_5", "bcr_5", "meshedness_5", "share_major_5", "footprint_median_5",
     "share_large_footprint_5", "share_pedestrian_5", "poi_5"]
NAMES = ["road density", "BCR", "meshedness", "share major", "median footprint",
         "share large fp.", "share pedestrian", "POI"]
z = (feat[F] - feat[F].mean()) / feat[F].std()

fig, ax = plt.subplots(1, 2, figsize=(15, 6.6), constrained_layout=True)
for marker, sel, stype in [("o", jpo, "JPO station"), ("s", ~jpo, "at-grade station")]:
    for colour, grp, gname in [("tab:red", cbd, "separate cluster (A-G, k=2)"), ("tab:blue", ~cbd, "other 31")]:
        idx = (sel & grp)[lambda s: s].index
        if len(idx):
            ax[0].scatter(pca.loc[idx, "PC1_5"], pca.loc[idx, "PC2_5"], marker=marker, color=colour, s=60,
                          label=f"{gname}, {stype}")
for s, (x, y) in pca[["PC1_5", "PC2_5"]].iterrows():
    ax[0].annotate(s, (x, y), fontsize=7, xytext=(3, 3), textcoords="offset points")
ax[0].axhline(0, color="grey", lw=.5)
ax[0].axvline(0, color="grey", lw=.5)
ax[0].set(xlabel="UF PC1 (42%): high BCR ← → large footprints, dense meshed streets",
          ylabel="UF PC2 (19%): built-up local ← → arterial-dominated",
          title="Urban-fabric gradient, 5-min isochrone (7 features)")
ax[0].legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)

med = pd.DataFrame({"separate cluster (3)": z[cbd].median(), "other 31": z[~cbd].median()})
med.index = NAMES
med.plot.barh(ax=ax[1], color=["tab:red", "tab:blue"])
ax[1].axvline(0, color="k", lw=.5)
ax[1].set(xlabel="median z-score (0 = mean of 34 stations)", title="Feature profile of the two A-G clusters (8 clustering features)")
ax[1].invert_yaxis()
fig.suptitle("RQ2 urban fabric (companion study data, open data only) — PRELIMINARY")
fig.savefig(OUT, dpi=130)
print("saved", OUT.relative_to(ROOT))
