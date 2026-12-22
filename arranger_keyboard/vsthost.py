"""VST3 instrument hosting.

Every VST3 instrument runs in its own helper process.  That solves two
problems at once:

* A plugin's native window needs the main thread of the process that shows
  it, and the main thread of the app already belongs to Pygame.  In the helper
  process the main thread is free for the plugin window.
* A plugin that crashes takes down only its helper, not the keyboard.

The app talks to the helper through a small pipe protocol (see ``_reader``).
The helper renders audio with Spotify's ``pedalboard`` library and plays it on
its own CoreAudio output stream, so no audio has to cross the process
boundary.

Parent side imports nothing heavy: ``pedalboard``, ``sounddevice``, ``mido``
and ``numpy`` are only imported inside the helper process.

Requirements:  pip install pedalboard sounddevice mido numpy
"""

import collections
import hashlib
import json
import multiprocessing as mp
import os
import queue
import threading
from pathlib import Path

SAMPLE_RATE = 44100
BLOCK = 256

KEY_PREFIX = "vst3:"
SUB_SEP = "::"
VST3_DIRS = (
    "/Library/Audio/Plug-Ins/VST3",
    os.path.expanduser("~/Library/Audio/Plug-Ins/VST3"),
)
STATE_DIR = (Path.home() / "Library" / "Application Support"
             / "Arranger Keyboard" / "vst_state")
SCAN_CACHE_FILE = STATE_DIR / "vst_scan_cache.json"


def is_vst_key(key):
    return isinstance(key, str) and key.startswith(KEY_PREFIX)


def vst_path(key):
    body = key[len(KEY_PREFIX):]
    if SUB_SEP in body:
        return body.split(SUB_SEP, 1)[0]
    return body


def vst_plugin_name(key):
    body = key[len(KEY_PREFIX):]
    if SUB_SEP in body:
        return body.split(SUB_SEP, 1)[1] or None
    return None


def _bundle_mtime(path):
    try:
        st = os.stat(path)
        latest = st.st_mtime
        macos_dir = os.path.join(path, "Contents", "MacOS")
        if os.path.isdir(macos_dir):
            for entry in os.listdir(macos_dir):
                try:
                    latest = max(latest, os.stat(os.path.join(macos_dir, entry)).st_mtime)
                except OSError:
                    pass
        return latest
    except OSError:
        return 0.0


def _load_scan_cache():
    try:
        data = json.loads(SCAN_CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_scan_cache(cache):
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SCAN_CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, indent=2), encoding="utf-8")
        os.replace(tmp, SCAN_CACHE_FILE)
    except Exception:
        pass


def _scan_worker(paths, out_queue):
    """Run inside a child process so pedalboard/VST3 binaries never load into the UI process."""
    results = {}
    try:
        from pedalboard import VST3Plugin
    except Exception:
        out_queue.put(None)
        return
    for path in paths:
        try:
            results[path] = list(VST3Plugin.get_plugin_names_for_file(path))
        except Exception:
            # Unknown (not "no plugins"): do not let the parent cache a
            # failure as a permanent empty result.
            results[path] = None
    out_queue.put(results)


def scan_vst3():
    """Return [(key, label)] for every loadable VST3 instrument/plugin on this Mac."""
    found = {}
    cache = _load_scan_cache()
    cache_dirty = False
    bundles = []
    uncached_paths = []

    for folder in VST3_DIRS:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if not name.lower().endswith(".vst3"):
                continue
            path = os.path.join(folder, name)
            bundle_label = name[:-5]
            mtime = _bundle_mtime(path)
            cached = cache.get(path)
            if (isinstance(cached, dict)
                    and cached.get("mtime") == mtime
                    and isinstance(cached.get("names"), list)):
                bundles.append((path, bundle_label, cached["names"]))
            else:
                bundles.append((path, bundle_label, None))
                uncached_paths.append((path, mtime))

    if uncached_paths:
        scanned = None
        try:
            ctx = mp.get_context("spawn")
            q = ctx.Queue()
            p = ctx.Process(
                target=_scan_worker,
                args=([path for path, _ in uncached_paths], q),
                daemon=True,
            )
            p.start()
            try:
                scanned = q.get(timeout=15.0)
            except Exception:
                scanned = None
            p.join(timeout=1.0)
            if p.is_alive():
                p.terminate()
        except Exception:
            scanned = None

        if isinstance(scanned, dict):
            for path, mtime in uncached_paths:
                sub_names = scanned.get(path)
                if isinstance(sub_names, list):
                    cache[path] = {"mtime": mtime, "names": sub_names}
                    cache_dirty = True
            bundles = [
                (path, lbl, names if names is not None
                 else cache.get(path, {}).get("names"))
                for path, lbl, names in bundles
            ]
        # On timeout/failure leave uncached bundles unlisted; the next
        # scan retries them instead of caching a guessed name.

    for path, bundle_label, sub_names in bundles:
        if not sub_names:
            continue
        if len(sub_names) == 1:
            found[KEY_PREFIX + path] = "%s \u2014 VST3" % bundle_label
        else:
            for pname in sub_names:
                key = "%s%s%s%s" % (KEY_PREFIX, path, SUB_SEP, pname)
                found[key] = "%s (%s) \u2014 VST3" % (pname, bundle_label)

    if cache_dirty:
        _save_scan_cache(cache)
    return sorted(found.items(), key=lambda item: item[1].lower())


