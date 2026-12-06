"""
Matrix product state (MPS) backend, grown out of mps_simulator.py from
Tensor-Network-Tests.

An n-qubit state is stored as a chain of tensors A[0], ..., A[n-1], each of
shape (left bond, 2, right bond). Memory is about n * 2 * chi^2 numbers, where
chi is the largest bond dimension, instead of 2^n. That's a huge saving when
entanglement stays low (chi = 2 for a GHZ state of any size) and no saving at
all when it doesn't.

What changed from the original:
- Gates can act on any qubits, not just neighbours. Qubits that aren't next
  to each other are brought together with SWAP gates, the gate is applied,
  and the SWAPs are undone.
- Gates can act on any number of qubits (Toffoli, multi-controlled Z, ...).
  The touched sites are merged into one tensor, the gate is applied, and the
  result is split back apart with a sweep of SVDs.
- The MPS is kept in mixed canonical form: every tensor left of a moving
  "center" is a left isometry and every tensor right of it a right isometry.
  That makes SVD truncation optimal and lets us read off Schmidt values
  (entanglement), sample measurements and compute amplitudes for hundreds of
  qubits without ever building the 2^n vector.
- Truncation is tracked. Every time small singular values are dropped, the
  discarded weight is recorded, and fidelity_estimate is the product of
  (1 - discarded weight) over all truncations.
"""

import numpy as np


