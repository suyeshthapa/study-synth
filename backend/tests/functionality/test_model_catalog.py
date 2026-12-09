import os
import unittest
from unittest.mock import patch
from urllib.error import URLError

from decks.model_catalog import get_model_catalog


class GroqModelCatalogFallbackTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "GROQ_API_KEY": "test-key",
        "GROQ_MODEL": "openai/gpt-oss-120b",
        "GOOGLE_API_KEY": "",
        "GEMINI_API_KEY": "",
    })
    @patch("decks.model_catalog._compatibility_models", return_value=None)
    @patch("decks.model_catalog._fetch_json", side_effect=URLError("offline"))
    def test_catalog_failure_keeps_configured_groq_model_available(self, _fetch, _compatibility):
        catalog = get_model_catalog(force_refresh=True)
        groq = next(item for item in catalog["providers"] if item["provider"] == "google-groq")

        self.assertTrue(groq["configured"])
        self.assertEqual(groq["models"][0]["id"], "openai/gpt-oss-120b")
        self.assertGreater(len(groq["models"]), 1)

    @patch.dict(os.environ, {
        "GROQ_API_KEY": "test-key",
        "GROQ_MODEL": "openai/gpt-oss-120b",
        "GOOGLE_API_KEY": "",
        "GEMINI_API_KEY": "",
    })
    @patch("decks.model_catalog._compatibility_models", return_value=None)
    @patch("decks.model_catalog._fetch_json", return_value={"data": []})
    def test_empty_live_groq_catalog_keeps_configured_model_available(self, _fetch, _compatibility):
        catalog = get_model_catalog(force_refresh=True)
        groq = next(item for item in catalog["providers"] if item["provider"] == "google-groq")

        self.assertEqual(groq["models"][0]["id"], "openai/gpt-oss-120b")
        self.assertGreater(len(groq["models"]), 1)
        self.assertIsNotNone(groq["error"])


if __name__ == "__main__":
    unittest.main()
