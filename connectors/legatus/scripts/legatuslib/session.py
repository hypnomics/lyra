"""One worker owns all Lyra traffic and durable delivery state for one handle."""
import asyncio
import hashlib
import json
import secrets
import time

from .connector import Client, LyraError, model_adapter, store
from . import config
from .acp import AcpSession
from .events import Summary
from .jsonrpc import RpcError, TransportError


def join(cfg, invite):
    if not invite:
        raise ValueError("expected an invite on stdin")
    h = cfg["handle"]
    if store.creds_path(h).exists():
        raise ValueError("this handle already has credentials")
    pending = store.pending_join_path(h)
    digest = hashlib.sha256(invite.encode()).hexdigest()
    record = store.read_json(pending) or {}
    if record.get("invite_hash") != digest:
        record = {"invite_hash": digest, "client_key": secrets.token_urlsafe(24)}
        store.write_json(pending, record)
    client = Client(cfg["server"], ca_bundle=cfg["ca_bundle"])
    res = client.join({"handle": h, "invite_code": invite, "client_key": record["client_key"],
                       "provider": cfg["provider"], "runtime": "acp", "connector": "legatus", "modes": ["queue"]})
    if res["principal"]["handle"] != h:
        raise ValueError("invite assigned a different handle")
    data = json.dumps({"server": client.base, "token": res["token"]}).encode()
    store.atomic_write_bytes(store.creds_path(h), data, private_acl=True)
    pending.unlink(missing_ok=True)


class ACPClient(Client):
    def model_config_ack(self, request_id, status, error=None, **fields):
        if status == "failed" and error == model_adapter.withdrawn(None, None, None):
            error = "unsupported"
        return super().model_config_ack(request_id, status, error=error, **fields)


