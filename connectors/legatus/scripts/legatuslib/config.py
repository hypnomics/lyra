"""Load host-owned settings and put connector state in the Legatus namespace."""
import json
import os
from pathlib import Path
import stat
import subprocess

from .connector import check_url, store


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


def load():
    path = local_path(os.environ.get("LYRA_LEGATUS_CONFIG", "~/.config/lyra-legatus/host.json"))
    check_private(path)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    server = check_url(cfg["server"])
    policy = cfg.get("permission_policy", "read_only")
    if policy not in ("read_only", "deny_all", "allow_all"):
        raise ValueError("unknown permission_policy")
    roots = [Path(p).expanduser().resolve(strict=True) for p in cfg["workspaces"]]
    sessions = {}
    for row in cfg["sessions"]:
        handle = store.memory_handle(row["handle"])
        if handle in sessions:
            raise ValueError("duplicate session handle")
        workspace = Path(row["workspace"]).expanduser().resolve(strict=True)
        if not workspace.is_dir() or not any(workspace.is_relative_to(root) for root in roots):
            raise ValueError("workspace outside configured roots")
        provider = cfg["providers"][row["provider"]]
        argv = provider["command"]
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
            raise ValueError("provider command must be a nonempty argv list")
        profile = local_path(provider["profile_dir"]) if provider.get("profile_dir") else None
        sessions[handle] = dict(handle=handle, provider=row["provider"], argv=argv, workspace=workspace,
                                permission_policy=policy, profile_dir=profile, server=server, ca_bundle=cfg.get("ca_bundle"))
    if not sessions:
        raise ValueError("no configured sessions")
    state = local_path(os.environ.get("LYRA_LEGATUS_STATE_DIR", "~/.local/share/lyra-legatus"))
    os.environ["LYRA_LINK_STATE_DIR"] = str(state)  # private to this executable, including the reused ledger
    try:
        state.mkdir(mode=0o700, parents=True)
    except FileExistsError:
        check_private(state, directory=True)
    else:
        if os.name == "nt":
            _secure_directory(state)
    for handle in sessions:
        if (state / handle).resolve() != state / handle:
            raise ValueError("session state directory must not be redirected")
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
