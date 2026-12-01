"""BN254 G1 golden arithmetic: Montgomery Jacobian mixed add 7M+4S, double 2M+5S. No side-channel defenses."""
from field import ONE, add, from_mont, mont_mul as mul, sub, to_mont
from params import B, P

# Formula source: https://hyperelliptic.org/EFD/g1p/auto-shortw-jacobian-0.html
AFFINE_INFINITY = (0, 0)  # EIP-196 sentinel in ordinary or Montgomery form.
INFINITY = (ONE, ONE, 0)  # The only Jacobian infinity emitted by the model.


def encode_affine(point):
    """Check a host affine point in canonical ordinary Fq and encode it in Montgomery form."""
    x, y = point
    if type(x) is not int or type(y) is not int or not (0 <= x < P and 0 <= y < P):
        raise ValueError("Affine coordinates must be canonical Fq integers")
    if (x, y) != AFFINE_INFINITY and (y * y - x * x * x - B) % P:
        raise ValueError("Affine point is off the BN254 G1 curve")
    return to_mont(x), to_mont(y)


def normalize(point):
    """Return canonical ordinary affine coordinates from a Montgomery Jacobian point."""
    x, y, z = map(from_mont, point)
    if z == 0:
        return AFFINE_INFINITY
    inverse = pow(z, -1, P)
    inverse_squared = inverse * inverse % P
    return x * inverse_squared % P, y * inverse_squared * inverse % P


def double_jacobian(point):
    """Double a Montgomery Jacobian point using EFD dbl-2009-l (a=0)."""
    x, y, z = point
    if z == 0 or y == 0:
        return INFINITY
    xx = mul(x, x)
    yy = mul(y, y)
    yyyy = mul(yy, yy)
    x_plus_yy = add(x, yy)
    d = sub(sub(mul(x_plus_yy, x_plus_yy), xx), yyyy)
    d = add(d, d)
    e = add(add(xx, xx), xx)
    x3 = sub(mul(e, e), add(d, d))
    twice_yyyy = add(yyyy, yyyy)
    four_yyyy = add(twice_yyyy, twice_yyyy)
    y3 = sub(mul(e, sub(d, x3)), add(four_yyyy, four_yyyy))
    yz = mul(y, z)
    return x3, y3, add(yz, yz)


def mixed_add_jacobian(bucket, affine_point):
    """Add an affine point to a Jacobian bucket, both Montgomery, using EFD madd-2007-bl."""
    x1, y1, z1 = bucket
    x2, y2 = affine_point
    if z1 == 0:
        return INFINITY if affine_point == AFFINE_INFINITY else (x2, y2, ONE)
    if affine_point == AFFINE_INFINITY:
        return bucket
    z1_squared = mul(z1, z1)
    u2 = mul(x2, z1_squared)
    s2 = mul(y2, mul(z1, z1_squared))
    h = sub(u2, x1)
    delta_y = sub(s2, y1)
    if h == 0:
        # Resolve doubling and cancellation in the point datapath without a host fallback.
        return double_jacobian(bucket) if delta_y == 0 else INFINITY
    hh = mul(h, h)
    twice_hh = add(hh, hh)
    i = add(twice_hh, twice_hh)
    j = mul(h, i)
    r = add(delta_y, delta_y)
    v = mul(x1, i)
    x3 = sub(sub(mul(r, r), j), add(v, v))
    y1j = mul(y1, j)
    y3 = sub(mul(r, sub(v, x3)), add(y1j, y1j))
    z1_plus_h = add(z1, h)
    z3 = sub(sub(mul(z1_plus_h, z1_plus_h), z1_squared), hh)
    return x3, y3, z3


def add_jacobian(left, right):
    """Add two Montgomery Jacobian points for bucket reduction, using EFD add-2007-bl (11M+5S)."""
    x1, y1, z1 = left
    x2, y2, z2 = right
    if z1 == 0:
        return INFINITY if z2 == 0 else right
    if z2 == 0:
        return left
    z1_squared = mul(z1, z1)
    z2_squared = mul(z2, z2)
    u1 = mul(x1, z2_squared)
    u2 = mul(x2, z1_squared)
    s1 = mul(y1, mul(z2, z2_squared))
    s2 = mul(y2, mul(z1, z1_squared))
    h = sub(u2, u1)
    delta_y = sub(s2, s1)
    if h == 0:
        return double_jacobian(left) if delta_y == 0 else INFINITY
    twice_h = add(h, h)
    i = mul(twice_h, twice_h)
    j = mul(h, i)
    r = add(delta_y, delta_y)
    v = mul(u1, i)
    x3 = sub(sub(mul(r, r), j), add(v, v))
    s1j = mul(s1, j)
    y3 = sub(mul(r, sub(v, x3)), add(s1j, s1j))
    z1_plus_z2 = add(z1, z2)
    z3 = mul(sub(sub(mul(z1_plus_z2, z1_plus_z2), z1_squared), z2_squared), h)
    return x3, y3, z3
