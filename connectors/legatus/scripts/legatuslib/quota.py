"""Host-local quota samples. Provider output and profile identities are never logged."""
from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import subprocess
import threading
import time

from .config import provider_environment

MAX_AGE = 600
BUCKETS = {
    "gemini-weekly": ("Gemini Weekly", "Gemini"),
    "gemini-5h": ("Gemini 5-hour", "Gemini"),
    "3p-weekly": ("Claude/GPT Weekly", "Claude/GPT"),
    "3p-5h": ("Claude/GPT 5-hour", "Claude/GPT"),
}


def profile_directory(cfg):
    """Return the directory selected by the provider's flags and configured environment."""
    profile = cfg.get("profile_dir")
    name = cfg.get("profile_env")
    if not name:
        return profile if cfg.get("profile_arg") else None
    # An explicit session environment value wins over the profile default in §18.
    configured = cfg.get("env", {})
    if os.name == "nt":
        configured = {k.upper(): v for k, v in configured.items()}
        name = name.upper()
    if name not in configured:
        return profile
    value = configured[name]
    if not value:
        return None
    selected = (Path(cfg["workspace"]) / value).resolve()
    if profile and cfg.get("profile_arg") and selected != profile:
        return None  # Provider-specific precedence. Keep this handle's sample isolated.
    return selected


def local_identity(cfg):
    profile = profile_directory(cfg)
    if not profile or cfg["lyra_provider"] != "google":
        return None
    for path, field in ((profile / "antigravity-cli" / "antigravity-oauth-token", "id_token_email"),
                        (profile / "google_accounts.json", "active")):
        try:
            with path.open(encoding="utf-8") as source:
                value = json.load(source).get(field)
            if isinstance(value, str) and value.strip():
                normalized = value.strip().lower()
                normalized.encode("utf-8")
                return normalized
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
    return None


def parse_metrics(raw):
    groups = json.loads(raw)["command"]["data"]["groups"]
    metrics = []
    for group in groups:
        for bucket in group["buckets"]:
            fraction = bucket.get("remaining_fraction")
            if type(fraction) not in (int, float) or not 0 <= fraction <= 1:
                continue
            name, category = BUCKETS.get(bucket.get("id"), (bucket.get("name"), group.get("name")))
            if not isinstance(name, str) or not name.strip():
                continue
            left = round(fraction * 100, 1)
            metric = dict(name=name.strip()[:40], remaining_pct=left, used_pct=round(100 - left, 1))
            if isinstance(category, str) and category.strip():
                metric["group"] = category.strip()[:32]
            reset = bucket.get("reset_time")
            if isinstance(reset, str) and reset.strip() and not reset.strip().startswith("1970-01-01"):
                metric["resets_at"] = reset.strip()[:64]
            metrics.append(metric)
            if len(metrics) == 12:
                return metrics
    if not metrics:
        raise ValueError("no metrics")
    return metrics


def command(cfg):
    argv = list(cfg["quota_cmd"])
    profile = cfg.get("profile_dir")
    if profile and cfg.get("profile_arg"):
        argv.extend((cfg["profile_arg"], str(profile)))
    return argv, provider_environment(cfg)


@dataclass
class Sample:
    metrics: list
    measured: float
    timestamp: float


@dataclass
class Entry:
    next_poll: float = 0
    worker: threading.Thread | None = None
    sample: Sample | None = None
    error: str = ""


class QuotaCache:
    def __init__(self, *, runner=None, clock=time.monotonic, wall=time.time):
        self.runner, self.clock, self.wall = runner or self.poll, clock, wall
        self.lock = threading.Lock()
        self.entries = {}
        self.profiles = {}
        self.children = set()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            for child in self.children:
                child.kill()

    def poll(self, cfg):
        argv, env = command(cfg)
        with subprocess.Popen(argv, cwd=cfg["workspace"], env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
            with self.lock:
                if self.closed:
                    child.kill()
                    raise OSError("quota stopped")
                self.children.add(child)
            try:
                raw, _ = child.communicate(timeout=30)
                if child.returncode:
                    raise subprocess.CalledProcessError(child.returncode, "quota")
                return parse_metrics(raw)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
            finally:
                with self.lock:
                    self.children.discard(child)

    def latest(self, cfg, account_id):
        """Starts a due worker and immediately returns the last eligible measurement."""
        if not cfg.get("quota_cmd"):
            return None, "disabled"
        profile = (cfg["lyra_provider"], profile_directory(cfg) or cfg["handle"])
        key = ("account", cfg["lyra_provider"], account_id) if account_id else ("profile", *profile)
        with self.lock:
            if self.closed:
                return None, "stopped"
            now = self.clock()
            entry = self.entries.setdefault(key, Entry())
            previous = self.profiles.get(profile)
            if previous is None or previous[0] != key:
                # After a switch, require a new sample even if this identity already has a cache entry.
                self.profiles[profile] = (key, entry.sample if previous else None)
            generation = self.profiles[profile]
            if entry.worker is None and now >= entry.next_poll:
                entry.next_poll = now + cfg.get("quota_interval_seconds", 180)
                entry.worker = threading.Thread(target=self._run, args=(cfg, account_id, profile, generation, entry),
                                                name="legatus-quota", daemon=False)
                entry.worker.start()
            sample = entry.sample
            if sample and (now - sample.measured >= MAX_AGE or sample is generation[1]):
                sample = None
            return sample, entry.error or ("ready" if sample else "waiting")

    def _run(self, cfg, account_id, profile, generation, entry):
        sample = None
        error = ""
        try:
            if local_identity(cfg) != account_id:
                error = "identity changed"
            else:
                metrics = self.runner(cfg)
                sample = Sample(metrics, self.clock(), self.wall())
        except subprocess.TimeoutExpired:
            error = "timeout"
        except subprocess.CalledProcessError:
            error = "nonzero exit"
        except OSError:
            error = "unavailable"
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            error = "invalid quota output"
        finally:
            if local_identity(cfg) != account_id:
                error = "identity changed"
            with self.lock:
                if self.profiles.get(profile) is not generation:
                    error = "identity changed"
                if error == "identity changed":
                    entry.sample = None
                elif sample:
                    entry.sample = sample
                entry.error, entry.worker = error, None
            if error and not self.closed:
                logging.getLogger(__name__).warning("Quota poll for %s: %s", cfg["handle"], error)
