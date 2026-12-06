"""
Circuits for standard states and algorithms. Every function returns a
Circuit, so each one runs on both backends.
"""

import numpy as np

from .circuit import Circuit
from . import gates as g


def bell():
    return Circuit(2).h(0).cx(0, 1)


def ghz(n):
    """(|00...0> + |11...1>) / sqrt(2): H on qubit 0, then a chain of CNOTs.
    Bond dimension stays at 2 no matter how large n gets."""
    c = Circuit(n).h(0)
    for i in range(n - 1):
        c.cx(i, i + 1)
    return c


def w_state(n):
    """(|100..0> + |010..0> + ... + |00..01>) / sqrt(n).
    Start from |100..0> and pass the excitation down the line. At step k the
    split gate keeps amplitude sqrt(1/(n-k)) on qubit k and moves the rest
    to qubit k+1."""
    c = Circuit(n).x(0)
    for k in range(n - 1):
        theta = np.arccos(np.sqrt(1 / (n - k)))
        c.unitary(g.split_gate(theta), [k, k + 1], name="SPLIT")
    return c


def qft(n, swaps=True):
    """Quantum Fourier transform on n qubits (qubit 0 most significant)."""
    c = Circuit(n)
    for j in range(n):
        c.h(j)
        for k in range(j + 1, n):
            c.cp(np.pi / 2 ** (k - j), k, j)
    if swaps:
        for j in range(n // 2):
            c.swap(j, n - 1 - j)
    return c


def basis_state(bits):
    c = Circuit(len(bits))
    for i, b in enumerate(bits):
        if b == "1":
            c.x(i)
    return c


def bernstein_vazirani(secret):
    """Finds a hidden bit string s from one call to f(x) = s . x (mod 2).
    Uses one ancilla (the last qubit) prepared in |->. The oracle is a CNOT
    from each qubit where s has a 1 onto the ancilla. Measuring the first
    len(secret) qubits gives s with certainty."""
    n = len(secret)
    c = Circuit(n + 1)
    c.x(n).h(n)
    for i in range(n):
        c.h(i)
    for i, b in enumerate(secret):
        if b == "1":
            c.cx(i, n)
    for i in range(n):
        c.h(i)
    c.h(n)
    return c


def grover(n, marked, iterations=None):
    """Grover search for one marked item among 2^n, built from gates instead
    of the dense 2^n x 2^n matrices used in Tensor-Network-Tests.

    Oracle: X on the qubits where the marked string has a 0, then a
    multi-controlled Z on all qubits, then the X's again. That flips the sign
    of the marked state only.
    Diffusion: H, X on every qubit, multi-controlled Z, X, H. That is
    2|s><s| - I up to a global phase."""
    if isinstance(marked, int):
        marked = format(marked, f"0{n}b")
    if iterations is None:
        iterations = int(np.floor(np.pi / 4 * np.sqrt(2 ** n)))
    everyone = list(range(n))
    zeros = [i for i, b in enumerate(marked) if b == "0"]

    c = Circuit(n)
    for q in everyone:
        c.h(q)
    for _ in range(iterations):
        for q in zeros:
            c.x(q)
        c.mcz(everyone)
        for q in zeros:
            c.x(q)
        for q in everyone:
            c.h(q)
            c.x(q)
        c.mcz(everyone)
        for q in everyone:
            c.x(q)
            c.h(q)
    return c


def random_circuit(n, depth, seed=None):
    """Brickwork circuit: each layer is a random single-qubit unitary on every
    qubit, then CZ on alternating neighbour pairs. Entanglement grows by about
    one bit per layer per cut until it saturates near n/2 bits, which is the
    worst case for an MPS."""
    rng = np.random.default_rng(seed)
    c = Circuit(n)
    for layer in range(depth):
        for q in range(n):
            c.unitary(g.random_unitary(2, rng), [q], name="U1")
        for q in range(layer % 2, n - 1, 2):
            c.cz(q, q + 1)
    return c
