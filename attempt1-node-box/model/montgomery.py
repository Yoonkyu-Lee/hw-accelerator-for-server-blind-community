"""Golden Montgomery product over the BN254 base field, the operation mont_mul_pipe computes.

For reference answers only: Python integers, not constant time.
"""
from params import P, R

R_INV = pow(R, -1, P)


def mont_mul(a, b):
    """a * b * R^-1 mod P: the product arkworks Fq multiplication computes on Montgomery-form operands."""
    return a * b * R_INV % P
