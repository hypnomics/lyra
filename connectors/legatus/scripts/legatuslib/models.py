"""Translate between ACP model IDs and Lyra model/effort choices."""
import re


EFFORTS = ("Minimal", "Low", "Medium", "High", "XHigh", "Max")
_EFFORT_NAMES = {effort.lower(): effort for effort in EFFORTS}
_VARIANT = re.compile(r"(.+?)\s+\(([^()]+)\)")


class ModelChoices:
    def __init__(self, entries):
        self.by_raw = {}
        self.variants = {}
        self.labels = {}
        names = {}
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            raw = entry.get("modelId")
            if not isinstance(raw, str) or not raw.strip() or raw in names:
                continue
            name = entry.get("name")
            name = name.strip() if isinstance(name, str) and name.strip() else raw
            match = _VARIANT.fullmatch(name)
            effort = _EFFORT_NAMES.get(match[2].lower()) if match else None
            names[raw] = (match[1] if effort else name, effort)

        grouped = {name for name, effort in names.values() if effort is not None}
        logical_ids = {raw: name if name in grouped else raw for raw, (name, _) in names.items()}
        reserved = set(logical_ids.values())
        # A group owns its base name. Allocate aliases for displaced standalone
        # IDs only after reserving every other model's ID, regardless of order.
        for raw in sorted(grouped.intersection(names)):
            name, _ = names[raw]
            if name in grouped:
                continue
            alias = name
            number = 2
            while alias in reserved:
                suffix = f"#{number}"
                alias = raw[:128 - len(suffix)] + suffix
                number += 1
            logical_ids[raw] = alias
            reserved.add(alias)

        for raw, (name, effort) in names.items():
            model = logical_ids[raw]
            self.labels.setdefault(model, name)
            self.by_raw[raw] = (model, effort)
            self.variants.setdefault(model, {}).setdefault(effort, raw)

    def selection(self, raw):
        return self.by_raw.get(raw, (raw, None))

    def catalog(self, current):
        active_model, active_effort = self.selection(current)
        return [{"id": model, "label": self.labels[model],
                 "efforts": [effort for effort in EFFORTS if effort in variants],
                 "default_effort": active_effort if model == active_model else None}
                for model, variants in self.variants.items()]

    def resolve(self, model, effort, current):
        if model is None and effort is None:
            return None
        active_model, active_effort = self.selection(current)
        if model is None:
            model = active_model
        variants = self.variants.get(model, {})
        if effort is None:
            # Model-only requests preserve a supported effort, then prefer a bare model.
            if active_effort in variants:
                effort = active_effort
            elif None not in variants:
                effort = next((e for e in EFFORTS if e in variants), None)
        if current in self.by_raw and (model, effort) == (active_model, active_effort):
            return current
        return variants.get(effort)
