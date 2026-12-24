"""The permanent demo account: balance and every closed trade, saved to disk after EVERY close.

data/account/ledger.json is rewritten atomically (temp file, then rename), so closing the program at any moment
can never leave a half-written file.  A copy of the previous version is kept as ledger.bak.json.
"""
import json, shutil, time
from pathlib import Path


class Ledger:
    def __init__(self, path="data/account/ledger.json"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def save(self, broker):
        data = {"version": 1, "saved_at": int(time.time()), "balance": broker.balance, "deposit": broker.start_balance,
                "ticket": broker._ticket, "session": broker.session, "closed": broker.closed}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, default=float), encoding="utf8")
        if self.path.exists():
            shutil.copyfile(self.path, self.path.with_suffix(".bak.json"))
        tmp.replace(self.path)

    def load(self, broker):
        """Put the saved balance and history into the broker. Returns True if a ledger existed."""
        for f in (self.path, self.path.with_suffix(".bak.json")):
            try:
                d = json.loads(f.read_text(encoding="utf8"))
            except Exception:
                continue
            broker.balance, broker.start_balance = float(d["balance"]), float(d["deposit"])
            broker._ticket, broker.session, broker.closed = int(d["ticket"]), int(d.get("session", 1)), d["closed"]
            return True
        return False

    def history(self, broker):
        """Balance after every closed trade, oldest first."""
        return [{"n": i + 1, "ticket": c["ticket"], "close_time": c["close_time"], "side": c["side"], "lots": c["lots"], "net": c["net"],
                 "balance_after": c["balance_after"], "sess": c.get("sess", 1), "reason": c["reason"]} for i, c in enumerate(broker.closed)]
