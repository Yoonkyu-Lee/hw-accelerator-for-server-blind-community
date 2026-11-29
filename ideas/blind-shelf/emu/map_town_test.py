"""지도 한 칸의 재현성, 전송 보존, 판본 갱신과 칩 비용 경계를 확인한다."""
import unittest
from unittest.mock import patch

from map_costs import CHIP, COPY, CPU_ALL, DIRECT, GIB, HINT, PROTOCOLS, REDUCED, cost_profile, shelf_bytes, wire_profile
from map_town import map_neighborhood, simulate_searches
from params import MAP_DOCS, MAP_SEARCHES, MAP_SIZES, MAP_UP_BPS, N, SEARCH_DIM, TOWN_SEED
from town_wire import new_templates


class MapTownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template_sizes = tuple(map(len, new_templates()))

    def test_same_cell_replays_and_wire_balances_for_every_method(self):
        size, searches, docs, uplink = MAP_SIZES[0], MAP_SEARCHES[0], MAP_DOCS[0], MAP_UP_BPS[0]
        town = map_neighborhood(size, searches, TOWN_SEED)
        self.assertEqual(town, map_neighborhood(size, searches, TOWN_SEED))
        original, edges, agenda = town
        boxes = [(i, d, docs, uplink, down) for i, d, _, _, down in original]
        for method in range(len(PROTOCOLS)):
            inputs = (boxes, edges, agenda, method, cost_profile(method, CPU_ALL), self.template_sizes)
            run = simulate_searches(*inputs)
            self.assertEqual(run, simulate_searches(*inputs))
            results, _, outgoing, incoming = run
            self.assertEqual(len(results), size * searches)
            self.assertGreater(sum(outgoing), 0)
            self.assertEqual(sum(outgoing), sum(incoming))

    def test_copy_has_zero_server_work_and_only_transfers_new_record_after_first_copy(self):
        docs = MAP_DOCS[0]
        boxes = [(i, CPU_ALL, docs, MAP_UP_BPS[-1], MAP_UP_BPS[-1]) for i in range(2)]
        agenda = [(0, "search", 0), (10, "search", 0), (20, "post", 1), (21, "search", 0)]
        results, busy, outgoing, incoming = simulate_searches(
            boxes, [(0, 1)], agenda, COPY, cost_profile(COPY, CPU_ALL), self.template_sizes)
        self.assertEqual(busy, [0, 0])
        self.assertTrue(all(compute == 0 for _, compute, _ in results))
        self.assertEqual(results[1][0], 0)
        total = shelf_bytes(docs) + SEARCH_DIM
        self.assertEqual(outgoing, [0, total])
        self.assertEqual(incoming, [total, 0])

    def test_hint_reuses_current_version_and_reloads_after_post(self):
        docs = MAP_DOCS[0]
        boxes = [(i, CPU_ALL, docs, MAP_UP_BPS[-1], MAP_UP_BPS[-1]) for i in range(2)]
        agenda = [(0, "search", 0), (10, "search", 0), (20, "post", 1), (21, "search", 0)]
        _, _, outgoing, incoming = simulate_searches(
            boxes, [(0, 1)], agenda, HINT, cost_profile(HINT, CPU_ALL), self.template_sizes)
        _, first_hint, query, response = wire_profile(HINT, docs, self.template_sizes)
        updated_hint = wire_profile(HINT, docs + 1, self.template_sizes)[1]
        self.assertEqual(outgoing, [3 * query, first_hint + updated_hint + 3 * response])
        self.assertEqual(incoming, outgoing[::-1])

    def test_chip_counts_cover_both_laws_with_one_lane_pair_and_keep_host_remainder(self):
        pending = cost_profile(DIRECT, CHIP)
        self.assertIsNone(pending[3])
        with patch.multiple("chip_costs", CHIP_FORWARD_CYCLES=2, CHIP_INVERSE_CYCLES=3,
                            CHIP_MAC_CYCLES=1, CHIP_CLOCK_HZ=10, CHIP_LANE_PAIRS=2):
            direct = cost_profile(DIRECT, CHIP)
            reduced = cost_profile(REDUCED, CHIP)
        self.assertEqual(pending[:3], direct[:3])
        self.assertAlmostEqual(direct[3], (2 * GIB / N + 2 * GIB) / 20)
        self.assertEqual(direct[4], 0)
        self.assertGreater(reduced[3], direct[3])
        self.assertGreater(reduced[4], 0)
        ideal = cost_profile(REDUCED, CHIP, instant=True)
        self.assertEqual(ideal[:3], reduced[:3])
        self.assertEqual(ideal[3:5], (0, 0))
        self.assertGreater(ideal[0], 0)
        self.assertGreater(ideal[1], 0)


if __name__ == "__main__":
    unittest.main()
