"""Check private retrieval against the source when the title is in another group beyond a polynomial boundary."""
import unittest
from random import Random

from fragment import FRAGMENTS_PER_POLY, FRAGMENT_QUERY, decode_fragment, fragment_layout, pack_fragments
from params import SEARCH_DOCS_PER_POLY, TOWN_FRAGMENT_BYTES
from search import encode_query, new_key, scan_shelf


class FragmentTest(unittest.TestCase):
    def test_recovers_title_at_start_of_second_polynomial(self):
        rng = Random(5)
        key = new_key(rng)
        doc = FRAGMENTS_PER_POLY
        title = "naïve punctuation"
        capacity = doc + SEARCH_DOCS_PER_POLY
        search_layout = (2, capacity)
        groups = [["other group"] * (doc + 1), ["other document"] * doc + [title]]
        layout = fragment_layout(search_layout)
        query = encode_query(FRAGMENT_QUERY, 1, key, rng, layout=layout)
        response = scan_shelf(pack_fragments(groups, search_layout), query, layout=layout)
        self.assertEqual(decode_fragment(response, key, search_layout, doc), title.encode()[:TOWN_FRAGMENT_BYTES])


if __name__ == "__main__":
    unittest.main()
