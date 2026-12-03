"""Adopt a verified identity and prepare its private lyra-link CLI state."""
import json
import os
from pathlib import Path

from . import config
from .connector import Client, LyraError, store


CLI = Path(__file__).resolve().parents[3] / "lyra-link" / "scripts" / "lyra_link.py"


def cli_root(handle):
    return store.state_root() / "roots" / store.memory_handle(handle)


def private_json(path, value):
    store.atomic_write_bytes(path, json.dumps(value).encode(), private_acl=True)


def capabilities(cfg, saved):
    return {key: cfg.get(key, saved.get(key, True)) for key in ("images", "files")}


def prepare_cli(cfg, token, principal, ca_bundle, caps):
    handle = cfg["handle"]
    root = cli_root(handle)
    for directory in (root.parent, root, root / handle):
        if directory.resolve() != directory:
            raise ValueError("redirected CLI state directory")
        directory.mkdir(mode=0o700, exist_ok=True)
        config.check_private(directory, directory=True)
    marker = root / store.LEGATUS_MARKER
    if not marker.exists():
        private_json(marker, {"handle": handle})
    config.check_private(marker)
    private_json(root / handle / "config.json", {"server_url": cfg["server"], "ca_bundle": ca_bundle,
                                                "supports_images": caps["images"], "supports_files": caps["files"]})
    private_json(root / handle / "credentials.json", {"token": token, "principal": principal})


def adopt(cfg, source, ca_bundle=None):
    handle = cfg["handle"]
    dest = store.creds_path(handle)
    if os.path.lexists(dest):
        raise ValueError("this handle already has credentials")
    source = config.local_path(source)
    if not (source / "credentials.json").is_file():
        source = config.local_path(source / handle)
    if source.is_relative_to(store.state_root().resolve()):
        raise ValueError("expected a separate lyra-link source directory")
    config.check_private(source, directory=True)
    credentials = source / "credentials.json"
    settings = source / "config.json"
    config.check_private(credentials)
    old = store.read_json(credentials) or {}
    if os.path.lexists(settings):
        config.check_private(settings)
        link = store.read_json(settings) or {}
    else:
        link = old
    if not isinstance(old, dict) or not isinstance(link, dict):
        raise ValueError("invalid source configuration")
    if not isinstance(link.get("server_url"), str) or link["server_url"].rstrip("/") != cfg["server"]:
        raise ValueError("source and host must use the same Lyra server")
    token = old.get("token")
    if not isinstance(token, str) or not token or not token.isprintable() or not token.isascii() or " " in token:
        raise ValueError("invalid source credential")
    ca = ca_bundle or link.get("ca_bundle") or cfg["ca_bundle"]
    try:
        principal = Client(cfg["server"], token, ca).me()["principal"]
    except LyraError as exc:
        raise ValueError(f"Lyra identity verification failed (HTTP {exc.status})") from None
    if principal.get("handle") != handle:
        raise ValueError("authenticated handle differs from requested handle")
    pid = principal.get("id")
    if type(pid) is not int or pid <= 0:
        raise ValueError("invalid authenticated principal ID")
    saved = {key: link.get("supports_" + key, link.get(key, True)) for key in ("images", "files")}
    if any(type(value) is not bool for value in saved.values()):
        raise ValueError("invalid source capabilities")
    prepare_cli(cfg, token, principal, ca, capabilities(cfg, saved))
    # Publishing the host credential last makes an interrupted import retryable.
    private_json(dest, {"server": cfg["server"], "token": token, "principal_id": pid, "ca_bundle": ca,
                        "capabilities": saved})
    return pid
