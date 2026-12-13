"""Real local HTTP checks; no external service, user settings, or global writes."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import unquote


SPEC = importlib.util.spec_from_file_location("hindsight_bridge_under_test",
                                            Path(__file__).resolve().parents[1] / "scripts/hindsight_bridge.py")
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.library = self.root / "library"
        self.library.mkdir()
        self.cards = {"alpha": self.card("alpha")}
        self.save_cards()
        self.requests, self.documents = [], {}
        self.response_override = None
        self.recall_override = None
        self.before_request = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, value=None, *, raw=None, headers=None, drip=False, no_length=False):
                encoded = raw if raw is not None else json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for name, content in (headers or {}).items():
                    self.send_header(name, content)
                if not no_length and (not headers or "Content-Length" not in headers):
                    self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                try:
                    if drip:
                        for byte in encoded:
                            self.wfile.write(bytes([byte]))
                            self.wfile.flush()
                            time.sleep(0.02)
                    else:
                        self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            def handle_method(self):
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length)) if length else None
                record = {"method": self.command, "path": self.path, "body": body,
                          "authorization": self.headers.get("Authorization")}
                owner.requests.append(record)
                if owner.before_request:
                    owner.before_request(record)
                if owner.response_override:
                    override = owner.response_override(record)
                    if override is not None:
                        if override.pop("disconnect", False):
                            self.close_connection = True
                            return
                        return self.reply(**override)
                route = self.path.removeprefix("/prefix")
                if self.command == "GET" and route == "/health":
                    return self.reply(200, {"status": "healthy"})
                if self.command == "POST" and route.endswith("/memories/recall"):
                    values = owner.recall_override
                    if values is None:
                        values = [{"id": str(i), "text": "REMOTE TEXT MUST NEVER BECOME A RULE",
                                   "document_id": key, "metadata": value["metadata"], "tags": value["tags"]}
                                  for i, (key, value) in enumerate(owner.documents.items())]
                    return self.reply(200, {"results": values})
                if self.command == "POST" and route.endswith("/memories"):
                    for item in body["items"]:
                        owner.documents[item["document_id"]] = item
                    return self.reply(200, {"success": True, "async": False})
                if self.command == "DELETE" and "/documents/" in route:
                    document_id = unquote(route.split("/documents/", 1)[1])
                    if document_id not in owner.documents:
                        return self.reply(404, {"detail": "Document not found"})
                    del owner.documents[document_id]
                    return self.reply(200, {"success": True})
                self.reply(404, {"private": "remote-sensitive-body"})

            do_GET = handle_method
            do_POST = handle_method
            do_DELETE = handle_method

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.config_file = self.root / "hindsight.json"
        self.settings = {"schema": 1, "enabled": True, "library": str(self.library),
                         "endpoint": f"http://127.0.0.1:{self.server.server_port}/prefix/",
                         "bank_id": "yunshu-test", "namespace": "yunshu"}
        self.config = self.load_settings()

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def card(self, card_id, **changes):
        result = {"id": card_id, "type": "workflow", "key": card_id, "status": "active",
                  "scope": "domain:software", "domains": ["software"], "triggers": ["build"],
                  "exclude": ["brainstorm"], "instruction": "Validate the actual output.",
                  "exceptions": ["Preserve the input."], "expires_at": None,
                  "basis": "PRIVATE BASIS", "evidence": [{"root": "C:/private", "quote": "PRIVATE CHAT"}],
                  "history": [{"private": True}]}
        result.update(changes)
        return result

    def save_cards(self):
        (self.library / "library.json").write_text(json.dumps({"schema": 1, "cards": self.cards}), encoding="utf-8")

    def load_settings(self, **changes):
        settings = {**self.settings, **changes}
        self.config_file.write_text(json.dumps(settings), encoding="utf-8")
        return bridge.load_config(self.config_file, self.library)

    def apply(self):
        return bridge.sync(self.config, self.cards, self.library, apply=True)

    def test_disabled_and_missing_default_have_no_side_effects(self):
        with patch.object(bridge.Path, "home", return_value=self.root):
            self.assertIsNone(bridge.load_config(None, self.library))
        self.config_file.write_text('{"schema":1,"enabled":false}', encoding="utf-8")
        self.assertIsNone(bridge.load_config(self.config_file, self.library))
        before = set(self.root.rglob("*"))
        self.assertEqual(bridge.recall(None, self.cards, "build")["status"]["reason"], "disabled")
        self.assertFalse(bridge.sync(None, self.cards, self.library, apply=True)["applied"])
        self.assertFalse(bridge.doctor(None)["health_reachable"])
        self.assertEqual(before, set(self.root.rglob("*")))
        self.assertEqual(self.requests, [])
        with self.assertRaisesRegex(bridge.BridgeError, "configuration_file_missing"):
            bridge.load_config(self.root / "absent.json", self.library)

    def test_config_binding_endpoint_and_numeric_limits_fail_closed(self):
        cases = [dict(library=str(self.root / "different")), dict(library="relative"),
                 dict(endpoint="http://example.com"), dict(endpoint="https://u:p@example.com"),
                 dict(endpoint="https://example.com/?secret=a"), dict(endpoint="https://example.com/#a"),
                 dict(endpoint="http://127.0.0.1/a/%2e%2e/b"), dict(endpoint="http://127.0.0.1/a//b"),
                 dict(endpoint="http://127.0.0.1/a%252fb"), dict(endpoint="http://127.0.0.1:99999"),
                 dict(timeout_seconds=0), dict(timeout_seconds=16), dict(retain_timeout_seconds=121),
                 dict(max_tokens=4097), dict(max_results=True), dict(namespace="../foreign"),
                 dict(schema=2), dict(enabled="true")]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(bridge.BridgeError):
                self.load_settings(**changes)
        self.assertEqual(self.requests, [])
        self.assertFalse((self.library / ".hindsight").exists())
        self.assertEqual(self.load_settings(endpoint="http://localhost:8888/prefix/")["endpoint"],
                         "http://127.0.0.1:8888/prefix")

    def test_unknown_home_means_not_configured_but_explicit_path_is_checked(self):
        with patch.object(bridge.Path, "home", side_effect=RuntimeError("Could not determine home directory")):
            self.assertIsNone(bridge.load_config(None, self.library))
            self.assertIsNotNone(bridge.load_config(self.config_file, self.library))
            with self.assertRaisesRegex(bridge.BridgeError, "configuration_file_missing"):
                bridge.load_config(self.root / "missing.json", self.library)
        self.assertEqual(self.requests, [])
        self.assertFalse((self.library / ".hindsight").exists())

    def test_explicit_api_key_required_and_never_returned(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(bridge.BridgeError, "api_key_missing"):
                self.load_settings(api_key_env="BRIDGE_TEST_KEY")
        with patch.dict(os.environ, {"BRIDGE_TEST_KEY": "SECRET-DO-NOT-PRINT"}):
            config = self.load_settings(api_key_env="BRIDGE_TEST_KEY")
            self.assertNotIn("SECRET", json.dumps(config))
            self.response_override = lambda _: {"status": 401, "value": {"secret": "SECRET-DO-NOT-PRINT"}}
            result = bridge.doctor(config)
            self.assertEqual(result["status"]["reason"], "authentication_failed")
            self.assertNotIn("SECRET", json.dumps(result))
            self.assertEqual(self.requests[-1]["authorization"], "Bearer SECRET-DO-NOT-PRINT")

    def test_dry_run_is_read_only_and_export_is_whitelisted(self):
        for card_id, changes in {"preference": {"type": "preference"}, "candidate": {"status": "candidate"},
                                 "deprecated": {"status": "deprecated"},
                                 "expired": {"expires_at": "2000-01-01T00:00:00Z"}}.items():
            self.cards[card_id] = self.card(card_id, **changes)
        self.save_cards()
        before = (self.library / "library.json").read_bytes()
        plan = bridge.sync(self.config, self.cards, self.library)
        self.assertEqual([r["card_id"] for r in plan["plan"]["upsert"]], ["alpha"])
        self.assertFalse(plan["applied"])
        self.assertFalse((self.library / ".hindsight").exists())
        self.assertEqual(self.requests, [])
        result = self.apply()
        self.assertEqual(result["status"], {"state": "ok"})
        document = next(iter(self.documents.values()))
        self.assertEqual(set(json.loads(document["content"])), set(bridge.EXPORT_FIELDS))
        self.assertNotIn("PRIVATE", json.dumps(document))
        self.assertNotIn("evidence", document["content"])
        self.assertEqual(document["update_mode"], "replace")
        self.assertIs(self.requests[-1]["body"]["async"], False)
        self.assertEqual(before, (self.library / "library.json").read_bytes())

    def test_retain_recall_and_incremental_sync_use_real_http(self):
        first = self.apply()
        self.assertEqual(len(first["completed"]["upsert"]), 1)
        self.assertEqual(self.apply()["plan"]["unchanged"], 1)
        self.assertEqual(len(self.requests), 1)
        recalled = bridge.recall(self.config, self.cards, "检查成果")
        self.assertEqual(recalled, {"ids": ["alpha"], "status": {"state": "ok"}})
        request = self.requests[-1]["body"]
        self.assertEqual(request["types"], ["world", "experience"])
        self.assertEqual(request["budget"], "low")
        self.assertEqual(request["tags_match"], "all_strict")
        self.assertEqual(request["max_tokens"], 512)
        self.assertNotIn("REMOTE", json.dumps(recalled))

    def test_recall_rejects_forged_or_unbound_results_and_deduplicates(self):
        self.apply()
        document = next(iter(self.documents.values()))
        valid = {"document_id": document["document_id"], "metadata": document["metadata"], "tags": document["tags"]}
        self.recall_override = [
            {"text": "looks useful"}, {**valid, "document_id": "foreign"},
            {**valid, "metadata": {"card_id": "alpha", "content_hash": "wrong"}},
            {**valid, "metadata": None}, {**valid, "tags": ["foreign"]},
            {**valid, "tags": [{}]}, {**valid, "document_id": ["invalid"]},
        ]
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["ids"], [])
        self.recall_override += [valid, valid]
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["ids"], ["alpha"])
        self.cards["alpha"]["status"] = "deprecated"
        self.save_cards()
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["ids"], [])

    def test_recall_rechecks_current_library_after_response(self):
        self.apply()
        stale = copy.deepcopy(self.cards)
        def change(record):
            if record["path"].endswith("/recall"):
                self.cards["alpha"]["status"] = "deprecated"
                self.save_cards()
        self.before_request = change
        self.assertEqual(bridge.recall(self.config, stale, "build")["ids"], [])

    def test_changed_content_replaces_then_prunes_only_owned_documents(self):
        self.apply()
        old = next(iter(self.documents))
        foreign = "another-namespace-document"
        self.documents[foreign] = {"text": "KEEP"}
        self.cards["alpha"]["instruction"] = "Validate the revised output."
        self.save_cards()
        result = self.apply()
        self.assertEqual(len(result["completed"]["upsert"]), 1)
        self.assertEqual(result["completed"]["remove"], [old])
        self.assertIn(foreign, self.documents)
        self.assertNotIn(old, self.documents)
        self.cards["alpha"]["expires_at"] = "2000-01-01T00:00:00Z"
        self.save_cards()
        self.assertEqual(len(self.apply()["completed"]["remove"]), 1)
        self.assertEqual(set(self.documents), {foreign})

    def test_partial_success_is_recorded_and_retry_is_incremental(self):
        self.cards["beta"] = self.card("beta")
        self.save_cards()
        self.response_override = lambda r: ({"status": 503, "value": {"private": "secret"}}
                                            if r["body"] and r["body"].get("items", [{}])[0].get("metadata", {}).get("card_id") == "beta" else None)
        first = self.apply()
        self.assertEqual(first["status"]["state"], "fallback")
        self.assertEqual(len(first["completed"]["upsert"]), 1)
        self.response_override = None
        second = self.apply()
        self.assertEqual(len(second["completed"]["upsert"]), 1)
        self.assertEqual(second["plan"]["unchanged"], 1)
        self.assertEqual(len(self.documents), 2)

    def test_unconfirmed_async_retain_is_not_recorded_and_retry_is_idempotent(self):
        def uncertain(record):
            if record["path"].endswith("/memories"):
                item = record["body"]["items"][0]
                self.documents[item["document_id"]] = item
                return {"status": 200, "value": {"success": True, "async": True, "operation_id": "queued"}}
        self.response_override = uncertain
        first = self.apply()
        self.assertEqual(first["status"]["reason"], "retain_not_confirmed")
        self.assertEqual(first["completed"]["upsert"], [])
        self.response_override = None
        second = self.apply()
        self.assertEqual(len(second["completed"]["upsert"]), 1)
        self.assertEqual(len(self.documents), 1)
        self.assertEqual(self.requests[0]["body"], self.requests[1]["body"])

    def test_library_change_during_sync_is_reported_and_can_be_pruned(self):
        def change(record):
            if record["path"].endswith("/memories"):
                self.cards["alpha"]["status"] = "deprecated"
                self.save_cards()
        self.before_request = change
        result = self.apply()
        self.assertEqual(result["status"]["reason"], "local_library_changed")
        self.assertEqual(len(result["completed"]["upsert"]), 1)
        self.before_request = None
        next_result = self.apply()
        self.assertEqual(len(next_result["completed"]["remove"]), 1)
        self.assertEqual(self.documents, {})

    def test_sync_rejects_stale_input_before_network(self):
        stale = copy.deepcopy(self.cards)
        self.cards["alpha"]["instruction"] = "A newer instruction."
        self.save_cards()
        result = bridge.sync(self.config, stale, self.library, apply=True)
        self.assertEqual(result["status"]["reason"], "local_library_changed")
        self.assertEqual(self.requests, [])

    def test_concurrent_sync_is_rejected_without_library_lock(self):
        started, resume = threading.Event(), threading.Event()
        result = []
        def hold(record):
            started.set()
            resume.wait(timeout=3)
        self.before_request = hold
        worker = threading.Thread(target=lambda: result.append(self.apply()), daemon=True)
        worker.start()
        try:
            self.assertTrue(started.wait(timeout=2))
            with self.assertRaisesRegex(bridge.BridgeError, "sync_locked"):
                self.apply()
            self.assertFalse((self.library / ".yunshu.lock").exists())
        finally:
            resume.set()
            worker.join(timeout=4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result[0]["status"], {"state": "ok"})

    def test_namespaces_have_separate_documents_and_manifests(self):
        self.apply()
        initial = set(self.documents)
        second = self.load_settings(namespace="other")
        bridge.sync(second, self.cards, self.library, apply=True)
        self.assertEqual(len(self.documents), 2)
        self.assertNotEqual(bridge._identity(self.config), bridge._identity(second))
        self.cards["alpha"]["status"] = "deprecated"
        self.save_cards()
        self.apply()
        self.assertFalse(initial.intersection(self.documents))
        self.assertEqual(len(self.documents), 1)
        with self.assertRaisesRegex(bridge.BridgeError, "library_binding_mismatch"):
            bridge.sync(self.config, self.cards, self.root, apply=True)

    def test_tampered_manifest_cannot_delete_foreign_document(self):
        self.apply()
        path = bridge._manifest_path(self.config)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["documents"]["foreign"] = {"card_id": "alpha", "content_hash": "a" * 64}
        path.write_text(json.dumps(data), encoding="utf-8")
        count = len(self.requests)
        with self.assertRaisesRegex(bridge.BridgeError, "manifest_document_invalid"):
            self.apply()
        self.assertEqual(len(self.requests), count)

    def test_http_errors_invalid_json_and_redirect_fallback_without_raw_body(self):
        for code, reason in [(404, "endpoint_not_found"), (401, "authentication_failed"),
                             (403, "authentication_failed"), (429, "rate_limited"), (500, "service_http_error"),
                             (302, "redirect_blocked")]:
            with self.subTest(code=code):
                self.response_override = lambda _, code=code: {"status": code, "raw": b"SECRET REMOTE BODY",
                    "headers": {"Location": f"http://127.0.0.1:{self.server.server_port}/must-not-follow"}}
                count = len(self.requests)
                result = bridge.recall(self.config, self.cards, "build")
                self.assertEqual(result["status"]["reason"], reason)
                self.assertNotIn("SECRET", json.dumps(result))
                self.assertEqual(len(self.requests), count + 1)
        self.response_override = lambda _: {"status": 200, "raw": b"SECRET invalid JSON"}
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["status"]["reason"], "response_invalid")

    def test_response_bytes_and_total_time_are_bounded(self):
        self.response_override = lambda _: {"status": 200, "raw": b"x",
            "headers": {"Content-Length": str(bridge.MAX_RESPONSE_BYTES + 1)}}
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["status"]["reason"], "response_too_large")
        config = self.load_settings(timeout_seconds=0.1)
        self.response_override = lambda _: {"status": 200, "value": {"results": []}, "drip": True}
        begin = time.monotonic()
        result = bridge.recall(config, self.cards, "build")
        self.assertEqual(result["status"]["reason"], "timeout")
        self.assertLess(time.monotonic() - begin, 1.0)

    def test_response_without_length_is_still_bounded(self):
        self.response_override = lambda _: {"status": 200, "raw": b"x" * (bridge.MAX_RESPONSE_BYTES + 10),
                                             "no_length": True}
        result = bridge.recall(self.config, self.cards, "build")
        self.assertEqual(result["status"]["reason"], "response_too_large")

    def test_name_resolution_cannot_exceed_request_deadline(self):
        config = self.load_settings(timeout_seconds=0.1)
        release = threading.Event()
        original = bridge.socket.getaddrinfo
        def slow_resolution(*args, **kwargs):
            release.wait(timeout=2)
            return original(*args, **kwargs)
        with patch.object(bridge.socket, "getaddrinfo", side_effect=slow_resolution):
            begin = time.monotonic()
            try:
                result = bridge.recall(config, self.cards, "build")
                self.assertEqual(result["status"]["reason"], "timeout")
                self.assertLess(time.monotonic() - begin, 1)
                self.assertEqual(self.requests, [])
            finally:
                release.set()

    def test_manifest_write_failure_preserves_old_file_and_retries_same_document(self):
        self.apply()
        path = bridge._manifest_path(self.config)
        original = path.read_bytes()
        self.cards["beta"] = self.card("beta")
        self.save_cards()
        with patch.object(bridge.os, "replace", side_effect=OSError("private filesystem detail")):
            result = self.apply()
        self.assertEqual(result["status"]["reason"], "manifest_write_failed")
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(len(result["completed"]["upsert"]), 1)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(list(path.parent.glob("*.lock")))
        self.assertFalse(list(path.parent.glob(".pending-*")))
        retry = self.apply()
        self.assertEqual(retry["status"], {"state": "ok"})
        self.assertEqual(len(retry["completed"]["upsert"]), 1)
        self.assertEqual(len(self.documents), 2)

    def test_max_results_and_expiry_during_recall(self):
        self.cards["beta"] = self.card("beta")
        self.save_cards()
        self.apply()
        config = self.load_settings(max_results=1)
        self.assertEqual(len(bridge.recall(config, self.cards, "build")["ids"]), 1)
        stale = copy.deepcopy(self.cards)
        def expire(record):
            if record["path"].endswith("/recall"):
                self.cards["alpha"]["expires_at"] = "2000-01-01T00:00:00Z"
                self.save_cards()
        self.before_request = expire
        self.assertEqual(bridge.recall(self.config, stale, "build")["ids"], ["beta"])

    def test_different_local_libraries_cannot_share_document_identity(self):
        self.apply()
        other = self.root / "other-library"
        other.mkdir()
        (other / "library.json").write_text(json.dumps({"schema": 1, "cards": self.cards}), encoding="utf-8")
        settings = {**self.settings, "library": str(other)}
        self.config_file.write_text(json.dumps(settings), encoding="utf-8")
        config = bridge.load_config(self.config_file, other)
        self.assertNotEqual(bridge._identity(config), bridge._identity(self.config))
        self.assertEqual(bridge.recall(config, self.cards, "build")["ids"], [])

    def test_failed_delete_is_retained_in_manifest_for_retry(self):
        self.apply()
        self.cards["alpha"]["status"] = "deprecated"
        self.save_cards()
        self.response_override = lambda r: ({"status": 200, "value": {"success": False}}
                                            if r["method"] == "DELETE" else None)
        failed = self.apply()
        self.assertEqual(failed["status"]["reason"], "delete_not_confirmed")
        self.assertEqual(failed["completed"]["remove"], [])
        self.response_override = None
        self.assertEqual(len(self.apply()["completed"]["remove"]), 1)
        self.assertEqual(self.documents, {})

    def test_delete_commit_disconnect_then_exact_missing_document_is_success(self):
        self.apply()
        self.cards["alpha"]["status"] = "deprecated"
        self.save_cards()
        def commit_then_disconnect(record):
            if record["method"] == "DELETE":
                owner_doc = unquote(record["path"].split("/documents/", 1)[1])
                self.documents.pop(owner_doc, None)
                return {"disconnect": True}
            return None
        self.response_override = commit_then_disconnect
        first = self.apply()
        self.assertEqual(first["status"]["state"], "fallback")
        self.assertEqual(first["status"]["reason"], "service_unavailable")
        self.assertEqual(first["completed"]["remove"], [])
        self.response_override = None
        retry = self.apply()
        self.assertEqual(retry["status"], {"state": "ok"})
        self.assertEqual(retry["completed"]["remove"], [first["plan"]["remove"][0]["document_id"]])
        self.assertEqual(self.documents, {})

    def test_non_target_404_and_wrong_missing_detail_are_not_idempotent_success(self):
        self.apply()
        self.cards["alpha"]["status"] = "deprecated"
        self.save_cards()
        for value in ({"detail": "Document not found", "extra": "no"}, {"detail": "Not Found"}):
            self.response_override = lambda r, value=value: ({"status": 404, "value": value}
                                                            if r["method"] == "DELETE" else None)
            wrong_detail = self.apply()
            self.assertEqual(wrong_detail["status"]["reason"], "endpoint_not_found")
            self.assertEqual(wrong_detail["completed"]["remove"], [])
        self.response_override = lambda r: ({"status": 404, "value": {"detail": "Document not found"}}
                                            if r["method"] == "POST" else None)
        # A route-not-found POST must not be converted into a delete success.
        self.cards["beta"] = self.card("beta")
        self.save_cards()
        self.assertEqual(bridge.recall(self.config, self.cards, "build")["status"]["reason"], "endpoint_not_found")

    def test_non_owned_document_404_is_not_accepted(self):
        self.response_override = lambda _: {"status": 404, "value": {"detail": "Document not found"}}
        with self.assertRaisesRegex(bridge.BridgeError, "endpoint_not_found"):
            bridge._request(self.config, "DELETE", bridge._route(self.config) + "/documents/foreign",
                            allow_missing_document=True)

    def test_retain_rejects_mismatched_optional_ack_fields(self):
        for extra in ({"bank_id": "wrong-bank"}, {"items_count": 0}, {"items_count": True}, {"items_count": 2}):
            self.response_override = lambda _, extra=extra: {"status": 200,
                "value": {"success": True, "async": False, **extra}}
            result = self.apply()
            self.assertEqual(result["status"]["reason"], "retain_not_confirmed")
            self.assertEqual(result["completed"]["upsert"], [])
        self.response_override = lambda _: {"status": 200, "value": {"success": True, "async": False,
            "bank_id": self.config["bank_id"], "items_count": 1}}
        self.assertEqual(self.apply()["status"], {"state": "ok"})

    def test_doctor_is_health_only_and_ignores_proxy_environment(self):
        with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "ALL_PROXY": "http://127.0.0.1:1"}):
            result = bridge.doctor(self.config)
        self.assertEqual(result["status"], {"state": "ok"})
        self.assertTrue(result["health_reachable"])
        self.assertFalse(result["llm_checked"])
        self.assertFalse(result["embedding_checked"])
        self.assertEqual([r["path"] for r in self.requests], ["/prefix/health"])


if __name__ == "__main__":
    unittest.main()
