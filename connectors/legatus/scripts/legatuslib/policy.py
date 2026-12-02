"""Select one offered, single-use ACP permission option."""

READ_ONLY = frozenset(('read', 'search', 'think'))


def decide(tool_call, options, policy='read_only'):
  if policy not in ('read_only', 'deny_all', 'allow_all'):
    raise ValueError('unknown permission policy')
  kind = tool_call.get('kind') if isinstance(tool_call, dict) else None
  allow = policy == 'allow_all' or (policy == 'read_only' and isinstance(kind, str) and kind in READ_ONLY)
  # If a one-time grant is unavailable, fall back to a one-time denial.
  choices = ('allow_once', 'reject_once') if allow else ('reject_once',)
  if isinstance(options, list):
    for choice in choices:
      for option in options:
        if isinstance(option, dict) and option.get('kind') == choice:
          option_id = option.get('optionId')
          if isinstance(option_id, str) and option_id:
            return {'outcome': {'outcome': 'selected', 'optionId': option_id}}
  return {'outcome': {'outcome': 'cancelled'}}