class MPS:
    def __init__(self, n_qubits, max_bond=None, trunc_tol=1e-12):
        self.n = n_qubits
        self.max_bond = max_bond  # None means no cap (exact up to trunc_tol)
        self.trunc_tol = trunc_tol
        self.tensors = [np.array([1, 0], dtype=complex).reshape(1, 2, 1)
                        for _ in range(n_qubits)]
        self.center = 0
        self.discarded_weight = 0.0
        self.fidelity_estimate = 1.0
        self.max_bond_seen = 1

    # canonical form

    def _shift_right(self, i):
        # make site i a left isometry and push the leftover into site i+1
        A = self.tensors[i]
        l, d, r = A.shape
        Q, R = np.linalg.qr(A.reshape(l * d, r))
        self.tensors[i] = Q.reshape(l, d, Q.shape[1])
        self.tensors[i + 1] = np.einsum("ab,bsr->asr", R, self.tensors[i + 1])

    def _shift_left(self, i):
        # make site i a right isometry and push the leftover into site i-1
        A = self.tensors[i]
        l, d, r = A.shape
        Q, R = np.linalg.qr(A.reshape(l, d * r).conj().T)
        self.tensors[i] = Q.conj().T.reshape(Q.shape[1], d, r)
        self.tensors[i - 1] = np.einsum("lsa,ab->lsb", self.tensors[i - 1], R.conj().T)

    def move_center(self, site):
        while self.center < site:
            self._shift_right(self.center)
            self.center += 1
        while self.center > site:
            self._shift_left(self.center)
            self.center -= 1

    # applying gates

    def apply(self, matrix, qubits):
        qubits = [int(q) for q in qubits]
        k = len(qubits)
        matrix = np.asarray(matrix, dtype=complex)
        diagonal = matrix.ndim == 1
        gate = matrix.reshape((2,) * (k if diagonal else 2 * k))

        if k == 1:
            q = qubits[0]
            if diagonal:
                self.tensors[q] = self.tensors[q] * gate[None, :, None]
            else:
                self.tensors[q] = np.einsum("ab,lbr->lar", gate, self.tensors[q])
            return

        # reorder the gate's legs so they match the qubits in increasing order
        order = list(np.argsort(qubits))
        if diagonal:
            gate = _Diagonal(gate.transpose(order))
        else:
            gate = gate.transpose(order + [k + o for o in order])
        sites = sorted(qubits)

        # bring the qubits next to each other with SWAPs
        start = sites[0]
        swaps = []
        for m, s in enumerate(sites[1:], start=1):
            for j in range(s, start + m, -1):
                self._apply_block(_SWAP, j - 1, 2)
                swaps.append(j - 1)

        self._apply_block(gate, start, k)

        for j in reversed(swaps):
            self._apply_block(_SWAP, j, 2)

    def _apply_block(self, gate, start, k):
        """Apply a gate (reshaped to (2,)*2k) to sites start..start+k-1."""
        stop = start + k - 1
        if self.center < start:
            self.move_center(start)
        elif self.center > stop:
            self.move_center(stop)

        # merge the k sites into one tensor of shape (l, 2, ..., 2, r)
        theta = self.tensors[start]
        for j in range(start + 1, stop + 1):
            theta = np.tensordot(theta, self.tensors[j], axes=(theta.ndim - 1, 0))

        # apply the gate to the physical legs 1..k
        if isinstance(gate, _Diagonal):
            theta = theta * gate.values[None, ..., None]
        else:
            theta = np.tensordot(gate, theta, axes=(list(range(k, 2 * k)), list(range(1, k + 1))))
            theta = np.moveaxis(theta, list(range(k)), list(range(1, k + 1)))

        # split back into k tensors, left to right
        l = theta.shape[0]
        r = theta.shape[-1]
        rest = theta
        for j in range(start, stop):
            remaining_phys = stop - j
            mat = rest.reshape(l * 2, (2 ** remaining_phys) * r)
            U, S, Vh = np.linalg.svd(mat, full_matrices=False)
            U, S, Vh = self._truncate(U, S, Vh)
            keep = S.size
            self.tensors[j] = U.reshape(l, 2, keep)
            rest = (S[:, None] * Vh).reshape((keep,) + (2,) * remaining_phys + (r,))
            l = keep
            self.max_bond_seen = max(self.max_bond_seen, keep)
        self.tensors[stop] = rest.reshape(l, 2, r)
        self.center = stop

    def _truncate(self, U, S, Vh):
        total = float((S ** 2).sum())
        keep = int((S > self.trunc_tol * S[0]).sum()) if S[0] > 0 else 1
        if self.max_bond is not None:
            keep = min(keep, self.max_bond)
        keep = max(keep, 1)
        dropped = float((S[keep:] ** 2).sum()) / total if total > 0 else 0.0
        if dropped > 0:
            self.discarded_weight += dropped
            self.fidelity_estimate *= (1 - dropped)
        U, S, Vh = U[:, :keep], S[:keep], Vh[:keep, :]
        S = S / np.linalg.norm(S)  # keep the state normalized
        return U, S, Vh

    # reading the state

    def statevector(self):
        if self.n > 26:
            raise MemoryError("statevector of more than 26 qubits would not fit in memory")
        vec = self.tensors[0].reshape(2, -1)
        for T in self.tensors[1:]:
            l, d, r = T.shape
            vec = (vec @ T.reshape(l, d * r)).reshape(-1, r)
        return vec.reshape(-1)

    def probabilities(self):
        return np.abs(self.statevector()) ** 2

    def amplitude(self, bits):
        """Amplitude of one basis state. Costs O(n * chi^2), so it works for
        any number of qubits."""
        if len(bits) != self.n:
            raise ValueError(f"need {self.n} bits, got {len(bits)}")
        v = np.ones(1, dtype=complex)
        for T, b in zip(self.tensors, bits):
            v = v @ T[:, int(b), :]
        return complex(v[0])

    def sample(self, shots, rng=None):
        """Draw measurement outcomes one qubit at a time, without the full
        state vector. With the center on site 0, everything to the right is a
        right isometry, so each conditional probability only needs the
        current site."""
        rng = np.random.default_rng(rng)
        self.move_center(0)
        counts = {}
        for _ in range(shots):
            left = np.ones(1, dtype=complex)
            bits = []
            for T in self.tensors:
                v0 = left @ T[:, 0, :]
                v1 = left @ T[:, 1, :]
                p0 = float(np.vdot(v0, v0).real)
                p1 = float(np.vdot(v1, v1).real)
                b = int(rng.random() * (p0 + p1) >= p0)
                v = v1 if b else v0
                left = v / np.linalg.norm(v)
                bits.append(str(b))
            key = "".join(bits)
            counts[key] = counts.get(key, 0) + 1
        return dict(sorted(counts.items()))

    def bond_dims(self):
        return [T.shape[2] for T in self.tensors[:-1]]

    def max_bond_dim(self):
        return max(self.bond_dims(), default=1)

    def memory_bytes(self):
        return sum(T.nbytes for T in self.tensors)

    # entanglement

    def schmidt_values(self, cut):
        """Schmidt coefficients across the cut between qubit cut-1 and qubit cut."""
        self.move_center(cut - 1)
        A = self.tensors[cut - 1]
        l, d, r = A.shape
        return np.linalg.svd(A.reshape(l * d, r), compute_uv=False)

    def entanglement_entropy(self, cut):
        from .entanglement import entropy_from_schmidt
        return entropy_from_schmidt(self.schmidt_values(cut))

    def entanglement_profile(self):
        return [self.entanglement_entropy(c) for c in range(1, self.n)]

    def is_fully_separable(self, tol=1e-9):
        from .entanglement import schmidt_rank
        return all(schmidt_rank(self.schmidt_values(c), tol) == 1 for c in range(1, self.n))

    def is_entangled(self, tol=1e-9):
        return not self.is_fully_separable(tol)

    # conversion

    @classmethod
    def from_statevector(cls, vec, max_bond=None, trunc_tol=1e-12):
        vec = np.asarray(vec, dtype=complex)
        n = int(round(np.log2(vec.size)))
        mps = cls(n, max_bond=max_bond, trunc_tol=trunc_tol)
        tensors = []
        rest = vec.reshape(1, -1)
        for _ in range(n - 1):
            l, size = rest.shape
            U, S, Vh = np.linalg.svd(rest.reshape(l * 2, size // 2), full_matrices=False)
            U, S, Vh = mps._truncate(U, S, Vh)
            tensors.append(U.reshape(l, 2, S.size))
            rest = S[:, None] * Vh
            mps.max_bond_seen = max(mps.max_bond_seen, S.size)
        tensors.append(rest.reshape(rest.shape[0], 2, 1))
        mps.tensors = tensors
        mps.center = n - 1
        return mps

    def __repr__(self):
        return f"MPS({self.n} qubits, max bond {self.max_bond_dim()})"


class _Diagonal:
    """Marks a diagonal gate (values has shape (2,)*k) so _apply_block
    multiplies it in instead of contracting a dense matrix."""

    def __init__(self, values):
        self.values = values


_SWAP = np.array([[1, 0, 0, 0],
                  [0, 0, 1, 0],
                  [0, 1, 0, 0],
                  [0, 0, 0, 1]], dtype=complex).reshape(2, 2, 2, 2)
