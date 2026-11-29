"""암호문을 훑어 꺼낸 점수를 평문 내적과 대조한다."""
import random
import unittest
from math import prod
from unittest.mock import patch

from params import MODULI, N, SEARCH_DIM, SEARCH_DOCS_PER_GROUP, SEARCH_GROUPS, SEARCH_NOISE_RADIUS, SEARCH_PLAINTEXT_MOD
from search import byte_residue, decode_scores, encode_query, new_key, noise_bound, pack_group, scan_shelf


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rng = random.Random(1)
        cls.key = new_key(cls.rng)
        cls.vector = tuple(-8 if i % 2 else 7 for i in range(SEARCH_DIM))
        cls.docs = [tuple(-8 if (i + j) % (j + 2) else 7 for i in range(SEARCH_DIM))
                    for j in range(SEARCH_DOCS_PER_GROUP)]
        cls.other_docs = [tuple(1 for _ in range(SEARCH_DIM))] * SEARCH_DOCS_PER_GROUP
        group = SEARCH_GROUPS - 1
        shelf = pack_group(cls.other_docs) + bytes(N * (group - 1)) + pack_group(cls.docs)
        cls.query = encode_query(cls.vector, group, cls.key, cls.rng)
        cls.response = scan_shelf(shelf, cls.query)

    def test_rejects_wrong_key(self):
        with self.assertRaises(ValueError):
            decode_scores(self.response, new_key(random.Random(2)))

    def test_rejects_truncated_and_noncanonical_messages(self):
        shelf = bytes(N * SEARCH_GROUPS)
        bad = MODULI[0].to_bytes(4, "little")
        with self.assertRaises(ValueError):
            scan_shelf(shelf, self.query[:-1])
        with self.assertRaises(ValueError):
            scan_shelf(shelf, bad + self.query[len(bad):])
        with self.assertRaises(ValueError):
            decode_scores(self.response[:-1], self.key)
        with self.assertRaises(ValueError):
            decode_scores(bad + self.response[len(bad):], self.key)

    def test_rejects_noise_parameters_above_rounding_bound(self):
        limit = prod(MODULI) // SEARCH_PLAINTEXT_MOD // 2
        self.assertLess(noise_bound(SEARCH_NOISE_RADIUS), limit)
        bad_radius = limit // noise_bound(1) + 1
        self.assertGreater(noise_bound(bad_radius), limit)
        with patch("search.SEARCH_NOISE_RADIUS", bad_radius):
            with self.assertRaises(ValueError):
                encode_query(self.vector, 0, self.key, self.rng)

    def test_only_selected_group_produces_plaintext_dots(self):
        want = [dot(doc, self.vector) for doc in self.docs]
        self.assertNotEqual(want, [dot(doc, self.vector) for doc in self.other_docs])
        self.assertEqual(decode_scores(self.response, self.key), want)

    def test_byte_residue_matches_spiral_boundary(self):
        for q in MODULI:
            self.assertEqual([byte_residue(b, q) for b in (0, 127, 128, 129, 255)],
                             [0, 127, 128, q - 127, q - 1])


if __name__ == "__main__":
    unittest.main()