def _state_file(path, plugin_name=None):
    ident = path if not plugin_name else "%s%s%s" % (path, SUB_SEP, plugin_name)
    digest = hashlib.sha1(ident.encode("utf-8")).hexdigest()[:16]
    return STATE_DIR / (digest + ".bin")


def _init_main_thread_app():
    """Called ONLY on the helper's main thread (Thread 0) before show_editor."""
    try:
        import AppKit
        app = AppKit.NSApplication.sharedApplication()
        app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    except Exception:
        pass


def _focus_main_thread():
    """Must execute on Thread 0 (main thread) or via AppHelper.callAfter."""
    try:
        import AppKit
        AppKit.NSRunningApplication.currentApplication().activateWithOptions_(
            AppKit.NSApplicationActivateIgnoringOtherApps
        )
        app = AppKit.NSApplication.sharedApplication()
        for win in app.windows():
            if win.isVisible():
                win.makeKeyAndOrderFront_(None)
    except Exception:
        pass


def _request_focus_async():
    """Thread-safe focus request from background threads."""
    try:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(_focus_main_thread)
    except Exception:
        try:
            import AppKit
            AppKit.NSRunningApplication.currentApplication().activateWithOptions_(
                AppKit.NSApplicationActivateIgnoringOtherApps
            )
        except Exception:
            pass


# ----------------------------------------------------------------------
# helper process
# ----------------------------------------------------------------------
def _host_main(path, plugin_name, conn, master, sample_rate, block):
    """Entry point of the helper process (runs on its main thread)."""
    try:
        import numpy as np
        import sounddevice as sd
        from mido import Message
        from pedalboard import load_plugin
        if plugin_name:
            plugin = load_plugin(path, plugin_name=plugin_name)
        else:
            plugin = load_plugin(path)
        if getattr(plugin, "is_instrument", True) is False:
            raise RuntimeError("this VST3 is an effect, not an instrument")
    except Exception as exc:                      # missing library, bad plugin
        try:
            conn.send(("error", "%s: %s" % (type(exc).__name__, exc)))
        except Exception:
            pass
        return

    state_file = _state_file(path, plugin_name)

    def load_state():
        try:
            plugin.raw_state = state_file.read_bytes()
        except FileNotFoundError:
            pass
        except Exception as exc:
            print("VST3 state could not be restored (%s)." % exc)

    def save_state():
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = state_file.with_suffix(".tmp")
            tmp.write_bytes(bytes(plugin.raw_state))
            os.replace(tmp, state_file)
        except Exception as exc:
            print("VST3 state could not be saved (%s)." % exc)

    load_state()

    events = collections.deque()          # mido messages for the next block
    plugin_lock = threading.Lock()
    gain = {"master": float(master), "voice": 1.0}
    alive = threading.Event()
    alive.set()
    close_editor = threading.Event()
    commands = queue.Queue()

    def callback(outdata, frames, time_info, status):
        messages = []
        while True:
            try:
                messages.append(events.popleft())
            except IndexError:
                break
        try:
            with plugin_lock:
                audio = plugin(messages, duration=frames / float(sample_rate),
                               sample_rate=sample_rate, num_channels=2,
                               buffer_size=frames, reset=False)
            n = min(frames, audio.shape[1])
            level = gain["master"] * gain["voice"]
            if audio.shape[0] == 1:
                mono = audio[0, :n] * level
                outdata[:n, 0] = mono
                outdata[:n, 1] = mono
            else:
                outdata[:n] = audio[:2, :n].T * level
            if n < frames:
                outdata[n:] = 0.0
        except Exception:
            outdata[:] = 0.0

    def reader():
        while alive.is_set():
            try:
                if not conn.poll(0.1):
                    continue
                msg = conn.recv()
            except (EOFError, OSError):
                break
            kind = msg[0]
            try:
                if kind == "on":
                    events.append(Message("note_on", note=int(msg[1]) & 127,
                                          velocity=max(1, int(msg[2]) & 127),
                                          channel=int(msg[3]) & 15))
                elif kind == "off":
                    events.append(Message("note_off", note=int(msg[1]) & 127,
                                          velocity=0,
                                          channel=int(msg[2]) & 15))
                elif kind == "cc":
                    events.append(Message("control_change",
                                          control=int(msg[1]) & 127,
                                          value=int(msg[2]) & 127,
                                          channel=int(msg[3]) & 15))
                elif kind == "master":
                    gain["master"] = max(0.0, min(1.5, float(msg[1])))
                elif kind == "gain":
                    gain["voice"] = max(0.0, min(1.5, float(msg[1])))
                elif kind == "show":
                    close_editor.clear()
                    commands.put("show")
                elif kind == "focus":
                    _request_focus_async()
                elif kind == "hide":
                    close_editor.set()
                elif kind == "quit":
                    break
            except Exception:
                continue
        alive.clear()
        close_editor.set()
        commands.put("quit")

    threading.Thread(target=reader, daemon=True).start()

    try:
        stream = sd.OutputStream(samplerate=sample_rate, blocksize=block,
                                 channels=2, dtype="float32", latency="low",
                                 callback=callback)
        stream.start()
    except Exception as exc:
        try:
            conn.send(("error", "audio output: %s" % exc))
        except Exception:
            pass
        return
    try:
        conn.send(("ready",))
    except Exception:
        pass

    # The main thread of this process owns the plugin window.
    _init_main_thread_app()
    while alive.is_set():
        try:
            command = commands.get(timeout=0.25)
        except queue.Empty:
            continue
        if command == "quit":
            break
        if command == "show":
            _focus_main_thread()
            raise_timer = threading.Timer(0.25, _request_focus_async)
            raise_timer.daemon = True
            raise_timer.start()
            try:
                try:
                    plugin.show_editor(close_editor)
                except TypeError:             # older pedalboard: no close_event
                    plugin.show_editor()
            except Exception as exc:
                try:
                    conn.send(("error", "plugin window: %s" % exc))
                except Exception:
                    pass
            finally:
                raise_timer.cancel()
            save_state()
            try:
                conn.send(("editor_closed",))
            except Exception:
                break

    save_state()
    try:
        stream.stop()
        stream.close()
    except Exception:
        pass


