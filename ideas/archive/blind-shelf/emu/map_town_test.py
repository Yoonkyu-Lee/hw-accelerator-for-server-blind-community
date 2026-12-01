"""Check reproducibility, traffic conservation, version updates, and chip cost boundaries for one map cell."""
import unittest

from chip_costs import CHIP_CLOCK, CHIP_PAIR_W, SPIRAL_FOLD, SPIRAL_REFERENCE_BYTES
from map_costs import COPY, CPU_ALL, DEVICES, DIRECT, GIB, HINT, PROTOCOLS, REDUCED, cost_profile, shelf_bytes, wire_profile
from map_town import map_neighborhood, simulate_searches, summary
from params import MAP_DOCS, MAP_SEARCHES, MAP_SIZES, MAP_UP_BPS, N, SEARCH_DIM, TOWN_SEED
from town_costs import PACKAGE_W
from town_wire import new_templates
from use_map import chip_power, comparison, energy_stats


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
            results, _, outgoing, incoming, _ = run
            self.assertEqual(len(results), size * searches)
            self.assertGreater(sum(outgoing), 0)
            self.assertEqual(sum(outgoing), sum(incoming))

    def test_copy_has_zero_server_work_and_only_transfers_new_record_after_first_copy(self):
        docs = MAP_DOCS[0]
        boxes = [(i, CPU_ALL, docs, MAP_UP_BPS[-1], MAP_UP_BPS[-1]) for i in range(2)]
        agenda = [(0, "search", 0), (10, "search", 0), (20, "post", 1), (21, "search", 0)]
        results, busy, outgoing, incoming, _ = simulate_searches(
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
        _, _, outgoing, incoming, _ = simulate_searches(
            boxes, [(0, 1)], agenda, HINT, cost_profile(HINT, CPU_ALL), self.template_sizes)
        _, first_hint, query, response = wire_profile(HINT, docs, self.template_sizes)
        updated_hint = wire_profile(HINT, docs + 1, self.template_sizes)[1]
        self.assertEqual(outgoing, [3 * query, first_hint + updated_hint + 3 * response])
        self.assertEqual(incoming, outgoing[::-1])

    def test_chip_scan_overlaps_transform_and_mac_and_reduced_fold_adds_its_own_counts(self):
        for device, (_, pairs) in enumerate(DEVICES):
            if not pairs:
                continue
            direct = cost_profile(DIRECT, device)
            reduced = cost_profile(REDUCED, device)
            frequency = CHIP_CLOCK[0] * pairs
            self.assertAlmostEqual(direct[3], GIB / frequency)
            self.assertEqual(direct[4], 0)
            forward, inverse, products = SPIRAL_FOLD
            fold = ((forward + inverse) * N + products) / (2 * frequency)
            self.assertAlmostEqual((reduced[3] - direct[3]) * SPIRAL_REFERENCE_BYTES / GIB, fold)
            self.assertGreater(reduced[4], 0)
            ideal = cost_profile(REDUCED, device, instant=True)
            self.assertEqual(ideal[:3], reduced[:3])
            self.assertEqual(ideal[3:5], (0, 0))
            self.assertGreater(ideal[0], 0)
            self.assertGreater(ideal[1], 0)

    def test_chip_box_energy_separates_both_host_power_bounds(self):
        docs, uplink = MAP_DOCS[0], MAP_UP_BPS[-1]
        boxes = [(i, CPU_ALL, docs, uplink, uplink) for i in range(2)]
        profile = (1, 0, 0, 0, 1)
        run = simulate_searches(boxes, [(0, 1)], [(0, "search", 0)], DIRECT, profile, self.template_sizes)
        self.assertEqual(run[1], [0, 2])
        self.assertEqual(run[-1], [0, 1])
        stats = summary(run)
        total_power = chip_power(DIRECT, 2)[0]
        direct = energy_stats(stats, total_power)
        host, chip, host0, host45 = direct[-4:]
        self.assertAlmostEqual(host, PACKAGE_W[0] / 2)
        self.assertAlmostEqual(chip, CHIP_PAIR_W[0])
        self.assertEqual(host0, host + chip)
        self.assertAlmostEqual(host45 - host0, PACKAGE_W[0] / 2)
        ratio0, ratio45, interval = comparison(energy_stats(stats, 0), direct)[-3:]
        self.assertAlmostEqual(ratio0, PACKAGE_W[0] / host0)
        self.assertAlmostEqual(ratio45, PACKAGE_W[0] / host45)
        self.assertEqual(interval, f"{ratio0:.2f}~{ratio45:.2f}×")

    def test_reduced_query_adds_inverse_hardware_for_both_laws(self):
        inverse_lane = 11 * 6.42e-3 + 2.41e-3 + (114_632 + 57_316) * (54.98e-9 + 18.55e-9)
        self.assertAlmostEqual(chip_power(REDUCED, 1)[0], CHIP_PAIR_W[0] + 2 * inverse_lane)
        self.assertEqual(chip_power(DIRECT, 1), CHIP_PAIR_W)
        self.assertEqual(chip_power(HINT, 1)[0], 0)


if __name__ == "__main__":
    unittest.main()
