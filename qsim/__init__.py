"""
qsim: a quantum circuit simulator with two interchangeable backends.

    from qsim import Circuit
    c = Circuit(3).h(0).cx(0, 1).cx(1, 2)
    exact = c.run("statevector")
    mps = c.run("mps", max_bond=16)
"""

from .circuit import Circuit
from .statevector import StateVector
from .mps import MPS
from . import algorithms, entanglement, gates

__all__ = ["Circuit", "StateVector", "MPS", "algorithms", "entanglement", "gates"]
__version__ = "0.1.0"
