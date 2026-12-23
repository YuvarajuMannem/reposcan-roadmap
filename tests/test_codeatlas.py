"""Unit and API tests for CodeAtlas."""

import unittest

from fastapi.testclient import TestClient

from app.main import app
from app.services.github_analyzer import detect_endpoints_in_source, parse_repo_slug


class TestCodeAtlas(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_parse_repo_slug_variants(self) -> None:
        self.assertEqual(parse_repo_slug("https://github.com/tiangolo/fastapi"), ("tiangolo", "fastapi"))
        self.assertEqual(parse_repo_slug("pallets/flask.git"), ("pallets", "flask"))
        with self.assertRaises(ValueError):
            parse_repo_slug("invalid")

    def test_detect_fastapi_and_express_and_spring_endpoints(self) -> None:
        py_src = '@router.post("/v1/users")\nasync def create_user():\n    return {}\n'
        py_eps = detect_endpoints_in_source(py_src, "app/routes.py")
        self.assertEqual(len(py_eps), 1)
        self.assertEqual(py_eps[0].method, "POST")
        self.assertEqual(py_eps[0].path, "/v1/users")

        js_src = 'router.get("/api/items", handler);'
        js_eps = detect_endpoints_in_source(js_src, "routes/items.js")
        self.assertEqual(len(js_eps), 1)
        self.assertEqual(js_eps[0].framework, "Express.js")

        java_src = '@GetMapping("/papers")\npublic List<String> listPapers() { return List.of(); }'
        java_eps = detect_endpoints_in_source(java_src, "PaperController.java")
        self.assertEqual(len(java_eps), 1)
        self.assertEqual(java_eps[0].handler, "listPapers")

    def test_api_health_sample_and_roadmap(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        sample = self.client.get("/api/repo/sample")
        self.assertEqual(sample.status_code, 200)
        self.assertGreaterEqual(len(sample.json()["endpoints"]), 3)

        roadmap = self.client.post(
            "/api/roadmap/generate",
            json={
                "target_role": "AI Engineer",
                "experience_level": "Junior",
                "current_skills": ["Python"],
                "weekly_hours": 10,
                "repo_context": "yuvaraju/codeatlas-demo",
            },
        )
        self.assertEqual(roadmap.status_code, 200)
        data = roadmap.json()
        self.assertEqual(len(data["phases"]), 4)
        self.assertGreaterEqual(len(data["interview_questions"]), 4)


if __name__ == "__main__":
    unittest.main()
