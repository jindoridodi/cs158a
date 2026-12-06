import math
import unittest

from analysis.e2 import summarize


class SummarizeTests(unittest.TestCase):
    def test_queue_delay_utilization_and_five_trial_sample_deviation(self):
        trials = [
            {
                "buffer": 1.0,
                "algorithm": "reno",
                "trial": trial,
                "rtt_ms": 20 + 2 * trial - 1,
                "rtt_min_ms": 20,
                "throughput_mbps": 10 * trial,
                "capacity_mbps": 100,
            }
            for trial in range(1, 6)
        ]

        result = summarize(trials)[(1.0, "reno")]

        self.assertEqual(result["queue_delay_ms"], (5.0, math.sqrt(10)))
        self.assertEqual(result["utilization"], (0.3, math.sqrt(0.025)))


if __name__ == "__main__":
    unittest.main()
