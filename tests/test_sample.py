from pathlib import Path
import unittest

from tokenizer import tokenize_greek
from validation import find_annotation_errors


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class SampleDatasetTests(unittest.TestCase):
    def test_reference_annotations_match_greek_tokens_and_pass_bio_validation(self):
        text = (EXAMPLES / "greek-noun-groups.txt").read_text(encoding="utf-8")
        reference = (EXAMPLES / "greek-noun-groups.tsv").read_text(encoding="utf-8")
        sentences, tokens, bounds = tokenize_greek(text)
        chunks = [chunk.splitlines() for chunk in reference.strip().split("\n\n")]
        self.assertEqual(len(sentences), len(chunks))

        tags = {}
        for (start, end), rows in zip(bounds, chunks):
            words_and_tags = [row.split("\t") for row in rows]
            self.assertEqual([word for word, _ in words_and_tags], [item["word"] for item in tokens[start:end]])
            for index, (_, tag) in enumerate(words_and_tags, start=start):
                self.assertIn(tag, {"O", "B-NG", "I-NG"})
                tags[index] = tag
        self.assertEqual(find_annotation_errors(tokens, tags), [])
