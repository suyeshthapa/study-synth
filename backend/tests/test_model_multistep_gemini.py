import json
import unittest
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.model.model import Model
from app.schema import MultiStepResponse


class GeminiMultiStepGenerationTests(unittest.TestCase):
    @patch("app.model.model.ChatGoogleGenerativeAI")
    def test_multistep_uses_json_mode_and_validates_full_response(self, gemini):
        expected_payload = {
            "generic_response": [{"block_type": "text", "content": "Overview"}],
            "notes": [{
                "title": "Photosynthesis",
                "sections": [{
                    "headings": "Core process",
                    "content": "Plants convert light into chemical energy.",
                    "key_terms": ["chlorophyll"],
                    "context": "This section explains photosynthesis.",
                    "content_blocks": None,
                }],
            }],
            "flashcards": None,
            "quiz": None,
            "study_sets": [],
        }
        raw_llm = Mock()
        raw_llm.bind.return_value = RunnableLambda(
            lambda _messages: AIMessage(content=json.dumps(expected_payload))
        )
        gemini.return_value = raw_llm

        model = Model(mode="google-genai", model="gemini-test")
        result = model.chat(
            "Explain photosynthesis and create study notes.",
            None,
            MultiStepResponse,
        )

        self.assertIsInstance(result, MultiStepResponse)
        self.assertEqual(result.notes[0].title, "Photosynthesis")
        raw_llm.with_structured_output.assert_not_called()
        raw_llm.bind.assert_called_once_with(
            response_mime_type="application/json", max_output_tokens=8000
        )


if __name__ == "__main__":
    unittest.main()
