import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import fitz  # PyMuPDF

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.rag.Loader import extract_text, load  # noqa: E402
from app.rag.rag_pipeline import RAGPipeline  # noqa: E402
from app.schema import GenericResponse  # noqa: E402


DOCUMENTS_DIR = Path(__file__).resolve().parent / "documents"


def create_sample_pdf(path: Path, pages: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


class TestPdfRagPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pdf_path = create_sample_pdf(
            DOCUMENTS_DIR / "sample_biology.pdf",
            [
                "Cellular respiration converts glucose and oxygen into ATP, carbon dioxide, and water.",
                "Glycolysis occurs in the cytoplasm and breaks glucose into two pyruvate molecules.",
            ],
        )

    def test_extract_text_from_pdf(self):
        text = extract_text(self.pdf_path)
        self.assertIn("Cellular respiration", text)
        self.assertIn("Glycolysis occurs in the cytoplasm", text)

    def test_load_pdf_document(self):
        document = load(str(self.pdf_path))
        self.assertIn("ATP", document.text)
        self.assertTrue(document.doc_id)

    @patch("app.rag.rag_pipeline.Model")
    @patch("app.rag.rag_pipeline.TaskRouter")
    @patch("app.rag.rag_pipeline.Embedder")
    @patch("app.rag.rag_pipeline.VectorDB")
    def test_rag_pipeline_with_pdf_document(
        self, mock_vectordb_cls, mock_embedder_cls, mock_router_cls, mock_model_cls
    ):
        mock_collection = MagicMock()
        mock_collection.get.return_value = {"ids": []}
        mock_vectordb = MagicMock()
        mock_vectordb.get_or_create_db_for_user.return_value = mock_collection
        mock_vectordb.query.return_value = {
            "documents": [[
                "Cellular respiration converts glucose and oxygen into ATP, carbon dioxide, and water."
            ]],
            "distances": [[0.1]],
        }
        mock_vectordb_cls.return_value = mock_vectordb

        mock_embedder = MagicMock()
        mock_embedder.embed_documents.return_value = [[0.1, 0.2, 0.3]]
        mock_embedder.embed_query.return_value = [0.1, 0.2, 0.3]
        mock_embedder_cls.return_value = mock_embedder

        mock_router = MagicMock()
        mock_router.classify_and_rewrite_query.return_value = (
            GenericResponse,
            MagicMock(rewritten_prompt="Explain cellular respiration"),
        )
        mock_router_cls.return_value = mock_router

        expected_response = GenericResponse(
            txt="Cellular respiration converts glucose and oxygen into ATP.",
            content_blocks=[],
        )
        mock_model = MagicMock()
        mock_model.chat.return_value = expected_response
        mock_model_cls.return_value = mock_model

        pipeline = RAGPipeline(
            chunk_size=500,
            chunk_overlap=50,
            top_k=3,
            model_mode="google-groq",
        )
        pipeline.use_cached_embedder = False
        result = pipeline.generate_response(
            model="openai/gpt-oss-120b",
            dir=str(DOCUMENTS_DIR),
            user_id=1,
            prompt="What is cellular respiration?",
        )

        self.assertIsInstance(result, GenericResponse)
        self.assertEqual(result.txt, expected_response.txt)
        mock_model.chat.assert_called_once()


if __name__ == "__main__":
    unittest.main()
