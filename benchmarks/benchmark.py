"""
Where does the MPS backend beat the state vector, and where does it lose?

Runs four experiments and writes plots plus a results.md table to
benchmarks/results/:

1. GHZ scaling: low entanglement, so MPS memory grows linearly with n while
   the state vector doubles with every qubit.
2. Random brickwork circuits: entanglement grows with depth, and so does
   the MPS bond dimension, until the MPS is slower than the state vector.
3. Truncation: capping the bond dimension on a deep random circuit, and
   comparing the true fidelity with the backend's own estimate.
4. Grover: the multi-controlled Z touches every qubit at once, so the MPS
   has to merge the whole chain and gains nothing.

Usage:  python benchmarks/benchmark.py [--quick]
"""

import argparse
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from qsim import algorithms as A
from qsim.entanglement import profile_table

OUT = os.path.join(os.path.dirname(__file__), "results")

SV_COLOR = "#2a6fdb"
MPS_COLOR = "#e07b39"


def timed(fn):
    t0 = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - t0


def best_of(fn, repeats=3):
    best, result = np.inf, None
    for _ in range(repeats):
        result, t = timed(fn)
        best = min(best, t)
    return result, best


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3, linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    if xlabel == "depth":
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))


def ghz_scaling(quick):
    sv_ns = list(range(4, 21 if quick else 25, 2))
    mps_ns = [4, 8, 16, 32, 64, 128, 256] + ([] if quick else [512, 1024])
    rows = []
    sv_t, sv_m, mps_t, mps_m = [], [], [], []
    for n in sv_ns:
        sim, t = best_of(lambda: A.ghz(n).run("statevector"))
        sv_t.append(t)
        sv_m.append(sim.memory_bytes())
    for n in mps_ns:
        sim, t = best_of(lambda: A.ghz(n).run("mps"))
        mps_t.append(t)
        mps_m.append(sim.memory_bytes())
        rows.append((n, sim.max_bond_dim(), sim.memory_bytes(), t))

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    axes[0].plot(sv_ns, np.array(sv_m) / 1e6, "o-", color=SV_COLOR, label="state vector")
    axes[0].plot(mps_ns, np.array(mps_m) / 1e6, "s-", color=MPS_COLOR, label="MPS")
    axes[0].set_xscale("log", base=2)
    axes[0].set_yscale("log")
    style(axes[0], "GHZ state: memory", "qubits", "MB")
    axes[0].legend(frameon=False)
    axes[1].plot(sv_ns, sv_t, "o-", color=SV_COLOR, label="state vector")
    axes[1].plot(mps_ns, mps_t, "s-", color=MPS_COLOR, label="MPS")
    axes[1].set_xscale("log", base=2)
    axes[1].set_yscale("log")
    style(axes[1], "GHZ state: build time", "qubits", "seconds")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "ghz_scaling.png"), dpi=150)
    plt.close(fig)
    return rows, max(sv_ns)


def random_depth(quick):
    n = 16 if quick else 20
    depths = list(range(1, 13 if quick else 21))
    sv_t, mps_t, chi, ent = [], [], [], []
    for d in depths:
        c = A.random_circuit(n, d, seed=d)
        _, t = best_of(lambda: c.run("statevector"), 2)
        sv_t.append(t)
        sim, t = best_of(lambda: c.run("mps"), 2)
        mps_t.append(t)
        chi.append(sim.max_bond_dim())
        ent.append(max(sim.entanglement_profile()))

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    axes[0].plot(depths, chi, "s-", color=MPS_COLOR)
    axes[0].axhline(2 ** (n // 2), color="gray", linestyle="--", linewidth=1)
    axes[0].text(depths[0], 2 ** (n // 2) * 1.15, f"ceiling 2^{n // 2}", fontsize=8, color="gray")
    axes[0].set_yscale("log", base=2)
    style(axes[0], f"Random circuit, {n} qubits: max bond dimension", "depth", "max bond dimension")
    axes[1].plot(depths, sv_t, "o-", color=SV_COLOR, label="state vector")
    axes[1].plot(depths, mps_t, "s-", color=MPS_COLOR, label="MPS (exact)")
    axes[1].set_yscale("log")
    style(axes[1], f"Random circuit, {n} qubits: run time", "depth", "seconds")
    axes[1].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "random_depth.png"), dpi=150)
    plt.close(fig)

    crossover = next((d for d, a, b in zip(depths, sv_t, mps_t) if b > a), None)
    return n, list(zip(depths, chi, ent, sv_t, mps_t)), crossover


def truncation(quick):
    n, depth = (14, 10) if quick else (16, 12)
    c = A.random_circuit(n, depth, seed=7)
    exact = c.run("statevector").statevector()
    chis = [2, 4, 8, 16, 32, 64, 128]
    rows = []
    for chi in chis:
        sim = c.run("mps", max_bond=chi)
        true_f = abs(np.vdot(exact, sim.statevector())) ** 2
        rows.append((chi, true_f, sim.fidelity_estimate, sim.memory_bytes()))

    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    ax.plot(chis, [r[1] for r in rows], "o-", color=MPS_COLOR, label="true fidelity")
    ax.plot(chis, [r[2] for r in rows], "s--", color="gray", label="estimate")
    ax.set_xscale("log", base=2)
    ax.set_ylim(0, 1.05)
    style(ax, f"Capped bond dimension, {n} qubits, depth {depth}", "max bond dimension", "fidelity")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "truncation.png"), dpi=150)
    plt.close(fig)
    return n, depth, rows


