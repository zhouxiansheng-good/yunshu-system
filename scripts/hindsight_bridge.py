"""Optional Hindsight index for local Yunshu cards. Standard library only.

The local library owns card status and content. Remote text is never returned as
instructions, and a successful health probe does not validate model providers.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time
from urllib.parse import quote, unquote, urlsplit, urlunsplit


MAX_RESPONSE_BYTES = 1024 * 1024
EXPORT_FIELDS = (
    "id", "type", "key", "scope", "domains", "triggers", "exclude",
    "instruction", "exceptions", "expires_at",
)
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")


class BridgeError(Exception):
    """Short, stable diagnostics without credentials or remote response text."""


def _need(value, reason):
    if not value:
        raise BridgeError(reason)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _hash(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _read(path, reason):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        raise BridgeError(reason) from None
    _need(isinstance(value, dict), reason)
    return value


def _absolute(value):
    _need(isinstance(value, (str, Path)) and bool(str(value).strip()), "library_path_invalid")
    try:
        path = Path(value).expanduser()
        _need(path.is_absolute(), "library_path_invalid")
        return path.resolve()
    except (OSError, RuntimeError):
        raise BridgeError("library_path_invalid") from None


def _endpoint(value):
    _need(isinstance(value, str) and value.strip() == value and bool(value), "endpoint_invalid")
    _need(not re.search(r"[\x00-\x20\x7f\\]", value), "endpoint_invalid")
    try:
        parts = urlsplit(value)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise BridgeError("endpoint_invalid") from None
    _need(parts.scheme in {"http", "https"} and host and parts.netloc, "endpoint_invalid")
    _need(parts.username is None and parts.password is None and not parts.query and not parts.fragment
          and "?" not in value and "#" not in value, "endpoint_invalid")
    host = host.lower()
    if parts.scheme == "http":
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = host == "localhost"
        _need(loopback, "http_requires_loopback")
        # Do not let name resolution turn the localhost exception into remote HTTP.
        if host == "localhost":
            host = "127.0.0.1"
    _need("%" not in host and (port is None or 1 <= port <= 65535), "endpoint_invalid")
    _need(not re.search(r"%(?![0-9A-Fa-f]{2})", parts.path), "endpoint_invalid")
    try:
        path = unquote(parts.path, errors="strict")
    except UnicodeError:
        raise BridgeError("endpoint_invalid") from None
    _need(not re.search(r"[\x00-\x20\x7f\\?#%]", path) and "//" not in path
          and all(segment not in {".", ".."} for segment in path.split("/")), "endpoint_invalid")
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != (80 if parts.scheme == "http" else 443):
        authority += f":{port}"
    return urlunsplit((parts.scheme, authority, quote(path.rstrip("/"), safe="/-._~"), "", ""))


def _config(data, library):
    _need(isinstance(data, dict) and data.get("schema") == 1 and not isinstance(data.get("schema"), bool), "configuration_schema_invalid")
    _need(isinstance(data.get("enabled"), bool), "configuration_enabled_invalid")
    if not data["enabled"]:
        return None
    actual = _absolute(library)
    configured = _absolute(data.get("library"))
    _need(actual == configured, "library_binding_mismatch")
    result = {"schema": 1, "enabled": True, "library": str(actual), "endpoint": _endpoint(data.get("endpoint"))}
    for field in ("bank_id", "namespace"):
        value = data.get(field)
        _need(isinstance(value, str) and IDENTIFIER.fullmatch(value), f"{field}_invalid")
        result[field] = value
    for field, default, low, high, integer in (
        ("timeout_seconds", 3, 0.1, 15, False),
        ("retain_timeout_seconds", 60, 1, 120, False),
        ("max_tokens", 512, 64, 4096, True),
        ("max_results", 20, 1, 100, True),
    ):
        value = data.get(field, default)
        _need(type(value) in (int, float) and math.isfinite(value) and low <= value <= high
              and (not integer or type(value) is int), f"{field}_invalid")
        result[field] = value
    if "api_key_env" in data:
        name = data["api_key_env"]
        _need(isinstance(name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", name), "api_key_env_invalid")
        secret = os.environ.get(name, "")
        _need(bool(secret.strip()) and "\r" not in secret and "\n" not in secret, "api_key_missing_or_invalid")
        result["api_key_env"] = name
    return result


def load_config(path: Path | None, library: Path) -> dict | None:
    """Read opt-in settings; never create settings or a library."""
    explicit = path is not None
    if explicit:
        selected = Path(path)
    else:
        try:
            selected = Path.home() / ".yunshu" / "hindsight.json"
        except (RuntimeError, OSError):
            # A restricted environment can lack a user home; no opt-in exists.
            return None
    if not selected.exists():
        _need(not explicit, "configuration_file_missing")
        return None
    return _config(_read(selected, "configuration_unreadable"), library)


def _bound(config, library=None):
    if config is None:
        return None
    return _config(config, library if library is not None else config.get("library"))


def _library_cards(library):
    state = _read(Path(library) / "library.json", "local_library_unreadable")
    _need(state.get("schema") == 1 and isinstance(state.get("cards"), dict), "local_library_invalid")
    return state["cards"]


def _exports(cards):
    _need(isinstance(cards, dict), "local_cards_invalid")
    result = {}
    for card_id, card in cards.items():
        _need(isinstance(card, dict), "local_card_invalid")
        if card.get("status") != "active" or card.get("type") not in {"workflow", "domain"}:
            continue
        expires = card.get("expires_at")
        if expires is not None:
            try:
                moment = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                _need(moment.tzinfo is not None, "local_expiry_invalid")
                if moment <= datetime.now(timezone.utc):
                    continue
            except (AttributeError, TypeError, ValueError):
                raise BridgeError("local_expiry_invalid") from None
        _need(isinstance(card_id, str) and IDENTIFIER.fullmatch(card_id) and card.get("id") == card_id, "local_card_id_invalid")
        for field in ("key", "instruction"):
            _need(isinstance(card.get(field), str) and card[field].strip(), "local_card_invalid")
        _need(isinstance(card.get("scope"), str) and (card["scope"] == "global"
              or re.fullmatch(r"(?:project|domain):[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", card["scope"])), "local_card_scope_invalid")
        for field in ("domains", "triggers", "exclude", "exceptions"):
            _need(isinstance(card.get(field), list) and all(isinstance(s, str) and s.strip() for s in card[field]), "local_card_invalid")
        _need(card["triggers"], "local_card_invalid")
        result[card_id] = {field: card.get(field) for field in EXPORT_FIELDS}
    return result


def _identity(config):
    library_hash = _hash(os.path.normcase(config["library"]))[:24]
    prefix = f"yunshu:{config['namespace']}:{library_hash}:"
    return prefix, ["yunshu", f"{config['namespace']}:{library_hash}"]


def _documents(config, cards):
    prefix, tags = _identity(config)
    docs = {}
    for card_id, exported in _exports(cards).items():
        content_hash = _hash(exported)
        document_id = f"{prefix}{card_id}:{content_hash}"
        docs[document_id] = {"content": _canonical(exported).decode("utf-8"), "document_id": document_id,
                             "metadata": {"card_id": card_id, "content_hash": content_hash},
                             "tags": tags, "update_mode": "replace"}
    return docs


def _request(config, method, route, payload=None, *, retain=False, allow_missing_document=False):
    """Direct transport: no proxy environment, redirect, or response-body errors."""
    parts = urlsplit(config["endpoint"])
    timeout = config["retain_timeout_seconds"] if retain else config["timeout_seconds"]
    deadline = time.monotonic() + timeout
    connection_type = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = connection_type(parts.hostname, parts.port, timeout=timeout)
    expired = threading.Event()
    live_socket = [None]

    def stop():
        expired.set()
        sock = live_socket[0]
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def remaining():
        left = deadline - time.monotonic()
        if left <= 0 or expired.is_set():
            raise BridgeError("timeout")
        if live_socket[0] is not None and live_socket[0].fileno() >= 0:
            live_socket[0].settimeout(left)
        return left

    def connect_with_deadline(address, timeout=None, source_address=None):
        # getaddrinfo has no portable timeout; bound waiting without leaving a
        # resolver thread able to open a connection after this request ends.
        resolved, finished = [], threading.Event()

        def resolve():
            try:
                resolved.append(socket.getaddrinfo(address[0], address[1], 0, socket.SOCK_STREAM))
            except OSError as exc:
                resolved.append(exc)
            finally:
                finished.set()

        resolver = threading.Thread(target=resolve, daemon=True)
        resolver.start()
        if not finished.wait(remaining()):
            raise BridgeError("timeout")
        remaining()
        if not resolved or isinstance(resolved[0], OSError):
            raise BridgeError("service_unavailable")
        for family, socktype, protocol, _, sockaddr in resolved[0]:
            sock = socket.socket(family, socktype, protocol)
            live_socket[0] = sock
            try:
                sock.settimeout(remaining())
                if source_address:
                    sock.bind(source_address)
                sock.connect(sockaddr)
                remaining()
                return sock
            except BridgeError:
                sock.close()
                raise
            except OSError:
                sock.close()
        remaining()
        raise BridgeError("service_unavailable")

    connection._create_connection = connect_with_deadline

    timer = threading.Timer(timeout, stop)
    timer.daemon = True
    body = _canonical(payload) if payload is not None else None
    _need(body is None or len(body) <= MAX_RESPONSE_BYTES, "request_too_large")
    headers = {"Accept": "application/json", "Connection": "close"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if "api_key_env" in config:
        secret = os.environ.get(config["api_key_env"], "")
        _need(secret.strip() and "\r" not in secret and "\n" not in secret, "api_key_missing_or_invalid")
        headers["Authorization"] = f"Bearer {secret}"
    try:
        timer.start()
        connection.connect()
        live_socket[0] = connection.sock
        remaining()
        connection.request(method, parts.path + route, body=body, headers=headers)
        remaining()
        response = connection.getresponse()
        remaining()
        if 300 <= response.status < 400:
            raise BridgeError("redirect_blocked")
        if response.status in {401, 403}:
            raise BridgeError("authentication_failed")
        if response.status == 429:
            raise BridgeError("rate_limited")
        # A DELETE of one of our exact document routes is idempotent. Hindsight
        # reports a document already removed by a previous attempt as this one
        # exact JSON detail. Other 404s must remain endpoint errors.
        owned_prefix = re.escape(_route(config) + "/documents/" + quote(_identity(config)[0], safe=""))
        missing_document = (allow_missing_document and method == "DELETE"
                            and re.fullmatch(owned_prefix + r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}%3A[0-9a-f]{64}", route) is not None)
        _need(200 <= response.status < 300 or (response.status == 404 and missing_document),
              "service_http_error" if response.status != 404 else "endpoint_not_found")
        length = response.getheader("Content-Length")
        if length is not None:
            try:
                _need(0 <= int(length) <= MAX_RESPONSE_BYTES, "response_too_large")
            except ValueError:
                raise BridgeError("response_invalid") from None
        pieces, count = [], 0
        while True:
            remaining()
            piece = response.read1(min(65536, MAX_RESPONSE_BYTES + 1 - count))
            if not piece:
                break
            pieces.append(piece)
            count += len(piece)
            _need(count <= MAX_RESPONSE_BYTES, "response_too_large")
        remaining()
        try:
            result = json.loads(b"".join(pieces).decode("utf-8"))
        except (UnicodeError, ValueError):
            raise BridgeError("response_invalid") from None
        _need(isinstance(result, dict), "response_invalid")
        if response.status == 404:
            _need(missing_document and result == {"detail": "Document not found"}, "endpoint_not_found")
            return {"success": True, "already_missing": True}
        return result
    except (TimeoutError, socket.timeout):
        raise BridgeError("timeout") from None
    except (OSError, http.client.HTTPException, UnicodeError):
        raise BridgeError("timeout" if expired.is_set() or time.monotonic() >= deadline else "service_unavailable") from None
    finally:
        timer.cancel()
        connection.close()


def _route(config):
    return f"/v1/default/banks/{quote(config['bank_id'], safe='')}"


def recall(config, cards: dict, query: str) -> dict:
    config = _bound(config)
    if config is None:
        return {"ids": [], "status": {"state": "fallback", "reason": "disabled"}}
    _need(isinstance(query, str) and query.strip(), "query_invalid")
    expected = _documents(config, cards)
    if not expected:
        return {"ids": [], "status": {"state": "ok"}}
    try:
        current = _documents(config, _library_cards(config["library"]))
        expected = {key: value for key, value in expected.items() if key in current}
        if not expected:
            return {"ids": [], "status": {"state": "fallback", "reason": "local_library_changed"}}
        response = _request(config, "POST", _route(config) + "/memories/recall", {
            "query": query, "types": ["world", "experience"], "budget": "low",
            "max_tokens": config["max_tokens"], "tags": _identity(config)[1], "tags_match": "all_strict",
        })
        _need(isinstance(response.get("results"), list), "response_invalid")
        current = _documents(config, _library_cards(config["library"]))
        ids = []
        for result in response["results"]:
            if not isinstance(result, dict) or not isinstance(result.get("document_id"), str):
                continue
            doc_id = result["document_id"]
            if doc_id not in expected or doc_id not in current:
                continue
            metadata = result.get("metadata")
            if not isinstance(metadata, dict) or any(metadata.get(k) != v for k, v in expected[doc_id]["metadata"].items()):
                continue
            tags = result.get("tags")
            if tags is not None and (not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags)
                                     or not set(_identity(config)[1]).issubset(tags)):
                continue
            card_id = metadata["card_id"]
            if card_id not in ids:
                ids.append(card_id)
            if len(ids) >= config["max_results"]:
                break
        return {"ids": ids, "status": {"state": "ok"}}
    except BridgeError as exc:
        return {"ids": [], "status": {"state": "fallback", "reason": str(exc)}}


def _binding(config):
    return {field: config[field] for field in ("endpoint", "bank_id", "namespace", "library")}


def _manifest_path(config):
    directory = Path(config["library"]) / ".hindsight"
    _need(not directory.is_symlink() and directory.resolve().parent == Path(config["library"]), "manifest_path_invalid")
    return directory / (_hash(_binding(config)) + ".json")


def _manifest(config, path):
    if not path.exists():
        return {"schema": 1, "binding": _binding(config), "documents": {}}
    _need(not path.is_symlink(), "manifest_path_invalid")
    data = _read(path, "manifest_unreadable")
    _need(data.get("schema") == 1 and data.get("binding") == _binding(config)
          and isinstance(data.get("documents"), dict), "manifest_binding_invalid")
    prefix = _identity(config)[0]
    for doc_id, metadata in data["documents"].items():
        _need(isinstance(metadata, dict) and set(metadata) == {"card_id", "content_hash"}
              and isinstance(metadata.get("card_id"), str)
              and IDENTIFIER.fullmatch(metadata["card_id"]) and isinstance(metadata.get("content_hash"), str)
              and re.fullmatch(r"[0-9a-f]{64}", metadata["content_hash"])
              and doc_id == f"{prefix}{metadata['card_id']}:{metadata['content_hash']}", "manifest_document_invalid")
    return data


@contextmanager
def _sync_lock(path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise BridgeError("sync_locked") from None
    except OSError:
        raise BridgeError("manifest_write_failed") from None
    try:
        os.close(fd)
        yield
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def _save_manifest(path, data):
    temporary = None
    try:
        _need(not path.is_symlink(), "manifest_path_invalid")
        fd, temporary = tempfile.mkstemp(prefix=".pending-", suffix=".json", dir=path.parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(_canonical(data) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError:
        raise BridgeError("manifest_write_failed") from None
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _plan(documents, manifest):
    known = manifest["documents"]
    def entry(doc_id, metadata):
        return {"document_id": doc_id, **metadata}
    return {"upsert": [entry(key, documents[key]["metadata"]) for key in sorted(documents.keys() - known.keys())],
            "remove": [entry(key, known[key]) for key in sorted(known.keys() - documents.keys())],
            "unchanged": len(documents.keys() & known.keys())}


def sync(config, cards: dict, library: Path, apply=False) -> dict:
    config = _bound(config, library)
    empty = {"applied": False, "plan": {"upsert": [], "remove": [], "unchanged": 0},
             "completed": {"upsert": [], "remove": []}, "status": {"state": "fallback", "reason": "disabled"}}
    if config is None:
        return empty
    desired = _documents(config, cards)
    path = _manifest_path(config)
    result = {**empty, "plan": _plan(desired, _manifest(config, path)), "status": {"state": "ok"}}
    if not apply:
        return result
    with _sync_lock(path.with_suffix(".lock")):
        manifest = _manifest(config, path)
        result["applied"] = True
        result["plan"] = _plan(desired, manifest)
        try:
            for action in ("upsert", "remove"):
                for entry in result["plan"][action]:
                    _need(_documents(config, _library_cards(config["library"])) == desired, "local_library_changed")
                    doc_id = entry["document_id"]
                    if action == "upsert":
                        response = _request(config, "POST", _route(config) + "/memories",
                                            {"items": [desired[doc_id]], "async": False}, retain=True)
                        _need(response.get("success") is True and response.get("async") is False, "retain_not_confirmed")
                        if "bank_id" in response:
                            _need(response["bank_id"] == config["bank_id"], "retain_not_confirmed")
                        if "items_count" in response:
                            _need(type(response["items_count"]) is int and response["items_count"] == 1, "retain_not_confirmed")
                        manifest["documents"][doc_id] = desired[doc_id]["metadata"]
                    else:
                        response = _request(config, "DELETE", _route(config) + "/documents/" + quote(doc_id, safe=""),
                                            allow_missing_document=True)
                        _need(response.get("success") is True, "delete_not_confirmed")
                        del manifest["documents"][doc_id]
                    result["completed"][action].append(doc_id)
                    _save_manifest(path, manifest)
                    _need(_documents(config, _library_cards(config["library"])) == desired, "local_library_changed")
            _need(_documents(config, _library_cards(config["library"])) == desired, "local_library_changed")
        except BridgeError as exc:
            result["status"] = {"state": "fallback", "reason": str(exc)}
    return result


def doctor(config) -> dict:
    config = _bound(config)
    result = {"status": {"state": "fallback", "reason": "disabled"},
              "health_reachable": False, "llm_checked": False, "embedding_checked": False}
    if config is None:
        return result
    try:
        response = _request(config, "GET", "/health")
        _need(response.get("status") in ("ok", "healthy", "ready") or response.get("healthy") is True, "health_not_ready")
        result.update(status={"state": "ok"}, health_reachable=True)
    except BridgeError as exc:
        result["status"] = {"state": "fallback", "reason": str(exc)}
    return result
