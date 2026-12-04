# Native agy quota reporting

Install the server and connector from the same release. Existing hosts opt in to native polling by adding these fields to the agy provider in the private host configuration.

```json
{
  "command": ["agy", "acp"],
  "quota_cmd": ["agy", "-p", "/quota", "--output-format", "json"],
  "profile_arg": "--gemini-dir",
  "quota_interval_seconds": 180
}
```

Set each session's `profile_dir` to the profile it actually uses. A provider that selects its profile through an environment variable can set `profile_env`. Polling starts on the next host run. Each distinct local account gets one poll per interval. Unidentified profiles have separate caches. The minimum interval is 60 seconds.

1. Leave the per-session `account_report` setting at its default of `false`. Confirm the designated reporter's profile and expected pool on the board.
2. Check `legatus status` or `legatus doctor` on that reporter. Retire the pool's sidecar only after a native sample shows **fresh** and **accepted for pool** with the expected ID. A non-reporter's check-in can succeed while its usage is ignored. If the sample expires or the pool is unconfirmed, keep the sidecar.
3. After stopping that pool's sidecar, enable `"account_report": true` for one session. At its next start, the connector compares its assigned pool before and after the first account report. Confirm **account verified** and the board's detected member before enabling the next session.
4. If the handle moves, its account reports stop across restarts. The owner can restore the handle or merge the pools. Restore the old pool's sidecar while recovering coverage. The gap clears when the old pool's designated reporter gets a fresh native measurement accepted there. A replacement reporter can run on another host. An expired sample stops refreshing the board, which can still display its last value.

A missing profile identity can mean agy uses the OS keyring. Doctor reports this without displaying the email. A verified account is identified locally by eight hexadecimal characters. Only the opaque account key and its provider are sent in an account report.