def grover_cost(quick):
    ns = list(range(3, 11 if quick else 13))
    rows = []
    for n in ns:
        c = A.grover(n, 2 ** n - 3)
        sv, t_sv = timed(lambda: c.run("statevector"))
        mps, t_mps = timed(lambda: c.run("mps"))
        rows.append((n, sv.probabilities()[2 ** n - 3], t_sv, t_mps, mps.max_bond_seen))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="smaller sizes, about 30 seconds")
    args = parser.parse_args()
    os.makedirs(OUT, exist_ok=True)

    print("1/4 GHZ scaling")
    ghz_rows, sv_max = ghz_scaling(args.quick)
    print("2/4 random circuits by depth")
    rn, rand_rows, crossover = random_depth(args.quick)
    print("3/4 truncation")
    tn, tdepth, trunc_rows = truncation(args.quick)
    print("4/4 Grover")
    grover_rows = grover_cost(args.quick)

    states = {
        "GHZ": A.ghz(12).run("mps"),
        "W": A.w_state(12).run("mps"),
        "QFT|0..01>": A.basis_state("0" * 11 + "1").extend(A.qft(12)).run("mps"),
        "Grover": A.grover(12, 1000).run("mps"),
        "random d=10": A.random_circuit(12, 10, seed=0).run("mps"),
    }

    md = ["# Benchmark results", ""]
    md.append(f"Generated by `python benchmarks/benchmark.py{' --quick' if args.quick else ''}`.")
    md.append("Times depend on the machine; the shapes of the curves are what matter.")
    md += ["", "## 1. GHZ state", "", "![](ghz_scaling.png)", "",
           "| qubits | max bond | MPS memory | MPS time (s) |", "|---|---|---|---|"]
    for n, chi, mem, t in ghz_rows:
        md.append(f"| {n} | {chi} | {mem / 1024:.1f} KB | {t:.4f} |")
    md += ["", f"The state vector stops at {sv_max} qubits here ({2 ** sv_max * 16 / 1e6:.0f} MB). "
           f"The MPS for {ghz_rows[-1][0]} qubits takes {ghz_rows[-1][2] / 1024:.0f} KB.", ""]

    md += ["## 2. Random brickwork circuits", "", "![](random_depth.png)", "",
           f"{rn} qubits. Exact MPS (no cap on the bond dimension).", "",
           "| depth | max bond | max entropy (bits) | state vector (s) | MPS (s) |", "|---|---|---|---|---|"]
    for d, chi, e, a, b in rand_rows:
        md.append(f"| {d} | {chi} | {e:.2f} | {a:.4f} | {b:.4f} |")
    md += ["", f"MPS is slower than the state vector from depth {crossover} on." if crossover
           else "MPS stayed faster at every depth tried.", ""]

    md += ["## 3. Capping the bond dimension", "", "![](truncation.png)", "",
           f"{tn} qubits, depth {tdepth}.", "",
           "| max bond | true fidelity | estimate | memory |", "|---|---|---|---|"]
    for chi, f, est, mem in trunc_rows:
        md.append(f"| {chi} | {f:.4f} | {est:.4f} | {mem / 1024:.1f} KB |")
    md.append("")

    md += ["## 4. Grover search", "",
           "| qubits | P(marked) | state vector (s) | MPS (s) | largest bond reached |", "|---|---|---|---|---|"]
    for n, p, a, b, chi in grover_rows:
        md.append(f"| {n} | {p:.3f} | {a:.4f} | {b:.4f} | {chi} |")
    md.append("")

    md += ["## Entanglement profiles (12 qubits)", "",
           "Entropy in bits at each of the 11 cuts.", "", "```", profile_table(states), "```", ""]

    with open(os.path.join(OUT, "results.md"), "w") as f:
        f.write("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
