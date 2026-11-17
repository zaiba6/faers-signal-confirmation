"""Firth penalised logistic regression, implemented here rather than installed.

Decision 115(A). `firthlogist` is not installed and will not be: this is the same call decision 111
made for exact linear Shapley values. The method is penalised iteratively reweighted least squares
and fits in a page, and a page of readable code is easier to defend in a methods section than a
pinned version of someone else's package.

WHAT FIRTH DOES. Maximum-likelihood logistic regression is biased away from zero when the number of
events per parameter is small, which is this project's regime exactly: 32 features against 277 to
588 training positives. Firth (1993) penalises the likelihood by the Jeffreys prior, |I(beta)|^(1/2),
which removes the O(1/n) bias and - the practical part - stays finite when a feature separates the
classes completely, where plain ML runs the coefficient off to infinity. The penalty enters the
score equation as a single extra term:

    U*(beta) = X'(y - p) + X'(h * (0.5 - p))

where h is the diagonal of the hat matrix H = W^(1/2) X (X'WX)^(-1) X' W^(1/2) and W = diag(p(1-p)).
Setting h to zero recovers ordinary logistic regression, which is a useful way to read it: Firth
nudges each observation half a unit toward the opposite class in proportion to its leverage.

NOT WEIGHTED. Unlike the project's L2 logistic (`class_weight='balanced'`) and LightGBM
(`scale_pos_weight`), this is fitted on the data as it stands. That is deliberate: Firth's whole
purpose is to handle the rare-event regime on its own terms, and weighting would reintroduce the
calibration-in-the-large problem that decision 115(C) measures. Its predicted probabilities are
therefore the only ones in the comparison that are on the natural scale.

COST. The hat diagonal is the only expensive part. It is computed by Cholesky, never by forming the
n-by-n matrix H: with a 101,000-row training fold and ~60 columns, H would be 76 GB and its diagonal
is a column-norm.
"""
import numpy as np
from scipy.linalg import cho_factor, cho_solve, LinAlgError
from scipy.special import expit


class FirthLogisticRegression:
    """Minimal sklearn-shaped estimator: fit / predict_proba / decision_function.

    `max_iter` and `tol` are generous because the fit happens once per fold, not in a loop.
    `fit_intercept` prepends a column of ones; the intercept is penalised like any other
    coefficient, which is standard for Firth and is what the Jeffreys prior implies.
    """

    def __init__(self, max_iter=200, tol=1e-6, fit_intercept=True, max_halvings=20):
        self.max_iter, self.tol = max_iter, tol
        self.fit_intercept, self.max_halvings = fit_intercept, max_halvings

    def _design(self, X):
        X = np.asarray(X, float)
        return np.hstack([np.ones((len(X), 1)), X]) if self.fit_intercept else X

    @staticmethod
    def _hat_diag(X, w):
        """diag(W^(1/2) X (X'WX)^-1 X' W^(1/2)), without ever forming the n-by-n matrix.

        A = sqrt(w) * X, so X'WX = A'A. Cholesky-solving A' against that gives B with
        h_i = ||B[:, i]||^2, which is the column-norm form of the same quantity.
        """
        A = X * np.sqrt(w)[:, None]
        I = A.T @ A
        for jitter in (0.0, 1e-10, 1e-8, 1e-6):
            try:
                c = cho_factor(I + jitter * np.eye(I.shape[0]), lower=True)
                break
            except LinAlgError:
                continue
        else:
            raise LinAlgError("information matrix is not positive definite even with jitter")
        B = cho_solve(c, A.T)
        return np.einsum("ij,ji->i", A, B), c

    @staticmethod
    def _loglik(y, eta, I_logdet):
        """Penalised log-likelihood: the usual one plus half the log-determinant of the
        information matrix. Only its ORDERING matters here - it is the step-halving criterion."""
        ll = np.sum(y * eta - np.logaddexp(0.0, eta))
        return ll + 0.5 * I_logdet

    def fit(self, X, y):
        X = self._design(X)
        y = np.asarray(y, float)
        n, p = X.shape
        beta = np.zeros(p)
        if self.fit_intercept:                       # start at the base rate, not at zero
            pi = np.clip(y.mean(), 1e-6, 1 - 1e-6)
            beta[0] = np.log(pi / (1 - pi))
        prev = -np.inf
        self.n_iter_ = 0
        for it in range(self.max_iter):
            eta = X @ beta
            pr = expit(eta)
            w = np.clip(pr * (1 - pr), 1e-12, None)
            h, c = self._hat_diag(X, w)
            logdet = 2.0 * np.sum(np.log(np.diag(c[0])))
            cur = self._loglik(y, eta, logdet)
            U = X.T @ (y - pr + h * (0.5 - pr))      # the penalised score
            if np.max(np.abs(U)) < self.tol:
                break
            step = cho_solve(c, U)
            # Step halving against the PENALISED likelihood. Without it the first Newton step from
            # a rare-event start can overshoot badly enough that the next hat diagonal is garbage.
            for _ in range(self.max_halvings):
                cand = beta + step
                eta_c = X @ cand
                pr_c = expit(eta_c)
                w_c = np.clip(pr_c * (1 - pr_c), 1e-12, None)
                try:
                    _, c_c = self._hat_diag(X, w_c)
                except LinAlgError:
                    step = step / 2
                    continue
                if self._loglik(y, eta_c, 2.0 * np.sum(np.log(np.diag(c_c[0])))) >= cur:
                    break
                step = step / 2
            beta = beta + step
            self.n_iter_ = it + 1
            if abs(cur - prev) < self.tol:
                break
            prev = cur
        self.converged_ = self.n_iter_ < self.max_iter
        if self.fit_intercept:
            self.intercept_, self.coef_ = np.array([beta[0]]), beta[1:].reshape(1, -1)
        else:
            self.intercept_, self.coef_ = np.zeros(1), beta.reshape(1, -1)
        self.beta_ = beta
        return self

    def decision_function(self, X):
        return self._design(X) @ self.beta_

    def predict_proba(self, X):
        e = self.decision_function(X)
        p1 = expit(e)
        return np.column_stack([1 - p1, p1])
