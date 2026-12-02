import unittest
from unittest.mock import patch

from app.model.model import MAX_HISTORY_TOKENS, Model
from app.schema import GenericResponse


class ModelHistoryTests(unittest.TestCase):
    def test_history_is_declared_on_model_and_initialized_on_each_instance(self):
        first = Model(mode="google-groq", model="test-model")
        second = Model(mode="google-groq", model="test-model")

        self.assertIn("history", Model.__annotations__)
        self.assertIsNone(first.history)
        self.assertIsNone(second.history)

    def test_history_is_instance_scoped(self):
        first = Model(mode="google-groq", model="test-model")
        second = Model(mode="google-groq", model="test-model")

        first.append_and_shrink_if_needed("private user turn")

        self.assertEqual(len(first.history), 1)
        self.assertIsNone(second.history)

    def test_prior_messages_use_model_history_and_are_bounded(self):
        model = Model(mode="google-groq", model="test-model")

        model.append_and_shrink_if_needed("USER:\nEarlier question")
        model.append_and_shrink_if_needed("ASSISTANT:\nEarlier answer")

        self.assertEqual(
            model.history,
            ["USER:\nEarlier question", "ASSISTANT:\nEarlier answer"],
        )

    def test_append_discards_oldest_turns_to_fit_token_budget(self):
        model = Model(mode="google-groq", model="test-model")
        model.history = ["old " + ("x" * 350_000), "recent context"]
        model.append_and_shrink_if_needed("new turn")

        self.assertLessEqual(
            sum(len(item.encode("utf-8")) for item in model.history) // 3,
            MAX_HISTORY_TOKENS,
        )
        self.assertEqual(model.history, ["recent context", "new turn"])

    def test_append_and_shrink_if_needed_drops_old_turns_before_adding_new_turn(self):
        model = Model(mode="google-groq", model="test-model")
        model.history = ["older " + ("x" * 350_000), "recent context"]
        model.append_and_shrink_if_needed("New prompt")

        self.assertEqual(model.history[-1], "New prompt")
        self.assertFalse(any("older" in item for item in model.history))
        self.assertLessEqual(
            sum(len(item.encode("utf-8")) for item in model.history) // 3,
            MAX_HISTORY_TOKENS,
        )

    @patch("app.model.model.generate_and_throw_if_malformed")
    def test_successful_generation_appends_user_and_assistant_turns(self, generate):
        model = Model(mode="google-groq", model="test-model")
        model.history = ["Earlier question"]
        generate.return_value = GenericResponse(txt="A concise answer.")

        result = model.chat("Follow up", None, GenericResponse)

        self.assertEqual(result.txt, "A concise answer.")
        self.assertIn("TASK:\nFollow up", model.history[-1])
        self.assertIn('"txt":"A concise answer."', model.history[-1])
        invoked_message = generate.call_args.args[0]
        self.assertIn("Earlier question", invoked_message[1]["content"])
        self.assertEqual(invoked_message[0]["role"], "system")
        self.assertEqual(invoked_message[1]["role"], "user")
        self.assertIn("TASK:\nFollow up", invoked_message[1]["content"])

    @patch("app.model.model.generate_and_throw_if_malformed")
    def test_failed_generation_does_not_append_an_incomplete_turn(self, generate):
        model = Model(mode="google-groq", model="test-model")
        generate.side_effect = RuntimeError("provider failed")

        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            model.chat("Try this", None, GenericResponse)

        self.assertIsNone(model.history)


if __name__ == "__main__":
    unittest.main()
