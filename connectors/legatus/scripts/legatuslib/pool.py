"""Per-handle account admission and native quota reporting on serialized check-ins."""
import json
import re
import time
from http.client import HTTPException

from .config import check_private
from .connector import LyraError, account, store
from .identity import private_json, secret_field
from .quota import MAX_AGE, local_identity


def binding(path):
    try:
        check_private(path)
        with path.open(encoding="utf-8") as source:
            state = json.load(source)
    except FileNotFoundError:
        return {}
    except (ValueError, OSError):
        return {"phase": "invalid"}
    if (not isinstance(state, dict) or state.get("phase") not in ("pending", "verified", "moved", "rejected")
            or type(state.get("pool")) is not int or state["pool"] <= 0 or not isinstance(state.get("key"), str)
            or not re.fullmatch(r"[0-9a-f]{32}", state["key"])):
        return {"phase": "invalid"}
    if state["phase"] == "moved" and ("moved_to" not in state or
            state["moved_to"] is not None and type(state["moved_to"]) is not int):
        return {"phase": "invalid"}
    return state


def current_pool(client, handle):
    try:
        principal = client.me()["principal"]
        if principal["handle"] == handle and "pool_id" in principal:
            value = principal["pool_id"]
            if value is None or type(value) is int and value > 0:
                return True, value
    except (LyraError, OSError, HTTPException, ValueError, KeyError, TypeError):
        pass
    return False, None


class PoolReporting:
    def __init__(self, cfg, directory, creds, cache):
        self.cfg, self.cache = cfg, cache
        self.handle = cfg["handle"]
        self.creds = directory / "credentials.json"
        self.secret = secret_field(creds).get("account_secret")
        self.path = directory / "account-binding.json"
        self.state = binding(self.path)
        self.check_membership = True
        self.view = {}

    def record(self, **changes):
        state = {**self.state, **changes}
        private_json(self.path, state)
        self.state = state

    def remember_secret(self, response):
        issued = secret_field(response)
        if issued and issued["account_secret"] != self.secret:
            current = store.read_json(self.creds)
            if not current or current.get("server") != self.cfg["server"]:
                raise ValueError("session credentials unavailable")
            private_json(self.creds, {**current, **issued})
            self.secret = issued["account_secret"]

    def compare_pool(self, client):
        known, pool = current_pool(client, self.handle)
        if known and pool != self.state["pool"]:
            self.record(phase="moved", moved_to=pool)
        return known

    def prepare_account(self, client, account_id):
        state = self.state
        phase = state.get("phase")
        if phase in ("moved", "invalid", "rejected"):
            return phase, None
        if phase == "pending":
            if not self.compare_pool(client):
                return "waiting for pool verification", None
            if self.state["phase"] == "moved":
                return "moved", None
        if not self.cfg.get("account_report"):
            return "disabled", None
        if not account_id:
            return "identity unavailable", None
        if not self.secret:
            return "waiting for account secret", None
        provider = self.cfg["lyra_provider"]
        key = account.compute_key(self.secret, provider, account_id)
        if phase and state["key"] != key:
            return "identity changed", None
        if not phase:
            known, pool = current_pool(client, self.handle)
            if not known or pool is None:
                return "waiting for assigned pool", None
            # Write the baseline before the network call, including across an ambiguous POST.
            self.record(phase="pending", pool=pool, key=key)
        elif phase == "verified" and self.check_membership:
            if not self.compare_pool(client):
                return "waiting for pool verification", None
            if self.state["phase"] == "moved":
                return "moved", None
        self.check_membership = False
        return self.state["phase"], {"provider": provider, "key": key}

    def exchange(self, client, payload):
        uses_profile = self.cfg.get("account_report") or self.cfg.get("quota_cmd")
        account_id = local_identity(self.cfg) if uses_profile else None
        reason, report = self.prepare_account(client, account_id)
        # A preflight /me can take time. Do not bind its old identity to a new profile.
        latest_id = local_identity(self.cfg) if uses_profile else None
        if latest_id != account_id:
            reason, report = "identity changed", None
        sample, poll_state = self.cache.latest(self.cfg, latest_id)
        if report:
            payload["account"] = report
        if self.state.get("phase") in ("pending", "moved"):
            payload["verify_account_pool"] = True
        if sample:
            payload["usage"] = {"metrics": sample.metrics}
            payload["native_sample_at"] = sample.timestamp
            payload["native_sample_age_seconds"] = max(0, self.cache.clock() - sample.measured)
        answer = client.checkin(payload)
        if report and answer.get("account") == "rejected":
            self.record(phase="rejected")
            reason = "rejected"
        elif report and self.state["phase"] == "pending":
            if self.compare_pool(client):
                if self.state["phase"] == "pending":
                    self.record(phase="verified")
                reason = self.state["phase"]
            else:
                reason = "waiting for pool verification"
        self.remember_secret(answer)
        accepted = bool(sample and answer.get("accepted_usage") is True)
        pool_id = answer.get("usage_pool_id") if accepted else None
        view = dict(account=reason, quota=poll_state)
        if self.state.get("phase") == "verified" and report and reason == "verified":
            view["verified_key_prefix"] = self.state["key"][:8]
        if sample:
            view.update(sample_at=sample.timestamp, accepted_usage=accepted)
            if type(pool_id) is int:
                view["usage_pool_id"] = pool_id
        if self.state.get("phase") == "moved":
            old = self.state["pool"]
            recovery = answer.get("quota_recovery") or {}
            view.update(old_pool=old, moved_to=self.state["moved_to"],
                        coverage_gap=not (recovery.get("pool_id") == old and recovery.get("covered") is True))
            if not view["coverage_gap"]:
                view["coverage_expires_at"] = self.cache.wall() + recovery.get("fresh_seconds_left", 0)
        self.view = view
        return answer


def diagnostic(view, now=None):
    if not view:
        return "awaiting native check-in"
    now = time.time() if now is None else now
    reason = view["account"]
    parts = ["account " + reason]
    if reason == "verified":
        parts.append("key prefix " + view["verified_key_prefix"])
    elif reason == "identity unavailable":
        parts.append("no readable account email in profile files (it may be in the OS keyring)")
    elif reason == "moved":
        parts.append(f"handle moved from pool {view['old_pool']} to {view['moved_to']}, owner must restore or merge pools")
        if view.get("coverage_gap") or now >= view.get("coverage_expires_at", 0):
            parts.append("old pool lacks a confirmed fresh reporter sample, restore sidecar pending confirmation")
        else:
            parts.append("old pool has a fresh accepted reporter sample")
    parts.append("quota " + view["quota"])
    if "sample_at" in view:
        age = int(now - view["sample_at"])
        fresh = 0 <= age < MAX_AGE
        parts.append(f"sample age {age}s ({'fresh' if fresh else 'expired'})")
        if view.get("accepted_usage"):
            parts.append(f"accepted for pool {view['usage_pool_id']}" if "usage_pool_id" in view else "accepted, pool unconfirmed")
        else:
            parts.append("not accepted as reporter")
    return ", ".join(parts)
