import numpy as np
import pytest

from qsim import Circuit, MPS, StateVector, algorithms as A
from qsim.entanglement import is_fully_separable

BACKENDS = ["statevector", "mps"]


# covers the check blocks in legacy/pyret/quantum-computer.arr, plus a few more
@pytest.mark.parametrize("vec,separable", [
    ([0, 1, 0, 0], True),
    ([1, 0, 0, 0], True),
    ([0.5, 0.5, 0.5, 0.5], True),
    ([1 / np.sqrt(2), 0, 0, 1 / np.sqrt(2)], False),       # Bell
    ([0, 1 / np.sqrt(2), 1 / np.sqrt(2), 0], False),       # Bell
    ([1 / np.sqrt(2), 0, 0, 0, 0, 0, 0, 1 / np.sqrt(2)], False),  # GHZ
    ([0, 0, 0, 0, 0, 0, 1, 0], True),
])
def test_separability_port(vec, separable):
    assert is_fully_separable(vec) == separable
    assert StateVector.from_vector(vec).is_fully_separable() == separable
    assert MPS.from_statevector(vec).is_fully_separable() == separable


@pytest.mark.parametrize("backend", BACKENDS)
def test_product_state_has_zero_entropy(backend):
    c = Circuit(5).h(0).rx(0.3, 1).x(3).ry(1.2, 4)
    prof = c.run(backend).entanglement_profile()
    assert np.allclose(prof, 0, atol=1e-9)


@pytest.mark.parametrize("backend", BACKENDS)
def test_ghz_has_one_bit_at_every_cut(backend):
    assert np.allclose(A.ghz(8).run(backend).entanglement_profile(), 1)


@pytest.mark.parametrize("backend", BACKENDS)
def test_w_state_entropy(backend):
    # cutting W_n after k qubits leaves a two-level split with weights k/n and (n-k)/n
    n = 6
    prof = A.w_state(n).run(backend).entanglement_profile()
    for k, e in enumerate(prof, start=1):
        p = np.array([k / n, (n - k) / n])
        assert e == pytest.approx(-(p * np.log2(p)).sum())


def test_backends_agree_on_entropy():
    c = A.random_circuit(8, 6, seed=2)
    a = c.run("statevector").entanglement_profile()
    b = c.run("mps").entanglement_profile()
    assert np.allclose(a, b, atol=1e-8)


def test_entropy_bounded_by_bond_dimension():
    mps = A.random_circuit(12, 8, seed=4).run("mps")
    for e, chi in zip(mps.entanglement_profile(), mps.bond_dims()):
        assert e <= np.log2(chi) + 1e-9
