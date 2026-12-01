import unittest

from pydantic import ValidationError

from app.schema import GeneratedNotes, MultiStepResponse


class MultiStepResponseTests(unittest.TestCase):
    def test_accepts_multiple_requested_note_documents(self):
        response = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[
                GeneratedNotes(title="Part one"),
                GeneratedNotes(title="Part two"),
            ],
        )

        self.assertEqual(len(response.notes), 2)

    def test_optional_deliverable_lists_reject_empty_lists(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                notes=[],
            )

    def test_optional_deliverable_lists_reject_more_than_ten_items(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                notes=[GeneratedNotes(title=f"Part {index}") for index in range(11)],
            )


if __name__ == "__main__":
    unittest.main()