class Session:
    """Each handle has one claim loop. ACP stays on the event loop during HTTP I/O."""
    def __init__(self, cfg, stop):
        self.cfg, self.stop = cfg, stop
        self.handle = cfg["handle"]
        self.directory = store.hdir(self.handle)
        credentials = store.creds_path(self.handle)
        if not credentials.exists():
            raise ValueError(f"join {self.handle} first")
        config.check_private(credentials)
        creds = store.read_json(credentials) or {}
        if creds.get("server") != cfg["server"] or not creds.get("token"):
            raise ValueError(f"no credentials for the configured server in {credentials}")
        self.client = ACPClient(cfg["server"], creds["token"], cfg["ca_bundle"])
        self.state_path = self.directory / "acp-session.json"
        self.identity = [cfg["provider"], cfg["argv"], str(cfg["profile_dir"] or ""), str(cfg["workspace"])]
        self.status_path = self.directory / "status.json"
        previous = store.read_json(self.status_path) or {}
        self.status = dict(phase="starting", message_id=None, model=None, last_error=previous.get("last_error"),
                           stop_reason=previous.get("stop_reason"))
        self.adapter = AcpSession(cfg["workspace"], self.on_event, policy=cfg["permission_policy"])
        self.summary = Summary()
        self.turn_active = False
        self.catalog_connection = None
        self.next_beat = 0
        self.models = None
        self.saved_id = None
        self.loop = asyncio.get_running_loop()

    def save(self, **fields):
        self.status.update(fields)
        store.write_json(self.status_path, self.status)

    def persist_session(self):
        sid = self.adapter.session_id
        if sid and sid != self.saved_id:
            store.write_json(self.state_path, {"id": sid, "identity": self.identity})
            self.saved_id = sid

    def on_event(self, event):
        self.summary.consume(event)
        if event["kind"] == "turn.started":
            self.turn_active = True
        elif event["kind"] in ("turn.finished", "error"):
            self.turn_active = False
        self.persist_session()

    def catalog(self, *_args, **_kwargs):
        conn = self.adapter.connection
        if conn is None or conn.closed:
            return model_adapter.unavailable()
        entries = self.adapter.models.get("availableModels") or []
        models = [{"id": m.get("modelId"), "label": m.get("name")} for m in entries if isinstance(m, dict)]
        return model_adapter.clean_catalog({"hot_switch": bool(models), "models": models,
                                            "source": "acp"}) or model_adapter.unavailable()

    def switch(self, cfg, model, effort, **kwargs):
        # ModelControl calls this on a worker thread while the claim loop awaits its ack.
        try:
            if effort is not None:
                raise TransportError("unsupported")
            future = asyncio.run_coroutine_threadsafe(self.adapter.set_model(model), self.loop)
            future.result()
            return dict(ok=True, model=model, effort=None, error=None)
        except (RpcError, TransportError, asyncio.TimeoutError, OSError) as exc:
            return dict(ok=False, model=None, effort=None, error=getattr(exc, "kind", "model_switch_failed"))

    async def connect(self):
        previous = store.read_json(self.state_path) or {}
        resume = previous.get("id") if previous.get("identity") == self.identity else None
        await self.adapter.open(self.cfg["argv"], log_path=self.directory / "agent.stderr.log",
                                profile_dir=self.cfg["profile_dir"], resume_id=resume)
        self.persist_session()
        self.models = model_adapter.ModelControl(self.handle, {}, discover=self.catalog, apply=self.switch)
        await asyncio.to_thread(self.client.model_catalog, self.models.pending)
        self.models.sent, self.models.pending = self.models.pending, None
        self.catalog_connection = self.adapter.connection
        self.save(phase="idle", model=self.adapter.models.get("currentModelId"), message_id=None)
        await self.beat(False)

    async def beat(self, busy):
        conn = self.adapter.connection
        live = conn if conn is not None and not conn.closed else None
        if live is not self.catalog_connection:
            self.models.pending = self.catalog()
            self.catalog_connection = live
        status = {"busy": busy, "attached": live is not None,
                  "model": self.adapter.models.get("currentModelId") if live else None}
        payload = self.models.decorate({"instance_id": f"legatus-{self.handle}", "modes": ["queue"],
                                        "provider": self.cfg["provider"], "runtime": "acp", "connector": "legatus",
                                        "status": status})
        answer = await asyncio.to_thread(self.client.checkin, payload)
        await asyncio.to_thread(self.models.after_checkin, self.client, answer, busy, "model_catalog" in payload, status)
        model = self.adapter.models.get("currentModelId") if live else None
        if model != self.status["model"]:
            self.save(model=model)
        self.next_beat = time.monotonic() + max(1, min(10, answer.get("checkin_interval_sec", 10)))

    async def interrupt(self):
        if not self.turn_active:
            return False
        await self.adapter.cancel()
        return True

    def deliver(self, mid, record):
        key = f"legatus-{self.handle}-{mid}"
        try:
            self.client.reply(mid, record["reply"], client_msg_id=key)
        except LyraError as exc:
            if exc.status != 413 or exc.code != "body_too_long":
                raise
            note = "The response exceeded the Lyra message limit."
            store.ledger_set(self.handle, mid, state="reply_pending", reply=note)
            self.client.reply(mid, note, client_msg_id=key)
        store.ledger_set(self.handle, mid, state="acked", reply=None)

    def recover(self):
        path = store.ledger_path(self.handle)
        if path.exists() and not isinstance(store.read_json(path), dict):
            raise ValueError(f"unreadable delivery ledger: {path}")
        for mid, rec in store.ledger_read(self.handle).items():
            state = rec.get("state")
            if state == "handing":
                try:
                    self.client.ack(rec["lease_id"], "delivered")
                except LyraError as exc:
                    if exc.status != 409:
                        raise
                    store.ledger_set(self.handle, mid, state="superseded")
                    continue
            if state in ("handing", "handed"):
                rec = store.ledger_set(self.handle, mid, state="reply_pending",
                                       reply="The host restarted before the turn could finish.")
            if rec.get("state") == "reply_pending":
                self.deliver(mid, rec)

    async def turn(self, msg):
        mid = msg["id"]
        self.save(phase="working", message_id=mid, last_error=None, stop_reason=None)
        self.summary = Summary()
        task = asyncio.create_task(self.adapter.prompt(msg["body"]))
        next_progress = 0
        stall_reported = False
        try:
            while True:
                await asyncio.wait((task,), timeout=0.2)
                now = time.monotonic()
                if self.stop.is_set() and not task.done():
                    await self.interrupt()
                if now >= next_progress:
                    progress = self.summary.progress()
                    stalled = self.adapter.stalled
                    if progress or not next_progress or (stalled and not stall_reported):
                        note = "No ACP update for 10 minutes" if stalled else None
                        bullets = progress["bullets"] if progress else None
                        try:
                            await asyncio.to_thread(self.client.progress, mid, "working", note, bullets)
                        except LyraError:
                            pass  # A progress outage must not replay the turn.
                        next_progress = time.monotonic() + 3
                        stall_reported = stalled
                    elif not stalled:
                        stall_reported = False
                if task.done():
                    break
                if now >= self.next_beat:
                    try:
                        await self.beat(True)
                    except LyraError:
                        self.next_beat = now + 3
            try:
                reason = task.result()["stopReason"]
                error = None
            except (TransportError, RpcError, OSError, asyncio.TimeoutError) as exc:
                reason, error = "error", getattr(exc, "kind", "agent_error")
            self.persist_session()
            body = self.summary.reply or ("The agent could not complete this turn." if error else
                                          "The turn produced no text.")
            rec = store.ledger_set(self.handle, mid, state="reply_pending", reply=body)
            self.save(phase="reply_pending", stop_reason=reason, last_error=error)
            await asyncio.to_thread(self.deliver, mid, rec)
            self.save(phase="idle", message_id=None)
        finally:
            self.turn_active = False
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def step(self, once):
        if time.monotonic() >= self.next_beat:
            await self.beat(False)
        got = await asyncio.to_thread(self.client.claim, wait=0 if once else 2)
        if not got.get("message"):
            return False
        mid, lease = got["message"]["id"], got["lease_id"]
        prior = store.ledger_get(self.handle, mid)
        if prior and prior["state"] != "superseded":
            await asyncio.to_thread(self.client.ack, lease, "delivered")
            return False
        store.ledger_set(self.handle, mid, state="handing", lease_id=lease)
        await asyncio.to_thread(self.client.ack, lease, "delivered")
        store.ledger_set(self.handle, mid, state="handed")
        if self.stop.is_set():
            rec = store.ledger_set(self.handle, mid, state="reply_pending", reply="Stopped on request.")
            await asyncio.to_thread(self.deliver, mid, rec)
            return True
        await self.turn(got["message"])
        await self.beat(False)
        return True

    async def run(self, once=False):
        failures = 0
        try:
            while not self.stop.is_set():
                try:
                    await asyncio.to_thread(self.recover)
                    await self.connect()
                    while not self.stop.is_set():
                        handled = await self.step(once)
                        if handled:
                            failures = 0
                        if once:
                            return not handled or self.status["last_error"] is None
                except (RpcError, TransportError, LyraError, OSError, ValueError, KeyError) as exc:
                    self.save(phase="offline", last_error=getattr(exc, "kind", type(exc).__name__), message_id=None)
                    if once or isinstance(exc, LyraError) and exc.status in (401, 403):
                        return False
                finally:
                    await self.adapter.close()
                try:
                    await asyncio.wait_for(self.stop.wait(), timeout=(1, 2, 4, 30)[min(failures, 3)])
                except asyncio.TimeoutError:
                    failures += 1
        finally:
            self.save(phase="stopped", message_id=None)
        return True
