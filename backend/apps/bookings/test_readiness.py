from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse


class ReadinessEndpointTests(TestCase):
    def test_liveness_endpoint_returns_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

    def test_readiness_endpoint_checks_database(self):
        response = self.client.get("/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready", "database": "ok"})


    @patch("config.urls.connection.cursor", side_effect=DatabaseError("database unavailable"))
    def test_readiness_returns_503_when_database_is_unavailable(self, mock_cursor):
        response = self.client.get("/ready/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "unavailable", "database": "unavailable"},
        )
