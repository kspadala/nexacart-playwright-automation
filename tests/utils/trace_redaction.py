import json
import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl
from zipfile import ZIP_DEFLATED, ZipFile

REDACTED = "[REDACTED]"
SENSITIVE = re.compile(r"password|passwd|passphrase|secret|token|credential|authorization|cookie", re.I)
BODY_KEYS = {"body", "payload", "postdata"}


def _is_sensitive_input(attributes):
    if str(attributes.get("type", "")).lower() == "password":
        return True
    return any(SENSITIVE.search(str(attributes.get(key, "")))
               for key in ("name", "id", "autocomplete"))


def _input_attributes(node):
    if isinstance(node, list) and len(node) > 1 and node[0] in {"INPUT", "TEXTAREA"}:
        attributes = node[1]
        if isinstance(attributes, dict) and _is_sensitive_input(attributes):
            return attributes
    return None


def _decode_body(value):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        pairs = parse_qsl(value, keep_blank_values=True)
        if pairs:
            return {key: item for key, item in pairs}
    return value


def _collect_secrets(value, secrets):
    attributes = _input_attributes(value)
    if attributes:
        for key in ("value", "__playwright_value__"):
            item = attributes.get(key)
            if isinstance(item, str) and item:
                secrets.add(item)
    if isinstance(value, dict):
        params = value.get("params")
        if (value.get("method") in {"fill", "type", "insert_text"}
                and isinstance(params, dict)
                and SENSITIVE.search(str(params.get("selector", "")))):
            item = params.get("value")
            if isinstance(item, str) and item:
                secrets.add(item)
        for key, item in value.items():
            if SENSITIVE.search(key) and isinstance(item, str) and item:
                secrets.add(item)
            elif key.lower() in BODY_KEYS and isinstance(item, str):
                _collect_secrets(_decode_body(item), secrets)
            else:
                _collect_secrets(item, secrets)
    elif isinstance(value, list):
        for item in value:
            _collect_secrets(item, secrets)


def _redact(value, secrets):
    attributes = _input_attributes(value)
    if attributes:
        for key in ("value", "__playwright_value__"):
            if key in attributes:
                attributes[key] = REDACTED
    if isinstance(value, dict):
        method, params = value.get("method"), value.get("params")
        redact_fill = (
            method in {"fill", "type", "insert_text"}
            and isinstance(params, dict)
            and SENSITIVE.search(str(params.get("selector", "")))
        )
        for key, item in list(value.items()):
            if SENSITIVE.search(key):
                value[key] = REDACTED
            elif key == "params" and redact_fill:
                params["value"] = REDACTED
                _redact(params, secrets)
            elif key.lower() in BODY_KEYS and isinstance(item, str):
                decoded = _decode_body(item)
                cleaned = _redact(decoded, secrets)
                value[key] = json.dumps(cleaned, separators=(",", ":")) if isinstance(cleaned, (dict, list)) else cleaned
            else:
                value[key] = _redact(item, secrets)
        return value
    if isinstance(value, list):
        return [_redact(item, secrets) for item in value]
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, REDACTED)
        return value
    return value


def _scrub_member(name, content, secrets):
    text = content.decode("utf-8", errors="ignore")
    if name.endswith(".trace"):
        records = []
        for line in text.splitlines():
            try:
                records.append(json.dumps(_redact(json.loads(line), secrets), separators=(",", ":")))
            except json.JSONDecodeError:
                records.append(_redact(line, secrets))
        return ("\n".join(records) + "\n").encode()
    if name.endswith(".json"):
        try:
            return json.dumps(_redact(json.loads(text), secrets), separators=(",", ":")).encode()
        except json.JSONDecodeError:
            pass
    return _redact(text, secrets).encode()


def sanitize_trace_archive(path):
    trace_path = Path(path)
    with ZipFile(trace_path) as source:
        entries = [(item, source.read(item.filename)) for item in source.infolist()]

    secrets = set()
    for item, content in entries:
        text = content.decode("utf-8", errors="ignore")
        if item.filename.endswith(".trace"):
            for line in text.splitlines():
                try:
                    _collect_secrets(json.loads(line), secrets)
                except json.JSONDecodeError:
                    continue
        elif item.filename.endswith(".json"):
            try:
                _collect_secrets(json.loads(text), secrets)
            except json.JSONDecodeError:
                continue

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=trace_path.parent, suffix=".zip", delete=False) as tmp:
            temporary_path = Path(tmp.name)
        with ZipFile(temporary_path, "w", ZIP_DEFLATED) as destination:
            for item, content in entries:
                destination.writestr(item, _scrub_member(item.filename, content, secrets))
        temporary_path.replace(trace_path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
