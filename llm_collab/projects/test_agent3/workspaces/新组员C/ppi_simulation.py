import numpy as np
import matplotlib.pyplot as plt
from matplotlib import rcParams

rcParams['font.size'] = 12
rcParams['axes.unicode_minus'] = False

# ============================================================
# 1. 模拟数据生成 & 模型误假设设置
# ============================================================
# 真实 DGP: Y = theta0_true + theta1_true * X + N(0, sigma^2)
# 外部函数 f(X) = a_f + b_f * X，可能偏离真实参数

def generate_data(N_large=10000, n_small=200, theta0_true=1.0, theta1_true=2.0,
                  sigma=1.0, f_bias_int=0.0, f_bias_slope=0.0, seed=42):
    """
    f_bias_int  : 截距偏差 a_f = theta0_true + f_bias_int
    f_bias_slope: 斜率偏差 b_f = theta1_true + f_bias_slope
    """
    rng = np.random.default_rng(seed)
    X_large = rng.uniform(-3, 3, size=N_large)
    X_small = rng.uniform(-3, 3, size=n_small)

    # 真实标签
    Y_small = theta0_true + theta1_true * X_small + rng.normal(0, sigma, size=n_small)

    return X_large, X_small, Y_small


def f_predict(X, theta0_f, theta1_f):
    """外部函数 f(X) —— 带截距的线性模型"""
    return theta0_f + theta1_f * X


# ============================================================
# 2. 损失函数与 PPI++ 估计量
# ============================================================
# 模型: Y = θ0 + θ1 * X + ε
# MSE 损失: L(θ) = (1/m) Σ (Y_i - θ0 - θ1 * X_i)²
#
# PPI++ 目标: min_θ [L̃^f_N(θ) + λ(L_n(θ) - L^f_n(θ))]
# = min_θ [mean((f(X_large)-θ0-θ1*X_large)²) + λ(mean((Y_small-θ0-θ1*X_small)²) - mean((f_small-θ0-θ1*X_small)²))]
#
# 解析解 (OLS):
#   Design matrix X = [1, x]
#   β̂ = (X_largeᵀX_large)⁻¹ [X_largeᵀf_large + λ X_smallᵀ(Y_small - f_small)]

def ppi_estimator(X_large, f_large, X_small, Y_small, f_small, lam=1.0):
    """
    PPI++ 估计量 (含截距的线性回归)，MSE 损失解析解。

    参数:
      X_large  : 大规模无标签特征 (N,)
      f_large  : 外部函数在大规模数据上的预测 (N,)
      X_small  : 小规模有标签特征 (n,)
      Y_small  : 小规模真实标签 (n,)
      f_small  : 外部函数在小规模数据上的预测 (n,)
      lam      : λ 权重参数

    返回:
      (theta0_hat, theta1_hat)
    """
    # 设计矩阵
    Xl_mat = np.column_stack([np.ones_like(X_large), X_large])  # (N, 2)
    Xs_mat = np.column_stack([np.ones_like(X_small), X_small])  # (n, 2)

    # X_largeᵀ X_large
    XlTXl = Xl_mat.T @ Xl_mat  # (2, 2)
    # X_largeᵀ f_large
    XlTf = Xl_mat.T @ f_large  # (2,)
    # X_smallᵀ (Y_small - f_small)
    XsTdiff = Xs_mat.T @ (Y_small - f_small)  # (2,)

    rhs = XlTf + lam * XsTdiff
    beta = np.linalg.solve(XlTXl, rhs)

    return beta[0], beta[1]


# ============================================================
# 3. Monte Carlo 仿真
# ============================================================

def run_single_trial(theta0_true, theta1_true, theta0_f, theta1_f,
                     N_large, n_small, sigma, lam, seed):
    X_large, X_small, Y_small = generate_data(
        N_large=N_large, n_small=n_small,
        theta0_true=theta0_true, theta1_true=theta1_true, sigma=sigma, seed=seed)

    f_large = f_predict(X_large, theta0_f, theta1_f)
    f_small = f_predict(X_small, theta0_f, theta1_f)

    t0, t1 = ppi_estimator(X_large, f_large, X_small, Y_small, f_small, lam=lam)
    return t0, t1


def monte_carlo_simulation(theta0_true=1.0, theta1_true=2.0,
                           N_large=10000, n_small=200, sigma=1.0, n_trials=500):
    """
    遍历不同 f 逼近程度和 λ 值。
    逼近程度通过 f 参数与真实参数的差异衡量。
    """
    # f 参数设置: (label, theta0_f, theta1_f) —— 偏离真实 (1.0, 2.0) 的程度
    f_specs = [
        ("Good (f = true)",                    1.0, 2.0),
        ("Slight bias (a=1.5, b=2.0)",         1.5, 2.0),
        ("Moderate (a=1.5, b=1.5)",            1.5, 1.5),
        ("Poor (a=3.0, b=1.0)",                3.0, 1.0),
        ("Reverse slope (a=3.0, b=-0.5)",      3.0, -0.5),
    ]

    lam_values = np.linspace(0.0, 3.0, 16)

    # 只用 θ₁ (斜率) 来考察 —— 更清晰
    results = {}
    for label, th0_f, th1_f in f_specs:
        bias_arr = np.zeros(len(lam_values))
        var_arr = np.zeros(len(lam_values))
        mse_arr = np.zeros(len(lam_values))

        for i, lam in enumerate(lam_values):
            estimates = np.zeros(n_trials)
            for trial in range(n_trials):
                t0, t1 = run_single_trial(
                    theta0_true=theta0_true, theta1_true=theta1_true,
                    theta0_f=th0_f, theta1_f=th1_f,
                    N_large=N_large, n_small=n_small, sigma=sigma,
                    lam=lam, seed=trial * 1000 + 42)
                estimates[trial] = t1  # 考察斜率 θ₁

            bias_arr[i] = np.mean(estimates) - theta1_true
            var_arr[i] = np.var(estimates, ddof=1)
            mse_arr[i] = bias_arr[i] ** 2 + var_arr[i]

        results[label] = {"lam": lam_values, "bias": bias_arr,
                          "var": var_arr, "mse": mse_arr}

    return results, lam_values


