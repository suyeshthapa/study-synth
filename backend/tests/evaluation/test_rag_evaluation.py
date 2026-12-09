import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import matplotlib.pyplot as plt

from tests.evaluation import evaluate
from tests.evaluation.generation_metrics import answer_content_coverage
from tests.evaluation.retrieval_metrics import retrieval_metrics
from tests.evaluation.evaluate import _counts_in_benchmark


class RagEvaluationTests(unittest.TestCase):
    def test_dataset_has_requested_question_types(self):
        dataset_path = Path(__file__).resolve().parents[2] / "results" / "dataset.json"
        dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
        self.assertEqual(200, len(dataset))
        self.assertEqual(15, len({case["parent_case"] for case in dataset}))
        self.assertEqual(
            {"direct", "multi_chunk", "comparison", "unanswerable", "specific_detail"},
            {case["category"] for case in dataset},
        )
        self.assertTrue(all("answer_should_contain" in case for case in dataset))
        self.assertTrue(all("reference" in case and "relevant_documents" in case and "relevant_chunk_terms" in case for case in dataset))

    def test_retrieval_metrics_rank_relevant_chunk(self):
        scores = retrieval_metrics(
            ["An algorithm overview.", "An algorithm is a sequence of steps for a problem."],
            ["algorithm", "steps", "problem"],
            k=2,
            relevant_chunk_terms=[["sequence", "steps", "problem"]],
        )
        self.assertEqual(scores, {"recall_at_k": 1.0, "precision_at_k": 0.5, "mrr": 0.5})

    def test_mrr_uses_all_labeled_terms_not_any_keyword(self):
        scores = retrieval_metrics(
            ["algorithm overview", "text says algorithm steps and problem"],
            ["algorithm", "steps", "problem"],
            k=2,
            relevant_chunk_terms=[["steps", "problem"]],
        )
        self.assertEqual(scores["mrr"], 0.5)

    def test_unanswerable_retrieval_has_no_invented_zero_score(self):
        self.assertEqual(
            retrieval_metrics(["irrelevant passage"], [], k=5),
            {"recall_at_k": None, "precision_at_k": None, "mrr": None},
        )

    def test_answer_phrase_coverage(self):
        self.assertEqual(answer_content_coverage("Govern, Map and Measure", ["Govern", "Map", "Manage"]), 2 / 3)

    def test_generation_failures_are_excluded_from_benchmarks(self):
        self.assertFalse(_counts_in_benchmark({"generation_error": "ValueError"}))
        self.assertTrue(_counts_in_benchmark({"generation_error": None}))

    def test_plot_discards_null_metrics_and_bars(self):
        captured_axes = []
        original_subplots = plt.subplots

        def spy_subplots(*args, **kwargs):
            fig, ax = original_subplots(*args, **kwargs)
            captured_axes.append(ax)
            return fig, ax

        sample_results = {
            "summary": {
                "total_cases": 15,
                "comparison": {
                    "without_reranker": {
                        "recall_at_5": 0.9,
                        "precision_at_5": 0.2,
                        "mrr": 0.7,
                        "faithfulness": None,
                        "context_recall": 0.85,
                        "answer_content_coverage": 0.75,
                    },
                    "with_reranker": {
                        "recall_at_5": 0.95,
                        "precision_at_5": 0.3,
                        "mrr": 0.8,
                        "faithfulness": None,
                        "context_recall": None,
                        "answer_content_coverage": 0.8,
                    },
                },
            }
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(evaluate, "RESULTS_DIR", Path(tmpdir)), patch.object(
                evaluate.plt, "subplots", side_effect=spy_subplots
            ):
                paths = evaluate._plot(sample_results)
            self.assertEqual(len(paths), 1)
            self.assertTrue(paths[0].is_file())

        ax = captured_axes[0]
        tick_labels = [tick.get_text() for tick in ax.get_yticklabels()]
        self.assertNotIn("Ragas Faithfulness", tick_labels)
        self.assertIn("Ragas Context Recall", tick_labels)
        texts = [text.get_text() for text in ax.texts]
        self.assertNotIn("N/A", texts)
        # 4 metrics with 2 bars + 1 metric (Ragas Context Recall) with 1 bar = 9 bars
        self.assertEqual(len(ax.patches), 9)
        self.assertEqual(len(texts), 9)


if __name__ == "__main__":
    unittest.main()
