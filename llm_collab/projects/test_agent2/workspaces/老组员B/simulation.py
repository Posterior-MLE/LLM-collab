"""
Semi-supervised Linear Regression Simulation:
Comparing PPI++ loss vs L^{M-PP} loss in terms of estimation variance and MSE.
Explores the effect of λ and prediction model f approximation quality.

PPI++ loss:
    L^{PP}_λ(θ) = L_n(θ) + λ · [L̃^f_N(θ) - L_n^f(θ)]
    where L_n(θ) = (1/n) Σ ½(θᵀX_i - Y_i)²
          L̃^f_N(θ) = (1/N) Σ ½(θᵀX̃_i - f(X̃_i))²
          L_n^f(θ) = (1/n) Σ ½(θᵀX_i - f(X_i))²

L^{M-PP} loss (Mean / no-debiasing variant):
    L^{M-PP}_λ(θ) = L_n(θ) + λ · L̃^f_N(θ)
    (omits the debiasing term L_n^f, so biased when f is imperfect)

Experiment design:
  - True model: Y = Xᵀθ* + ε,  ε ~ N(0, σ²)
  - Prediction model f: approximates the true response with varying quality
  - Vary λ ∈ [0, 1] and f quality to compare estimation variance / MSE
"""

import numpy as np
from scipy.optimize import minimize
import matplotlib.pyplot as plt
from collections import defaultdict
import warnings
warnings.filterwarnings("ignore")

np.random.seed(42)

# ============================================================
# 1. Data Generation
# ============================================================

def generate_data(n_labeled, n_unlabeled, d, sigma, theta_star, seed=None):
    """
    Generate labeled and unlabeled data.
    X ~ N(0, I_d),  Y = Xθ* + ε, ε ~ N(0, σ²)
    """
    if seed is not None:
        np.random.seed(seed)
    # Labeled set
    X_l = np.random.randn(n_labeled, d)
    eps_l = np.random.randn(n_labeled) * sigma
    Y_l = X_l @ theta_star + eps_l
    # Unlabeled set
    X_u = np.random.randn(n_unlabeled, d)
    eps_u = np.random.randn(n_unlabeled) * sigma
    Y_u = X_u @ theta_star + eps_u  # ground truth (not observed)
    return X_l, Y_l, X_u, Y_u


def prediction_model(X, theta_star, alpha):
    """
    Prediction model f with controlled approximation quality α ∈ [0, 1].
    α = 1 → perfect prediction (f(X) = Xθ*)
    α = 0 → random prediction around θ_star

    Uses a perturbed parameter: θ_f = θ_star + (1-α)·noise
    """
    d = theta_star.shape[0]
    noise = np.random.randn(d)
    noise = noise / np.linalg.norm(noise) * np.linalg.norm(theta_star)
    theta_f = theta_star + (1.0 - alpha) * noise
    return X @ theta_f


# ============================================================
# 2. Loss functions
# ============================================================

def squared_loss(theta, X, Y):
    """L_n(θ): Mean squared error on labeled data."""
    residuals = X @ theta - Y
    return 0.5 * np.mean(residuals ** 2)


def pseudo_loss(theta, X_u, preds_u):
    """L̃^f_N(θ): MSE using pseudo-labels on unlabeled data."""
    residuals = X_u @ theta - preds_u
    return 0.5 * np.mean(residuals ** 2)


def rectification_loss(theta, X_l, preds_l):
    """L_n^f(θ): MSE using pseudo-labels on labeled data (debiasing term)."""
    residuals = X_l @ theta - preds_l
    return 0.5 * np.mean(residuals ** 2)


def ppi_plus_loss(theta, X_l, Y_l, X_u, preds_u, preds_l, lam):
    """
    PPI++ loss:
    L^PP_λ = L_n + λ · (L̃^f_N - L_n^f)
    """
    Ln = squared_loss(theta, X_l, Y_l)
    tLfN = pseudo_loss(theta, X_u, preds_u)
    Lnf = rectification_loss(theta, X_l, preds_l)
    return Ln + lam * (tLfN - Lnf)


def mpp_loss(theta, X_l, Y_l, X_u, preds_u, lam):
    """
    L^{M-PP}_λ = L_n + λ · L̃^f_N
    (No debiasing term — simpler but biased)
    """
    Ln = squared_loss(theta, X_l, Y_l)
    tLfN = pseudo_loss(theta, X_u, preds_u)
    return Ln + lam * tLfN


# ============================================================
# 3. Gradient functions (closed-form for efficient optimization)
# ============================================================

def ppi_plus_grad(theta, X_l, Y_l, X_u, preds_u, preds_l, lam):
    """Gradient of PPI++ loss w.r.t. θ."""
    n, d = X_l.shape
    N = X_u.shape[0]
    grad_Ln = X_l.T @ (X_l @ theta - Y_l) / n
    grad_tLfN = X_u.T @ (X_u @ theta - preds_u) / N
    grad_Lnf = X_l.T @ (X_l @ theta - preds_l) / n
    return grad_Ln + lam * (grad_tLfN - grad_Lnf)


