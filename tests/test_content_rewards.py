"""The access to Content Rewards, with a false server that follows its public pages of 28 December 2026. Nothing leaves this PC."""
import base64
import contextlib
import hashlib
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from tools import cli, content_rewards

SECRETS = ("access-secret", "refresh-secret", "code-secret")


class FalseRewards:
    def __init__(self):
        self.submissions, self.answers, self.scope, self.renewed = {}, [], None, 0  # `answers`: what happens to the next submissions.
        self.campaigns = [{"id": f"cmp_{number}", "name": f"Campaign {number}", "status": "active", "platforms": [{"platform": "instagram"}]} for number in range(3)]
        self.asked, self.revoked, self.browser = [], [], {}
        self.tool_error = self.down = self.stay = self.strange = None
        self.access, self.lost = None, []  # `lost`: renewals that go through without an answer.
        self.revoke_status, self.expired = 200, 0  # `expired`: how many requests are refused for their token.

    def __call__(self, request):
        path = request.url.path
        self.asked.append((request.url.host, path))
        if self.down == path:
            raise httpx.ConnectError("down")
        if path == "/oauth2/register":
            self.client = json.loads(request.content)
            return httpx.Response(201, json={"client_id": "client1"})
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        if path == "/oauth2/token" and form["grant_type"] == "refresh_token":
            good = form["refresh_token"] == ("refresh-secret" if not self.renewed else f"refresh-secret-{self.renewed}")
            self.renewed += 1
            if good:
                self.access = f"access-secret-{self.renewed}"  # The former one does not open anything any more.
            if self.lost:
                raise self.lost.pop()
            return httpx.Response(200, json={"access_token": self.access, "refresh_token": f"refresh-secret-{self.renewed}"}) if good else \
                httpx.Response(400, json={"error": "invalid_grant", "error_description": "Already used."})
        if path == "/oauth2/token":
            challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            good = form["code"] == "code-secret" and challenge == self.page["code_challenge"] and form["redirect_uri"] == self.page["redirect_uri"]
            self.access = "access-secret"
            return httpx.Response(200, json={"access_token": self.access, "refresh_token": "refresh-secret", "scope": self.scope or self.page["scope"]}) if good else \
                httpx.Response(400, json={"error": "invalid_grant", "error_description": "The code_verifier doesn't match."})
        if path == "/oauth2/revoke":
            self.revoked.append(form["token"])
            if form["token"] == "access-secret":  # Seen on the real server on 28 December 2026.
                return httpx.Response(400, json={"error": "unsupported_token_type"})
            return httpx.Response(self.revoke_status)
        return self.tool(request)

    def tool(self, request):
        body = json.loads(request.content)
        if self.expired or request.headers.get("authorization") != f"Bearer {self.access}":
            self.expired = max(0, self.expired - 1)
            return httpx.Response(401, json={"code": "invalid_token", "detail": "No."})
        assert request.headers["mcp-name"] == body["params"]["name"]
        assert request.headers["mcp-method"] == body["method"] == "tools/call"
        assert body["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] == request.headers["mcp-protocol-version"]
        if self.tool_error:
            return httpx.Response(200, json={"result": {"isError": True, "content": [{"type": "text", "text": json.dumps(self.tool_error)}]}})
        if self.strange:
            return httpx.Response(200, json={"result": {"structuredContent": self.strange}})
        arguments = body["params"]["arguments"]
        if body["params"]["name"] == "create_my_submission":
            assert request.url.path == "/mcp" and set(arguments) == {"campaign", "url", "idempotency_key", "intent"}
            return self.create(arguments)
        assert arguments["intent"] and arguments["limit"] <= 25
        if body["params"]["name"] == "list_my_submissions":
            return httpx.Response(200, json={"result": {"structuredContent": {"data": [
                {"id": item["id"], "status": item.get("status", "pending"), "review_comment": item.get("comment")} for item in self.submissions.values()], "has_more": False, "next_cursor": None}}})
        start = int(arguments.get("cursor", 0))
        more = start + 2 < len(self.campaigns)
        return httpx.Response(200, json={"result": {"structuredContent": {
            "object": "list", "data": self.campaigns[start:start + 2], "has_more": more, "next_cursor": str(start + 2) if more else None}}})

    def create(self, arguments):
        """The same key gives the same submission. Another one for the same post is a conflict."""
        answer = self.answers.pop(0) if self.answers else None
        if isinstance(answer, dict):
            return httpx.Response(200, json={"result": {"isError": True, "content": [{"type": "text", "text": json.dumps(answer)}]}})
        key, url = arguments["idempotency_key"], arguments["url"]
        if key not in self.submissions and url in [item["url"] for item in self.submissions.values()]:
            return httpx.Response(200, json={"result": {"isError": True, "content": [{"type": "text", "text": json.dumps({"code": "conflict", "detail": "Already submitted."})}]}})
        done = self.submissions.setdefault(key, {"id": f"sub_{len(self.submissions) + 1}", "url": url, "campaign": arguments["campaign"]})
        if answer:  # The submission went through, and its answer is lost.
            raise answer
        return httpx.Response(200, json={"result": {"structuredContent": {"object": "submission", "id": done["id"], "status": "pending"}}})

    def open(self, address):
        """The person signs in, and the browser comes back to Shorty."""
        self.address = address
        self.page = {name: values[0] for name, values in parse_qs(urlsplit(address).query).items()}
        if self.stay:
            return
        answer = {"code": "code-secret", "state": self.page["state"], "iss": content_rewards.SIGN_IN, **self.browser}
        threading.Thread(target=self.visit, args=(answer,), daemon=True).start()

    def visit(self, answer):
        with contextlib.suppress(urllib.error.URLError, OSError):
            urllib.request.urlopen(f"{self.page['redirect_uri']}?{urlencode({name: value for name, value in answer.items() if value})}", timeout=5).close()


class ContentRewardsTests(unittest.TestCase):
    def setUp(self):
        self.rewards = FalseRewards()
        for patcher in (patch.object(content_rewards, "_client", lambda: httpx.Client(transport=httpx.MockTransport(self.rewards))),
                        patch.object(content_rewards.webbrowser, "open", self.rewards.open), patch.object(content_rewards.time, "sleep", lambda _: None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def command(self):
        """(exit code, all that the command printed)."""
        out, code = io.StringIO(), 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            arguments = cli.build_parser().parse_args(["rewards", "try"])
            try:
                arguments.func(arguments)
            except SystemExit as stop:
                code = stop.code
        for secret in SECRETS:
            self.assertNotIn(secret, out.getvalue())
        return code, out.getvalue()

    def test_lists_every_page_then_signs_out(self):
        code, text = self.command()
        self.assertEqual(code, 0, text)
        for number in range(3):
            self.assertIn(f"Campaign {number} (ouverte ; instagram) cmp_{number}", text)
        self.assertIn("Rien n'a été soumis. Shorty est déconnecté", text)
        self.assertEqual(self.rewards.revoked, ["refresh-secret"])

    def test_asks_only_to_read_campaigns(self):
        self.command()
        self.assertEqual(self.rewards.page["scope"], "campaigns:read")
        self.assertEqual(self.rewards.page["resource"], "https://mcp.contentrewards.com/mcp/readonly")
        self.assertEqual({path for host, path in self.rewards.asked if host == "mcp.contentrewards.com"}, {"/mcp/readonly"})
        self.assertTrue(self.rewards.page["redirect_uri"].startswith("http://127.0.0.1:"))
        self.assertEqual(self.rewards.client["redirect_uris"], [self.rewards.page["redirect_uri"]])

    def test_refuses_any_other_action(self):
        self.assertEqual(content_rewards.ACTIONS, ("list_my_campaigns", "create_my_submission", "list_my_submissions"))
        with content_rewards.connection() as client, content_rewards.Access(client, content_rewards.SUBMIT, lambda text: None) as access:
            before = list(self.rewards.asked)
            for action in ("approve_submission", "fund_campaign", "get_my_balance"):
                with self.assertRaises(ValueError):
                    access.call(action, "")
            self.assertEqual(self.rewards.asked, before)

    def test_a_refusal_on_the_page_stops_the_trial(self):
        self.rewards.browser = {"code": None, "error": "access_denied"}
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("access_denied", text)
        self.assertNotIn(("id.contentrewards.com", "/oauth2/token"), self.rewards.asked)

    def test_an_answer_from_elsewhere_is_not_used(self):
        self.rewards.browser = {"iss": "https://elsewhere.example"}
        self.assertIn("wrong_issuer", self.command()[1])
        self.assertNotIn(("id.contentrewards.com", "/oauth2/token"), self.rewards.asked)

    def test_an_unknown_state_is_ignored(self):
        self.rewards.browser = {"state": "forged"}
        with patch.object(content_rewards, "PATIENCE", 1):
            code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("timeout", text)

    def test_nobody_signs_in(self):
        self.rewards.stay = True
        with patch.object(content_rewards, "PATIENCE", 0.1):
            self.assertIn("timeout", self.command()[1])

    def test_signs_out_even_when_the_list_is_refused(self):
        self.rewards.tool_error = {"code": "context_not_allowed", "detail": "Not here."}
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("(context_not_allowed). Content Rewards a refusé la lecture : Not here.", text)
        self.assertEqual(self.rewards.revoked, ["refresh-secret"])

    def test_an_unreadable_list_is_not_an_empty_one(self):
        self.rewards.strange = {"object": "list"}
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("illisible", text)
        self.assertEqual(self.rewards.revoked, ["refresh-secret"])

    def test_says_when_signing_out_is_not_confirmed(self):
        self.rewards.revoke_status = 503
        code, text = self.command()
        self.assertEqual(code, 0)
        self.assertIn("Connected apps", text)
        self.assertNotIn("Shorty est déconnecté", text)

    def test_no_connection(self):
        self.rewards.down = "/oauth2/register"
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("(network)", text)

    def test_a_name_cannot_drive_the_terminal(self):
        self.rewards.campaigns = [{"id": "cmp_1", "name": "Nice\x1b[2J\nRien", "status": "paused", "platforms": None}]
        text = self.command()[1]
        self.assertNotIn("\x1b", text)
        self.assertIn("- Nice [2J Rien (en pause ; plateformes non précisées)", text)


if __name__ == "__main__":
    unittest.main()
