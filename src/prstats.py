"""Quantile estimators and the document-level bootstrap.

Three distinct ideas, kept separate on purpose:
  * item-weighted point estimates (primary): every eligible item counts once;
  * document-level bootstrap (uncertainty): purchase documents are resampled
    with replacement, so items of one document stay together; the estimator
    inside each resample is still item-weighted;
  * equal-document weighting (sensitivity): each item weighted 1/(items of its
    document in the analysed population), so every document counts once.

Percentile convention for primary estimates: linear interpolation between
order statistics (Hyndman-Fan type 7) = numpy/pandas default = Power BI
PERCENTILE.INC = the SQL views. Integer resampling weights reproduce exactly
the type-7 value of the replicated sample.
"""
import numpy as np


def q7(x, p):
    """Type-7 quantile of an unweighted sample."""
    return float(np.quantile(np.asarray(x, dtype=float), p))


def q7_sorted_counts(xs, cumw, p):
    """Type-7 quantile of a sample given as sorted values xs with integer
    multiplicities, passed as their cumulative sum cumw (len(xs)).
    Equals q7(np.repeat(xs, w), p). Works row-wise if cumw is 2-D (resamples x items).
    """
    cumw = np.atleast_2d(cumw)
    n = cumw[:, -1].astype(float)
    empty = n == 0
    n = np.where(empty, 1, n)
    h = (n - 1) * p
    lo = np.floor(h)
    frac = h - lo
    # replicated position j (0-based) sits at the first item k with cumw[k] >= j + 1
    # (binary search per row; rows are non-decreasing)
    k_lo = np.fromiter((np.searchsorted(row, t) for row, t in zip(cumw, lo + 1)), int, len(n))
    k_hi = np.fromiter((np.searchsorted(row, t) for row, t in zip(cumw, np.minimum(lo + 2, n))), int, len(n))
    k_lo = np.minimum(k_lo, len(xs) - 1)
    k_hi = np.minimum(k_hi, len(xs) - 1)
    out = xs[k_lo] + frac * (xs[k_hi] - xs[k_lo])
    out[empty] = np.nan
    return out


def wq_inverse_cdf(x, w, p):
    """Weighted quantile, inverse-CDF definition: smallest x whose cumulative
    weight share is >= p. Used for the equal-document sensitivity (real weights)."""
    x = np.asarray(x, dtype=float)
    w = np.asarray(w, dtype=float)
    o = np.argsort(x, kind="stable")
    cw = np.cumsum(w[o]) / w.sum()
    return float(x[o][np.searchsorted(cw, p - 1e-12)])


def doc_weights(doc_ids):
    """1 / (number of items of the same document) for each item."""
    _, inv, counts = np.unique(doc_ids, return_inverse=True, return_counts=True)
    return 1.0 / counts[inv]


def resample_doc_counts(n_docs, n_boot, rng):
    """Multinomial document counts: n_boot x n_docs integer matrix, each row
    = how many times each document is drawn when drawing n_docs with replacement."""
    return rng.multinomial(n_docs, np.full(n_docs, 1.0 / n_docs), size=n_boot).astype(np.int32)
