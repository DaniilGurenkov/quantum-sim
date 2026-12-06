"""
Gate definitions.

Every gate is a unitary matrix plus the qubits it acts on. For a gate on
qubits (a, b, ...), the first qubit listed is the most significant bit of the
gate's matrix, the same convention the whole package uses for states
(qubit 0 is the leftmost bit of a basis state).
"""

from dataclasses import dataclass

import numpy as np

SQRT2 = np.sqrt(2)

I2 = np.eye(2, dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
Z = np.array([[1, 0], [0, -1]], dtype=complex)
H = np.array([[1, 1], [1, -1]], dtype=complex) / SQRT2
S = np.diag([1, 1j]).astype(complex)
T = np.diag([1, np.exp(1j * np.pi / 4)]).astype(complex)

CNOT = np.array([[1, 0, 0, 0],
                 [0, 1, 0, 0],
                 [0, 0, 0, 1],
                 [0, 0, 1, 0]], dtype=complex)
CZ = np.diag([1, 1, 1, -1]).astype(complex)
SWAP = np.array([[1, 0, 0, 0],
                 [0, 0, 1, 0],
                 [0, 1, 0, 0],
                 [0, 0, 0, 1]], dtype=complex)

TOFFOLI = np.eye(8, dtype=complex)
TOFFOLI[[6, 7], :] = TOFFOLI[[7, 6], :]


def rx(theta):
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    return np.array([[c, -1j * s], [-1j * s, c]], dtype=complex)


def ry(theta):
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    return np.array([[c, -s], [s, c]], dtype=complex)


def rz(theta):
    return np.diag([np.exp(-1j * theta / 2), np.exp(1j * theta / 2)])


def phase(phi):
    return np.diag([1, np.exp(1j * phi)]).astype(complex)


def cphase(phi):
    return np.diag([1, 1, 1, np.exp(1j * phi)]).astype(complex)


def mcz(k):
    # Z on the all-ones state of k qubits, identity everywhere else.
    # Returned as its diagonal (a vector of length 2^k): the dense matrix for
    # 12 qubits would already be 268 MB, and the backends multiply diagonal
    # gates in elementwise.
    d = np.ones(2 ** k, dtype=complex)
    d[-1] = -1
    return d


def split_gate(theta):
    # Two-qubit gate used to build W states. It sends |10> to
    # cos(theta)|10> + sin(theta)|01> and leaves |00> alone.
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[1, 0, 0, 0],
                     [0, c, s, 0],
                     [0, -s, c, 0],
                     [0, 0, 0, 1]], dtype=complex)


def random_unitary(dim, rng):
    # Haar-random unitary from the QR decomposition of a complex Gaussian matrix
    z = (rng.standard_normal((dim, dim)) + 1j * rng.standard_normal((dim, dim))) / SQRT2
    q, r = np.linalg.qr(z)
    d = np.diag(r)
    return q * (d / np.abs(d))


@dataclass
class Gate:
    """A gate's matrix is either a full 2^k x 2^k unitary or, for diagonal
    gates, a vector of the 2^k diagonal entries."""

    name: str
    matrix: np.ndarray
    qubits: tuple

    def __post_init__(self):
        self.qubits = tuple(int(q) for q in self.qubits)
        k = len(self.qubits)
        if self.matrix.shape not in [(2 ** k, 2 ** k), (2 ** k,)]:
            raise ValueError(f"{self.name}: matrix shape {self.matrix.shape} does not fit {k} qubits")
        if len(set(self.qubits)) != k:
            raise ValueError(f"{self.name}: repeated qubit in {self.qubits}")

    @property
    def is_diagonal(self):
        return self.matrix.ndim == 1

    def __repr__(self):
        return f"{self.name}{list(self.qubits)}"
