"""Check scores recovered by scanning ciphertext against plaintext dot products."""
import random
import unittest
from math import prod
from unittest.mock import patch

from params import MODULI, SEARCH_DIM, SEARCH_DOCS_PER_POLY, SEARCH_NOISE_RADIUS, SEARCH_PLAINTEXT_MOD
from search import byte_residue, decode_scores, encode_query, new_key, noise_bound, pack_group, scan_shelf

LAYOUT = (2, 3 * SEARCH_DOCS_PER_POLY)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rng = random.Random(1)
        cls.key = new_key(cls.rng)
        cls.vector = tuple(-8 if i % 2 else 7 for i in range(SEARCH_DIM))
        cls.docs = [tuple(-8 if (i + j) % (j + 2) else 7 for i in range(SEARCH_DIM))
                    for j in range(LAYOUT[1])]
        cls.other_docs = [tuple(1 for _ in range(SEARCH_DIM))] * LAYOUT[1]
        cls.shelf = pack_group(cls.other_docs) + pack_group(cls.docs)
        cls.query = encode_query(cls.vector, 1, cls.key, cls.rng, layout=LAYOUT)
        cls.response = scan_shelf(cls.shelf, cls.query, layout=LAYOUT)

    def test_rejects_wrong_key(self):
        with self.assertRaises(ValueError):
            decode_scores(self.response, new_key(random.Random(2)), layout=LAYOUT)

    def test_rejects_truncated_and_noncanonical_messages(self):
        bad = MODULI[0].to_bytes(4, "little")
        with self.assertRaises(ValueError):
            scan_shelf(self.shelf, self.query[:-1], layout=LAYOUT)
        with self.assertRaises(ValueError):
            scan_shelf(self.shelf[:-1], self.query, layout=LAYOUT)
        with self.assertRaises(ValueError):
            scan_shelf(self.shelf, bad + self.query[len(bad):], layout=LAYOUT)
        with self.assertRaises(ValueError):
            decode_scores(self.response[:-1], self.key, layout=LAYOUT)
        last_poly = len(self.response) * 2 // 3
        with self.assertRaises(ValueError):
            decode_scores(self.response[:last_poly] + bad + self.response[last_poly + len(bad):],
                          self.key, layout=LAYOUT)

    def test_rejects_noise_parameters_above_rounding_bound(self):
        limit = prod(MODULI) // SEARCH_PLAINTEXT_MOD // 2
        self.assertLess(noise_bound(SEARCH_NOISE_RADIUS, LAYOUT[0]), limit)
        bad_radius = limit // noise_bound(1, LAYOUT[0]) + 1
        self.assertGreater(noise_bound(bad_radius, LAYOUT[0]), limit)
        with patch("search.SEARCH_NOISE_RADIUS", bad_radius):
            with self.assertRaises(ValueError):
                encode_query(self.vector, 0, self.key, self.rng, layout=LAYOUT)

    def test_rejects_group_outside_layout(self):
        for group in (-1, LAYOUT[0]):
            with self.assertRaisesRegex(ValueError, "group index"):
                encode_query(self.vector, group, self.key, self.rng, layout=LAYOUT)

    def test_rejects_group_with_partial_polynomial(self):
        bad_layout = (LAYOUT[0], LAYOUT[1] + 1)
        with self.assertRaisesRegex(ValueError, "polynomial"):
            encode_query(self.vector, 1, self.key, self.rng, layout=bad_layout)
        with self.assertRaisesRegex(ValueError, "polynomial"):
            scan_shelf(self.shelf, self.query, layout=bad_layout)
        with self.assertRaisesRegex(ValueError, "polynomial"):
            decode_scores(self.response, self.key, layout=bad_layout)

    def test_only_selected_group_produces_plaintext_dots(self):
        want = [dot(doc, self.vector) for doc in self.docs]
        self.assertNotEqual(want, [dot(doc, self.vector) for doc in self.other_docs])
        self.assertEqual(decode_scores(self.response, self.key, layout=LAYOUT), want)

    def test_byte_residue_matches_spiral_boundary(self):
        for q in MODULI:
            self.assertEqual([byte_residue(b, q) for b in (0, 127, 128, 129, 255)],
                             [0, 127, 128, q - 127, q - 1])


if __name__ == "__main__":
    unittest.main()
