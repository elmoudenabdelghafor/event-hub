import os
import secrets
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from gateway.main import app


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("gateway.registry.blocked", return_value=False))
        self.key = secrets.token_hex(32)
        self.tenant = str(uuid4())
        self.claims = dict(iss="test", sub=str(uuid4()), aud="authenticated",
                           iat=int(time.time()), exp=int(time.time()) + 600,
                           role="authenticated", app_metadata={"role": "tenant_admin",
                                                               "tenant_id": self.tenant})
        env = patch.dict(os.environ, AUTH_JWT_SECRET=self.key, AUTH_ISSUER="test")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def headers(self, key=None, **changes):
        token = jwt.encode(self.claims | changes, key or self.key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(uuid4())}

    def test_invalid_tokens(self):
        for headers in ({}, self.headers(key=secrets.token_hex(32)), self.headers(exp=1),
                        self.headers(iss="other"), self.headers(aud="other"),
                        self.headers(app_metadata={"role": "tenant_admin"}),
                        self.headers(app_metadata={"role": "unknown"}),
                        self.headers(app_metadata={}, user_metadata={"role": "platform_admin"})):
            self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 401)

    @patch("gateway.registry.lookup", return_value=None)
    def test_missing_membership(self, lookup):
        response = self.client.get("/api/tenant", headers=self.headers())
        self.assertEqual(response.status_code, 403)

    @patch("gateway.registry.lookup", return_value={"name": "test"})
    @patch("gateway.main.forward")
    def test_forged_header(self, events, lookup):
        events.return_value = {"events": [], "tenant_id": self.tenant}
        response = self.client.get("/api/tenant/events", headers=self.headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(events.await_args.args[2]), self.tenant)

    def test_password_not_echoed_or_role_accepted(self):
        password = secrets.token_hex(16)
        response = self.client.post("/api/auth/register", json={
            "email": "test@example.com", "password": password, "role": "platform_admin"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(password, response.text)
