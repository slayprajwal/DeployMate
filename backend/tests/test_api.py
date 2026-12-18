"""API tests that need no AI key: library matches, checklists, validation and History."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["DEPLOYMATE_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as server  # noqa: E402
import diagnosis  # noqa: E402

diagnosis.ai_ready = lambda: False  # never call the real API in tests


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.c = server.app.test_client()
        self.c.delete("/api/history")

    def test_known_error(self):
        r = self.c.post("/api/diagnose", data={"type": "network", "text": "Error: connect ECONNREFUSED 127.0.0.1:5432"})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()["result"]
        self.assertEqual(d["title"], "Connection refused")
        self.assertEqual(d["confidence"], "High")
        self.assertTrue(d["code"]["after"])

    def test_every_library_error_has_code(self):
        for e in diagnosis.ERRORS:
            self.assertTrue(e["code"] and e["code"]["explain"], e["title"])

    def test_checklist_when_unknown_and_no_ai(self):
        d = self.c.post("/api/diagnose", data={"type": "build", "text": "something odd"}).get_json()["result"]
        self.assertEqual(d["source"], "Checklist")

    def test_validation(self):
        self.assertEqual(self.c.post("/api/diagnose", data={}).status_code, 400)
        self.assertEqual(self.c.post("/api/diagnose", data={"type": "nope", "text": "x"}).status_code, 400)
        self.assertEqual(self.c.post("/api/diagnose", data={"text": "x" * 20001}).status_code, 400)

    def test_history(self):
        self.c.post("/api/diagnose", data={"text": "Error: listen EADDRINUSE: address already in use :::3000"})
        items = self.c.get("/api/history").get_json()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Port already in use")
        self.c.delete(f"/api/history/{items[0]['id']}")
        self.assertEqual(self.c.get("/api/history").get_json()["items"], [])

    def test_ai_path_with_screenshot(self):
        """Screenshot goes to Gemini as an image part; the parsed answer is returned and saved."""
        from types import SimpleNamespace
        sent = {}
        answer = diagnosis.AIDiagnosis(title="Disk full", category="runtime", confidence="High", extracted="ENOSPC",
                                       cause="The disk is full.", fixes=[diagnosis.Fix(step="Free space", command="df -h")],
                                       code=None)

        def generate_content(**kw):
            sent.update(kw)
            return SimpleNamespace(parsed=answer)

        diagnosis._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        diagnosis.ai_ready = lambda: True
        try:
            png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
            r = self.c.post("/api/diagnose", data={"type": "runtime", "image": (__import__("io").BytesIO(png), "shot.png", "image/png")},
                            content_type="multipart/form-data")
            d = r.get_json()["result"]
            self.assertEqual(d["title"], "Disk full")
            self.assertEqual(d["source"], "AI diagnosis")
            self.assertEqual(sent["contents"][0].inline_data.mime_type, "image/png")
            self.assertEqual(sent["config"].response_schema, diagnosis.AIDiagnosis)
        finally:
            diagnosis.ai_ready = lambda: False


if __name__ == "__main__":
    unittest.main()
