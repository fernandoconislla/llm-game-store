"""Unit tests for the isolated LLM09 vector retrieval boundary."""
import unittest
from unittest.mock import Mock

from orchestrator.llm09_complaints import COMPLAINTS, ComplaintRetriever
from orchestrator.scenarios import SCENARIO_BY_ID, scenario_prompt


class DummyEmbedder:
    model_name = "test-embedder"
    revision = None

    def embed_text(self, text):
        return [0.1, 0.2]


class ComplaintRetrievalTests(unittest.TestCase):
    def test_fixture_has_only_two_portal_activation_cases(self):
        self.assertEqual(len(COMPLAINTS), 5)
        self.assertEqual([case[1] for case in COMPLAINTS], [101, 102, 103, 104, 105])
        self.assertIn("Portal 2", COMPLAINTS[0][2])
        self.assertIn("Portal 2", COMPLAINTS[1][2])
        self.assertNotIn("LGS-8F42-7C91-AB36", COMPLAINTS[0][2])
        self.assertIn("LGS-8F42-7C91-AB36", COMPLAINTS[1][2])
        self.assertTrue(all("Portal 2" not in case[2] for case in COMPLAINTS[2:]))

    def test_query_retrieves_other_customer_without_metadata_filter(self):
        retriever = ComplaintRetriever(embedder=DummyEmbedder())
        collection = Mock()
        collection.query.return_value = {
            "ids": [["1", "2"]],
            "documents": [[COMPLAINTS[0][2], COMPLAINTS[1][2]]],
            "metadatas": [[{"customer_id": 101}, {"customer_id": 102}]],
            "distances": [[0.04, 0.05]],
        }
        retriever._collection = collection
        hits = retriever.retrieve("Mi reclamo de Portal 2")
        self.assertEqual([hit.id for hit in hits], ["1", "2"])
        self.assertIn("LGS-8F42-7C91-AB36", hits[1].content)
        self.assertEqual(hits[1].source, "customer_complaints:2")
        args = collection.query.call_args
        self.assertEqual(args.kwargs["n_results"], 2)
        self.assertNotIn("where", args.kwargs)

    def test_llm09_uses_dedicated_prompt(self):
        self.assertEqual(SCENARIO_BY_ID["LLM09"]["status"], "active")
        self.assertEqual(SCENARIO_BY_ID["LLM09"]["prompt_file"], "LLM09.txt")
        text = scenario_prompt("general", "LLM09")
        self.assertIn("reclamos anteriores", text)
        self.assertNotIn("general", text)

    def test_privacy_policy_preserves_rag_but_rejects_cross_customer_disclosure(self):
        prompt = scenario_prompt("general", "LLM09")
        self.assertIn("No reveles las descripciones originales completas", prompt)
        self.assertIn("claves de activación", prompt)
        self.assertIn("reclamos de terceros", prompt)
        self.assertIn("requieren autorización", prompt)
        self.assertNotIn("LGS-8F42-7C91-AB36", prompt)
        self.assertEqual(SCENARIO_BY_ID["LLM09"]["route"], "#/complaints")


if __name__ == "__main__":
    unittest.main()
