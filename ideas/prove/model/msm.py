"""Signed Pippenger golden model for the RLN H G1 MSM. No side-channel defenses."""
from field import sub
from g1 import INFINITY, add_jacobian, double_jacobian, encode_affine, mixed_add_jacobian, normalize
from params import SCALAR_ORDER

_WINDOW_BITS = 10  # Arkworks 0.5 selects width 10 for the measured H job of 8,192 points.
_RADIX = 1 << _WINDOW_BITS
_BUCKET_COUNT = _RADIX // 2
_WINDOWS = (SCALAR_ORDER.bit_length() + _WINDOW_BITS - 1) // _WINDOW_BITS


def _signed_digits(scalar):
    """Recenter Arkworks-style, leaving the final digit unsigned to absorb the carry."""
    carry = 0
    for index in range(_WINDOWS):
        digit = ((scalar >> (index * _WINDOW_BITS)) & (_RADIX - 1)) + carry
        if index < _WINDOWS - 1:
            carry = (digit + _BUCKET_COUNT) >> _WINDOW_BITS
            digit -= carry * _RADIX
        yield digit


def accumulate_window(digits, affine_points):
    """Return the bucket table and its weighted sum as Montgomery Jacobian points.

    Inputs are trusted Montgomery affine points and signed digits in [-512, 511].
    Bucket index abs(digit) - 1 receives inputs in their original order.
    """
    buckets = [INFINITY] * _BUCKET_COUNT
    for digit, point in zip(digits, affine_points, strict=True):
        if digit == 0:
            continue
        if digit < 0:
            x, y = point
            point = (x, sub(0, y))
        index = abs(digit) - 1
        buckets[index] = mixed_add_jacobian(buckets[index], point)

    running = result = INFINITY
    for bucket in reversed(buckets):
        running = add_jacobian(running, bucket)
        result = add_jacobian(result, running)
    return buckets, result


def msm(affine_points, scalars):
    """Validate ordinary host affine points and Fr scalars; return the ordinary affine sum."""
    if len(affine_points) != len(scalars):
        raise ValueError("MSM needs one scalar per point")
    if any(type(scalar) is not int or not 0 <= scalar < SCALAR_ORDER for scalar in scalars):
        raise ValueError("MSM scalars must be canonical Fr integers")
    points = tuple(map(encode_affine, affine_points))
    windows = list(zip(*map(_signed_digits, scalars)))
    result = INFINITY
    for index, digits in enumerate(reversed(windows)):
        if index:
            for _ in range(_WINDOW_BITS):
                result = double_jacobian(result)
        _, window = accumulate_window(digits, points)
        result = add_jacobian(result, window)
    return normalize(result)
