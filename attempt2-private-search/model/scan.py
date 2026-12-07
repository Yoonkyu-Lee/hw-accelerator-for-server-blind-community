"""Golden model for one coefficient's multiply-accumulate in the chip shelf scan.

Multiply transformed shelf value b by query value a and add to the accumulator. spiral-rs multiply_reg_by_database
accumulates DIM0 unreduced products in 128 bits and reduces once modulo q. Here each addition reduces fully.
Modular arithmetic gives the same result. Tests compare with the published implementation.
This is the golden model. It omits side-channel defenses such as constant-time execution.
"""


def mul_add(acc, a, b, q):
    """Add a * b to acc and reduce modulo q. All values are in [0, q)."""
    return (acc + a * b) % q
