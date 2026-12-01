"""Check neighborhood boundaries, traffic totals, budgets, posts, actual searches, and fragment recovery."""
import unittest

from params import TOWN_DAILY_WIRE, TOWN_DEADLINE_S, TOWN_DOCS, TOWN_SEED, TOWN_SIZES, TOWN_SLOW_UP_BPS
from town import neighborhood, simulate, summary
from town_wire import demo_catalog, new_templates


class TownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = new_templates()

    def test_seed_repeats_town_and_results(self):
        size = TOWN_SIZES[1]
        town = neighborhood(size, TOWN_SEED)
        self.assertEqual(town, neighborhood(size, TOWN_SEED))
        result = simulate(*town, self.templates)
        self.assertEqual(result, simulate(*town, self.templates))

    def test_queries_and_fragments_stay_with_direct_neighbors_and_conserve_bytes(self):
        for size in TOWN_SIZES:
            boxes, edges, agenda = neighborhood(size, TOWN_SEED)
            self.assertEqual((boxes[0][2], boxes[0][3]), (max(TOWN_DOCS), TOWN_SLOW_UP_BPS))
            results, _, outgoing, incoming, transfers, arrivals, fetched, _ = simulate(
                boxes, edges, agenda, self.templates)
            self.assertEqual(len(results), sum(kind == "search" for _, kind, _ in agenda))
            self.assertEqual(len(fetched), len(results))
            neighbors = set(edges)
            sent, received = [0] * size, [0] * size
            for _, _, _, src, dst, byte_count in transfers:
                self.assertIn((min(src, dst), max(src, dst)), neighbors)
                sent[src] += byte_count
                received[dst] += byte_count
            self.assertEqual(outgoing, sent)
            self.assertEqual(incoming, received)
            self.assertEqual(sum(outgoing), sum(incoming))
            self.assertLessEqual(max(outgoing), TOWN_DAILY_WIRE[0])
            self.assertLessEqual(max(incoming), TOWN_DAILY_WIRE[1])
            self.assertEqual({(req, src, dst) for req, _, kind, src, dst, _ in transfers if kind == "search"},
                             {(req, reader, peer) for req, reader, peer, _ in arrivals})

    def test_late_and_budget_rejected_requests_remain_in_results(self):
        boxes, edges, _ = neighborhood(TOWN_SIZES[0], TOWN_SEED)
        agenda = [(0, "search", 1)]
        run = simulate(boxes, edges, agenda, self.templates)
        self.assertGreater(run[0][0][2], TOWN_DEADLINE_S)
        self.assertEqual(summary(run)[5:], (1, 1))
        for budget in [(0, TOWN_DAILY_WIRE[1]), (TOWN_DAILY_WIRE[0], 0)]:
            run = simulate(boxes, edges, agenda, self.templates, daily_wire=budget)
            self.assertEqual(run[0], [(0, 1, None, True)])
            self.assertEqual(run[6], [(0, 1, None)])
            self.assertEqual(summary(run)[5:], (1, 0))

    def test_simultaneous_searches_wait_on_the_same_link(self):
        boxes, edges, _ = neighborhood(TOWN_SIZES[0], TOWN_SEED)
        results, *_ = simulate(boxes, edges, [(0, "search", 1), (0, "search", 1)], self.templates)
        first, second = sorted(results)
        self.assertGreater(second[2], first[2])

    def test_two_boxes_send_real_ciphertexts_and_fetch_the_top_titles_fragment(self):
        boxes, edges, _ = neighborhood(TOWN_SIZES[0], TOWN_SEED)
        agenda = [(0, "post", 1), (1, "search", 0)]
        catalog = demo_catalog()
        modeled = simulate(boxes, edges, agenda, self.templates)
        real = simulate(boxes, edges, agenda, self.templates, catalog=catalog)
        self.assertEqual(real[:-1], modeled[:-1])
        self.assertEqual(real[5], [(1, 0, 1, boxes[1][2] + 1)])
        self.assertEqual(len(real[-1]), 1)
        _, _, _, _, _, title, fragment = real[-1][0]
        self.assertTrue(title.encode().startswith(fragment.rstrip(b"\0")))
        self.assertTrue(fragment.rstrip(b"\0"))


if __name__ == "__main__":
    unittest.main()
