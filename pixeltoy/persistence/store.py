"""Small JSON file store: atomic writes, survives corrupt files."""
import json
import logging
import os
import time

log = logging.getLogger(__name__)


class JsonStore:
    def __init__(self, path):
        self.path = path
        self.recovered = False      # True when a corrupt file was set aside on load

    def load(self):
        """Returns the stored dict, or {} when missing or unreadable.

        A corrupt file is renamed to `<name>.corrupt` so the next save does
        not silently destroy it.
        """
        self.recovered = False
        try:
            with open(self.path, encoding="utf-8-sig") as fh:     # tolerate a BOM (Notepad, PowerShell)
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError("top level is not an object")
            return data
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("could not read %s (%s); using defaults", self.path, exc)
            self.recovered = True
            try:
                os.replace(self.path, self.path + ".corrupt")
            except OSError:
                pass
            return {}

    def save(self, data):
        """Write atomically (temp file + rename). Returns True on success."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = f"{self.path}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, sort_keys=True)
            for attempt in range(3):
                try:
                    os.replace(tmp, self.path)
                    return True
                except PermissionError:      # file briefly locked (antivirus, indexer)
                    time.sleep(0.05)
            os.remove(tmp)
        except OSError as exc:
            log.warning("could not save %s: %s", self.path, exc)
        return False
