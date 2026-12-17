import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import annotation
from database import get_db
from main import create_app
from semantic import SemanticIndex


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "test.db"
        self.app = create_app(self.database)
        self.app.testing = True
        self.client = self.app.test_client()
        for name, tokenizer in (
            ("sent_tokenize", lambda text, **_: [text]),
            ("word_tokenize", lambda text, **_: text.split()),
        ):
            mock = patch(f"tokenizer.nltk.{name}", side_effect=tokenizer)
            mock.start()
            self.addCleanup(mock.stop)
        with self.app.app_context(), get_db() as db:
            self.document = db.execute(
                "INSERT INTO documents (filename, content) VALUES (?, ?)",
                ("test.txt", "one two three four five"),
            ).lastrowid
        self.post("switch_document", document_id=self.document)

    def post(self, endpoint, **payload):
        response = self.client.post(f"/api/{endpoint}", json=payload)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def labels(self, user_id=1):
        with self.app.app_context():
            return [tuple(row) for row in get_db().execute(
                "SELECT global_index, tag FROM annotations WHERE user_id = ? ORDER BY global_index",
                (user_id,),
            )]

    def test_jumping_preserves_existing_labels_and_fills_gaps(self):
        self.post("apply_tag", tag="B-NG")
        self.post("apply_tag", tag="I-NG")
        self.post("jump_to", index=0)
        self.assertEqual(self.post("jump_to", index=3)["progress"], 3)
        self.assertEqual(self.labels(), [(0, "B-NG"), (1, "I-NG"), (2, "O")])

        self.post("jump_to", index=0)
        self.post("apply_tag", tag="O")
        self.assertEqual(self.labels()[0], (0, "O"))

    def test_jump_rolls_back_if_filling_the_gap_fails(self):
        save = annotation._save_annotation

        def fail_on_second_word(conn, idx, tag, **options):
            if idx == 1:
                raise sqlite3.OperationalError("simulated write failure")
            save(conn, idx, tag, **options)

        with patch.object(annotation, "_save_annotation", side_effect=fail_on_second_word):
            with self.assertRaises(sqlite3.OperationalError):
                self.post("jump_to", index=3)
        self.assertEqual(self.labels(), [])
        self.assertEqual(self.client.get("/api/get_current_state").get_json()["progress"], 0)

    def test_jump_is_scoped_to_the_current_annotator(self):
        self.post("apply_tag", tag="B-NG")
        self.post("set_user", user_id=2)
        self.post("jump_to", index=2)
        self.assertEqual(self.labels(), [(0, "B-NG")])
        self.assertEqual(self.labels(2), [(0, "O"), (1, "O")])
        self.assertIn("Agreement between", self.client.get("/api/get_agreement").get_json()["message"])

    def test_invalid_jump_and_document_switch_preserve_state(self):
        self.post("apply_tag", tag="B-NG")
        self.assertIn("error", self.post("switch_document", document_id=999))
        self.assertIn("error", self.post("jump_to", index="2"))
        self.assertEqual(self.client.get("/api/get_current_state").get_json()["progress"], 1)
        self.assertEqual(self.labels(), [(0, "B-NG")])

    def test_database_connection_closes_after_request(self):
        opened = []

        def capture_connection():
            opened.append(get_db())
            self.assertIs(opened[-1], get_db())
            return opened[-1]

        with patch.object(annotation, "get_db", side_effect=capture_connection):
            self.assertEqual(self.client.get("/api/get_current_state").status_code, 200)
        self.assertTrue(opened)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].execute("SELECT 1")

    def test_app_instances_have_independent_workspace_state(self):
        second_app = create_app(self.database)
        second_client = second_app.test_client()
        self.assertTrue(second_client.get("/api/get_current_state").get_json()["no_document"])
        self.assertEqual(self.client.get("/api/get_current_state").get_json()["word"], "one")

    def test_lint_reports_invalid_bio_tag(self):
        self.post("apply_tag", tag="I-NG")
        errors = self.client.get("/api/lint_dataset").get_json()["errors"]
        self.assertEqual([error["global_index"] for error in errors], [0])


class SemanticIndexTests(unittest.TestCase):
    def test_build_for_previous_document_cannot_publish(self):
        queued = []

        class DeferredThread:
            def __init__(self, *, target, args, daemon):
                self.run = lambda: target(*args)

            def start(self):
                queued.append(self.run)

        model = Mock()
        index = SemanticIndex(model_loader=lambda: model)

        def encode(sentences, **options):
            if sentences == ["first document"]:
                index.invalidate()
                self.assertEqual(index.start(["second document"]), "building")
            return sentences

        model.encode.side_effect = encode
        with patch("semantic.Thread", DeferredThread):
            source = ["first document"]
            self.assertEqual(index.start(source), "building")
            self.assertEqual(index.start(source), "building")
            self.assertEqual(len(queued), 1)
            source.clear()
            queued.pop(0)()
            self.assertEqual(index.status, "building")
            self.assertIsNone(index._embeddings)
            queued.pop(0)()
            self.assertEqual(index.status, "ready")
            self.assertEqual(index._embeddings, ["second document"])
