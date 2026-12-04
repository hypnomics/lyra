"""Load host-owned settings and put connector state in the Legatus namespace."""
import json
import os
from pathlib import Path
import stat
import subprocess

from .connector import check_url, store
from .events import DEFAULT_SHOW_PROGRAM_NAMES


DEFAULT_LYRA_PROVIDERS = {
    "agy": "google", "google": "google", "anthropic": "anthropic", "openai": "openai",
    "grok": "xai", "xai": "xai",
}
DEFAULT_PROVIDER_COMMANDS = {
    "grok": ["grok", "agent", "--no-leader", "--leader-socket", "{session_dir}/leader.sock", "stdio"],
    "xai": ["grok", "agent", "--no-leader", "--leader-socket", "{session_dir}/leader.sock", "stdio"],
}
RESERVED_ENV = frozenset({
    "LYRA_LEGATUS_STATE_DIR", "LYRA_LEGATUS_CONFIG", "LYRA_LINK_STATE_DIR",
    "GROK_SESSION_ID", "GROK_AGENT",
})


def expand_argv(argv, directory):
    session_dir = str(directory)
    expanded = []
    for arg in argv:
        if "{session_dir}" not in arg:
            expanded.append(arg)
        elif arg == "{session_dir}":
            expanded.append(session_dir)
        elif arg.startswith(("{session_dir}/", "{session_dir}\\")):
            expanded.append(str(directory / Path(arg[len("{session_dir}") + 1:])))
        else:
            expanded.append(arg.replace("{session_dir}", session_dir))
    return expanded


def provider_environment(cfg):
    """Use the same profile and environment precedence for ACP and quota subprocesses."""
    env = dict(os.environ)
    configured = cfg.get("env", {})
    profile_env = cfg.get("profile_env")
    if os.name == "nt":
        configured = {k.upper(): v for k, v in configured.items()}
        profile_env = profile_env.upper() if profile_env else None
    if cfg.get("profile_dir") and profile_env:
        env[profile_env] = str(cfg["profile_dir"])
    env.update(configured)
    return {k: v for k, v in env.items() if k.upper() not in RESERVED_ENV}


def _explicit_token(provider, key):
    """Return (value, was_set). Explicit null is allowed. Omitted keys are not set."""
    if key not in provider:
        return None, False
    value = provider[key]
    if value is None:
        return None, True
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"{key} must be a nonempty printable string or null")
    if key == "profile_env" and "=" in value:
        raise ValueError(f"{key} must be an environment variable name or null")
    if key == "profile_env" and value.upper() in RESERVED_ENV:
        raise ValueError(f"{key} cannot name a reserved environment variable")
    return value, True


def local_path(value):
    path = Path(value).expanduser().resolve()
    cloud = {"google drive", "icloud drive", "iclouddrive", "mobile documents", "cloudstorage"}
    if any("dropbox" in s.lower() or s.lower().startswith(("onedrive", "googledrive"))
           or s.lower() in cloud for s in path.parts):
        raise ValueError("host configuration and state require a non-synced directory")
    for key in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        if os.environ.get(key) and path.is_relative_to(Path(os.environ[key]).resolve()):
            raise ValueError("synced host directory")
    return path


