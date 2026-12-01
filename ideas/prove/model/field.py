"""BN254 Fq golden arithmetic: 254-bit residues in 256-bit words, canonical [0, p) I/O. No side-channel defenses."""
from params import P, R

ONE = R % P
_R_INV = pow(R, -1, P)


def to_mont(a):
    return a * R % P


def from_mont(a):
    return a * _R_INV % P


def mont_mul(a, b):
    return a * b * _R_INV % P


def add(a, b):
    total = a + b
    return total - P if total >= P else total


def sub(a, b):
    difference = a - b
    return difference + P if difference < 0 else difference
