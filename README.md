# Quantum Circuit Simulator: State Vector + MPS

A quantum circuit simulator in Python with two backends you can swap with one argument: an exact state-vector simulator and a matrix product state (MPS) simulator. You write a circuit once, run it on both, and check that they agree. The MPS backend handles low-entanglement circuits on hundreds of qubits, and the benchmarks show exactly where it stops being worth it.

This project merges two earlier ones of mine:

- **Quantum-Computer-v1** (Pyret): a state-vector simulator for up to 5 qubits with a recursive test for entanglement. It's ported to NumPy here as the `statevector` backend, and the original is kept in `legacy/pyret/`.
- **Tensor-Network-Tests** (Python): an MPS simulator, Grover's search and tensor-train compression of an insurance data cube. The MPS code became the `mps` backend, and the compression script is in `examples/`.

## Quick start

    pip install numpy matplotlib pandas pytest

```python
from qsim import Circuit

c = Circuit(3).h(0).cx(0, 1).cx(1, 2)       # 3-qubit GHZ state

exact = c.run("statevector")
mps = c.run("mps")

exact.statevector()           # [0.707, 0, 0, 0, 0, 0, 0, 0.707]
mps.bond_dims()               # [2, 2]
mps.entanglement_profile()    # [1.0, 1.0]  (bits at each cut)
mps.sample(1000, rng=0)       # {'000': 515, '111': 485}
```

Then:

    python examples/quickstart.py
    python benchmarks/benchmark.py      # about 3 minutes; --quick for ~30 s
    python -m pytest

Qubit 0 is the leftmost bit of a basis state, the same convention as the Pyret version.

## The two backends

| | `statevector` | `mps` |
|---|---|---|
| Stores | all 2^n amplitudes | a chain of n tensors with bond dimension chi |
| Memory | 16 · 2^n bytes | about 32 · n · chi^2 bytes |
| Exact? | always | yes, unless you set `max_bond` |
| Practical size | about 25 qubits | hundreds of qubits if entanglement stays low |

Both support any gate on any qubits, in any order. The MPS backend brings qubits that aren't neighbours together with SWAPs, applies the gate, and swaps them back. Gates on three or more qubits (Toffoli, multi-controlled Z) are applied by merging the touched sites into one tensor and splitting it back apart with SVDs.

The MPS is kept in mixed canonical form, so it can do things that would otherwise need the full state vector:

- `amplitude("0110...")` in O(n · chi^2)
- `sample(shots)` one qubit at a time, never building the full vector (1000 shots of a 500-qubit GHZ state take about 4 s)
- `entanglement_profile()` reads Schmidt values straight off each bond
- `fidelity_estimate` tracks how much weight was thrown away by truncation

## Gates

H, X, Y, Z, S, T, RX, RY, RZ, phase, CNOT, CZ, SWAP, controlled phase, Toffoli, multi-controlled Z, and any unitary you pass in with `c.unitary(matrix, qubits)`. Diagonal gates can be given as just their diagonal, which keeps a 12-qubit multi-controlled Z at 4096 numbers instead of a 268 MB matrix.

## Entanglement

The Pyret simulator answered a yes/no question: does the state factor into single qubits? That test is ported as `is_fully_separable()`, with its original check cases in the tests. On top of it, `entanglement_entropy(cut)` measures how much entanglement crosses a cut in bits, and `entanglement_profile()` does every cut at once. Both backends give the same numbers.

```
12 qubits, entropy in bits at each cut
GHZ            1.00 1.00 1.00 1.00 1.00 1.00 1.00 1.00 1.00 1.00 1.00
W              0.41 0.65 0.81 0.92 0.98 1.00 0.98 0.92 0.81 0.65 0.41
random d=10    0.97 1.93 2.34 2.89 2.60 3.14 3.02 3.02 2.55 1.86 0.96
```

This matters because an MPS needs bond dimension at least 2^S to hold S bits of entanglement at a cut. So the entropy profile predicts the MPS's cost before you run anything big.

## Algorithms

All in `qsim/algorithms.py`, all returning circuits that run on either backend:

- GHZ and W states
- Quantum Fourier transform (tested against the DFT matrix)
- Bernstein-Vazirani with an ancilla, so the oracle is a set of long-range CNOTs
- Grover's search built from X, H and multi-controlled Z gates, instead of the dense 2^n × 2^n oracle and diffusion matrices the old version used
- Random brickwork circuits, for benchmarking

## Benchmark results

Full tables are in [`benchmarks/results/results.md`](benchmarks/results/results.md). Times are from one run in a cloud container, so yours will differ. The shapes of the curves are what carry over.

**GHZ scaling.** The MPS keeps bond dimension 2 at any size. A 1024-qubit GHZ state takes 128 KB and 0.07 s. The state vector stops at 24 qubits, where it already needs 268 MB.

![](benchmarks/results/ghz_scaling.png)

**Random circuits.** On 20 qubits the MPS bond dimension doubles every two layers until it hits the ceiling of 2^10. The MPS is about 80 times faster than the state vector at depth 1 and loses from depth 18 on.

![](benchmarks/results/random_depth.png)

**Truncation.** Capping the bond dimension on a 16-qubit, depth-12 random circuit: chi = 16 keeps fidelity 0.967 with 75 KB of memory, and the backend's own estimate matches the true fidelity to three decimals once chi is 16 or more.

![](benchmarks/results/truncation.png)

**Grover.** The surprise. My old README said Grover's search spreads entanglement across every qubit. It doesn't: the bond dimension never goes above 2, because the state during Grover is always a combination of just two states, the marked item and the uniform superposition. The MPS still loses (0.10 s vs 0.06 s at 12 qubits), but for a different reason. The multi-controlled Z touches every qubit, so the MPS has to merge the whole chain into one 2^n tensor for each gate. The cost comes from the gates, not from the state.

## Layout

```
qsim/
  circuit.py        Circuit class, runs on either backend
  statevector.py    state-vector backend (port of the Pyret simulator)
  mps.py            MPS backend
  entanglement.py   separability test, Schmidt values, entropy
  algorithms.py     GHZ, W, QFT, Bernstein-Vazirani, Grover, random circuits
  gates.py          gate matrices
tests/              pytest: backends agree, algorithms, entanglement
benchmarks/         benchmark.py and its results
examples/           quickstart.py, tensor_train_compression.py
legacy/pyret/       the original Pyret simulator, unchanged
```

## Tests

`python -m pytest` runs 97 tests. The main one builds random circuits from every gate type (including 3-qubit gates on qubits in scrambled order) and checks that the two backends produce the same state to 1e-9.

## The Pyret version

`legacy/pyret/quantum-computer.arr` is the original interactive simulator. Paste it into [code.pyret.org](https://code.pyret.org) and click Run. Its README is next to it.

## Limits

- `statevector()` and `probabilities()` on the MPS still build the full vector, so they refuse more than 26 qubits. Use `amplitude` or `sample` for bigger states.
- No noise model and no mid-circuit measurement yet.
- The SWAP routing is the simple version: it can make long-range gates expensive on deep circuits.