def mpp_grad(theta, X_l, Y_l, X_u, preds_u, lam):
    """Gradient of L^{M-PP} loss w.r.t. θ."""
    n, d = X_l.shape
    N = X_u.shape[0]
    grad_Ln = X_l.T @ (X_l @ theta - Y_l) / n
    grad_tLfN = X_u.T @ (X_u @ theta - preds_u) / N
    return grad_Ln + lam * grad_tLfN


# ============================================================
# 4. Closed-form solutions
# ============================================================

def solve_ppi_plus_closed(X_l, Y_l, X_u, preds_u, preds_l, lam):
    """Closed-form solution for PPI++ (linear regression with squared loss)."""
    n, d = X_l.shape
    N = X_u.shape[0]
    A = (X_l.T @ X_l) / n + lam * ((X_u.T @ X_u) / N - (X_l.T @ X_l) / n)
    b = (X_l.T @ Y_l) / n + lam * ((X_u.T @ preds_u) / N - (X_l.T @ preds_l) / n)
    return np.linalg.solve(A, b)


def solve_mpp_closed(X_l, Y_l, X_u, preds_u, lam):
    """Closed-form solution for L^{M-PP}."""
    n, d = X_l.shape
    N = X_u.shape[0]
    A = (X_l.T @ X_l) / n + lam * (X_u.T @ X_u) / N
    b = (X_l.T @ Y_l) / n + lam * (X_u.T @ preds_u) / N
    return np.linalg.solve(A, b)


def solve_classical(X_l, Y_l):
    """Classical OLS using only labeled data."""
    return np.linalg.solve(X_l.T @ X_l, X_l.T @ Y_l)


# ============================================================
# 5. Single experiment
# ============================================================

def run_experiment(n_labeled, n_unlabeled, d, sigma, theta_star,
                   alpha, lam_values, n_reps=200):
    """
    Run one configuration: fixed alpha, sweep over λ values.
    Returns variance and MSE for PPI++ and M-PP at each λ.
    """
    results = {
        "lam": lam_values,
        "ppi_var": np.zeros(len(lam_values)),
        "ppi_mse": np.zeros(len(lam_values)),
        "mpp_var": np.zeros(len(lam_values)),
        "mpp_mse": np.zeros(len(lam_values)),
    }
    theta_ppi_all = {lam: [] for lam in lam_values}
    theta_mpp_all = {lam: [] for lam in lam_values}

    for rep in range(n_reps):
        seed = 1000 + rep
        X_l, Y_l, X_u, Y_u = generate_data(n_labeled, n_unlabeled, d, sigma, theta_star, seed)
        preds_u = prediction_model(X_u, theta_star, alpha)
        preds_l = prediction_model(X_l, theta_star, alpha)

        for i, lam in enumerate(lam_values):
            # Classical baseline (λ = 0)
            if lam == 0.0:
                theta_ppi = solve_classical(X_l, Y_l)
                theta_mpp = theta_ppi.copy()
            else:
                theta_ppi = solve_ppi_plus_closed(X_l, Y_l, X_u, preds_u, preds_l, lam)
                theta_mpp = solve_mpp_closed(X_l, Y_l, X_u, preds_u, lam)

            theta_ppi_all[lam].append(theta_ppi)
            theta_mpp_all[lam].append(theta_mpp)

    # Compute Monte Carlo statistics
    for i, lam in enumerate(lam_values):
        ppi_ests = np.array(theta_ppi_all[lam])  # shape (n_reps, d)
        mpp_ests = np.array(theta_mpp_all[lam])

        # Averaged across all d dimensions
        ppi_bias_sq = np.mean((np.mean(ppi_ests, axis=0) - theta_star) ** 2)
        ppi_var = np.mean(np.var(ppi_ests, axis=0))
        results["ppi_var"][i] = ppi_var
        results["ppi_mse"][i] = ppi_bias_sq + ppi_var

        mpp_bias_sq = np.mean((np.mean(mpp_ests, axis=0) - theta_star) ** 2)
        mpp_var = np.mean(np.var(mpp_ests, axis=0))
        results["mpp_var"][i] = mpp_var
        results["mpp_mse"][i] = mpp_bias_sq + mpp_var

    return results


# ============================================================
# 6. Main simulation
# ============================================================

