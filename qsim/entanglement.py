"""
Entanglement measures.

is_fully_separable is a port of the recursive test from the Pyret simulator:
split the state into its q0 = 0 half and q0 = 1 half. If one half is zero or
the two halves are proportional, qubit 0 factors out, and the test repeats on
the rest. That answers yes or no.

The entropy functions say how much entanglement there is. Cutting the qubit
line into a left block and a right block, the state's Schmidt coefficients
s_i (its singular values across the cut) give the von Neumann entropy
S = -sum s_i^2 log2 s_i^2. A product state has S = 0 at every cut, a Bell pair
has S = 1 bit, and k bits of entropy need a bond dimension of at least 2^k in
an MPS. That last fact is why entanglement decides whether the MPS backend is
cheap or expensive.
"""

import numpy as np


def entropy_from_schmidt(s, tol=1e-14):
    p = np.abs(np.asarray(s)) ** 2
    p = p / p.sum()
    p = p[p > tol]
    return max(0.0, float(-(p * np.log2(p)).sum()))


def schmidt_rank(s, tol=1e-10):
    s = np.abs(np.asarray(s))
    return int((s > tol * s.max()).sum())


def _proportional(a, b, tol):
    # a and b are proportional when the 2 x len matrix [a; b] has rank <= 1
    m = np.vstack([a, b])
    sv = np.linalg.svd(m, compute_uv=False)
    return sv[1] <= tol * max(sv[0], 1e-300)


def is_fully_separable(vec, tol=1e-9):
    vec = np.asarray(vec, dtype=complex)
    if vec.size <= 2:
        return True
    half = vec.size // 2
    top, bottom = vec[:half], vec[half:]
    top_zero = np.linalg.norm(top) <= tol
    bottom_zero = np.linalg.norm(bottom) <= tol
    if top_zero and bottom_zero:
        raise ValueError("zero vector is not a state")
    if top_zero:
        rest = bottom
    elif bottom_zero:
        rest = top
    elif _proportional(top, bottom, tol):
        rest = top if np.linalg.norm(top) >= np.linalg.norm(bottom) else bottom
    else:
        return False
    return is_fully_separable(rest / np.linalg.norm(rest), tol)


def profile_table(states):
    """Format entanglement profiles of several named states as text.
    states is a dict of name -> backend object."""
    lines = []
    for name, sim in states.items():
        prof = sim.entanglement_profile()
        cells = " ".join(f"{e:4.2f}" for e in prof)
        lines.append(f"{name:<14} max {max(prof):4.2f} bits | {cells}")
    return "\n".join(lines)
