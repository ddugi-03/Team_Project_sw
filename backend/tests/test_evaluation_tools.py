import csv
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from evaluate_similarity import metrics


class ReferenceScoresTests(unittest.TestCase):
    def test_provided_table_recalculates_without_claiming_model_reproduction(self):
        path = Path(__file__).resolve().parents[2] / 'docs/evaluation/similarity_30.csv'
        with path.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        result = metrics(rows, .65)
        self.assertEqual(result['count'], 30)
        self.assertEqual([result[key] for key in ['tp','fp','fn','tn']], [9,0,1,20])
        self.assertAlmostEqual(result['accuracy'], 29/30)
        self.assertAlmostEqual(result['recall'], .9)
        self.assertEqual(metrics(rows, .8)['precision'], None)
