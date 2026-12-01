"""Compare encrypted and plaintext group scores on real documents. Measure traffic and top-result losses."""
import unittest

from params import SEARCH_COMPARISON_LAYOUT, SEARCH_LAYOUT
from search_once import HERE, cluster, dot, pack_shelf, rank_groups, read_vectors, search_once

TOP = 10
REQUESTS = 3


def retained_top_ten(ranked, groups, selected):
    remaining = set(ranked)
    counts = []
    for group in selected:
        remaining.difference_update(groups[group])
        counts.append(len(ranked) - len(remaining))
    return counts, next((doc for doc in ranked if doc in remaining), None)


class SearchOnceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = read_vectors(HERE / "corpus.jsonl")
        cls.layouts = {layout: cluster(cls.corpus, layout) for layout in (SEARCH_LAYOUT, SEARCH_COMPARISON_LAYOUT)}
        cls.queries = read_vectors(HERE / "queries.jsonl")

    def test_clusters_have_equal_capacity_and_cover_the_same_corpus(self):
        for (count, capacity), (groups, reps) in self.layouts.items():
            self.assertEqual(len(reps), count)
            self.assertEqual([len(group) for group in groups], [capacity] * count)
            self.assertEqual(sorted(doc for group in groups for doc in group), list(range(len(self.corpus))))

    def test_encrypted_scores_match_and_wire_totals_include_each_request(self):
        _, query = self.queries[0]
        for layout, (groups, reps) in self.layouts.items():
            shelf = pack_shelf(self.corpus, groups)
            up = down = 0
            for requests, group in enumerate(rank_groups(query, reps)[:REQUESTS], 1):
                scores, query_bytes, response_bytes = search_once(query, shelf, group, layout)
                self.assertEqual(scores, [dot(query, self.corpus[doc][1]) for doc in groups[group]])
                if requests == 1:
                    first_wire_size = (query_bytes, response_bytes)
                self.assertEqual((query_bytes, response_bytes), first_wire_size)
                up += query_bytes
                down += response_bytes
                print(f"measured: {layout[0]} groups × {layout[1]} documents, {requests} queries, upload {up:,}, download {down:,} bytes")

    def test_reports_retained_full_search_top_ten(self):
        self.assertGreaterEqual(len(self.queries), 20)
        self.assertEqual(retained_top_ten([4, 3, 2], [[1, 2], [3, 5], [4, 6]], [0, 2]), ([1, 2], 3))
        top = [sorted(range(len(self.corpus)), key=lambda i: -dot(query, self.corpus[i][1]))[:TOP]
               for _, query in self.queries]
        total = TOP * len(self.queries)
        for layout, (groups, reps) in self.layouts.items():
            kept = [0] * REQUESTS
            missed = None
            for ranked, (text, query) in zip(top, self.queries):
                selected = rank_groups(query, reps)[:REQUESTS]
                counts, missing_doc = retained_top_ten(ranked, groups, selected)
                kept = [a + b for a, b in zip(kept, counts)]
                if missed is None and missing_doc is not None:
                    missed = text, self.corpus[missing_doc][0]
            for requests, count in enumerate(kept, 1):
                print(f"measured: {layout[0]} groups × {layout[1]} documents, {requests} queries, "
                      f"top {TOP}: retained {count}/{total} results ({count / total:.1%})")
            if missed is not None:
                print(f"missed example: {missed[0]} → {missed[1]}")


if __name__ == "__main__":
    unittest.main()
