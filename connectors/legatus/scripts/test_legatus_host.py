import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parents[2] / "server" / "tests"))
import test_server as fixture
from legatuslib import config, host
from legatuslib.connector import store


class Isolated:
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = self.root / "state"
        self.cfg = self.root / "host.json"
        self.workspace = self.root / "work"
        self.workspace.mkdir()
        self.script = self.root / "script.json"
        self.trace = self.root / "trace.jsonl"
        self.fake([{"update": {"sessionUpdate": "tool_call", "toolCallId": "one", "kind": "read",
                               "title": "RAW_TITLE", "rawOutput": "RAW_CONTENT",
                               "locations": [{"path": "sample.txt"}]}},
                   {"update": {"sessionUpdate": "agent_message_chunk",
                               "content": {"type": "text", "text": "hello world"}}}])
        env = patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root),
            "LYRA_LEGATUS_STATE_DIR": str(self.state), "LYRA_LINK_STATE_DIR": str(self.state),
            "LYRA_LEGATUS_CONFIG": str(self.cfg)})
        env.start()
        self.addCleanup(env.stop)
        self.definition = {"server": getattr(self, "base", "http://127.0.0.1"), "providers": {"agy": {
            "command": [sys.executable, "-B", str(SCRIPTS / "fake_acp_agent.py"), "--script", str(self.script), "--trace", str(self.trace)],
            "profile_dir": str(self.root / "unused-profile")}}, "workspaces": [str(self.workspace)],
            "sessions": [{"handle": "agy-test", "provider": "agy", "workspace": str(self.workspace)}]}
        self.save_config()

    def fake(self, steps, **options):
        self.script.write_text(json.dumps(dict(steps=steps, **options)), encoding="utf-8")

    def save_config(self):
        store.atomic_write_bytes(self.cfg, json.dumps(self.definition).encode(), private_acl=True)

    def cli(self, *args, stdin=None, check=True):
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "legatus.py"), *args], input=stdin,
                                text=True, capture_output=True, timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result


class UnitTests(Isolated, unittest.TestCase):
    def test_config_boundaries(self):
        _, cfg = config.load()
        self.assertEqual(cfg["agy-test"]["profile_dir"], self.root / "unused-profile")
        self.assertFalse((self.root / "unused-profile").exists())
        self.definition["sessions"][0]["workspace"] = str(self.root)
        self.save_config()
        with self.assertRaisesRegex(ValueError, "outside"):
            config.load()
        if os.name != "nt":
            self.cfg.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "host.json"):
                config.load()

    @unittest.skipIf(os.name == "nt", "POSIX ownership and Unix socket modes")
    def test_unsafe_credential_and_socket_modes(self):
        config.load()
        credentials = store.creds_path("agy-test")
        credentials.write_text("{}", encoding="utf-8")
        credentials.chmod(0o640)
        result = self.cli("run", "--once", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(credentials), result.stderr)
        path = self.state / "control.sock"
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(path))
            path.chmod(0o660)
            with self.assertRaisesRegex(ValueError, "control.sock"):
                host.request(self.state, "stop")


