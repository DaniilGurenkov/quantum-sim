"""The two backends must agree on every circuit when the MPS isn't truncated."""

import numpy as np
import pytest

from qsim import Circuit, MPS, StateVector, gates as g


def random_mixed_circuit(n, n_gates, seed):
    rng = np.random.default_rng(seed)
    c = Circuit(n)
    for _ in range(n_gates):
        kind = rng.integers(0, 6) if n >= 3 else rng.integers(0, 4)
        if kind == 0 or n == 1:
            c.unitary(g.random_unitary(2, rng), [int(rng.integers(n))])
        elif kind == 1:
            a, b = rng.choice(n, 2, replace=False)
            c.cx(int(a), int(b))
        elif kind == 2:
            a, b = rng.choice(n, 2, replace=False)
            c.unitary(g.random_unitary(4, rng), [int(a), int(b)])
        elif kind == 3:
            a, b = rng.choice(n, 2, replace=False)
            c.cp(float(rng.uniform(0, 2 * np.pi)), int(a), int(b))
        elif kind == 4:
            a, b, t = rng.choice(n, 3, replace=False)
            c.ccx(int(a), int(b), int(t))
        else:
            qs = rng.choice(n, 3, replace=False)
            c.unitary(g.random_unitary(8, rng), [int(q) for q in qs])
    return c


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("seed", range(5))
def test_backends_agree(n, seed):
    c = random_mixed_circuit(n, 30, seed)
    sv = c.run("statevector").statevector()
    mps = c.run("mps")
    assert np.allclose(sv, mps.statevector(), atol=1e-9)
    assert np.isclose(np.linalg.norm(mps.statevector()), 1)
    assert mps.fidelity_estimate > 1 - 1e-9


@pytest.mark.parametrize("seed", range(5))
def test_diagonal_gates_match_dense(seed):
    rng = np.random.default_rng(seed)
    n = 5
    prep = random_mixed_circuit(n, 15, seed + 100)
    for k in [1, 2, 3, 4]:
        qs = [int(q) for q in rng.choice(n, k, replace=False)]
        d = np.exp(1j * rng.uniform(0, 2 * np.pi, 2 ** k))
        dense = Circuit(n).extend(prep).unitary(np.diag(d), qs)
        diag = Circuit(n).extend(prep).unitary(d, qs)
        expected = dense.run().statevector()
        assert np.allclose(diag.run().statevector(), expected)
        assert np.allclose(diag.run("mps").statevector(), expected)


def test_gate_order_matters():
    # CNOT(0 -> 2) and CNOT(2 -> 0) are different gates
    for backend in ["statevector", "mps"]:
        a = Circuit(3).x(0).cx(0, 2).run(backend).probabilities()
        b = Circuit(3).x(0).cx(2, 0).run(backend).probabilities()
        assert a[0b101] == pytest.approx(1)
        assert b[0b100] == pytest.approx(1)


def test_single_gates_match_definitions():
    for q in range(3):
        for name, m in [("X", g.X), ("H", g.H), ("S", g.S), ("T", g.T)]:
            c = Circuit(3).unitary(m, [q], name)
            full = np.kron(np.kron(np.eye(2 ** q), m), np.eye(2 ** (2 - q)))
            expected = full[:, 0]
            assert np.allclose(c.run().statevector(), expected)
            assert np.allclose(c.run("mps").statevector(), expected)


def test_toffoli_truth_table():
    for bits in range(8):
        s = format(bits, "03b")
        c = Circuit(3)
        for i, b in enumerate(s):
            if b == "1":
                c.x(i)
        c.ccx(0, 1, 2)
        out = s[:2] + (str(1 - int(s[2])) if s[:2] == "11" else s[2])
        for backend in ["statevector", "mps"]:
            assert c.run(backend).probabilities()[int(out, 2)] == pytest.approx(1)


def test_from_statevector_roundtrip():
    rng = np.random.default_rng(0)
    v = rng.standard_normal(64) + 1j * rng.standard_normal(64)
    v /= np.linalg.norm(v)
    assert np.allclose(MPS.from_statevector(v).statevector(), v)
    assert np.allclose(StateVector.from_vector(v).statevector(), v)


def test_from_qubits_is_tensor_product():
    # the Pyret get-state: |1> (x) |+> (x) |0>
    plus = [1, 1]
    sv = StateVector.from_qubits([[0, 1], plus, [1, 0]])
    expected = np.kron(np.kron([0, 1], np.array(plus) / np.sqrt(2)), [1, 0])
    assert np.allclose(sv.statevector(), expected)


def test_truncation_lowers_fidelity_estimate():
    from qsim.algorithms import random_circuit
    c = random_circuit(10, 10, seed=1)
    exact = c.run().statevector()
    approx = c.run("mps", max_bond=4)
    assert approx.max_bond_dim() <= 4
    true_fid = abs(np.vdot(exact, approx.statevector())) ** 2
    assert approx.fidelity_estimate < 0.999
    assert 0 < true_fid < 1
    # the estimate tracks the true fidelity roughly, not exactly
    assert abs(approx.fidelity_estimate - true_fid) < 0.25


def test_bad_inputs():
    with pytest.raises(ValueError):
        Circuit(2).cx(0, 2)
    with pytest.raises(ValueError):
        Circuit(2).cx(1, 1)
    with pytest.raises(ValueError):
        Circuit(2).run("gpu")