def main():
    # Problem setup
    d = 5                        # feature dimension
    n_labeled = 50               # labeled samples (small)
    n_unlabeled = 500            # unlabeled samples (large)
    sigma = 1.0                  # noise std
    theta_star = np.random.randn(d)
    theta_star = theta_star / np.linalg.norm(theta_star)
    lam_values = np.linspace(0, 1, 51)
    n_reps = 500
    alpha_values = [0.0, 0.25, 0.5, 0.75, 0.9, 1.0]

    print(f"Simulation setup: d={d}, n={n_labeled}, N={n_unlabeled}, σ={sigma}")
    print(f"λ grid: {len(lam_values)} values from 0 to 1")
    print(f"Repetitions per config: {n_reps}")
    print(f"α values (f quality): {alpha_values}")
    print("=" * 60)

    # Run for each α
    all_results = {}
    for alpha in alpha_values:
        print(f"Running α = {alpha:.2f} ...", end=" ", flush=True)
        res = run_experiment(n_labeled, n_unlabeled, d, sigma, theta_star,
                             alpha, lam_values, n_reps=n_reps)
        all_results[alpha] = res
        print("done")

    # ============================================================
    # 7. Plotting
    # ============================================================

    fig, axes = plt.subplots(2, 3, figsize=(18, 11))
    fig.suptitle(
        r"Comparing PPI++ ($L^{PP}_\lambda$) vs $L^{M-PP}_\lambda$ in Semi-Supervised Linear Regression",
        fontsize=14, fontweight="bold"
    )

    colors = {"ppi": "#2196F3", "mpp": "#FF5722"}
    styles = {"ppi": "-", "mpp": "--"}

    for idx, alpha in enumerate(alpha_values):
        row, col = divmod(idx, 3)
        ax = axes[row][col]
        res = all_results[alpha]

        ax.plot(res["lam"], res["ppi_var"], styles["ppi"], color=colors["ppi"],
                linewidth=2, label=r"PPI++ variance")
        ax.plot(res["lam"], res["mpp_var"], styles["mpp"], color=colors["mpp"],
                linewidth=2, label=r"$L^{M-PP}$ variance")

        ax.set_title(rf"$\alpha = {alpha:.2f}$ (f quality)", fontsize=11)
        ax.set_xlabel(r"$\lambda$")
        ax.set_ylabel("Variance")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig("variance_comparison.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("Saved: variance_comparison.png")

    # --- MSE plot ---
    fig2, axes2 = plt.subplots(2, 3, figsize=(18, 11))
    fig2.suptitle(
        "MSE Comparison across α (f quality) and λ",
        fontsize=14, fontweight="bold"
    )

    for idx, alpha in enumerate(alpha_values):
        row, col = divmod(idx, 3)
        ax = axes2[row][col]
        res = all_results[alpha]

        ax.plot(res["lam"], res["ppi_mse"], styles["ppi"], color=colors["ppi"],
                linewidth=2, label=r"PPI++ MSE")
        ax.plot(res["lam"], res["mpp_mse"], styles["mpp"], color=colors["mpp"],
                linewidth=2, label=r"$L^{M-PP}$ MSE")

        ax.set_title(rf"$\alpha = {alpha:.2f}$", fontsize=11)
        ax.set_xlabel(r"$\lambda$")
        ax.set_ylabel("MSE")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig("mse_comparison.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("Saved: mse_comparison.png")

    # --- Summary: best MSE per method vs α ---
    fig3, axes3 = plt.subplots(1, 2, figsize=(14, 5))

    best_ppi_mse = []
    best_mpp_mse = []
    best_ppi_lam = []
    best_mpp_lam = []

    for alpha in alpha_values:
        res = all_results[alpha]
        best_ppi_mse.append(np.min(res["ppi_mse"]))
        best_mpp_mse.append(np.min(res["mpp_mse"]))
        best_ppi_lam.append(res["lam"][np.argmin(res["ppi_mse"])])
        best_mpp_lam.append(res["lam"][np.argmin(res["mpp_mse"])])

    ax1 = axes3[0]
    ax1.plot(alpha_values, best_ppi_mse, "o-", color=colors["ppi"],
             linewidth=2, markersize=8, label="PPI++ (best λ)")
    ax1.plot(alpha_values, best_mpp_mse, "s--", color=colors["mpp"],
             linewidth=2, markersize=8, label=r"$L^{M-PP}$ (best λ)")
    ax1.set_xlabel(r"$\alpha$ (f quality)")
    ax1.set_ylabel("Minimum achievable MSE")
    ax1.set_title("Best MSE vs Prediction Quality")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2 = axes3[1]
    ax2.plot(alpha_values, best_ppi_lam, "o-", color=colors["ppi"],
             linewidth=2, markersize=8, label="PPI++ optimal λ")
    ax2.plot(alpha_values, best_mpp_lam, "s--", color=colors["mpp"],
             linewidth=2, markersize=8, label=r"$L^{M-PP}$ optimal λ")
    ax2.set_xlabel(r"$\alpha$ (f quality)")
    ax2.set_ylabel(r"Optimal $\lambda$")
    ax2.set_title(r"Optimal $\lambda$ vs Prediction Quality")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig("summary.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("Saved: summary.png")

    # --- Print numeric summary ---
    print("\n" + "=" * 70)
    print(f"{'α':>6} | {'PPI++ best λ':>12} | {'PPI++ best MSE':>14} | "
          f"{'M-PP best λ':>12} | {'M-PP best MSE':>14}")
    print("-" * 70)
    for i, alpha in enumerate(alpha_values):
        print(f"{alpha:6.2f} | {best_ppi_lam[i]:12.4f} | {best_ppi_mse[i]:14.6e} | "
              f"{best_mpp_lam[i]:12.4f} | {best_mpp_mse[i]:14.6e}")
    print("=" * 70)

    print("\nSimulation complete. All plots saved.")


if __name__ == "__main__":
    main()
