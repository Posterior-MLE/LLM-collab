"""
PPI++ vs M-PP Loss: Simulation Experiment
=========================================
Compares the original PPI++ loss and a modified M-PP loss under various
conditions, focusing on estimation bias and variance.

PPI++ (Angelopoulos et al.):
    L_PPI++(θ) = L_l(θ) + L_u(θ_f) - L_l(θ_f)
    where L_l = labeled loss, L_u = unlabeled loss with surrogate predictions,
    and θ_f is the predictor-based loss minimizer.

M-PP (Modified Prediction-Powered):
    L_MPP(θ) = L_l(θ) + ω · [L_u(θ_f) - L_l(θ_f)]
    where ω ∈ [0,1] controls the weight of the correction term.
    ω=0  → classical (labeled only)
    ω=1  → equivalent to PPI++
    ω<1  → dampened correction (less variance, more bias from surrogate)
"""

import numpy as np
from scipy.optimize import minimize
from dataclasses import dataclass, field
from typing import Callable, Optional
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

# Configuration
np.random.seed(42)
OUTPUT_DIR = Path(__file__).parent / "figures"
OUTPUT_DIR.mkdir(exist_ok=True)


# ──────────────────────────────────────────────────────────────────────
# Data Generation
# ──────────────────────────────────────────────────────────────────────

def generate_data(
    n_labeled: int,
    n_unlabeled: int,
    d: int,
    g: Callable[[np.ndarray], np.ndarray],
    sigma: float,
    rng: np.random.Generator,
):
    """Generate labeled and unlabeled data."""
    X_l = rng.normal(0, 1, (n_labeled, d))
    Y_l = g(X_l) + rng.normal(0, sigma, n_labeled)

    X_u = rng.normal(0, 1, (n_unlabeled, d))
    Y_u_true = g(X_u) + rng.normal(0, sigma, n_unlabeled)  # hidden truth

    return X_l, Y_l, X_u, Y_u_true


def generate_predictor(
    d: int,
    g: Callable[[np.ndarray], np.ndarray],
    sigma: float,
    n_train: int,
    rng: np.random.Generator,
):
    """
    Train a prediction function f on auxiliary data.
    Returns f(X) = predicted Y for given X, and the true parameter used.
    For linear g, fits a linear model; for nonlinear, fits a misspecified linear model.
    """
    X_train = rng.normal(0, 1, (n_train, d))
    Y_train = g(X_train) + rng.normal(0, sigma, n_train)

    # Fit linear model as predictor (may be misspecified)
    XtX = X_train.T @ X_train
    XtY = X_train.T @ Y_train
    gamma_hat = np.linalg.solve(XtX + 1e-6 * np.eye(d), XtY)

    def f(X):
        return X @ gamma_hat

    return f, gamma_hat


# ──────────────────────────────────────────────────────────────────────
# Loss Functions
# ──────────────────────────────────────────────────────────────────────

def squared_loss(theta, X, Y):
    """Mean squared error loss."""
    residuals = Y - X @ theta
    return np.mean(residuals ** 2)


def squared_loss_grad(theta, X, Y):
    """Gradient of mean squared error loss."""
    residuals = Y - X @ theta
    return -2 * np.mean(X * residuals[:, np.newaxis], axis=0)


def compute_ppi_plus_estimator(X_l, Y_l, X_u, f, theta_init):
    """
    PPI++ estimator:
    θ̂ = argmin_θ L_l(θ) + L_u(θ_f) - L_l(θ_f)
    where θ_f = argmin L_u (surrogate loss minimizer).

    For squared loss, the objective simplifies to:
    θ̂ = (X_u^T X_u)^{-1} [X_l^T(Y_l - f(X_l)) + X_u^T f(X_u)]
    """
    # Compute surrogate predictions
    Yhat_l = f(X_l)
    Yhat_u = f(X_u)

    # Closed-form PPI++ solution for squared loss
    XtX_u_inv = np.linalg.solve(X_u.T @ X_u + 1e-8 * np.eye(X_l.shape[1]), np.eye(X_l.shape[1]))

    theta_hat = XtX_u_inv @ (X_l.T @ (Y_l - Yhat_l) + X_u.T @ Yhat_u)
    return theta_hat


