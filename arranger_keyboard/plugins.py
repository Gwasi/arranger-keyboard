import json
import os
import threading
from pathlib import Path

import AVFoundation as av

from vsthost import is_vst_key, scan_vst3, vst_path, vst_plugin_name
from voices import DEFAULT_CATEGORY, valid_category

PLUGIN_FILE = (Path.home() / "Library" / "Application Support"
               / "Arranger Keyboard" / "plugins.json")


class PluginCatalog:
    def __init__(self):
        self._lock = threading.RLock()
        self._descriptions = {}
        self._labels = {}
        self._added, self._categories = self._load_added()
        self.discover()

    def _load_added(self):
        added = set()
        categories = {}
        try:
            data = json.loads(PLUGIN_FILE.read_text(encoding="utf-8"))
            for key in data.get("added", []):
                if isinstance(key, str):
                    added.add(key)
            raw = data.get("categories") or {}
            if isinstance(raw, dict):
                for key, category in raw.items():
                    if isinstance(key, str) and valid_category(category):
                        categories[key] = category
        except FileNotFoundError:
            pass
        except Exception as exc:
            print("Plugin preferences unavailable (%s)." % exc)
        for key in added:
            categories.setdefault(key, DEFAULT_CATEGORY)
        return added, categories

    def _save_added(self):
        PLUGIN_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PLUGIN_FILE.with_suffix(".tmp")
        data = {"added": sorted(self._added), "categories": self._categories}
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True),
                       encoding="utf-8")
        os.replace(tmp, PLUGIN_FILE)

    def category(self, key):
        with self._lock:
            return self._categories.get(key, DEFAULT_CATEGORY)

    def set_category(self, key, category):
        if not valid_category(category):
            category = DEFAULT_CATEGORY
        with self._lock:
            self._categories[key] = category
            self._save_added()

    def discover(self):
        # Merge into the previous catalog instead of starting empty: a
        # transient AU/VST failure must not wipe every plugin voice.
        with self._lock:
            descriptions = dict(self._descriptions)
            labels = dict(self._labels)
        try:
            manager = av.AVAudioUnitComponentManager.sharedAudioUnitComponentManager()
            components = manager.componentsPassingTest_(
                lambda component, stop: (
                    component.typeName() == av.AVAudioUnitTypeMusicDevice,
                    False,
                )
            )
            for component in components:
                description = component.audioComponentDescription()
                key = "au:%08x:%08x:%08x" % (
                    int(description[1]),
                    int(description[2]),
                    int(description[3]),
                )
                name = str(component.name()).replace("\0", " ").strip()
                manufacturer = (str(component.manufacturerName())
                                .replace("\0", " ").strip())
                label = name if not manufacturer else "%s — %s" % (
                    name,
                    manufacturer,
                )
                descriptions[key] = description
                labels[key] = label
        except Exception as exc:
            print("Audio Unit discovery unavailable (%s)." % exc)
        try:
            for key, label in scan_vst3():
                descriptions[key] = ("vst3", vst_path(key), vst_plugin_name(key))
                labels[key] = label
        except Exception as exc:
            print("VST3 discovery unavailable (%s)." % exc)
        with self._lock:
            self._descriptions = descriptions
            self._labels = labels

    def instruments(self):
        with self._lock:
            return sorted(((key, label) for key, label in self._labels.items()
                           if key in self._added),
                          key=lambda item: item[1].lower())

    def manager_entries(self, query=""):
        query = query.strip().lower()
        with self._lock:
            entries = []
            for key, label in self._labels.items():
                if query and query not in label.lower() and query not in key:
                    continue
                entries.append({"key": key, "label": label,
                                "added": key in self._added,
                                "category": self._categories.get(
                                    key, DEFAULT_CATEGORY)})
            return sorted(entries, key=lambda item: (
                not item["added"], item["label"].lower()))

    def is_added(self, key):
        with self._lock:
            return key in self._added and key in self._descriptions

    def add(self, key, category=None):
        with self._lock:
            if key not in self._descriptions:
                return False
            self._added.add(key)
            self._categories[key] = (category if valid_category(category)
                                     else DEFAULT_CATEGORY)
            self._save_added()
            return True

    def remove(self, key):
        with self._lock:
            if key not in self._added:
                return False
            self._added.discard(key)
            self._categories.pop(key, None)
            self._save_added()
            return True

    def description(self, key):
        with self._lock:
            if key not in self._added:
                return None
            return self._descriptions.get(key)

    def preview_description(self, key):
        with self._lock:
            return self._descriptions.get(key)
