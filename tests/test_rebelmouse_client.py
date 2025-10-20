from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock

import requests

from rm_content.rebelmouse_client import RebelMouseClient


class FakeResponse:
    def __init__(self, status_code: int = 200, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


class RebelMouseClientTestCase(unittest.TestCase):
    def test_create_post_with_site_root_auth(self) -> None:
        session = MagicMock()
        session.request.return_value = FakeResponse(payload={"id": 1})
        client = RebelMouseClient(api_key="secret", api_base="https://example.com", session=session)

        payload = {"headline": "Demo"}
        response = client.create_post(payload)

        session.request.assert_called_once()
        args, kwargs = session.request.call_args
        self.assertEqual(args[0], "POST")
        self.assertIn("/api/1.3/posts", args[1])
        self.assertEqual(kwargs["headers"]["X-RMAuth"], "secret")
        self.assertEqual(kwargs["json"], payload)
        self.assertEqual(response["id"], 1)

    def test_create_post_with_central_auth(self) -> None:
        session = MagicMock()
        session.request.return_value = FakeResponse(payload={"id": 2})
        client = RebelMouseClient(
            api_key="secret",
            use_central=True,
            site_slug="premierguitar",
            site_domain="premierguitar.com",
            session=session,
        )

        client.create_post({"headline": "Demo"})

        _, kwargs = session.request.call_args
        self.assertNotIn("X-RMAuth", kwargs["headers"])
        self.assertEqual(kwargs["params"]["api_key"], "secret")
        self.assertEqual(kwargs["params"]["site"], "premierguitar")
        self.assertEqual(kwargs["params"]["site_domain"], "premierguitar.com")

    def test_error_response_raises_http_error(self) -> None:
        session = MagicMock()
        session.request.return_value = FakeResponse(status_code=500, payload={"error": "server"})
        client = RebelMouseClient(api_key="secret", session=session)

        with self.assertRaises(requests.HTTPError):
            client.create_post({"headline": "fail"})


if __name__ == "__main__":
    unittest.main()