class Loopback(Isolated, fixture.ServerCase):
    def setUp(self):
        super().setUp()
        self.h = "test-" + self._testMethodName.split("_")[1]
        self.definition["sessions"][0]["handle"] = self.h
        self.save_config()
        self.owner_client = self.owner()
        status, invite = self.owner_client.call("POST", "/api/v1/admin/invites", {"handle": self.h})
        self.assertEqual(status, 200, invite)
        self.cli("join", self.h, "--invite", "-", stdin=invite["code"]+"\n")
        creds = store.read_json(store.creds_path(self.h))
        if os.name != "nt":
            self.assertEqual(store.creds_path(self.h).stat().st_mode & 0o777, 0o600)
        self.agent_client = fixture.Client(self.base, origin=None)
        self.agent_client.token = creds["token"]
        _, me = self.agent_client.call("GET", "/api/v1/me")
        self.pid = me["principal"]["id"]

    def send(self, body):
        st, data = self.owner_client.call("POST", "/api/v1/messages", {"to": self.pid, "body": body})
        self.assertEqual(st, 200, data)
        return data["message"]

    def answers(self, msg):
        _, page = self.owner_client.call("GET", f"/api/v1/conversations/{msg['conversation_id']}/messages")
        return [m["body"] for m in page["messages"] if (m.get("reply_to") or {}).get("id") == msg["id"]]

    def wait_for(self, predicate, timeout=15):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            value = predicate()
            if value:
                return value
            time.sleep(0.05)
        self.fail("timed out awaiting loopback state")

    def test_recovery_interrupted_handoff(self):
        msg = self.send("ambiguous delivery")
        got = self.claim(self.agent_client, wait=0)
        store.ledger_set(self.h, msg["id"], state="handing", lease_id=got["lease_id"])
        self.cli("run", "--once")
        self.cli("run", "--once")
        self.assertEqual(self.answers(msg), ["The host restarted before the turn could finish."])
        self.assertEqual(store.ledger_get(self.h, msg["id"])["state"], "acked")

    def test_roundtrip_once_and_recovery(self):
        msg = self.send("one")
        payloads = []
        original = fixture.web.Ctx.body
        def capture(ctx, *args):
            data = original(ctx, *args)
            payloads.append(data)
            return data
        with patch.object(fixture.web.Ctx, "body", capture):
            self.cli("run", "--once")
        self.assertEqual(self.answers(msg), ["hello world"])
        self.assertEqual(self.app.message_view(msg["id"])["state"], "delivered")
        progress = [p for p in payloads if p.get("phase") == "working"]
        self.assertTrue(any(p.get("bullets") for p in progress))
        self.assertNotIn("RAW_", json.dumps(payloads))
        self.assertNotIn(str(self.workspace), json.dumps(payloads))
        self.assertEqual(store.ledger_get(self.h, msg["id"])["state"], "acked")
        # A lost HTTP response after a successful reply must not duplicate it.
        store.ledger_set(self.h, msg["id"], state="reply_pending", reply="hello world")
        self.cli("run", "--once")
        self.assertEqual(self.answers(msg), ["hello world"])
        self.assertEqual(store.read_json(self.state/self.h/"status.json")["stop_reason"], "end_turn")
        self.assertIn("stopped", self.cli("status").stdout)

    def test_empty_once_after_agent_error(self):
        self.fake([{"crash": True}])
        first = self.send("crash")
        self.assertNotEqual(self.cli("run", "--once", check=False).returncode, 0)
        self.assertEqual(self.answers(first), ["The agent could not complete this turn."])
        self.cli("run", "--once")
        status = store.read_json(self.state / self.h / "status.json")
        self.assertEqual(status["last_error"], "agent_exited")

    def start_host(self):
        proc = subprocess.Popen([sys.executable, "-B", str(SCRIPTS/"legatus.py"), "run"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        def cleanup():
            try:
                if proc.poll() is None:
                    host.request(self.state, "stop")
                    proc.wait(timeout=22)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            finally:
                proc.stderr.close()
        self.addCleanup(cleanup)
        return proc

    def test_interrupt_switch_and_stop(self):
        self.fake([{"permission": {
            "toolCall": {"toolCallId": "edit-1", "kind": "edit"},
            "options": [{"kind": "allow_once", "optionId": "yes"}, {"kind": "reject_once", "optionId": "no"}]}},
            {"wait_cancel": True}], session={"models": {"currentModelId": "small", "availableModels": [
                {"modelId": "small", "name": "Small"}, {"modelId": "large", "name": "Large"}]}})
        slow = self.send("slow")
        proc = self.start_host()
        self.wait_for(lambda: (self.app.message_view(slow["id"]).get("progress") or {}).get("phase") == "working")
        st, result = self.owner_client.call("PUT", f"/api/v1/admin/principals/{self.pid}/model-config", {"model":"large"})
        self.assertEqual(st, 200, result)
        status = self.state / self.h / "status.json"
        self.assertEqual(store.read_json(status)["model"], "small")
        self.cli("interrupt", self.h)
        self.wait_for(lambda: self.answers(slow))
        self.assertEqual(self.answers(slow), ["Stopped on request."])
        self.wait_for(lambda: (store.read_json(status) or {}).get("model") == "large")
        fresh = self.send("fresh")
        self.wait_for(lambda: (self.app.message_view(fresh["id"]).get("progress") or {}).get("phase") == "working")
        self.cli("stop")
        self.assertEqual(proc.wait(timeout=22), 0)
        self.assertEqual(self.answers(fresh), ["Stopped on request."])
        trace = [json.loads(line) for line in self.trace.read_text(encoding="utf-8").splitlines()]
        methods = [m.get("method") for m in trace]
        self.assertLess(methods.index("session/cancel"), methods.index("session/set_model"))
        prompts = [i for i, method in enumerate(methods) if method == "session/prompt"]
        self.assertEqual(len(prompts), 2)
        self.assertLess(methods.index("session/set_model"), prompts[1])
        grants = [m["result"]["outcome"]["optionId"] for m in trace if "result" in m]
        self.assertEqual(grants, ["no", "no"])

    def test_multisession_independent_turns(self):
        other = self.h + "-other"
        self.definition["providers"]["slow"] = {
            "command": [sys.executable, "-B", str(SCRIPTS / "fake_acp_agent.py"),
                        "--script", str(self.root / "slow.json")]}
        (self.root / "slow.json").write_text(json.dumps({"steps": [{"wait_cancel": True}]}), encoding="utf-8")
        self.definition["sessions"].append({"handle": other, "provider": "slow", "workspace": str(self.workspace)})
        self.save_config()
        st, invite = self.owner_client.call("POST", "/api/v1/admin/invites", {"handle": other})
        self.assertEqual(st, 200, invite)
        self.cli("join", other, "--invite", "-", stdin=invite["code"] + "\n")
        _, route = self.owner_client.call("POST", "/api/v1/messages", {"to": other, "body": "slow"})
        slow = route["message"]
        proc = self.start_host()
        self.wait_for(lambda: (self.app.message_view(slow["id"]).get("progress") or {}).get("phase") == "working")
        fast = self.send("fast")
        self.wait_for(lambda: self.answers(fast))
        self.assertEqual(self.answers(fast), ["hello world"])
        self.assertEqual(self.answers(slow), [])
        self.assertIn("holds the lock", self.cli("run", "--once", check=False).stderr)
        self.cli("interrupt", other)
        self.wait_for(lambda: self.answers(slow))
        self.assertEqual(self.answers(slow), ["Stopped on request."])
        self.cli("stop")
        self.assertEqual(proc.wait(timeout=22), 0)
        self.assertIsNone(store.ledger_get(self.h, slow["id"]))
        self.assertIsNone(store.ledger_get(other, fast["id"]))

    def test_crash_recovery_no_replay(self):
        self.fake([{"update": {"sessionUpdate": "agent_message_chunk",
                              "content": {"type": "text", "text": "RAW_PARTIAL"}}}, {"crash": True}])
        first = self.send("crash")
        proc = self.start_host()
        self.wait_for(lambda: self.answers(first))
        self.assertEqual(self.answers(first), ["The agent could not complete this turn."])
        self.fake([{"update": {"sessionUpdate": "agent_message_chunk",
                              "content": {"type": "text", "text": "recovered"}}}])
        fresh = self.send("next")
        self.wait_for(lambda: self.answers(fresh))
        self.assertEqual(self.answers(fresh), ["recovered"])
        self.cli("stop")
        self.assertEqual(proc.wait(timeout=22), 0)
        trace = [json.loads(line) for line in self.trace.read_text(encoding="utf-8").splitlines()]
        prompts = [m["params"]["prompt"][0]["text"] for m in trace if m.get("method") == "session/prompt"]
        self.assertEqual(prompts, ["crash", "next"])
        self.assertTrue(any(m.get("method") == "session/load" for m in trace))

if __name__ == "__main__":
    unittest.main()