# ============================================================
# 4. 运行并可视化
# ============================================================

print("Running Monte Carlo simulation (500 trials each, 16 λ × 5 specs)...")
results, lam_values = monte_carlo_simulation(
    theta0_true=1.0, theta1_true=2.0,
    N_large=10000, n_small=200, sigma=1.0, n_trials=500)
print("Simulation complete.\n")

# ===========================
# 图1: Bias / Variance / MSE vs λ
# ===========================
fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))

colors = plt.cm.tab10(np.arange(len(results)))
markers = ['o', 's', 'D', '^', 'v']

for idx, (label, data) in enumerate(results.items()):
    ax = axes[0]
    ax.plot(data["lam"], data["bias"], color=colors[idx], marker=markers[idx],
            markersize=5, label=label, linewidth=1.5)
    axes[1].plot(data["lam"], data["var"], color=colors[idx], marker=markers[idx],
                 markersize=5, label=label, linewidth=1.5)
    axes[2].plot(data["lam"], data["mse"], color=colors[idx], marker=markers[idx],
                 markersize=5, label=label, linewidth=1.5)

for ax in axes:
    ax.axvline(x=1.0, color='red', linestyle='--', alpha=0.5,
               label='Original PPI++ (λ=1)')
    ax.set_xlabel('λ')

axes[0].set_ylabel('Bias of θ̂₁')
axes[0].set_title('Estimation Bias vs λ')
axes[0].grid(True, alpha=0.3)
axes[0].legend(fontsize=7, loc='upper right')

axes[1].set_ylabel('Variance of θ̂₁')
axes[1].set_title('Estimation Variance vs λ')
axes[1].grid(True, alpha=0.3)
axes[1].legend(fontsize=7, loc='upper right')

axes[2].set_ylabel('MSE of θ̂₁')
axes[2].set_title('MSE (Bias² + Variance) vs λ')
axes[2].grid(True, alpha=0.3)
axes[2].legend(fontsize=7, loc='upper right')

plt.tight_layout()
plt.savefig('ppi_comparison.png', dpi=150, bbox_inches='tight')
plt.show()

# ===========================
# 图2: 偏差-方差分解热力图
# ===========================
fig2, axes2 = plt.subplots(1, 2, figsize=(14, 5))

labels_short = [l.split('(')[0].strip() for l in results.keys()]

bias_matrix = np.array([results[l]["bias"] for l in results.keys()])
var_matrix = np.array([results[l]["var"] for l in results.keys()])

im1 = axes2[0].imshow(bias_matrix, aspect='auto', cmap='RdBu_r',
                       extent=[lam_values[0], lam_values[-1],
                               len(results) - 0.5, -0.5],
                       vmin=-2, vmax=2)
axes2[0].set_yticks(range(len(results)))
axes2[0].set_yticklabels(labels_short)
axes2[0].set_xlabel('λ')
axes2[0].set_title('Bias Heatmap')
axes2[0].axvline(x=1.0, color='red', linestyle='--', alpha=0.7)
plt.colorbar(im1, ax=axes2[0])

im2 = axes2[1].imshow(var_matrix, aspect='auto', cmap='YlOrRd',
                       extent=[lam_values[0], lam_values[-1],
                               len(results) - 0.5, -0.5])
axes2[1].set_yticks(range(len(results)))
axes2[1].set_yticklabels(labels_short)
axes2[1].set_xlabel('λ')
axes2[1].set_title('Variance Heatmap')
axes2[1].axvline(x=1.0, color='red', linestyle='--', alpha=0.7)
plt.colorbar(im2, ax=axes2[1])

plt.tight_layout()
plt.savefig('ppi_heatmaps.png', dpi=150, bbox_inches='tight')
plt.show()

# ===========================
# 文本输出: 最优 λ 及与 λ=1 的对比
# ===========================
print("\n" + "=" * 72)
print(f"{'f Specification':<35} {'Best λ':<8} {'Bias':<10} {'Var':<10} {'MSE':<10}")
print("=" * 72)
for label, data in results.items():
    best_idx = np.argmin(data["mse"])
    print(f"{label:<35} {data['lam'][best_idx]:<8.2f} "
          f"{data['bias'][best_idx]:<10.4f} {data['var'][best_idx]:<10.6f} "
          f"{data['mse'][best_idx]:<10.6f}")

print()
print(f"{'':<35} {'λ=1.00':<8} {'Bias':<10} {'Var':<10} {'MSE':<10}")
print("-" * 72)
for label, data in results.items():
    idx_l1 = np.argmin(np.abs(data["lam"] - 1.0))
    print(f"{label:<35} {'λ=1':<8} "
          f"{data['bias'][idx_l1]:<10.4f} {data['var'][idx_l1]:<10.6f} "
          f"{data['mse'][idx_l1]:<10.6f}")

print(f"\nPlots saved: ppi_comparison.png, ppi_heatmaps.png")
