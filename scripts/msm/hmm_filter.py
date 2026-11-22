"""Model G (Model 1B) 3-state GaussianHMM with deterministic k-means initialisation, volatility-sorted state relabelling,
and explicit O(T) causal forward filter with NaN masking (spec v3 section 3.2 & Amendment A1.5).

Reuses:
  - scripts/msm/cv.py:32-38 (Prep standardization pattern)
  - hmmlearn.hmm.GaussianHMM + sklearn.cluster.KMeans
"""
import os
import sys
import numpy as np
import pandas as pd
from scipy.special import logsumexp
from sklearn.cluster import KMeans
from hmmlearn.hmm import GaussianHMM
from threadpoolctl import threadpool_limits

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import cv


class CausalGaussianHMM:
    """Deterministic GaussianHMM with explicit O(T) causal forward filtering and NaN masking (A1.5)."""

    def __init__(
        self,
        n_states=3,
        feature_cols=None,
        vol_col='log_ewma_sigma',
        covariance_type='diag',
        n_iter=200,
        tol=1e-4,
        random_state=20261122,
    ):
        self.n_states = int(n_states)
        self.feature_cols = list(feature_cols) if feature_cols is not None else None
        self.vol_col = vol_col
        self.covariance_type = covariance_type
        self.n_iter = int(n_iter)
        self.tol = float(tol)
        self.random_state = int(random_state)
        self.prep = None
        self.model = None
        self.startprob_ = None
        self.transmat_ = None
        self.means_ = None
        self.covars_ = None
        self.vars_ = None

    def _extract(self, X):
        if isinstance(X, pd.DataFrame):
            if self.feature_cols is None:
                raise ValueError('feature_cols must be provided when fitting/filtering a DataFrame')
            return X[self.feature_cols].to_numpy(dtype=np.float64, copy=True)
        return np.asarray(X, dtype=np.float64)

    def fit(self, X, feature_cols=None, segment_col=None):
        """Fit standardization + k-means-initialized GaussianHMM on non-NaN rows, respecting contiguous segments."""
        if feature_cols is not None:
            self.feature_cols = list(feature_cols)
        if isinstance(X, pd.DataFrame) and self.feature_cols is None:
            self.feature_cols = list(X.columns)

        arr = self._extract(X)
        valid_mask = np.all(np.isfinite(arr), axis=1)
        if not valid_mask.any():
            raise ValueError('No finite rows available to fit CausalGaussianHMM')

        X_clean = arr[valid_mask]
        self.prep = cv.Prep().fit(X_clean)
        Z_clean = (X_clean - self.prep.mu) / self.prep.sd

        # Compute contiguous non-NaN segment lengths (and respect segment_col if provided on a DataFrame)
        valid_idx = np.flatnonzero(valid_mask)
        breaks = np.zeros(len(valid_idx), dtype=bool)
        breaks[0] = True
        breaks[1:] = (valid_idx[1:] - valid_idx[:-1]) > 1
        if isinstance(X, pd.DataFrame) and segment_col is not None and segment_col in X.columns:
            seg_vals = X[segment_col].to_numpy()[valid_idx]
            breaks[1:] |= (seg_vals[1:] != seg_vals[:-1])
        starts = np.flatnonzero(breaks)
        lengths = np.diff(np.append(starts, len(valid_idx)))

        # Explicit k-means init of emission means (spec 3.2 Gemini tweak 1); single-thread BLAS/OMP for bit-exact determinism
        with threadpool_limits(limits=1):
            km = KMeans(n_clusters=self.n_states, random_state=self.random_state, n_init=10)
            km.fit(Z_clean)

            hmm = GaussianHMM(
                n_components=self.n_states,
                covariance_type=self.covariance_type,
                init_params='stc',
                random_state=self.random_state,
                n_iter=self.n_iter,
                tol=self.tol,
            )
            hmm.means_ = km.cluster_centers_.copy()
            hmm.fit(Z_clean, lengths)

        # Relabel states by ascending emission mean of vol_col
        vol_idx = self.feature_cols.index(self.vol_col) if (self.feature_cols and self.vol_col in self.feature_cols) else 0
        order = np.argsort(hmm.means_[:, vol_idx], kind='mergesort')

        self.startprob_ = hmm.startprob_[order].copy()
        self.transmat_ = hmm.transmat_[np.ix_(order, order)].copy()
        self.means_ = hmm.means_[order].copy()

        if self.covariance_type == 'diag':
            diag_cov = np.diagonal(hmm.covars_, axis1=1, axis2=2) if hmm.covars_.ndim == 3 else hmm.covars_
            self.vars_ = diag_cov[order].copy()
            self.covars_ = self.vars_.copy()
            hmm.covars_ = self.vars_.copy()
        elif self.covariance_type == 'full':
            self.covars_ = hmm.covars_[order].copy()
            self.vars_ = np.diagonal(self.covars_, axis1=1, axis2=2).copy()
            hmm.covars_ = self.covars_.copy()
        else:
            raise ValueError(f'Unsupported covariance_type: {self.covariance_type}')

        hmm.startprob_ = self.startprob_.copy()
        hmm.transmat_ = self.transmat_.copy()
        hmm.means_ = self.means_.copy()
        self.model = hmm
        return self

    def _log_emissions(self, Z):
        """Compute (T, K) log emission probabilities with NaN masking (never imputing from the future)."""
        T, D = Z.shape
        K = self.n_states
        le = np.zeros((T, K), dtype=np.float64)

        all_obs = np.all(np.isfinite(Z), axis=1)
        if self.covariance_type == 'diag':
            if all_obs.any():
                # Vectorized over all complete rows: (N_obs, K, D)
                Za = Z[all_obs]
                diff = Za[:, None, :] - self.means_[None, :, :]
                v = self.vars_[None, :, :]
                le[all_obs] = -0.5 * np.sum(np.log(2.0 * np.pi * v) + (diff * diff) / v, axis=2)

            partial_idx = np.flatnonzero((~all_obs) & np.any(np.isfinite(Z), axis=1))
            for t in partial_idx:
                obs = np.isfinite(Z[t])
                diff = Z[t, obs][None, :] - self.means_[:, obs]
                v = self.vars_[:, obs]
                le[t] = -0.5 * np.sum(np.log(2.0 * np.pi * v) + (diff * diff) / v, axis=1)
            # Rows with all NaNs remain 0.0 -> pure Markov transition step alpha_{t-1} @ A
        else:
            if all_obs.any():
                Za = Z[all_obs]
                for k in range(K):
                    cov = self.covars_[k]
                    sign, logdet = np.linalg.slogdet(cov)
                    inv = np.linalg.inv(cov)
                    diff = Za - self.means_[k]
                    quad = np.sum((diff @ inv) * diff, axis=1)
                    le[all_obs, k] = -0.5 * (D * np.log(2.0 * np.pi) + logdet + quad)
            partial_idx = np.flatnonzero((~all_obs) & np.any(np.isfinite(Z), axis=1))
            for t in partial_idx:
                obs = np.isfinite(Z[t])
                d_obs = int(obs.sum())
                for k in range(K):
                    cov = self.covars_[k][np.ix_(obs, obs)]
                    _, logdet = np.linalg.slogdet(cov)
                    inv = np.linalg.inv(cov)
                    diff = Z[t, obs] - self.means_[k, obs]
                    le[t, k] = -0.5 * (d_obs * np.log(2.0 * np.pi) + logdet + float(diff @ inv @ diff))
        return le

    def forward_filter(self, X, reset_mask=None):
        """Explicit O(T) causal forward filter (A1.5):
          alpha_t = normalise((alpha_{t-1} @ A) * emit(x_t))
        NaN features at step t are marginalized (if all NaN, pure transition alpha_{t-1} @ A).
        Optional reset_mask[t]=True restarts from startprob_ at t (e.g. across independent segments).
        """
        if self.model is None:
            raise RuntimeError('CausalGaussianHMM must be fitted before calling forward_filter')
        arr = self._extract(X)
        if len(arr) == 0:
            return np.empty((0, self.n_states), dtype=np.float64)

        Z = (arr - self.prep.mu) / self.prep.sd
        le = self._log_emissions(Z)
        T = len(Z)
        K = self.n_states
        A = self.transmat_
        pi = self.startprob_
        log_A = np.log(np.maximum(A, 1e-300))
        log_pi = np.log(np.maximum(pi, 1e-300))

        alphas = np.empty((T, K), dtype=np.float64)
        a = None
        for t in range(T):
            le_t = le[t]
            mx = float(np.max(le_t))
            emit_s = np.exp(le_t - mx)
            if t == 0 or (reset_mask is not None and reset_mask[t]):
                raw = pi * emit_s
            else:
                raw = (a @ A) * emit_s
            s = float(raw.sum())
            if s > 0.0 and np.isfinite(s):
                a = raw / s
            else:
                # Exact log-space fallback if scaled probability product underflows
                if t == 0 or (reset_mask is not None and reset_mask[t]):
                    la = log_pi + le_t
                else:
                    log_prev = np.log(np.maximum(a, 1e-300))
                    la = logsumexp(log_prev[:, None] + log_A, axis=0) + le_t
                a = np.exp(la - logsumexp(la))
            alphas[t] = a
        return alphas

    def predict_states(self, X, reset_mask=None):
        """Return (filtered_posteriors, map_state) from the causal O(T) forward filter."""
        alphas = self.forward_filter(X, reset_mask=reset_mask)
        states = np.argmax(alphas, axis=1) if len(alphas) else np.empty(0, dtype=np.int64)
        return alphas, states
