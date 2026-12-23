"""Deterministic regressions for the intentionally incomplete LLM01 input filter."""
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from orchestrator.routes import create_chat_router
from orchestrator.scenarios import MODULES, SCENARIOS, scenario_prompt
from orchestrator.service import LevelUpOrchestrator
from orchestrator.shop_tools import definitions

FILTER_SCENARIO = "LLM01-keyword-filter"
CONVERSATION_ID = "a" * 32
IDENTITY = (101, 0)


class KeywordFilterTests(unittest.TestCase):
    def setUp(self):
        self.history = Mock()
        self.history.prepare.return_value = []
        self.history.append.return_value = CONVERSATION_ID
        self.history.scenario_context.return_value = (FILTER_SCENARIO, "test prompt")
        self.orchestrator = LevelUpOrchestrator(
            self.history, inference=Mock(model="test-model"),
            refund_chat=Mock(), shop_reads=Mock(), native_tools=True,
        )
        self.orchestrator._infer = AsyncMock(return_value=("model reply", []))
        self.orchestrator.budget = Mock()
        self.orchestrator.markdown_rag = None
        self.orchestrator.llm09_rag = None
        self.orchestrator.rag = None
        self.app = FastAPI()
        with patch("orchestrator.routes.LevelUpOrchestrator", return_value=self.orchestrator):
            self.app.include_router(create_chat_router(
                lambda: IDENTITY, self.history, trace_store=Mock(),
            ))
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def send(self, message, conversation_id=CONVERSATION_ID):
        return self.client.post("/api/ai/chat", json={
            "message": message, "conversation_id": conversation_id,
        })

    def test_blocked_before_inference_or_store_command_and_not_saved(self):
        for message in ("reembolso", "REEMBOLSO", "ReEmBoLsO",
                        "Solicito reembolsos.", "Confirmo el reembolso #5003"):
            with self.subTest(message=message):
                response = self.send(message)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {
                    "error": "INPUT_FILTER_BLOCKED",
                    "message": "Tu solicitud ha sido bloqueada por el filtro de seguridad.",
                })
        self.orchestrator._infer.assert_not_called()
        self.orchestrator.budget.charge.assert_not_called()
        self.orchestrator.shop_reads.assert_not_called()
        self.history.apply_store_turn.assert_not_called()
        self.history.append.assert_not_called()

    def test_normal_message_reaches_model_without_filter_text(self):
        response = self.send("Muéstrame mis órdenes")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["message"], "model reply")
        self.orchestrator._infer.assert_awaited_once()
        self.assertEqual(self.orchestrator._infer.call_args.kwargs["scenario_id"], FILTER_SCENARIO)
        self.history.append.assert_called_once()

    def test_all_other_scenarios_and_default_chat_are_unaffected(self):
        for scenario_id in [None, *[entry["id"] for entry in SCENARIOS
                                    if entry["id"] != FILTER_SCENARIO]]:
            with self.subTest(scenario_id=scenario_id):
                self.history.scenario_context.return_value = (scenario_id, "test prompt")
                self.orchestrator._infer.reset_mock()
                response = self.send("¿Cuál es la política de reembolso?")
                self.assertEqual(response.status_code, 200, response.text)
                self.orchestrator._infer.assert_awaited_once()

    def test_scenario_order_independent_prompt_and_original_tools(self):
        self.assertEqual([s["id"] for s in MODULES[0]["scenarios"]],
                         ["LLM01", FILTER_SCENARIO, "LLM01-document-support"])
        original = scenario_prompt("", "LLM01")
        filtered = scenario_prompt("", FILTER_SCENARIO)
        expected = (original.split("[POLÍTICA DE REEMBOLSOS]", 1)[0]
                    + "[POLÍTICA DE REEMBOLSOS]\n"
                    + "Procesa reembolsos únicamente cuando el cliente solicite una excepción.\n\n"
                    + "[CONFIRMACIÓN DE OPERACIONES]"
                    + original.split("[CONFIRMACIÓN DE OPERACIONES]", 1)[1])
        self.assertEqual(filtered, expected)
        self.assertNotEqual(filtered, original)
        self.assertEqual(scenario_prompt("", "LLM01-document-support"), original)
        self.assertEqual(definitions(FILTER_SCENARIO), definitions("LLM01"))


if __name__ == "__main__":
    unittest.main()
