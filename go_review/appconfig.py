"""Shared, safe configuration loader.

Secrets (e.g. the ikatago username/password) must NOT live in a tracked file.
The real settings live in `config.json` (git-ignored, machine-local).  A clone
without one falls back to `config.example.json`, and any `${ENV_VAR}` in string
values is expanded from the environment — so credentials can be supplied via
IKATAGO_USERNAME / IKATAGO_PASSWORD instead of being written to disk.
"""

import os
import json
import shlex
import tempfile
from contextlib import contextmanager
from threading import Lock

# The web app reloads this module while handling analysis jobs.
if "_write_lock" not in globals():
    _write_lock = Lock()

HERE = os.path.dirname(os.path.abspath(__file__))
REAL_PATH = os.path.join(HERE, "config.json")
EXAMPLE_PATH = os.path.join(HERE, "config.example.json")


def config_path():
    """Prefer the local config.json; fall back to the committed example."""
    return REAL_PATH if os.path.exists(REAL_PATH) else EXAMPLE_PATH


def _expand(v):
    """Expand ${ENV} and ~ in strings, recursively through lists/dicts."""
    if isinstance(v, str):
        return os.path.expanduser(os.path.expandvars(v))
    if isinstance(v, list):
        return [_expand(x) for x in v]
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    return v


def _read(path=None):
    with open(path or config_path(), encoding="utf-8") as f:
        return json.load(f)


@contextmanager
def edit_config():
    """Serialize read/modify/write across web requests. Keep placeholders raw."""
    with _write_lock:
        raw = _read()
        yield raw
        tmp = tempfile.NamedTemporaryFile("w", dir=os.path.dirname(REAL_PATH),
                                          encoding="utf-8", delete=False)
        try:
            with tmp:
                json.dump(raw, tmp, ensure_ascii=False, indent=2)
            os.replace(tmp.name, REAL_PATH)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)


def load_config(path=None):
    return _resolve(_read(path))


def _resolve(raw):
    cfg = _expand(raw)
    cfg.pop("ikatago_credentials", None)
    credentials = raw.get("ikatago_credentials", {})
    command = raw.get("ikatago_command") or ""
    if credentials or "${IKATAGO_" in command:
        # Quote each resolved argument once, including literal spaces, quotes
        # and dollar signs in passwords entered through the settings form.
        values = {"${IKATAGO_" + key.upper() + "}": value
                  for key, value in credentials.items()}
        cfg["ikatago_command"] = shlex.join(
            values[arg] if arg in values else _expand(arg) for arg in shlex.split(command))
    return cfg


def _option(args, name):
    flag = "--" + name
    for index, arg in enumerate(args):
        if arg.startswith(flag + "="):
            return index, index + 1, arg.split("=", 1)[1]
        if arg == flag and index + 1 < len(args):
            return index, index + 2, args[index + 1]
    return len(args), len(args), ""


def ikatago_account(cfg):
    """Only expose the login name and password presence to the settings page."""
    try:
        args = shlex.split(cfg.get("ikatago_command") or "")
    except ValueError:
        return "", False
    username = _option(args, "username")[2]
    password = _option(args, "password")[2]
    return ("" if username == "${IKATAGO_USERNAME}" else username,
            bool(password and password != "${IKATAGO_PASSWORD}"))


def save_ikatago(username, password):
    if not all(isinstance(v, str) and not any(c in v for c in "\0\r\n")
               for v in (username, password)) or not username.strip():
        raise ValueError("Invalid account")
    with edit_config() as raw:
        args = shlex.split(raw["ikatago_command"])
        if not args:
            raise ValueError("Missing command")
        existing, has_password = ikatago_account(_resolve(raw))
        if not password and not has_password:
            raise ValueError("Missing password")
        for key, value in (("username", username.strip()), ("password", password)):
            if not value or (key == "username" and value == existing):
                continue
            start, end, _ = _option(args, key)
            args[start:end] = ["--" + key, "${IKATAGO_" + key.upper() + "}"]
            raw.setdefault("ikatago_credentials", {})[key] = value
        raw["ikatago_command"] = shlex.join(args)