def check_private(path, directory=False, control_socket=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISSOCK if control_socket else stat.S_ISREG
    if not expected(info.st_mode):
        raise ValueError(f"unexpected file type: {path}")
    if os.name != "nt":
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError(f"expected owner-only permissions: {path}")
        return
    # Windows mode bits do not represent permissions. Inspect SIDs through .NET.
    script = """
$ErrorActionPreference='Stop'
$p=$env:LEGATUS_ACL_PATH
if ([IO.Directory]::Exists($p)) { $a=[IO.Directory]::GetAccessControl($p) } else { $a=[IO.File]::GetAccessControl($p) }
$me=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$trusted=@($me,'S-1-5-18','S-1-5-32-544')
if ($trusted -notcontains $a.GetOwner([Security.Principal.SecurityIdentifier]).Value) { exit 1 }
foreach ($r in $a.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
  if ($r.AccessControlType -eq 'Allow' -and $trusted -notcontains $r.IdentityReference.Value) { exit 1 }
}
"""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            env={**os.environ, "LEGATUS_ACL_PATH": str(path)}, capture_output=True,
                            timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise ValueError(f"expected a private owner ACL: {path}")


def config_path():
    return local_path(os.environ.get("LYRA_LEGATUS_CONFIG", "~/.config/lyra-legatus/host.json"))


def state_dir():
    return local_path(os.environ.get("LYRA_LEGATUS_STATE_DIR", "~/.local/share/lyra-legatus"))


def private_directory(path):
    if path.resolve() != path:
        raise ValueError(f"redirected directory: {path}")
    if not path.parent.exists():
        private_directory(path.parent)
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        check_private(path, directory=True)
    else:
        if os.name == "nt":
            _secure_directory(path)
        else:
            path.chmod(0o700)
            check_private(path, directory=True)
    return path


def settings_json(path):
    check_private(path)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("expected an object in host.json")
    return cfg


def read_host():
    return settings_json(config_path())


DEFAULT_DRAIN_SECONDS = 600


def drain_seconds(cfg):
    seconds = cfg.get("drain_seconds", DEFAULT_DRAIN_SECONDS)
    if type(seconds) is not int or seconds < 0:
        raise ValueError("drain_seconds must be a nonnegative integer")
    return seconds


def validate(cfg, *, allow_empty=False):
    from .layout import session_handle

    drain = drain_seconds(cfg)
    server = check_url(cfg["server"])
    policy = cfg.get("permission_policy", "read_only")
    teammate_policy = cfg.get("teammate_policy", "allow_all")
    guest_policy = cfg.get("guest_policy", "deny_all")
    if any(value not in ("read_only", "deny_all", "allow_all") for value in (policy, teammate_policy, guest_policy)):
        raise ValueError("unknown permission_policy, teammate_policy or guest_policy")
    roots = [Path(p).expanduser().resolve(strict=True) for p in cfg["workspaces"]]
    sessions = {}
    for row in cfg["sessions"]:
        handle = session_handle(row["handle"])
        if handle in sessions:
            raise ValueError("duplicate session handle")
        workspace = local_path(row["workspace"]).resolve(strict=True)
        if not workspace.is_dir() or not any(workspace.is_relative_to(root) for root in roots):
            raise ValueError("workspace outside configured roots")
        provider_key = row["provider"]
        provider = cfg["providers"][provider_key]
        enforces_reads = provider.get("enforces_read_permission", False)
        if type(enforces_reads) is not bool:
            raise ValueError("enforces_read_permission must be a boolean")
        lyra_provider = provider.get("lyra_provider", DEFAULT_LYRA_PROVIDERS.get(provider_key))
        if "lyra_provider" in provider and (not isinstance(lyra_provider, str) or not lyra_provider.strip()
                                            or len(lyra_provider) > 40 or not lyra_provider.isprintable()):
            raise ValueError("lyra_provider must be a nonempty provider name of at most 40 characters")
        if "command" in provider or provider_key not in DEFAULT_PROVIDER_COMMANDS:
            argv = provider["command"]
        else:
            argv = list(DEFAULT_PROVIDER_COMMANDS[provider_key])
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
            raise ValueError("provider command must be a nonempty argv list")
        args = row.get("args", provider.get("args", []))
        env = row.get("env", provider.get("env", {}))
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            raise ValueError("provider args must be a string list")
        if not isinstance(env, dict) or not all(isinstance(k, str) and k and "=" not in k and isinstance(v, str)
                                               and "\x00" not in k + v for k, v in env.items()):
            raise ValueError("provider env must contain environment variable names and string values")
        profile_dir = row.get("profile_dir", provider.get("profile_dir"))
        profile = local_path(profile_dir) if profile_dir else None
        profile_arg, arg_set = _explicit_token(provider, "profile_arg")
        profile_env, env_set = _explicit_token(provider, "profile_env")
        grok_like = provider_key in ("grok", "xai")
        if not arg_set:
            profile_arg = None if grok_like else "--gemini-dir"
        if not env_set:
            profile_env = "GROK_HOME" if grok_like else None
        quota_cmd = provider.get("quota_cmd")
        if quota_cmd is not None and (not isinstance(quota_cmd, list) or not quota_cmd or
                                      not all(isinstance(arg, str) and arg and "\x00" not in arg for arg in quota_cmd)):
            raise ValueError("quota_cmd must be a nonempty argv list")
        interval = provider.get("quota_interval_seconds", cfg.get("quota_interval_seconds", 180))
        if type(interval) is not int or interval < 60:
            raise ValueError("quota_interval_seconds must be an integer of at least 60")
        if quota_cmd and profile and not (profile_arg or profile_env):
            raise ValueError("a profile-scoped quota_cmd requires profile_arg or profile_env")
        account_report = row.get("account_report", False)
        if type(account_report) is not bool:
            raise ValueError("account_report must be a per-session boolean")
        capabilities = {k: row.get(k, cfg.get(k)) for k in ("images", "files") if k in row or k in cfg}
        if any(type(v) is not bool for v in capabilities.values()):
            raise ValueError("images and files must be booleans")
        show_program_names = row.get("show_program_names", cfg.get("show_program_names", DEFAULT_SHOW_PROGRAM_NAMES))
        if type(show_program_names) is not bool:
            raise ValueError("show_program_names must be a boolean")
        sessions[handle] = dict(handle=handle, drain_seconds=drain, provider=provider_key, lyra_provider=lyra_provider,
                                argv=argv + args, env=env, show_program_names=show_program_names,
                                account_report=account_report, quota_cmd=quota_cmd, quota_interval_seconds=interval,
                                workspace=workspace, enforces_read_permission=enforces_reads, **capabilities,
                                permission_policy=policy, teammate_policy=teammate_policy, guest_policy=guest_policy,
                                profile_dir=profile, profile_arg=profile_arg, profile_env=profile_env,
                                server=server, ca_bundle=cfg.get("ca_bundle"))
    if not sessions and not allow_empty:
        raise ValueError("no configured sessions")
    return sessions


def load(*, migrate=False, allow_empty=False):
    from . import layout
    sessions = validate(read_host(), allow_empty=allow_empty)
    state = private_directory(state_dir())
    layout.prepare(state, sessions, migrate=migrate)
    os.environ["LYRA_LINK_STATE_DIR"] = str(state / "sessions")
    for handle, row in sessions.items():
        directory = state / "sessions" / handle
        if directory.resolve() != directory:
            raise ValueError("session state directory must not be redirected")
        row["argv"] = expand_argv(row["argv"], directory)
    return state, sessions


def _secure_directory(path):
    # Grant inheritable owner rights on Windows, including to the local control token.
    script = """
$ErrorActionPreference='Stop'
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetOwner($sid)
$acl.SetAccessRuleProtection($true,$false)
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
[IO.Directory]::SetAccessControl($env:LEGATUS_ACL_PATH,$acl)
"""
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env={**os.environ, "LEGATUS_ACL_PATH": str(path)}, capture_output=True, check=True,
                   timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
