"""Hierarchical clustering of the stations, with a stability and a null-model check."""

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, fcluster, linkage
from scipy.spatial.distance import pdist, squareform
from sklearn.metrics import adjusted_rand_score, silhouette_score

K_RANGE = range(2, 8)
MIN_CLUSTER_SIZE = 3
MIN_STABLE_ARI = 0.6
N_BOOT = 500
N_NULL = 200


def screen(df: pd.DataFrame, priority: list[str], rho_max: float = 0.70):
    """Keep features in priority order and drop those with |rho| >= rho_max to a kept one.

    Returns the kept features and a table with the reason for every dropped one.
    """
    rho = df.corr(method="spearman")
    kept, rows = [], []
    for f in priority:
        repeats = [g for g in kept if abs(rho.loc[f, g]) >= rho_max]
        if df[f].nunique() <= 1:
            rows.append((f, False, "constant"))
        elif repeats:
            g = repeats[0]
            rows.append((f, False, f"redundant with {g} (rho = {rho.loc[f, g]:.2f})"))
        else:
            kept.append(f)
            rows.append((f, True, ""))
    return kept, pd.DataFrame(rows, columns=["feature", "kept", "reason"])


def zscore(X: pd.DataFrame) -> pd.DataFrame:
    return (X - X.mean()) / X.std(ddof=0)


def euclidean(X: pd.DataFrame, weights=None) -> np.ndarray:
    """Euclidean distance on z-scores. Weights sum to 1; equal weights change nothing."""
    Z = zscore(X).values
    if weights is not None:
        w = np.asarray(weights, dtype=float)
        Z = Z * np.sqrt(len(w) * w)
    return squareform(pdist(Z))


def gower(X: pd.DataFrame, weights=None) -> np.ndarray:
    """Gower distance: weighted mean of |difference| / range over the features."""
    A = X.values.astype(float)
    n_features = A.shape[1]
    w = np.ones(n_features) / n_features if weights is None else np.asarray(weights, dtype=float)
    span = A.max(axis=0) - A.min(axis=0)
    span[span == 0] = 1
    D = np.zeros((len(A), len(A)))
    for j in range(n_features):
        D += w[j] * np.abs(A[:, None, j] - A[None, :, j]) / span[j]
    D /= w.sum()
    np.fill_diagonal(D, 0)
    return D


# configuration -> distance function and linkage; Ward linkage needs Euclidean distances
CONFIGS = {"A": (euclidean, "ward"), "A-G": (gower, "average")}


def hac(D: np.ndarray, k: int, method: str) -> np.ndarray:
    """Labels 1..k of agglomerative clustering on a distance matrix."""
    return fcluster(linkage(squareform(D, checks=False), method=method), k, criterion="maxclust")


def bootstrap_ari(D, labels, method: str, rng, n_boot: int = N_BOOT) -> pd.DataFrame:
    """Agreement (adjusted Rand index) of the labels with those of resampled stations.

    One row per resample: the ARI and the positions of the drawn stations.
    """
    n, k = len(D), labels.max()
    rows = []
    for _ in range(n_boot):
        idx = np.unique(rng.choice(n, n, replace=True))
        if len(idx) > k:
            resampled = hac(D[np.ix_(idx, idx)], k, method)
            rows.append({"ari": adjusted_rand_score(labels[idx], resampled), "drawn": idx})
    return pd.DataFrame(rows)


def evaluate(X: pd.DataFrame, distance, method: str, rng, k_range=K_RANGE):
    """Silhouette, null95 and bootstrap stability for every k.

    null95 is the 95th percentile of the silhouette on data sets whose columns are shuffled
    independently. Returns the distance matrix and a table with one row per k.
    """
    D = distance(X)
    null = []
    for _ in range(N_NULL):
        shuffled = {c: rng.permutation(X[c].values) for c in X.columns}
        null.append(distance(pd.DataFrame(shuffled, index=X.index)))
    rows = {}
    for k in k_range:
        labels = hac(D, k, method)
        sizes = np.bincount(labels)[1:]
        ari = bootstrap_ari(D, labels, method, rng).ari
        null_sil = [silhouette_score(N, hac(N, k, method), metric="precomputed") for N in null]
        rows[k] = {
            "silhouette": silhouette_score(D, labels, metric="precomputed"),
            "null95": np.percentile(null_sil, 95),
            "sizes": sorted(sizes.tolist(), reverse=True),
            "min_size": int(sizes.min()),
            "boot_ARI_median": np.median(ari),
            "boot_ARI_p10": np.percentile(ari, 10),
        }
    ev = pd.DataFrame.from_dict(rows, orient="index").rename_axis("k")
    ev["above_null"] = ev.silhouette > ev.null95
    return D, ev


def pick_k(ev: pd.DataFrame) -> tuple[int, str]:
    """Admissible k (clusters large enough and stable) with the highest silhouette.

    If no k is admissible, the stability and then the size condition is dropped, and the returned
    text says so.
    """
    large = ev.min_size >= MIN_CLUSTER_SIZE
    stable = ev.boot_ARI_median >= MIN_STABLE_ARI
    if (large & stable).any():
        return int(ev[large & stable].silhouette.idxmax()), "admissible"
    if large.any():
        return int(ev[large].silhouette.idxmax()), "no stable k"
    return int(ev.silhouette.idxmax()), "no k with large enough clusters"


def summary_row(ev: pd.DataFrame, k: int) -> dict:
    """The evaluation of the chosen k, for comparison tables."""
    cols = ["sizes", "silhouette", "null95", "above_null", "boot_ARI_median", "boot_ARI_p10"]
    return {"k": k, **ev.loc[k, cols].to_dict()}


def small_clusters(labels, names) -> str:
    """Members of all clusters except the largest one."""
    s = pd.Series(labels, index=names)
    largest = s.value_counts().idxmax()
    return " | ".join(", ".join(g.index) for k, g in s.groupby(s) if k != largest)


def plot_dendrogram(ax, D, method: str, names, k: int) -> None:
    """Dendrogram with a dashed line at the cut into k clusters."""
    L = linkage(squareform(D, checks=False), method=method)
    cut = (L[-k, 2] + L[-k + 1, 2]) / 2
    dendrogram(
        L, labels=list(names), color_threshold=cut, leaf_rotation=90, leaf_font_size=7, ax=ax
    )
    ax.axhline(cut, color="k", ls="--", lw=0.8)


def profile(X: pd.DataFrame, labels) -> pd.DataFrame:
    """Median of every feature per cluster (share of ones for binary features) and its members."""

    def centre(s):
        return s.mean() if set(s.dropna().unique()) <= {0, 0.5, 1} else s.median()

    g = X.groupby(pd.Series(labels, index=X.index, name="cluster"))
    table = g.agg(centre)
    table.insert(0, "n_stations", g.size())
    table["stations"] = [", ".join(X.index[labels == k]) for k in table.index]
    return table
