"""Trade journal (notes + chart screenshots) and save/load of whole practice sessions.

Layout on disk:
  data/sessions/_current/        the live session: notes.json + shots/<ticket>.jpg
  data/sessions/<name>/          a saved session: state.json + notes + shots/
"""
import base64, json, re, shutil, time
from pathlib import Path


class JournalError(ValueError):
    pass


def _clean_name(name):
    name = (name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 _\-]{1,40}", name) or name.startswith("_"):
        raise JournalError("Session name: 1-40 letters, numbers, spaces, - or _ (cannot start with _)")
    return name


class Journal:
    def __init__(self, root="data/sessions"):
        self.root = Path(root)
        self.cur = self.root / "_current"
        (self.cur / "shots").mkdir(parents=True, exist_ok=True)
        self.notes = {}
        f = self.cur / "notes.json"
        if f.exists():
            self.notes = json.loads(f.read_text(encoding="utf8"))

    # ---------------------------------------------------------------- notes + screenshots
    def reset(self):
        """A brand-new practice session starts: forget the old notes and screenshots."""
        shutil.rmtree(self.cur, ignore_errors=True)
        (self.cur / "shots").mkdir(parents=True, exist_ok=True)
        self.notes = {}

    def _save_notes(self):
        (self.cur / "notes.json").write_text(json.dumps(self.notes), encoding="utf8")

    def set_note(self, ticket, text):
        self.notes[str(int(ticket))] = str(text)[:5000]
        self._save_notes()

    def note(self, ticket):
        return self.notes.get(str(int(ticket)), "")

    def shot_path(self, ticket):
        return self.cur / "shots" / f"{int(ticket)}.jpg"

    def has_shot(self, ticket):
        return self.shot_path(ticket).exists()

    def save_shot(self, ticket, data_url):
        m = re.fullmatch(r"data:image/(jpeg|png);base64,([A-Za-z0-9+/=]+)", data_url or "")
        if not m:
            raise JournalError("Screenshot must be a base64 jpeg/png data URL")
        raw = base64.b64decode(m.group(2))
        if len(raw) > 1_500_000:
            raise JournalError("Screenshot too large")
        self.shot_path(ticket).write_bytes(raw)

    # ---------------------------------------------------------------- sessions
    def save_session(self, name, engine, broker, settings, drawings, ui=None):
        name = _clean_name(name)
        final, d = self.root / name, self.root / "_saving"     # build the new copy first, then swap it in
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        state = {"version": 1, "saved_at": int(time.time()), "name": name,
                 "engine": {"t": engine.t, "speed": engine.speed, "start_t": getattr(engine, "start_t", int(engine.t))},
                 "settings": settings, "broker": broker.to_state(), "notes": self.notes, "drawings": drawings, "ui": ui or {}}
        (d / "state.json").write_text(json.dumps(state, default=float), encoding="utf8")
        shutil.copytree(self.cur / "shots", d / "shots")
        shutil.rmtree(final, ignore_errors=True)
        d.rename(final)
        return self.summary(state)

    def load_session(self, name):
        name = _clean_name(name)
        f = self.root / name / "state.json"
        if not f.exists():
            raise JournalError("No such saved session")
        return json.loads(f.read_text(encoding="utf8"))

    def adopt(self, name, state):
        """Make a loaded session the live one (restore its notes and screenshots)."""
        shutil.rmtree(self.cur, ignore_errors=True)
        shutil.copytree(self.root / _clean_name(name) / "shots", self.cur / "shots")
        self.notes = dict(state.get("notes", {}))
        self._save_notes()

    def delete_session(self, name):
        shutil.rmtree(self.root / _clean_name(name), ignore_errors=True)

    @staticmethod
    def summary(state):
        b = state["broker"]
        return {"name": state["name"], "saved_at": state["saved_at"], "sim_time": int(state["engine"]["t"]),
                "start_time": state["engine"]["start_t"], "balance": round(b["balance"], 2), "trades": len(b["closed"]),
                "open_positions": len(b["positions"]), "account_type": state["settings"].get("account_type")}

    # ---------------------------------------------------------------- automatic save (survives closing the program)
    def autosave(self, engine, broker, settings, mode="replay"):
        d = self.root / "_autosave"; d.mkdir(parents=True, exist_ok=True)
        state = {"version": 1, "wall": time.time(), "running": bool(engine.running), "name": "_autosave", "mode": mode, "saved_at": int(time.time()),
                 "engine": {"t": engine.t, "speed": engine.speed, "start_t": getattr(engine, "start_t", int(engine.t))},
                 "settings": settings, "broker": broker.to_state(), "notes": self.notes}
        tmp = d / "state.tmp"; tmp.write_text(json.dumps(state, default=float), encoding="utf8"); tmp.replace(d / "state.json")   # atomic: never a half-written file

    def load_autosave(self):
        f = self.root / "_autosave" / "state.json"
        try:
            return json.loads(f.read_text(encoding="utf8")) if f.exists() else None
        except Exception:
            return None

    def clear_autosave(self):
        shutil.rmtree(self.root / "_autosave", ignore_errors=True)

    def list_sessions(self):
        out = []
        for d in sorted(self.root.iterdir() if self.root.exists() else []):
            f = d / "state.json"
            if d.is_dir() and not d.name.startswith("_") and f.exists():
                try:
                    out.append(self.summary(json.loads(f.read_text(encoding="utf8"))))
                except Exception:
                    pass
        return sorted(out, key=lambda s: -s["saved_at"])