def compute_mpp_estimator(X_l, Y_l, X_u, f, omega, theta_init):
    """
    M-PP (Modified Prediction-Powered) estimator:
    θ̂ = argmin_θ L_l(θ) + ω · [L_u(θ_f) - L_l(θ_f)]

    For squared loss, this is:
    θ̂ = (X_l^T X_l / n + X_u^T X_u / N)^{-1} · [ X_l^T Y_l / n + ω · (X_u^T f(X_u))/N - ω · (X_l^T f(X_l))/n ]
    Wait, this isn't right for the general form. Let me use gradient descent.

    Actually for squared loss, the general M-PP objective is:
    L(θ) = (1/n)Σ(Y_i - X_i^Tθ)² + ω·[(1/N)Σ(f(X_j) - X_j^Tθ)² - (1/n)Σ(f(X_i) - X_i^Tθ)²]

    The gradient w.r.t. θ:
    ∇L = (-2/n)Σ X_i(Y_i - X_i^Tθ) + ω·[(-2/N)Σ X_j(f(X_j) - X_j^Tθ) - (-2/n)Σ X_i(f(X_i) - X_i^Tθ)]

    Setting to zero:
    (1/n)Σ X_i Y_i + ω·[(1/N)Σ X_j f(X_j) - (1/n)Σ X_i f(X_i)] = [(1/n)Σ X_i X_i^T + ω·((1/N)Σ X_j X_j^T - (1/n)Σ X_i X_i^T)] θ

    Wait, let me be more careful.

    L(θ) = (1/n) Σ (Y_i - X_i^T θ)² + ω [ (1/N) Σ (f_j - X_j^T θ)² - (1/n) Σ (f_i - X_i^T θ)² ]

    ∇L = (2/n) Σ X_i (X_i^T θ - Y_i) + ω [ (2/N) Σ X_j (X_j^T θ - f_j) - (2/n) Σ X_i (X_i^T θ - f_i) ]

    Set ∇L = 0:
    (1/n) Σ X_i X_i^T θ + ω [ (1/N) Σ X_j X_j^T θ - (1/n) Σ X_i X_i^T θ ] = (1/n) Σ X_i Y_i + ω [ (1/N) Σ X_j f_j - (1/n) Σ X_i f_i ]

    LHS: [(1 - ω)(1/n) Σ X_i X_i^T + ω (1/N) Σ X_j X_j^T] θ
    RHS: (1/n) Σ X_i (Y_i - ω f_i) + ω (1/N) Σ X_j f_j

    So:
    θ̂_M-PP = A^{-1} · b
    where A = (1 - ω)(1/n) X_l^T X_l + ω (1/N) X_u^T X_u
    and b = (1/n) X_l^T (Y_l - ω f(X_l)) + ω (1/N) X_u^T f(X_u)

    Check: when ω = 1, we get:
    A = (1/N) X_u^T X_u
    b = (1/n) X_l^T (Y_l - f(X_l)) + (1/N) X_u^T f(X_u)
    This matches PPI++ ✓

    When ω = 0, we get:
    A = (1/n) X_l^T X_l
    b = (1/n) X_l^T Y_l
    This is classical LS ✓
    """
    Yhat_l = f(X_l)
    Yhat_u = f(X_u)
    n = len(Y_l)
    N = len(Yhat_u)
    d = X_l.shape[1]

    A = (1 - omega) * (X_l.T @ X_l) / n + omega * (X_u.T @ X_u) / N + 1e-8 * np.eye(d)
    b = (X_l.T @ (Y_l - omega * Yhat_l)) / n + omega * (X_u.T @ Yhat_u) / N

    theta_hat = np.linalg.solve(A, b)
    return theta_hat


def compute_classical_estimator(X_l, Y_l):
    """Classical estimator using only labeled data."""
    n, d = X_l.shape
    A = X_l.T @ X_l / n + 1e-8 * np.eye(d)
    b = X_l.T @ Y_l / n
    return np.linalg.solve(A, b)


def compute_naive_pp_estimator(X_l, Y_l, X_u, f):
    """Naive prediction-powered: treat all predictions as true labels."""
    Yhat_l = f(X_l)
    Yhat_u = f(X_u)

    X_all = np.vstack([X_l, X_u])
    Y_all = np.concatenate([Y_l, Yhat_u])

    n = len(Y_l) + len(Yhat_u)
    A = X_all.T @ X_all / n + 1e-8 * np.eye(X_all.shape[1])
    b = X_all.T @ Y_all / n
    return np.linalg.solve(A, b)


