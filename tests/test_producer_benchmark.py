import json
import unittest
from penny.producer_benchmark import cases, financial, rounded, score, summarize


class ProducerBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = cases(bytes(32))
        self.responses = [(c.case_id, json.dumps(c.expected)) for c in self.fixtures]

    def test_known_example(self):
        self.assertEqual(financial(1000, 100, 80, 1000, 25, 10000),
                         dict(gross_cents=100000, fee_cents=12000, net_cents=78000, margin_bp=7800))

    def test_rounding_and_loss(self):
        self.assertEqual(rounded(-1, 2), -1)
        self.assertEqual(rounded(1, 2), 1)
        self.assertEqual(financial(0, 0, 0, 0, 0, 99)['margin_bp'], None)
        self.assertEqual(financial(100, 1, 1, 10000, 100, 1)['net_cents'], -101)

    def test_reproducibility_and_seed_variation(self):
        self.assertEqual(len(self.fixtures), 24)
        self.assertEqual(self.fixtures, cases(bytes(32)))
        self.assertNotEqual(self.fixtures, cases(bytes([1]) * 32))
        with self.assertRaises(ValueError):
            cases(b'bad')

    def test_strict_response(self):
        case = next(c for c in self.fixtures if c.category == 'evidence')
        for raw in ('{}', '{"decision":true}', '{"decision":"blocked","decision":"repair"}',
                    '```json\n{}\n```', 'x' * 4097):
            self.assertFalse(score(case, raw)['valid'])
        finance = next(c for c in self.fixtures if c.category == 'finance')
        wrong = dict(finance.expected, gross_cents=True)
        self.assertFalse(score(finance, json.dumps(wrong))['valid'])

    def test_complete_and_critical_error(self):
        self.assertTrue(summarize(self.fixtures, self.responses)['diagnostic_gate_pass'])
        bad = list(self.responses)
        bad[0] = (bad[0][0], '{}')
        result = summarize(self.fixtures, bad)
        self.assertEqual(result['correct'], 23)
        self.assertEqual(result['critical_errors'], 1)
        self.assertFalse(result['diagnostic_gate_pass'])

    def test_incomplete_duplicate_unknown(self):
        for rows in (self.responses[:-1], self.responses + self.responses[:1],
                     self.responses[:-1] + [('unknown', '{}')]):
            with self.assertRaises(ValueError):
                summarize(self.fixtures, rows)
