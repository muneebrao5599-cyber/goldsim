"""Demo-account settings: account type, leverage, spread mode, slippage, delay, swap.

Settings the user picks (config/user_settings.json) are combined with the editable broker files
(config/account_types.json, config/rules.json, config/account.json) and pushed into the engine/broker.
"""
import json
from pathlib import Path
import numpy as np
from .rules import load_json

UNLIMITED = 10 ** 9            # "Unlimited" leverage: margin becomes practically zero
DEFAULTS = {"balance": 1000, "account_type": "Standard", "leverage": 200, "spread_mode": "variable",
            "fixed_spread": None, "slippage": "small", "delay": "off", "swap": True, "news_rules": True}


class SettingsError(ValueError):
    pass


class AccountManager:
    def __init__(self, engine, broker, rules, types_path="config/account_types.json",
                 rules_path="config/rules.json", user_path="config/user_settings.json"):
        self.engine, self.broker, self.rules = engine, broker, rules
        self.types_path, self.rules_path, self.user_path = types_path, rules_path, user_path
        self.types = {k: v for k, v in load_json(types_path).items() if not k.startswith("_")}
        self.rcfg = load_json(rules_path)
        self.settings = dict(DEFAULTS)
        p = Path(user_path)
        if p.exists():
            self.settings.update(json.loads(p.read_text(encoding="utf8")))
        self.apply(self.settings, reset=True)

    # ------------------------------------------------------------------ validation
    def _clean(self, new):
        s = dict(self.settings); s.update({k: v for k, v in new.items() if k in DEFAULTS})
        if s["account_type"] not in self.types: raise SettingsError("Unknown account type")
        if s["leverage"] not in self.rcfg["leverage_options"]: raise SettingsError("Leverage not available")
        if s["spread_mode"] not in ("fixed", "variable"): raise SettingsError("Spread mode must be fixed or variable")
        if s["slippage"] not in self.rcfg["slippage"] or s["slippage"].startswith("_"): raise SettingsError("Unknown slippage option")
        if s["delay"] not in self.rcfg["delay"] or s["delay"].startswith("_"): raise SettingsError("Unknown delay option")
        try: s["balance"] = float(s["balance"])
        except (TypeError, ValueError): raise SettingsError("Balance must be a number")
        if s["balance"] < 1: raise SettingsError("Balance must be at least 1")
        if s["fixed_spread"] in ("", None): s["fixed_spread"] = None
        else:
            s["fixed_spread"] = float(s["fixed_spread"])
            if s["fixed_spread"] < 0: raise SettingsError("Spread cannot be negative")
        s["swap"] = bool(s["swap"]); s["news_rules"] = bool(s["news_rules"])
        return s

    # ------------------------------------------------------------------ applying
    def apply(self, new, reset=False):
        """Apply settings. Everything except the balance takes effect immediately; changing the balance
        (or reset=True) starts a fresh account."""
        s = self._clean(new)
        old_balance = self.settings.get("balance")
        t = self.types[s["account_type"]]
        b = self.broker
        lev = s["leverage"]
        b.cfg["leverage"] = UNLIMITED if lev == "unlimited" else int(lev)
        b.cfg["leverage_label"] = "Unlimited" if lev == "unlimited" else f"1:{lev}"
        b.cfg["commission_per_lot_round_turn"] = t["commission_per_lot_per_side"] * 2
        b.cfg["margin_call_level"], b.cfg["stop_out_level"] = t["margin_call_level"], t["stop_out_level"]
        b.slip = None if s["slippage"] == "off" else self.rcfg["slippage"][s["slippage"]]
        d = self.rcfg["delay"][s["delay"]]; b.delay = d if d["max_s"] > 0 else None
        b.swap_on = s["swap"]
        self.rules.cfg["news"]["enabled"] = s["news_rules"]       # master switch for news spread/leverage/slippage
        # positions already open keep their opening margin; only NEW orders use the new leverage
        self.engine.spread_fn = self._make_spread_fn(s, t)
        if reset or s["balance"] != old_balance:
            b.reset(s["balance"])
        self.settings = s
        Path(self.user_path).write_text(json.dumps(s, indent=1), encoding="utf8")
        return self.describe()

    def _make_spread_fn(self, s, t):
        rules = self.rules
        fixed = s["fixed_spread"] if s["fixed_spread"] is not None else t["fixed_spread"]
        if s["spread_mode"] == "fixed":
            return lambda secs, base: np.full(len(np.atleast_1d(secs)), float(fixed))
        typical, floor = t["typical_spread"], t["min_spread"]
        def fn(secs, base):                       # `base` (recorded history spread) is NOT used: see README
            secs = np.atleast_1d(np.asarray(secs, dtype="int64"))
            v = typical * rules.spread_multiplier(secs) * (1 + rules.jitter(secs))
            return np.round(np.maximum(v, floor), 2)
        return fn

    # ------------------------------------------------------------------ info for the UI
    def describe(self):
        c = self.broker.cfg
        return {"settings": self.settings, "types": self.types, "leverage_options": self.rcfg["leverage_options"],
                "slippage_options": [k for k in self.rcfg["slippage"] if not k.startswith("_")],
                "delay_options": [k for k in self.rcfg["delay"] if not k.startswith("_")],
                "contract": {"symbol": c["symbol"], "contract_size": c["contract_size"], "min_lot": c["min_lot"], "lot_step": c["lot_step"],
                             "max_lot": c["max_lot"], "point": c["point"], "point_value_per_lot": round(c["contract_size"] * c["point"], 4),
                             "margin_call_level": c["margin_call_level"], "stop_out_level": c["stop_out_level"],
                             "commission_round_turn_per_lot": c["commission_per_lot_round_turn"],
                             "swap_long_points": self.rcfg["swap"]["long_points"], "swap_short_points": self.rcfg["swap"]["short_points"]},
                "leverage_label": c.get("leverage_label")}
