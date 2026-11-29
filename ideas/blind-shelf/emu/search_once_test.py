"""실제 문서로 암호 점수와 평문 점수를 맞추고, 묶음을 하나 고를 때 빠지는 제목을 센다."""
import unittest

from params import SEARCH_DOCS_PER_GROUP
from search_once import HERE, dot, load_shelf, pack_shelf, read_vectors, representatives, search_once, select_group

TOP = 10


def retained_top_ten(query, docs, chosen):
    ranked = sorted(range(len(docs)), key=lambda i: -dot(query, docs[i][1]))[:TOP]
    kept = sum(i // SEARCH_DOCS_PER_GROUP == chosen for i in ranked)
    missed = next((docs[i][0] for i in ranked if i // SEARCH_DOCS_PER_GROUP != chosen), None)
    return kept, missed


class SearchOnceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = load_shelf()
        cls.reps = representatives(cls.groups)
        cls.queries = read_vectors(HERE / "queries.jsonl")

    def test_encrypted_scores_match_cleartext_on_same_candidates(self):
        _, query = self.queries[0]
        chosen, scores, up, down = search_once(query, pack_shelf(self.groups), self.reps)
        self.assertEqual(scores, [dot(query, vector) for _, vector in self.groups[chosen]])
        print(f"측정: 읽는 박스 상향 {up:,} 바이트, 하향 {down:,} 바이트")

    def test_reports_retained_full_search_top_ten(self):
        self.assertGreaterEqual(len(self.queries), 20)
        ordered = [(str(i), (i,)) for i in range(3 * SEARCH_DOCS_PER_GROUP)]
        self.assertEqual(retained_top_ten((1,), ordered, 0), (0, ordered[-1][0]))

        docs = [row for group in self.groups for row in group]
        kept, missed = 0, None
        for text, query in self.queries:
            chosen = select_group(query, self.reps)
            count, title = retained_top_ten(query, docs, chosen)
            kept += count
            if missed is None and title is not None:
                missed = (text, title)

        total = TOP * len(self.queries)
        print(f"측정: 질의 {len(self.queries)}개의 전체 평문 상위 {TOP}건 중 "
              f"{kept}/{total}건 유지 ({kept / total:.1%})")
        print(f"놓친 예: {missed[0]} → {missed[1]}")


if __name__ == "__main__":
    unittest.main()
