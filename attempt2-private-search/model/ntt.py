"""Negacyclic NTT (x^N + 1) and inverse for one modulus. Golden model for the chip transform.

This code specifies results. It is unoptimized and has no side-channel defenses such as constant-time execution.

The forward Cooley-Tukey butterflies take inputs in natural order and give bit-reversed order. The inverse Gentleman-Sande butterflies
restore natural order, so no permutation is needed between transformations. Multiplying transformed polynomials
coefficient by coefficient gives the negacyclic product after inversion. The chip follows the same butterfly order stage by stage.
Both outputs match spiral-rs ntt_forward and ntt_inverse bit for bit, as tested. spiral-rs keeps partially reduced
values in [0, 4q) until the end and distributes N^-1 as a factor of 1/2 per inverse stage. This model fully reduces each butterfly.
"""
from params import N, PSI

LOG_N = N.bit_length() - 1


def bitrev(i):
    """Reverse i's LOG_N bits."""
    return int(format(i, f"0{LOG_N}b")[::-1], 2)


def butterfly(u, v, w, q):
    """One forward butterfly, the golden model for the chip's butterfly module. All values are in [0, q)."""
    t = v * w % q
    return (u + t) % q, (u - t) % q


def butterfly_gs(u, v, w, q):
    """One inverse Gentleman-Sande butterfly, the golden model for butterfly_gs."""
    return (u + v) % q, (u - v) * w % q


def forward(a, q):
    """Transform N natural-order coefficients a in [0, q) to bit-reversed values."""
    psi = PSI[q]
    a = list(a)
    m, t = 1, N
    while m < N:  # m blocks per stage and butterfly spacing t within a block.
        t //= 2
        for i in range(m):
            w = pow(psi, bitrev(m + i), q)  # Twiddle for this block.
            for j in range(2 * i * t, 2 * i * t + t):
                a[j], a[j + t] = butterfly(a[j], a[j + t], w, q)
        m *= 2
    return a


def inverse(a, q):
    """Inverse of forward. Convert bit-reversed values back to natural-order coefficients."""
    psi_inv = pow(PSI[q], -1, q)
    a = list(a)
    m, t = N, 1
    while m > 1:
        h = m // 2
        for i in range(h):
            w = pow(psi_inv, bitrev(h + i), q)
            for j in range(2 * i * t, 2 * i * t + t):
                a[j], a[j + t] = butterfly_gs(a[j], a[j + t], w, q)
        t *= 2
        m = h
    n_inv = pow(N, -1, q)
    return [x * n_inv % q for x in a]
