"""
A short tour: one circuit, two backends, and what entanglement does to the cost.

    python examples/quickstart.py
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from qsim import Circuit, algorithms as A


def section(title):
    print(f"\n=== {title} ===")


section("Bell state on both backends")
c = Circuit(2).h(0).cx(0, 1)
sv = c.run("statevector")
mps = c.run("mps")
print("state vector:", np.round(sv.statevector(), 3))
print("MPS         :", np.round(mps.statevector(), 3))
print("entangled?  :", sv.is_entangled(), "| entropy:", round(sv.entanglement_entropy(1), 3), "bits")

section("Toffoli on non-neighbouring qubits")
c = Circuit(5).x(0).x(4).ccx(4, 0, 2)
for backend in ["statevector", "mps"]:
    print(f"{backend:<12}", c.run(backend).sample(1, rng=0))

section("GHZ state on 500 qubits (MPS only)")
n = 500
big = A.ghz(n).run("mps")
print("max bond dimension:", big.max_bond_dim())
print("memory            :", big.memory_bytes() // 1024, "KB  (a state vector would need 2^500 amplitudes)")
print("amplitude |0...0> :", round(big.amplitude("0" * n).real, 4))
print("amplitude |1...1> :", round(big.amplitude("1" * n).real, 4))
counts = big.sample(1000, rng=1)
print("1000 shots        :", {k[:6] + "...": v for k, v in counts.items()})

section("Entanglement profiles, 10 qubits")
for name, circ in [("GHZ", A.ghz(10)), ("W", A.w_state(10)),
                   ("random d=8", A.random_circuit(10, 8, seed=0))]:
    prof = circ.run("mps").entanglement_profile()
    print(f"{name:<11}", " ".join(f"{e:.2f}" for e in prof))

section("Bernstein-Vazirani")
secret = "1101001"
counts = A.bernstein_vazirani(secret).run("mps").sample(20, rng=2)
print("secret:", secret, "| measured:", {k[:-1]: v for k, v in counts.items()})

section("Grover, 16 items, marked = 11")
p = A.grover(4, 11).run("statevector").probabilities()
print("P(11) =", round(p[11], 4), "(a random guess gets 0.0625)")

section("Capping the bond dimension")
c = A.random_circuit(14, 10, seed=3)
exact = c.run("statevector").statevector()
for chi in [4, 16, 64]:
    approx = c.run("mps", max_bond=chi)
    f = abs(np.vdot(exact, approx.statevector())) ** 2
    print(f"max bond {chi:>3}: true fidelity {f:.4f}, estimated {approx.fidelity_estimate:.4f}")