# ----------------------------------------------------------------------
# app side
# ----------------------------------------------------------------------
class VstInstrument:
    """Proxy for one hosted VST3 instrument.

    It offers the small part of the ``AVAudioUnitSampler`` interface that
    ``BankSynth`` uses, so a VST3 can be dropped in wherever an Audio Unit
    instrument is used.
    """

    def __init__(self, path, master=0.6, plugin_name=None):
        self.path = path
        self.plugin_name = plugin_name
        self.alive = True
        self.ready = False
        self.error = None
        self.editor_open = False
        self.just_closed = False
        self._lock = threading.Lock()
        ctx = mp.get_context("spawn")
        self._conn, child_conn = ctx.Pipe()
        self._proc = ctx.Process(
            target=_host_main,
            args=(path, plugin_name, child_conn, float(master), SAMPLE_RATE, BLOCK),
            daemon=True)
        self._proc.start()
        child_conn.close()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        while self.alive:
            try:
                if not self._conn.poll(0.2):
                    if not self._proc.is_alive():
                        break
                    continue
                msg = self._conn.recv()
            except (EOFError, OSError):
                break
            if msg[0] == "ready":
                self.ready = True
            elif msg[0] == "error":
                self.error = msg[1]
                self.editor_open = False
                label = self.plugin_name or os.path.basename(self.path)
                print("VST3 %s: %s" % (label, msg[1]))
                if not self.ready:
                    self.alive = False
            elif msg[0] == "editor_closed":
                self.editor_open = False
                self.just_closed = True
        if self.editor_open:
            self.just_closed = True
        self.editor_open = False
        self.alive = False

    def _send(self, msg):
        if not self.alive:
            return False
        try:
            with self._lock:
                self._conn.send(msg)
            return True
        except (OSError, ValueError):
            self.alive = False
            return False

    # sampler-style interface -------------------------------------------
    # Notes sent while the plugin is still loading would pile up and all
    # sound at once when it is ready, so they are dropped instead.
    def startNote_withVelocity_onChannel_(self, note, velocity, channel):
        if self.ready:
            self._send(("on", int(note), int(velocity), int(channel)))

    def stopNote_onChannel_(self, note, channel):
        if self.ready:
            self._send(("off", int(note), int(channel)))

    def sendController_withValue_onChannel_(self, controller, value, channel):
        if self.ready:
            self._send(("cc", int(controller), int(value), int(channel)))

    def setVolume_(self, value):
        self._send(("gain", float(value)))

    # extras -------------------------------------------------------------
    def set_master(self, value):
        self._send(("master", float(value)))

    def show_editor(self):
        if not self.editor_open:
            self.editor_open = True
            self._send(("show",))
        else:
            self._send(("focus",))

    def hide_editor(self):
        self._send(("hide",))

    def close(self):
        self._send(("quit",))
        self.alive = False
        try:
            self._proc.join(timeout=0.25)
            if self._proc.is_alive():
                self._proc.terminate()
                self._proc.join(timeout=0.15)
        except Exception:
            pass
        try:
            self._conn.close()
        except Exception:
            pass
