"""
State-vector backend, ported from the Pyret simulator in legacy/pyret.

The Pyret version built the full 2^n x 2^n matrix for every gate. Here the
state is kept as an n-dimensional array of shape (2, 2, ..., 2) and a gate is
contracted only against the axes of the qubits it touches, so a k-qubit gate
costs O(2^n * 2^k) instead of O(4^n). Memory is still 2^n amplitudes, which is
what limits this backend to roughly 25-30 qubits.
"""

import numpy as np


class StateVector:
    def __init__(self, n_qubits):
        self.n = n_qubits
        self.tensor = np.zeros((2,) * n_qubits, dtype=complex)
        self.tensor[(0,) * n_qubits] = 1.0

    @classmethod
    def from_qubits(cls, qubits):
        """Build a product state from single-qubit states, like get-state in
        the Pyret version: |q0> (x) |q1> (x) ... by repeated Kronecker products."""
        vec = np.array([1.0], dtype=complex)
        for q in qubits:
            q = np.asarray(q, dtype=complex)
            vec = np.kron(vec, q / np.linalg.norm(q))
        return cls.from_vector(vec)

    @classmethod
    def from_vector(cls, vec):
        vec = np.asarray(vec, dtype=complex)
        n = int(round(np.log2(vec.size)))
        if 2 ** n != vec.size:
            raise ValueError("length of a state vector must be a power of 2")
        sv = cls(n)
        sv.tensor = vec.reshape((2,) * n).copy()
        return sv

    # applying gates

    def apply(self, matrix, qubits):
        qubits = list(qubits)
        k = len(qubits)
        matrix = np.asarray(matrix, dtype=complex)
        if matrix.ndim == 1:
            # diagonal gate: multiply each amplitude by its diagonal entry
            diag = matrix.reshape((2,) * k)
            t = np.moveaxis(self.tensor, qubits, list(range(k)))
            t = t * diag.reshape(diag.shape + (1,) * (self.n - k))
            self.tensor = np.moveaxis(t, list(range(k)), qubits)
            return
        gate = matrix.reshape((2,) * (2 * k))
        # contract the gate's input legs with the state's qubit axes;
        # the gate's output legs end up as the first k axes of the result
        out = np.tensordot(gate, self.tensor, axes=(list(range(k, 2 * k)), qubits))
        # move those axes back to where the qubits live
        self.tensor = np.moveaxis(out, list(range(k)), qubits)

    # reading the state

    def statevector(self):
        return self.tensor.reshape(-1).copy()

    def probabilities(self):
        return np.abs(self.statevector()) ** 2

    def amplitude(self, bits):
        """Amplitude of one basis state, given as a string like '0110'."""
        return complex(self.tensor[tuple(int(b) for b in bits)])

    def sample(self, shots, rng=None):
        rng = np.random.default_rng(rng)
        p = self.probabilities()
        idx = rng.choice(p.size, size=shots, p=p / p.sum())
        counts = {}
        for i in idx:
            key = format(i, f"0{self.n}b")
            counts[key] = counts.get(key, 0) + 1
        return dict(sorted(counts.items()))

    def memory_bytes(self):
        return self.tensor.nbytes

    # entanglement

    def schmidt_values(self, cut):
        """Schmidt coefficients across the cut between qubit cut-1 and qubit cut."""
        m = self.tensor.reshape(2 ** cut, -1)
        return np.linalg.svd(m, compute_uv=False)

    def entanglement_entropy(self, cut):
        from .entanglement import entropy_from_schmidt
        return entropy_from_schmidt(self.schmidt_values(cut))

    def entanglement_profile(self):
        """Entropy in bits across every cut 1..n-1 of the qubit line."""
        return [self.entanglement_entropy(c) for c in range(1, self.n)]

    def is_fully_separable(self, tol=1e-9):
        from .entanglement import is_fully_separable
        return is_fully_separable(self.statevector(), tol)

    def is_entangled(self, tol=1e-9):
        return not self.is_fully_separable(tol)

    def __repr__(self):
        return f"StateVector({self.n} qubits)"
