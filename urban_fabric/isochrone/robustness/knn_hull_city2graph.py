"""k-nearest-neighbour concave hull (Moreira & Santos, 2007), copied from City2Graph 1.1.0.

Source: https://github.com/c2g-dev/city2graph, city2graph/utils/spatial.py and _processing.py
(Sato et al., 2026). The functions are unchanged. The copy is used only when City2Graph itself
cannot be installed, because version 1.0 and later need Python 3.12.

Copyright (c) 2025-2026, Yuta Sato & City2Graph developers. BSD 3-Clause License, see
LICENSES/city2graph-BSD-3-Clause.txt.
"""
from __future__ import annotations

import typing
from dataclasses import dataclass
import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.geometry import MultiPoint
from shapely.geometry import MultiPolygon
from shapely.geometry import Point
from shapely.geometry import Polygon
from collections.abc import Iterator


_HULL_NEIGHBOR_CACHE_BYTES = 8388608
_KNN_HULL_MAX_ATTEMPTS = 50


# from city2graph/_processing.py
def row_batches(rows: int, columns: int) -> Iterator[slice]:
    """
    Generate bounded slices in original row order.

    A single row may exceed the byte budget; rows are never truncated.

    Parameters
    ----------
    rows : int
        Total number of rows.
    columns : int
        Number of float64 values per row.

    Yields
    ------
    slice
        Contiguous row slice containing at most 256 rows.
    """
    size = max(1, min(256, (8 * 1024 * 1024) // max(8 * columns, 1)))
    for start in range(0, rows, size):
        yield slice(start, min(start + size, rows))


@dataclass(slots=True)
class _HullWalkState:
    """
    Mutable state for a single greedy concave-hull walk.

    The state tracks accepted edge endpoints and their axis-aligned bounds so
    edge intersection checks can run fully vectorized in NumPy.
    """

    seg_starts: np.ndarray
    seg_ends: np.ndarray
    seg_bounds_min: np.ndarray
    seg_bounds_max: np.ndarray
    segment_count: int
    neighbor_cache: dict[int, np.ndarray]

    @classmethod
    def create(
        cls, max_segments: int, *, neighbor_cache: dict[int, np.ndarray] | None = None
    ) -> "_HullWalkState":
        """
        Build an empty walk state with preallocated segment-bound arrays.

        This initializer centralizes array allocation and optional cache wiring
        so each hull trace starts from a predictable memory layout.

        Parameters
        ----------
        max_segments : int
            Upper bound for the number of segments expected during one hull
            trace. The preallocated arrays are sized from this value.
        neighbor_cache : dict[int, np.ndarray] or None, optional
            Optional shared cache for KDTree neighbor index lookups.

        Returns
        -------
        _HullWalkState
            Initialized state ready for a hull walk.
        """
        return cls(
            seg_starts=np.empty((max_segments, 2), dtype=float),
            seg_ends=np.empty((max_segments, 2), dtype=float),
            seg_bounds_min=np.empty((max_segments, 2), dtype=float),
            seg_bounds_max=np.empty((max_segments, 2), dtype=float),
            segment_count=0,
            neighbor_cache={} if neighbor_cache is None else neighbor_cache,
        )

    def append_segment(self, start: np.ndarray, end: np.ndarray) -> None:
        """
        Append an accepted hull segment and cache its endpoints and bbox.

        Raw endpoint coordinates and min/max bounds are written into
        preallocated arrays so intersection checks stay fully vectorized.

        Parameters
        ----------
        start : np.ndarray
            Segment start coordinate as a length-2 array.
        end : np.ndarray
            Segment end coordinate as a length-2 array.
        """
        if self.segment_count >= len(self.seg_bounds_min):
            grow_by = max(1, len(self.seg_bounds_min))
            grow = np.empty((grow_by, 2), dtype=float)
            self.seg_starts = np.vstack([self.seg_starts, grow])
            self.seg_ends = np.vstack([self.seg_ends, grow.copy()])
            self.seg_bounds_min = np.vstack([self.seg_bounds_min, grow.copy()])
            self.seg_bounds_max = np.vstack([self.seg_bounds_max, grow.copy()])
        self.seg_starts[self.segment_count] = start
        self.seg_ends[self.segment_count] = end
        self.seg_bounds_min[self.segment_count] = np.minimum(start, end)
        self.seg_bounds_max[self.segment_count] = np.maximum(start, end)
        self.segment_count += 1

    def bounds_min_view(self) -> np.ndarray:
        """
        Return the populated minimum bounds view.

        This slices the preallocated bounds array to only the rows associated
        with currently accepted segments.

        Returns
        -------
        np.ndarray
            Array of shape ``(segment_count, 2)`` with per-segment minimum
            coordinates.
        """
        return self.seg_bounds_min[: self.segment_count]

    def bounds_max_view(self) -> np.ndarray:
        """
        Return the populated maximum bounds view.

        This slices the preallocated bounds array to only the rows associated
        with currently accepted segments.

        Returns
        -------
        np.ndarray
            Array of shape ``(segment_count, 2)`` with per-segment maximum
            coordinates.
        """
        return self.seg_bounds_max[: self.segment_count]

    def starts_view(self) -> np.ndarray:
        """
        Return the populated segment start-point view.

        This slices the preallocated endpoint array to only the rows
        associated with currently accepted segments.

        Returns
        -------
        np.ndarray
            Array of shape ``(segment_count, 2)`` with per-segment start
            coordinates.
        """
        return self.seg_starts[: self.segment_count]

    def ends_view(self) -> np.ndarray:
        """
        Return the populated segment end-point view.

        This slices the preallocated endpoint array to only the rows
        associated with currently accepted segments.

        Returns
        -------
        np.ndarray
            Array of shape ``(segment_count, 2)`` with per-segment end
            coordinates.
        """
        return self.seg_ends[: self.segment_count]


def _cross_2d(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """
    Compute the scalar 2D cross product with broadcasting.

    This replaces ``np.cross`` for 2D inputs, whose 2D-vector support is
    deprecated since NumPy 2.0.

    Parameters
    ----------
    a : np.ndarray
        First vector(s), last axis of size 2.
    b : np.ndarray
        Second vector(s), last axis of size 2.

    Returns
    -------
    np.ndarray
        Scalar cross products ``a.x * b.y - a.y * b.x``.
    """
    return np.asarray(a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0])


def _closing_touch_allowed_mask(
    start: np.ndarray,
    end: np.ndarray,
    hit_starts: np.ndarray,
    hit_ends: np.ndarray,
    hit_indices: np.ndarray,
) -> np.ndarray:
    """
    Identify allowed single-point contacts for the loop-closing edge.

    The closing edge is permitted to meet the first hull segment in exactly
    one point. Only a collinear overlap of positive length (a shared line
    section rather than a point) still invalidates the edge, mirroring the
    previous ``isinstance(intersection, Point)`` check.

    Parameters
    ----------
    start : np.ndarray
        Start coordinate of the closing edge as a length-2 array.
    end : np.ndarray
        End coordinate of the closing edge (the hull start vertex).
    hit_starts : np.ndarray
        Start coordinates of bbox-filtered hull segments, shape ``(n, 2)``.
    hit_ends : np.ndarray
        End coordinates of bbox-filtered hull segments, shape ``(n, 2)``.
    hit_indices : np.ndarray
        Original hull segment indices of the bbox-filtered segments.

    Returns
    -------
    np.ndarray
        Boolean mask of shape ``(n,)`` that is ``True`` where an intersection
        should be tolerated.
    """
    is_first_segment = hit_indices == 0
    if not bool(np.any(is_first_segment)):
        return np.zeros(len(hit_indices), dtype=bool)

    seg_dirs = hit_ends - hit_starts
    new_dir = end - start
    collinear = (
        (_cross_2d(seg_dirs, start - hit_starts) == 0)
        & (_cross_2d(seg_dirs, end - hit_starts) == 0)
        & (_cross_2d(new_dir, seg_dirs) == 0)
    )

    # Positive-length overlap of the two collinear segments along the
    # dominant axis means the intersection is a LineString, not a Point.
    axis = np.where(
        np.abs(hit_ends[:, 0] - hit_starts[:, 0]) >= np.abs(hit_ends[:, 1] - hit_starts[:, 1]),
        0,
        1,
    )
    idx = np.arange(len(hit_starts))
    seg_lo = np.minimum(hit_starts[idx, axis], hit_ends[idx, axis])
    seg_hi = np.maximum(hit_starts[idx, axis], hit_ends[idx, axis])
    edge_lo = np.minimum(start[axis], end[axis])
    edge_hi = np.maximum(start[axis], end[axis])
    overlap = np.minimum(seg_hi, edge_hi) - np.maximum(seg_lo, edge_lo)

    point_contact = ~(collinear & (overlap > 0))
    return typing.cast("np.ndarray", is_first_segment & point_contact)


def _edges_valid_block(
    start: np.ndarray,
    ends: np.ndarray,
    closing_mask: np.ndarray,
    hull_state: _HullWalkState,
) -> np.ndarray:
    """
    Validate a batch of candidate edges against the accepted hull segments.

    All candidate edges share the same start vertex. An edge is invalid when
    it intersects any existing hull segment, except that the loop-closing
    edge may touch the first hull segment in a single point.

    Parameters
    ----------
    start : np.ndarray
        Shared start coordinate of the candidate edges as a length-2 array.
    ends : np.ndarray
        Candidate end coordinates with shape ``(m, 2)``.
    closing_mask : np.ndarray
        Boolean mask of shape ``(m,)`` flagging candidates that close the
        hull loop back to the start vertex.
    hull_state : _HullWalkState
        Accepted hull segments with cached endpoints and bounds.

    Returns
    -------
    np.ndarray
        Boolean mask of shape ``(m,)`` that is ``True`` for valid edges.
    """
    seg_bounds_min = hull_state.bounds_min_view()
    seg_bounds_max = hull_state.bounds_max_view()

    # Prefilter segments against the union bbox of all candidate edges.
    union_min = np.minimum(ends.min(axis=0), start)
    union_max = np.maximum(ends.max(axis=0), start)
    overlap = np.flatnonzero(
        np.all((seg_bounds_max >= union_min) & (seg_bounds_min <= union_max), axis=1)
    )
    if len(overlap) == 0:
        return np.ones(len(ends), dtype=bool)

    seg_starts = hull_state.starts_view()[overlap]
    seg_ends = hull_state.ends_view()[overlap]
    seg_dirs = seg_ends - seg_starts
    new_dirs = ends - start

    # Orientation terms; d1 depends only on the shared start vertex.
    d1 = _cross_2d(seg_dirs, start - seg_starts)
    d2 = _cross_2d(seg_dirs[np.newaxis], ends[:, np.newaxis, :] - seg_starts[np.newaxis])
    d3 = _cross_2d(new_dirs[:, np.newaxis, :], (seg_starts - start)[np.newaxis])
    d4 = _cross_2d(new_dirs[:, np.newaxis, :], (seg_ends - start)[np.newaxis])

    proper = (d1[np.newaxis] * d2 < 0) & (d3 * d4 < 0)

    seg_lo = np.minimum(seg_starts, seg_ends)
    seg_hi = np.maximum(seg_starts, seg_ends)
    start_on = (d1 == 0) & np.all((start >= seg_lo) & (start <= seg_hi), axis=1)
    ends_on = (d2 == 0) & np.all(
        (ends[:, np.newaxis, :] >= seg_lo[np.newaxis])
        & (ends[:, np.newaxis, :] <= seg_hi[np.newaxis]),
        axis=2,
    )
    edge_lo = np.minimum(ends, start)[:, np.newaxis, :]
    edge_hi = np.maximum(ends, start)[:, np.newaxis, :]
    seg_starts_on = (d3 == 0) & np.all(
        (seg_starts[np.newaxis] >= edge_lo) & (seg_starts[np.newaxis] <= edge_hi), axis=2
    )
    seg_ends_on = (d4 == 0) & np.all(
        (seg_ends[np.newaxis] >= edge_lo) & (seg_ends[np.newaxis] <= edge_hi), axis=2
    )

    intersects = proper | start_on[np.newaxis] | ends_on | seg_starts_on | seg_ends_on

    # Allow the loop-closing edge to touch the first hull segment in a single
    # point (shared start vertex or transversal crossing); only a collinear
    # overlap of positive length still invalidates it.
    closing_rows = np.flatnonzero(closing_mask)
    first_seg_pos = np.flatnonzero(overlap == 0)
    if len(closing_rows) and len(first_seg_pos):
        for row in closing_rows:
            allowed = _closing_touch_allowed_mask(
                start,
                ends[row],
                seg_starts[first_seg_pos],
                seg_ends[first_seg_pos],
                overlap[first_seg_pos],
            )
            intersects[row, first_seg_pos] &= ~allowed

    return typing.cast("np.ndarray", ~np.any(intersects, axis=1))


def _edges_valid_batch(
    start: np.ndarray,
    ends: np.ndarray,
    closing_mask: np.ndarray,
    hull_state: _HullWalkState,
) -> np.ndarray:
    """
    Validate hull candidates in bounded batches.

    Candidate blocks retain original order and use the same exact intersection predicates.

    Parameters
    ----------
    start : numpy.ndarray
        Shared candidate start coordinate.
    ends : numpy.ndarray
        Candidate endpoint coordinates.
    closing_mask : numpy.ndarray
        Whether each edge closes the hull.
    hull_state : _HullWalkState
        Previously accepted hull segments.

    Returns
    -------
    numpy.ndarray
        Boolean validity mask in candidate order.
    """
    valid = np.empty(len(ends), dtype=bool)
    for batch in row_batches(len(ends), max(1, hull_state.segment_count * 8)):
        valid[batch] = _edges_valid_block(start, ends[batch], closing_mask[batch], hull_state)
    return valid


def _find_best_candidate(
    coords: np.ndarray,
    current_idx: int,
    candidates: list[int],
    prev_vec: np.ndarray,
    hull_indices: list[int],
    start_idx: int,
    hull_state: _HullWalkState | None = None,
) -> int | None:
    """
    Find the best candidate point with the largest right-turn angle.

    This function evaluates a list of candidate points by calculating the angle
    deviation from the previous vector. It prioritizes points that form the sharpest
    right turn (largest inner angle) to ensure the hull wraps tightly around the shape.

    Parameters
    ----------
    coords : np.ndarray
        Array of all point coordinates.
    current_idx : int
        Index of the current point in the hull.
    candidates : list[int]
        List of indices of candidate points.
    prev_vec : np.ndarray
        Vector of the previous edge in the hull.
    hull_indices : list[int]
        List of indices currently in the hull.
    start_idx : int
        Index of the starting point of the hull.
    hull_state : _HullWalkState or None, optional
        Cached hull edges and segment bounds used to prevent self-intersections.

    Returns
    -------
    int or None
        The index of the best candidate, or None if no valid candidate found.
    """
    current_pos = coords[current_idx]
    candidate_pos = coords[candidates]

    # Calculate vectors and normalize
    vecs = (candidate_pos - current_pos).astype(float)
    norms = np.linalg.norm(vecs, axis=1)

    # Filter zero-length vectors
    valid_mask = norms > 0
    if not np.any(valid_mask):
        return None

    vecs = vecs[valid_mask]
    candidates_array = np.asarray(candidates, dtype=int)[valid_mask]
    vecs /= norms[valid_mask][:, np.newaxis]

    # Calculate angles relative to previous vector
    prev_angle = np.arctan2(prev_vec[1], prev_vec[0])
    angles = np.arctan2(vecs[:, 1], vecs[:, 0])

    # Calculate angle difference (preference for right turns / largest inner angle)
    # We want the point that is "most right" relative to our current direction
    diffs = (angles - prev_angle + np.pi) % (2 * np.pi) - np.pi
    sorted_indices = np.argsort(diffs)

    if hull_state is None:
        hull_state = _HullWalkState.create(max(0, len(hull_indices) - 2))

    if hull_state.segment_count == 0:
        return int(candidates_array[sorted_indices[0]])

    # Validate candidates in blocks so the segment-intersection test runs as
    # a single vectorized operation per block instead of one Python call per
    # candidate. The first valid candidate in preference order wins.
    ordered = candidates_array[sorted_indices]
    block_size = 32
    for block_start in range(0, len(ordered), block_size):
        block = ordered[block_start : block_start + block_size]
        valid = _edges_valid_batch(
            start=current_pos.astype(float),
            ends=coords[block].astype(float),
            closing_mask=block == start_idx,
            hull_state=hull_state,
        )
        hits = np.flatnonzero(valid)
        if len(hits):
            return int(block[hits[0]])

    return None


class _HullNeighborCache(dict[int, np.ndarray]):
    """
    Bound retained neighbours while preserving query sizes and tie ordering.

    Evicted arrays can be recomputed with the same query size, including ties.
    """

    def __init__(self) -> None:
        """
        Initialise cache accounting.

        Query sizes survive eviction so subsequent queries retain their ordering.
        """
        super().__init__()
        self.sizes: dict[int, int] = {}
        self.nbytes = 0

    def __setitem__(self, key: int, value: np.ndarray) -> None:
        """
        Store neighbours within the cache budget.

        Query sizes are recorded even when the corresponding array is evicted.

        Parameters
        ----------
        key : int
            Point position used as a query origin.
        value : numpy.ndarray
            Ordered neighbour positions returned by the spatial index.
        """
        self.sizes[key] = len(value)
        previous = self.pop(key, None)
        if previous is not None:
            self.nbytes -= previous.nbytes
        budget = _HULL_NEIGHBOR_CACHE_BYTES
        while self and self.nbytes + value.nbytes > budget:
            self.nbytes -= self.pop(next(iter(self))).nbytes
        if value.nbytes <= budget:
            super().__setitem__(key, value)
            self.nbytes += value.nbytes


def _find_next_hull_point(
    tree: cKDTree,
    coords: np.ndarray,
    current_idx: int,
    k: int,
    prev_vec: np.ndarray,
    hull_indices: list[int],
    start_idx: int,
    visited: set[int],
    n_points: int,
    hull_state: _HullWalkState | None = None,
) -> int | None:
    """
    Find the next point in the concave hull.

    This helper function queries the KDTree for nearest neighbors and iterates through
    candidates to find the best next point that satisfies the concave hull criteria.
    It handles increasing k if no valid candidate is found initially.

    Parameters
    ----------
    tree : scipy.spatial.cKDTree
        The KDTree for nearest neighbor search.
    coords : np.ndarray
        Array of all point coordinates.
    current_idx : int
        Index of the current point in the hull.
    k : int
        The number of nearest neighbors to consider.
    prev_vec : np.ndarray
        Vector of the previous edge in the hull.
    hull_indices : list[int]
        List of indices currently in the hull.
    start_idx : int
        Index of the starting point of the hull.
    visited : set[int]
        Set of visited point indices.
    n_points : int
        Total number of points.
    hull_state : _HullWalkState or None, optional
        Cached hull edges, segment bounds, and nearest-neighbor query results.

    Returns
    -------
    int or None
        The index of the next point, or None if no valid point found.
    """
    current_k = max(2, min(int(k), n_points - 1))
    neighbor_cache = {} if hull_state is None else hull_state.neighbor_cache
    neighbor_indices = neighbor_cache.get(current_idx)

    # Candidates rejected at a smaller k stay rejected: nothing in the hull
    # state changes between escalations, so only the newly added neighbors
    # need to be evaluated on each retry.
    tested = 0

    while current_k <= n_points - 1:
        required = min(current_k + 1, n_points)

        if neighbor_indices is None or len(neighbor_indices) < required:
            previous_size = (
                neighbor_cache.sizes.get(current_idx, 0)
                if isinstance(neighbor_cache, _HullNeighborCache)
                else (len(neighbor_indices) if neighbor_indices is not None else 0)
            )
            query_k = min(
                n_points,
                max(required, previous_size if previous_size >= required else previous_size * 2),
            )
            _, neighbor_indices = tree.query(coords[current_idx], k=query_k)
            neighbor_indices = np.atleast_1d(neighbor_indices)
            neighbor_cache[current_idx] = neighbor_indices

        # Filter candidates
        candidates = [
            int(idx)
            for idx in neighbor_indices[tested:required]
            if idx != current_idx
            and (idx not in visited or (idx == start_idx and len(hull_indices) >= 3))
        ]
        tested = required

        if candidates:
            best_idx = _find_best_candidate(
                coords,
                current_idx,
                candidates,
                prev_vec,
                hull_indices,
                start_idx,
                hull_state=hull_state,
            )
            if best_idx is not None:
                return best_idx

        current_k = n_points if current_k == n_points - 1 else min(current_k + 5, n_points - 1)

    return None


def _trace_concave_hull_once(
    coords: np.ndarray,
    start_idx: int,
    k: int,
    *,
    tree: cKDTree | None = None,
    neighbor_cache: dict[int, np.ndarray] | None = None,
) -> list[int] | None:
    """
    Run one greedy k-NN hull walk.

    The walk iteratively chooses valid next hull points until it closes on the
    start index or fails to find a legal extension.

    Parameters
    ----------
    coords : np.ndarray
        Unique 2D point coordinates used to build the hull.
    start_idx : int
        Index of the starting vertex in ``coords``.
    k : int
        Number of nearest neighbors considered at each step.
    tree : scipy.spatial.cKDTree, optional
        Optional KDTree built from ``coords`` to avoid rebuilding it.
    neighbor_cache : dict[int, np.ndarray] or None, optional
        Optional cache of neighbor indices keyed by point index.

    Returns
    -------
    list[int] or None
        Ordered hull vertex indices when a closed walk is found, otherwise
        ``None``.
    """
    n_points = len(coords)
    tree = cKDTree(coords) if tree is None else tree

    hull_indices = [start_idx]
    current_idx = start_idx
    prev_vec = np.array([1.0, 0.0], dtype=float)
    visited = {start_idx}
    hull_state = _HullWalkState.create(max(0, n_points - 1), neighbor_cache=neighbor_cache)

    for _ in range(n_points + 1):
        next_idx = _find_next_hull_point(
            tree=tree,
            coords=coords,
            current_idx=current_idx,
            k=k,
            prev_vec=prev_vec,
            hull_indices=hull_indices,
            start_idx=start_idx,
            visited=visited,
            n_points=n_points,
            hull_state=hull_state,
        )

        if next_idx is None:
            return None

        if next_idx == start_idx:
            return hull_indices

        if len(hull_indices) >= 2:
            hull_state.append_segment(coords[hull_indices[-2]], coords[hull_indices[-1]])

        hull_indices.append(next_idx)
        visited.add(next_idx)
        prev_vec = coords[next_idx] - coords[current_idx]
        current_idx = next_idx

    return None


def _concave_hull_alpha(
    points: list[Point], ratio: float, allow_holes: bool
) -> Polygon | MultiPolygon:
    """
    Compute the alpha shape (concave hull) of a set of points.

    This function uses shapely.concave_hull to generate the geometry.

    Parameters
    ----------
    points : list[Point]
        The input points.
    ratio : float
        The ratio for the concave hull (0.0 to 1.0).
    allow_holes : bool
        Whether to allow holes in the hull.

    Returns
    -------
    Polygon or MultiPolygon
        The computed alpha shape.
    """
    unique_coords = {(p.x, p.y) for p in points}
    if len(unique_coords) >= 3:
        unique_points = MultiPoint([Point(c) for c in unique_coords])
        return shapely.concave_hull(unique_points, ratio=ratio, allow_holes=allow_holes)

    # Fallback to convex hull for degenerate cases
    return MultiPoint(points).convex_hull


def _concave_fallback_alpha(
    coords: np.ndarray,
) -> Polygon | MultiPolygon | LineString | Point:
    """
    Build a fallback concave hull using alpha-shape candidates.

    Multiple alpha ratios are attempted from tighter to smoother boundaries
    before returning a final fallback geometry.

    Parameters
    ----------
    coords : np.ndarray
        Input 2D coordinates.

    Returns
    -------
    Polygon or MultiPolygon or LineString or Point
        First non-empty polygonal result, or the final alpha-shape fallback for
        degenerate inputs.
    """
    points = [Point(x, y) for x, y in coords]

    for ratio in (0.05, 0.1, 0.2, 0.35, 0.5):
        geom = _concave_hull_alpha(points, ratio=ratio, allow_holes=False)
        if isinstance(geom, (Polygon, MultiPolygon)) and not geom.is_empty:
            return geom

    return _concave_hull_alpha(points, ratio=0.5, allow_holes=False)


def _polygon_covers_all_points(
    poly: Polygon | MultiPolygon, coords: MultiPoint | np.ndarray, tol: float = 1e-9
) -> bool:
    """
    Check whether all points are covered by the polygonal hull.

    A small positive buffer is applied before testing to reduce numerical
    precision issues near polygon boundaries.

    Parameters
    ----------
    poly : Polygon or MultiPolygon
        Candidate hull geometry.
    coords : MultiPoint or np.ndarray
        Input points to test against the hull.
    tol : float, default=1e-9
        Buffer distance used to stabilize boundary inclusion checks.

    Returns
    -------
    bool
        ``True`` when all points are covered or touched by the buffered hull.
    """
    test_poly = poly.buffer(tol)
    point_coords = (
        shapely.get_coordinates(coords)
        if isinstance(coords, MultiPoint)
        else np.asarray(coords, dtype=float)
    )
    point_geoms = shapely.points(point_coords)
    shapely.prepare(test_poly)
    return bool(np.all(shapely.covers(test_poly, point_geoms)))


def _concave_hull_knn(
    points: list[Point] | np.ndarray, k: int
) -> Polygon | MultiPolygon | LineString | Point:
    """
    Compute the concave hull of a set of points using the k-nearest neighbors approach.

    This function implements the k-nearest neighbors algorithm to generate a concave hull
    from a set of points. It constructs the hull by iteratively finding the next point
    that forms the largest right-turn angle, ensuring a tight fit around the point cloud.
    Larger values of `k` usually produce a smoother, less detailed boundary and can
    make the result approach the convex hull, while smaller values allow tighter,
    more locally adaptive concavities.

    Parameters
    ----------
    points : list[Point] or np.ndarray
        The input points.
    k : int
        The number of nearest neighbors to consider. Increasing `k` generally
        reduces concavity and smooths the hull.

    Returns
    -------
    Polygon or LineString or Point
        The concave hull geometry.

    References
    ----------
    .. [1] Moreira, Adriano and Santos, Maribel Yasmina. "Concave hull:
       A k-nearest neighbours approach for the computation of the region occupied
       by a set of points." International Conference on Computer Graphics Theory
       and Applications, vol. 2, pp. 61-68, SciTePress, 2007.
    """
    raw_coords = (
        np.asarray([(p.x, p.y) for p in points], dtype=float)
        if isinstance(points, list)
        else np.asarray(points, dtype=float)
    )

    raw_coords = np.atleast_2d(raw_coords) if raw_coords.ndim == 1 else raw_coords
    if raw_coords.size == 0 or raw_coords.shape[1] < 2:
        return LineString()

    raw_coords = raw_coords[:, :2]
    raw_coords = raw_coords[np.isfinite(raw_coords).all(axis=1)]

    # Preserve original degenerate-case behavior before de-duplication.
    if len(raw_coords) < 3:
        return Point(raw_coords[0]) if len(raw_coords) == 1 else LineString(raw_coords)

    coords = np.unique(raw_coords, axis=0)
    n_points = len(coords)

    if n_points < 3:
        return LineString(coords) if n_points == 2 else Point(coords[0])

    start_idx = int(np.lexsort((coords[:, 0], coords[:, 1]))[0])
    min_k = max(2, min(int(k), n_points - 1))
    tree = cKDTree(coords)
    neighbor_cache: dict[int, np.ndarray] = _HullNeighborCache()

    # Cap the number of k-escalation retries: each retry is a full O(n) hull
    # walk, so an unbounded `range(min_k, n_points)` can degrade to O(n^2) on
    # large point clouds. Past the cap, fall back to the alpha-shape hull.
    max_k = min(n_points - 1, min_k + _KNN_HULL_MAX_ATTEMPTS - 1)

    for current_k in range(min_k, max_k + 1):
        hull_indices = _trace_concave_hull_once(
            coords,
            start_idx,
            current_k,
            tree=tree,
            neighbor_cache=neighbor_cache,
        )
        if hull_indices is None or len(hull_indices) < 3:
            continue

        poly = Polygon(coords[hull_indices])
        if not poly.is_valid:
            poly = poly.buffer(0)

        if poly.is_empty or not isinstance(poly, (Polygon, MultiPolygon)):
            continue

        if _polygon_covers_all_points(poly, coords):
            return poly

    return _concave_fallback_alpha(coords)
