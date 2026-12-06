"""
A circuit is a list of gates. It doesn't hold a state, so the same circuit
can be run on either backend and the results compared.
"""

import numpy as np

from . import gates as g
from .gates import Gate


class Circuit:
    def __init__(self, n_qubits):
        if n_qubits < 1:
            raise ValueError("a circuit needs at least one qubit")
        self.n = n_qubits
        self.ops = []

    # adding gates

    def add(self, name, matrix, qubits):
        for q in qubits:
            if not 0 <= q < self.n:
                raise ValueError(f"qubit {q} is out of range for {self.n} qubits")
        self.ops.append(Gate(name, np.asarray(matrix, dtype=complex), tuple(qubits)))
        return self

    def h(self, q): return self.add("H", g.H, [q])
    def x(self, q): return self.add("X", g.X, [q])
    def y(self, q): return self.add("Y", g.Y, [q])
    def z(self, q): return self.add("Z", g.Z, [q])
    def s(self, q): return self.add("S", g.S, [q])
    def t(self, q): return self.add("T", g.T, [q])
    def rx(self, theta, q): return self.add("RX", g.rx(theta), [q])
    def ry(self, theta, q): return self.add("RY", g.ry(theta), [q])
    def rz(self, theta, q): return self.add("RZ", g.rz(theta), [q])
    def p(self, phi, q): return self.add("P", g.phase(phi), [q])

    def cx(self, control, target): return self.add("CNOT", g.CNOT, [control, target])
    def cz(self, a, b): return self.add("CZ", g.CZ, [a, b])
    def swap(self, a, b): return self.add("SWAP", g.SWAP, [a, b])
    def cp(self, phi, a, b): return self.add("CP", g.cphase(phi), [a, b])
    def ccx(self, c1, c2, target): return self.add("TOFFOLI", g.TOFFOLI, [c1, c2, target])

    def mcz(self, qubits):
        return self.add(f"MCZ{len(qubits)}", g.mcz(len(qubits)), list(qubits))

    def unitary(self, matrix, qubits, name="U"):
        return self.add(name, matrix, list(qubits))

    def extend(self, other):
        if other.n != self.n:
            raise ValueError("circuits have different numbers of qubits")
        self.ops.extend(other.ops)
        return self

    # running

    def run(self, backend="statevector", **options):
        """Run the circuit from |00...0> and return the backend object."""
        if backend == "statevector":
            from .statevector import StateVector
            sim = StateVector(self.n)
        elif backend == "mps":
            from .mps import MPS
            sim = MPS(self.n, **options)
        else:
            raise ValueError(f"unknown backend {backend!r} (use 'statevector' or 'mps')")
        for gate in self.ops:
            sim.apply(gate.matrix, gate.qubits)
        return sim

    # info

    def count_ops(self):
        counts = {}
        for gate in self.ops:
            counts[gate.name] = counts.get(gate.name, 0) + 1
        return counts

    def __len__(self):
        return len(self.ops)

    def __repr__(self):
        return f"Circuit({self.n} qubits, {len(self.ops)} gates)"

    def draw(self):
        """Plain-text listing of the gates, one per line."""
        lines = [f"{self.n}-qubit circuit"]
        for i, gate in enumerate(self.ops):
            lines.append(f"{i:4d}  {gate.name:<8} {list(gate.qubits)}")
        return "\n".join(lines)