def compute_oracle_estimator(X_l, Y_l, X_u, Y_u_true):
    """Oracle: uses true Y for all data (unattainable upper bound)."""
    X_all = np.vstack([X_l, X_u])
    Y_all = np.concatenate([Y_l, Y_u_true])

    n = len(Y_all)
    A = X_all.T @ X_all / n + 1e-8 * np.eye(X_all.shape[1])
    b = X_all.T @ Y_all / n
    return np.linalg.solve(A, b)


# ──────────────────────────────────────────────────────────────────────
# Experiment Runner
# ──────────────────────────────────────────────────────────────────────

@dataclass
class ExperimentConfig:
    """Configuration for a single experiment scenario."""
    d: int = 5
    sigma: float = 1.0
    n_labeled: int = 50
    n_unlabeled: int = 500
    n_predictor_train: int = 200
    n_trials: int = 500
    g_type: str = "linear"  # "linear" or "nonlinear"
    omega_values: list = field(default_factory=lambda: [0.0, 0.25, 0.5, 0.75, 1.0])


def run_experiment(config: ExperimentConfig):
    """Run a full experiment with the given config, returning results."""

    # True parameter
    rng = np.random.default_rng(42)
    true_beta = rng.normal(0, 1, config.d)
    true_beta = true_beta / np.linalg.norm(true_beta) * 2.0

    # Define g function
    if config.g_type == "linear":
        g = lambda X: X @ true_beta
    elif config.g_type == "nonlinear":
        g = lambda X: X @ true_beta + 0.5 * np.sin(X[:, 0]) * np.cos(X[:, 1])
    else:
        raise ValueError(f"Unknown g_type: {config.g_type}")

    # Storage
    oracle_estimates = np.zeros((config.n_trials, config.d))
    classical_estimates = np.zeros((config.n_trials, config.d))
    naive_pp_estimates = np.zeros((config.n_trials, config.d))
    ppi_plus_estimates = np.zeros((config.n_trials, config.d))
    mpp_estimates = {w: np.zeros((config.n_trials, config.d)) for w in config.omega_values}

    for trial in range(config.n_trials):
        trial_rng = np.random.default_rng(trial + 1000)

        # Generate predictor from auxiliary data
        f, _ = generate_predictor(config.d, g, config.sigma, config.n_predictor_train, trial_rng)

        # Generate experimental data
        X_l, Y_l, X_u, Y_u_true = generate_data(
            config.n_labeled, config.n_unlabeled, config.d, g, config.sigma, trial_rng
        )

        # Compute estimators
        oracle_estimates[trial] = compute_oracle_estimator(X_l, Y_l, X_u, Y_u_true)
        classical_estimates[trial] = compute_classical_estimator(X_l, Y_l)
        naive_pp_estimates[trial] = compute_naive_pp_estimator(X_l, Y_l, X_u, f)
        ppi_plus_estimates[trial] = compute_ppi_plus_estimator(X_l, Y_l, X_u, f, None)

        for w in config.omega_values:
            mpp_estimates[w][trial] = compute_mpp_estimator(X_l, Y_l, X_u, f, w, None)

    # Compute metrics
    results = {}

    def compute_metrics(estimates):
        bias = np.mean(estimates, axis=0) - true_beta
        bias_sq_norm = np.sum(bias ** 2)
        variance = np.trace(np.cov(estimates.T))
        mse = np.mean(np.sum((estimates - true_beta) ** 2, axis=1))
        return bias_sq_norm, variance, mse

    results["oracle"] = compute_metrics(oracle_estimates)
    results["classical"] = compute_metrics(classical_estimates)
    results["naive_pp"] = compute_metrics(naive_pp_estimates)
    results["ppi_plus"] = compute_metrics(ppi_plus_estimates)
    for w in config.omega_values:
        results[f"mpp_w={w}"] = compute_metrics(mpp_estimates[w])

    return results, true_beta


# ──────────────────────────────────────────────────────────────────────
# Plotting
# ──────────────────────────────────────────────────────────────────────

