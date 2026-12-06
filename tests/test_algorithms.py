import numpy as np
import pytest

from qsim import algorithms as A

BACKENDS = ["statevector", "mps"]


@pytest.mark.parametrize("backend", BACKENDS)
def test_bell(backend):
    v = A.bell().run(backend).statevector()
    assert np.allclose(v, [1 / np.sqrt(2), 0, 0, 1 / np.sqrt(2)])


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("n", [2, 5, 10])
def test_ghz(backend, n):
    p = A.ghz(n).run(backend).probabilities()
    assert p[0] == pytest.approx(0.5)
    assert p[-1] == pytest.approx(0.5)


def test_large_ghz_on_mps_only():
    n = 300
    mps = A.ghz(n).run("mps")
    assert mps.max_bond_dim() == 2
    assert mps.amplitude("0" * n) == pytest.approx(1 / np.sqrt(2))
    assert mps.amplitude("1" * n) == pytest.approx(1 / np.sqrt(2))
    assert mps.amplitude("01" * (n // 2)) == pytest.approx(0)
    counts = mps.sample(200, rng=0)
    assert set(counts) <= {"0" * n, "1" * n}


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("n", [2, 3, 6])
def test_w_state(backend, n):
    v = A.w_state(n).run(backend).statevector()
    expected = np.zeros(2 ** n)
    for k in range(n):
        expected[1 << (n - 1 - k)] = 1 / np.sqrt(n)
    assert np.allclose(v, expected)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("n", [1, 2, 3, 5])
def test_qft_matches_dft(backend, n):
    N = 2 ** n
    dft = np.exp(2j * np.pi * np.outer(range(N), range(N)) / N) / np.sqrt(N)
    for x in [0, 1, N - 1, N // 2]:
        bits = format(x, f"0{n}b")
        c = A.basis_state(bits).extend(A.qft(n))
        assert np.allclose(c.run(backend).statevector(), dft[:, x])


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("secret", ["1", "101", "110010", "0000"])
def test_bernstein_vazirani(backend, secret):
    counts = A.bernstein_vazirani(secret).run(backend).sample(50, rng=3)
    assert {k[:-1] for k in counts} == {secret}


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("n,marked", [(3, 5), (4, 11), (5, 0), (6, 42)])
def test_grover(backend, n, marked):
    p = A.grover(n, marked).run(backend).probabilities()
    assert p[marked] > 0.9
    assert np.argmax(p) == marked


def test_grover_matches_old_dense_version():
    # Tensor-Network-Tests reported 0.961 for 16 items, 3 iterations
    p = A.grover(4, 11, iterations=3).run("mps").probabilities()
    assert p[11] == pytest.approx(0.961, abs=1e-3)
