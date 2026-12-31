import unittest

import numpy as np

from src.microgrid.q1_cycle import to_physical_day, to_template_order


class TestQ1CycleMapping(unittest.TestCase):
    def test_rotation_places_last_source_row_at_physical_midnight(self):
        source = np.arange(144)
        physical = to_physical_day(source)
        self.assertEqual(physical[0], 143)
        self.assertTrue(np.array_equal(physical[1:], source[:-1]))

    def test_inverse_rotation_preserves_all_slots_and_sum(self):
        source = np.linspace(0.25, 144.25, 144)
        physical = to_physical_day(source)
        restored = to_template_order(physical)
        self.assertTrue(np.array_equal(restored, source))
        self.assertEqual(float(restored.sum()), float(source.sum()))

    def test_rotation_requires_complete_representative_day(self):
        with self.assertRaises(ValueError):
            to_physical_day(np.arange(143))
        with self.assertRaises(ValueError):
            to_template_order(np.arange(145))


if __name__ == "__main__":
    unittest.main()