def plot_comparison(conditions, all_results, x_label, x_values, filename):
    """Plot bias and variance across conditions."""
    n_conditions = len(conditions)
    first_result = all_results[0]
    omega_keys = sorted([k for k in first_result.keys() if k.startswith("mpp_w=")], key=lambda k: float(k.split("=")[1]))
    estimator_names = ["oracle", "classical", "naive_pp", "ppi_plus"] + omega_keys

    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    axes = axes.flatten()

    colors = plt.cm.viridis(np.linspace(0.1, 0.9, len(estimator_names)))
    markers = ['s', 'o', '^', 'D', 'v', '<', '>', 'p', '*', 'h']

    for idx, name in enumerate(estimator_names):
        bias_sq = [all_results[i][name][0] for i in range(n_conditions)]
        var = [all_results[i][name][1] for i in range(n_conditions)]
        mse = [all_results[i][name][2] for i in range(n_conditions)]

        label = name.replace("mpp_w=", "M-PP(ω=").replace("_", " ") + ")"

        # Short labels for legend
        short_labels = {
            "oracle": "Oracle (all true Y)",
            "classical": "Classical (labeled only)",
            "naive_pp": "Naive PP",
            "ppi_plus": "PPI++ (ω=1)",
        }
        for k, v in short_labels.items():
            if name.startswith(k):
                label = v
                break
        if name.startswith("mpp_w=0.0"):
            label = "M-PP (ω=0)"
        elif name.startswith("mpp_w=0.25"):
            label = "M-PP (ω=0.25)"
        elif name.startswith("mpp_w=0.5"):
            label = "M-PP (ω=0.5)"
        elif name.startswith("mpp_w=0.75"):
            label = "M-PP (ω=0.75)"
        elif name.startswith("mpp_w=1.0"):
            label = "M-PP (ω=1)"  # should match PPI++

        ax = axes[0]
        ax.plot(x_values, bias_sq, marker=markers[idx % len(markers)],
                color=colors[idx], label=label, markersize=6, linewidth=1.5)
        ax.set_xlabel(x_label)
        ax.set_ylabel("Squared Bias ||E[θ̂] - θ*||²")
        ax.set_title("Bias Comparison")
        ax.set_yscale("log")
        ax.grid(True, alpha=0.3)

        ax = axes[1]
        ax.plot(x_values, var, marker=markers[idx % len(markers)],
                color=colors[idx], label=label, markersize=6, linewidth=1.5)
        ax.set_xlabel(x_label)
        ax.set_ylabel("Variance (trace of Cov)")
        ax.set_title("Variance Comparison")
        ax.set_yscale("log")
        ax.grid(True, alpha=0.3)

        ax = axes[2]
        ax.plot(x_values, mse, marker=markers[idx % len(markers)],
                color=colors[idx], label=label, markersize=6, linewidth=1.5)
        ax.set_xlabel(x_label)
        ax.set_ylabel("MSE = Bias² + Variance")
        ax.set_title("MSE Comparison")
        ax.set_yscale("log")
        ax.grid(True, alpha=0.3)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 0.02),
               ncol=5, fontsize=8, framealpha=0.9)

    plt.tight_layout(rect=[0, 0.08, 1, 1])
    plt.savefig(OUTPUT_DIR / filename, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {filename}")


def plot_omega_tradeoff(all_results, omega_values, title, filename):
    """Show bias-variance-mse as a function of ω for a specific condition."""
    n_cond = len(all_results)

    fig, axes = plt.subplots(1, n_cond, figsize=(5 * n_cond, 4))
    if n_cond == 1:
        axes = [axes]

    for ci, axis in enumerate(axes):
        results = all_results[ci]
        bias_sq = [results[f"mpp_w={w}"][0] for w in omega_values]
        var = [results[f"mpp_w={w}"][1] for w in omega_values]
        mse = [results[f"mpp_w={w}"][2] for w in omega_values]

        axis.plot(omega_values, bias_sq, 's-', color='C0', label='Bias²', markersize=6)
        axis.plot(omega_values, var, 'o-', color='C1', label='Variance', markersize=6)
        axis.plot(omega_values, mse, 'D-', color='C2', label='MSE', markersize=6)
        axis.set_xlabel("ω (correction weight)")
        axis.set_ylabel("Value (log scale)")
        axis.set_yscale("log")
        axis.set_title(title[ci] if isinstance(title, list) else f"{title} (cond {ci})")
        axis.grid(True, alpha=0.3)
        axis.legend()

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / filename, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {filename}")


# ──────────────────────────────────────────────────────────────────────
# Main: Run Experiments
# ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("PPI++ vs M-PP Loss Simulation Experiment")
    print("=" * 60)

    # ── Experiment 1: Varying labeled data size ───────────────────────
    print("\n[Experiment 1] Varying labeled data size (n)...")
    n_values = [20, 50, 100, 200, 500]
    results_exp1 = {}
    for n in n_values:
        config = ExperimentConfig(
            d=5, sigma=1.0, n_labeled=n, n_unlabeled=1000,
            n_predictor_train=500, n_trials=500, g_type="linear"
        )
        res, _ = run_experiment(config)
        results_exp1[n] = res
        print(f"  n={n:>4}: PPI++ MSE={res['ppi_plus'][2]:.4f}, Classical MSE={res['classical'][2]:.4f}")

    plot_comparison(
        list(results_exp1.keys()),
        [results_exp1[n] for n in n_values],
        "Number of labeled samples (n)",
        n_values,
        "exp1_vary_n.png"
    )

    # Combine results for omega tradeoff plot
    all_results_exp1 = [results_exp1[n] for n in n_values]
    plot_omega_tradeoff(
        all_results_exp1,
        ExperimentConfig().omega_values,
        [f"n_labeled = {n}" for n in n_values],
        "exp1_omega_tradeoff.png"
    )

    # ── Experiment 2: Varying prediction quality (via auxiliary data size) ──
    print("\n[Experiment 2] Varying predictor quality (n_train)...")
    train_sizes = [50, 100, 200, 500, 2000]
    results_exp2 = {}
    for n_train in train_sizes:
        config = ExperimentConfig(
            d=5, sigma=1.0, n_labeled=50, n_unlabeled=1000,
            n_predictor_train=n_train, n_trials=500, g_type="linear"
        )
        res, _ = run_experiment(config)
        results_exp2[n_train] = res
        print(f"  n_train={n_train:>5}: PPI++ MSE={res['ppi_plus'][2]:.4f}, Classical MSE={res['classical'][2]:.4f}")

    plot_comparison(
        list(results_exp2.keys()),
        [results_exp2[n] for n in train_sizes],
        "Predictor training samples (model quality)",
        train_sizes,
        "exp2_vary_predictor_quality.png"
    )

    all_results_exp2 = [results_exp2[n] for n in train_sizes]
    plot_omega_tradeoff(
        all_results_exp2,
        ExperimentConfig().omega_values,
        [f"n_train = {n}" for n in train_sizes],
        "exp2_omega_tradeoff.png"
    )

    # ── Experiment 3: Varying noise level ─────────────────────────────
    print("\n[Experiment 3] Varying noise level (σ)...")
    sigma_values = [0.1, 0.5, 1.0, 2.0, 5.0]
    results_exp3 = {}
    for sigma in sigma_values:
        config = ExperimentConfig(
            d=5, sigma=sigma, n_labeled=50, n_unlabeled=1000,
            n_predictor_train=500, n_trials=500, g_type="linear"
        )
        res, _ = run_experiment(config)
        results_exp3[sigma] = res
        print(f"  σ={sigma:.1f}: PPI++ MSE={res['ppi_plus'][2]:.4f}, Classical MSE={res['classical'][2]:.4f}")

    plot_comparison(
        list(results_exp3.keys()),
        [results_exp3[s] for s in sigma_values],
        "Noise level (σ)",
        sigma_values,
        "exp3_vary_noise.png"
    )

    # ── Experiment 4: Varying unlabeled data size ─────────────────────
    print("\n[Experiment 4] Varying unlabeled data size (N)...")
    N_values = [100, 500, 1000, 5000, 10000]
    results_exp4 = {}
    for N in N_values:
        config = ExperimentConfig(
            d=5, sigma=1.0, n_labeled=50, n_unlabeled=N,
            n_predictor_train=500, n_trials=500, g_type="linear"
        )
        res, _ = run_experiment(config)
        results_exp4[N] = res
        print(f"  N={N:>5}: PPI++ MSE={res['ppi_plus'][2]:.4f}, Classical MSE={res['classical'][2]:.4f}")

    plot_comparison(
        list(results_exp4.keys()),
        [results_exp4[N] for N in N_values],
        "Number of unlabeled samples (N)",
        N_values,
        "exp4_vary_N.png"
    )

    # ── Experiment 5: Nonlinear setting (model misspecification) ──────
    print("\n[Experiment 5] Nonlinear g(X) — model misspecification...")
    config_nonlinear = ExperimentConfig(
        d=5, sigma=1.0, n_labeled=50, n_unlabeled=1000,
        n_predictor_train=500, n_trials=500, g_type="nonlinear"
    )
    res_nl, true_beta_nl = run_experiment(config_nonlinear)

    # For nonlinear, also run linear baseline for comparison
    config_linear = ExperimentConfig(
        d=5, sigma=1.0, n_labeled=50, n_unlabeled=1000,
        n_predictor_train=500, n_trials=500, g_type="linear"
    )
    res_lin, true_beta_lin = run_experiment(config_linear)

    print(f"\n  Linear setting:   PPI++ MSE={res_lin['ppi_plus'][2]:.4f}, Classical MSE={res_lin['classical'][2]:.4f}")
    print(f"  Nonlinear setting: PPI++ MSE={res_nl['ppi_plus'][2]:.4f}, Classical MSE={res_nl['classical'][2]:.4f}")

    # Plot nonlinear vs linear
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    estimator_names = ["classical", "naive_pp", "ppi_plus"] + [f"mpp_w={w}" for w in ExperimentConfig().omega_values]

    for setting_name, results in [("Linear", res_lin), ("Nonlinear", res_nl)]:
        for idx, name in enumerate(estimator_names):
            if name not in results:
                continue
            bias, var, mse = results[name]
            x_pos = idx * 2 + (0 if setting_name == "Linear" else 0.8)
            color = 'C0' if setting_name == "Linear" else 'C1'
            alpha = 1.0 if setting_name == "Linear" else 0.7

            axes[0].bar(x_pos, bias, width=0.7, color=color, alpha=alpha,
                       label=setting_name if idx == 0 else "")
            axes[1].bar(x_pos, var, width=0.7, color=color, alpha=alpha)
            axes[2].bar(x_pos, mse, width=0.7, color=color, alpha=alpha)

    for ax, title in zip(axes, ["Bias²", "Variance", "MSE"]):
        ax.set_title(title)
        ax.set_yscale("log")
        ax.set_xticks([i * 2 + 0.4 for i in range(len(estimator_names))])
        ax.set_xticklabels([n.replace("mpp_w=", "ω=") for n in estimator_names], rotation=45, ha='right', fontsize=8)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.2, axis='y')

    plt.suptitle("Linear vs Nonlinear g(X): Impact of Model Misspecification", fontsize=13)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "exp5_nonlinear_comparison.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved: exp5_nonlinear_comparison.png")

    # ── Experiment 6: Bias-Variance decomposition across all ω ────────
    print("\n[Experiment 6] Detailed ω sweep under varying labeled ratios...")
    omega_sweep = np.linspace(0, 1, 21)

    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    n_labeled_list = [20, 50, 100, 200]
    colors = plt.cm.coolwarm(np.linspace(0.2, 0.9, len(n_labeled_list)))

    for ni, n_l in enumerate(n_labeled_list):
        config = ExperimentConfig(
            d=5, sigma=1.0, n_labeled=n_l, n_unlabeled=1000,
            n_predictor_train=500, n_trials=300, g_type="linear",
            omega_values=list(omega_sweep)
        )
        res, _ = run_experiment(config)

        # Find the M-PP keys in the results and sort by omega value
        mpp_keys = sorted(
            [k for k in res.keys() if k.startswith("mpp_w=")],
            key=lambda k: float(k.split("=")[1])
        )
        mpp_omega_vals = np.array([float(k.split("=")[1]) for k in mpp_keys])
        bias_sq_list = np.array([res[k][0] for k in mpp_keys])
        var_list = np.array([res[k][1] for k in mpp_keys])
        mse_list = np.array([res[k][2] for k in mpp_keys])

        axes[0].plot(mpp_omega_vals, bias_sq_list, color=colors[ni], label=f"n={n_l}", linewidth=2)
        axes[1].plot(mpp_omega_vals, var_list, color=colors[ni], label=f"n={n_l}", linewidth=2)
        axes[2].plot(mpp_omega_vals, mse_list, color=colors[ni], label=f"n={n_l}", linewidth=2)

    for ax, title in zip(axes, ["Bias² vs ω", "Variance vs ω", "MSE vs ω"]):
        ax.set_xlabel("ω (correction weight)")
        ax.set_ylabel("Value (log scale)")
        ax.set_title(title)
        ax.set_yscale("log")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)

    plt.suptitle("Bias-Variance Tradeoff: ω ∈ [0, 1] Under Different Labeled Data Sizes", fontsize=13)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "exp6_omega_sweep.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved: exp6_omega_sweep.png")

    # ── Summary ───────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("All experiments completed. Figures saved to:")
    for f in sorted(OUTPUT_DIR.glob("*.png")):
        print(f"  {f.name}")
    print("=" * 60)


if __name__ == "__main__":
    main()
