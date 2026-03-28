#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S  PC Tool Server  —  Created by Haseeb Ali
Agent S4 Architecture (UPGRADED):
  Planner       : Python-side task planning + step generation
  Executor      : gemini-2.5-flash-native-audio (live audio + tools)
  ErrorHandler  : RETRY / SKIP / REPLAN / ABORT decisions
  TaskQueue     : Priority queue (HIGH/NORMAL/LOW) + UUID + cancel
  Memory        : Persistent JSON — name, job, city, prefs across sessions
  FileCtrl      : write/read/copy/move/find/delete — dedicated file ops
  BrowserCtrl   : Playwright real browser automation (click/type/scroll)
  DesktopMgr    : Organize desktop, wallpaper, stats, clean
  Reminders     : Windows Task Scheduler integration
"""

import sys, os, asyncio, threading, json, subprocess
import time, math, platform, socket, webbrowser, urllib.parse
import base64, io, uuid, shutil, glob, re
from datetime import datetime
from pathlib import Path

# ── COM init helper — background threads ONLY ────────────────────────────────
def _com_init_thread():
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except Exception:
        pass

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QFrame
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QRect, QtMsgType, qInstallMessageHandler
from PyQt5.QtGui import QPainter, QPen, QBrush, QColor, QFont, QRadialGradient, QPalette

def _qt_msg_handler(msg_type, context, msg):
    if 'OleInitialize' in msg or 'OleSetClipboard' in msg or 'COM error' in msg:
        return
    print(msg, file=sys.stderr)

qInstallMessageHandler(_qt_msg_handler)

import websockets

try:    import pyautogui; pyautogui.FAILSAFE = False; AG = True
except: AG = False
try:    import psutil; PS = True
except: PS = False
try:    from PIL import ImageGrab, Image; PIL_OK = True
except: PIL_OK = False
try:    import pygetwindow as gw; GW = True
except: GW = False
try:
    from pywinauto import Desktop, Application as WinApp
    from pywinauto.findwindows import ElementNotFoundError
    PWA = True
except: PWA = False
try:
    from duckduckgo_search import DDGS
    DDG = True
except: DDG = False
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except: PLAYWRIGHT = False

APP     = "J.A.R.V.I.S"
CREATOR = "Haseeb Ali"
CFG     = os.path.join(os.path.expanduser("~"), ".jarvis_pc.json")
MEMORY  = os.path.join(os.path.expanduser("~"), ".jarvis_memory.json")
WS_PORT = 7788

C = {
    "bg":"#060a12","bg2":"#09101d","panel":"#0c1525","border":"#1a3050",
    "cyan":"#00d4ff","blue":"#0a84ff","dcyan":"#003d55","text":"#c8e8f8",
    "t2":"#5a8aa8","dim":"#1e3a4a","g":"#00e676","y":"#ffd740","r":"#ff4444",
}


# ═══════════════════════════════════════════════════════════════════════════════
# PERSISTENT MEMORY — JSON file, cross-session, multilingual
# ═══════════════════════════════════════════════════════════════════════════════
class MemoryManager:
    """
    Persistent JSON memory — saves user info across sessions.
    Mark-XXX style: 2-stage update (check YES/NO first, then extract).
    Keys: name, job, city, language, hobbies, preferences + custom facts.
    """
    def __init__(self):
        self._path = MEMORY
        self._data = self._load()

    def _load(self):
        try:
            if os.path.exists(self._path):
                with open(self._path, encoding='utf-8') as f:
                    return json.load(f)
        except Exception:
            pass
        return {
            "user": {},
            "facts": [],
            "preferences": {},
            "last_updated": None,
            "sessions": 0,
        }

    def save(self):
        try:
            self._data["last_updated"] = datetime.now().isoformat()
            json.dump(self._data, open(self._path, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        except Exception:
            pass

    def new_session(self):
        self._data["sessions"] = self._data.get("sessions", 0) + 1
        self.save()

    def set(self, key, value, category="user"):
        """Set a memory value. category: user / preferences / facts"""
        if category == "facts":
            facts = self._data.setdefault("facts", [])
            # Avoid duplicates
            if not any(f.get("key") == key for f in facts):
                facts.append({"key": key, "value": value, "ts": datetime.now().isoformat()})
            else:
                for f in facts:
                    if f.get("key") == key:
                        f["value"] = value
                        break
        else:
            self._data.setdefault(category, {})[key] = value
        self.save()
        return f"Memory saved: {key} = {value}"

    def get(self, key=None, category="user"):
        if key:
            if category == "facts":
                for f in self._data.get("facts", []):
                    if f.get("key") == key:
                        return f.get("value")
            return self._data.get(category, {}).get(key)
        return self._data.get(category, {})

    def get_context_string(self):
        """Returns a formatted memory summary for AI system prompt injection."""
        parts = []
        user = self._data.get("user", {})
        if user:
            parts.append("USER INFO: " + ", ".join(f"{k}={v}" for k, v in user.items()))
        prefs = self._data.get("preferences", {})
        if prefs:
            parts.append("PREFERENCES: " + ", ".join(f"{k}={v}" for k, v in prefs.items()))
        facts = self._data.get("facts", [])
        if facts:
            parts.append("KNOWN FACTS: " + "; ".join(f"{f['key']}={f['value']}" for f in facts[:10]))
        sessions = self._data.get("sessions", 0)
        parts.append(f"SESSIONS: {sessions}")
        return "\n".join(parts) if parts else "No memory yet."

    def get_all(self):
        return json.dumps(self._data, ensure_ascii=False, indent=2)

    def delete(self, key, category="user"):
        if category == "facts":
            self._data["facts"] = [f for f in self._data.get("facts", []) if f.get("key") != key]
        else:
            self._data.get(category, {}).pop(key, None)
        self.save()
        return f"Memory deleted: {key}"

    def clear_all(self):
        self._data = {"user": {}, "facts": [], "preferences": {}, "sessions": self._data.get("sessions", 0)}
        self.save()
        return "All memory cleared."


# ═══════════════════════════════════════════════════════════════════════════════
# TASK QUEUE — Priority queue with UUID, cancel, threading
# ═══════════════════════════════════════════════════════════════════════════════
import queue

class TaskPriority:
    HIGH   = 0
    NORMAL = 1
    LOW    = 2

class Task:
    def __init__(self, name, payload, priority=TaskPriority.NORMAL):
        self.id        = str(uuid.uuid4())[:8]
        self.name      = name
        self.payload   = payload
        self.priority  = priority
        self.status    = "queued"   # queued / running / done / cancelled / failed
        self.result    = None
        self.created   = datetime.now().isoformat()
        self.retries   = 0

    def to_dict(self):
        return {
            "id": self.id, "name": self.name,
            "priority": self.priority, "status": self.status,
            "result": str(self.result)[:200] if self.result else None,
            "created": self.created, "retries": self.retries,
        }

class TaskQueue:
    """
    Priority task queue.
    Supports: enqueue, cancel, list, clear.
    """
    def __init__(self):
        self._q       = queue.PriorityQueue()
        self._tasks   = {}   # id → Task
        self._counter = 0    # tiebreaker for same priority
        self._lock    = threading.Lock()

    def enqueue(self, name, payload, priority=TaskPriority.NORMAL):
        t = Task(name, payload, priority)
        with self._lock:
            self._counter += 1
            self._q.put((priority, self._counter, t))
            self._tasks[t.id] = t
        return t

    def get_next(self, block=False, timeout=None):
        try:
            _, _, task = self._q.get(block=block, timeout=timeout)
            if task.status == "cancelled":
                return None  # skip
            task.status = "running"
            return task
        except queue.Empty:
            return None

    def cancel(self, task_id):
        with self._lock:
            t = self._tasks.get(task_id)
            if t:
                t.status = "cancelled"
                return f"Task {task_id} cancelled"
            return f"Task {task_id} not found"

    def list_tasks(self):
        with self._lock:
            return [t.to_dict() for t in self._tasks.values()]

    def clear(self):
        with self._lock:
            for t in self._tasks.values():
                t.status = "cancelled"
            self._tasks.clear()
        while not self._q.empty():
            try: self._q.get_nowait()
            except: break
        return "All tasks cleared"

    def get_status(self, task_id):
        with self._lock:
            t = self._tasks.get(task_id)
            return t.to_dict() if t else {"error": "Not found"}


# ═══════════════════════════════════════════════════════════════════════════════
# ERROR HANDLER — RETRY / SKIP / REPLAN / ABORT
# ═══════════════════════════════════════════════════════════════════════════════
class ErrorHandler:
    """
    Decides what to do when a task step fails.
    Actions: RETRY (up to 3x) / SKIP (continue next step) / REPLAN / ABORT
    """
    MAX_RETRIES = 3

    def decide(self, task_name, step_desc, error_msg, retry_count=0):
        """
        Returns: "RETRY" | "SKIP" | "REPLAN" | "ABORT"
        Logic:
          - Timeout/network: RETRY (up to 3x)
          - Not found / unavailable: SKIP
          - Critical (delete/format/crash): ABORT
          - Complex logic errors: REPLAN
        """
        err_l   = error_msg.lower()
        step_l  = step_desc.lower()

        # ABORT conditions — irreversible or dangerous
        if any(k in err_l for k in ["access denied", "permission denied", "critical", "fatal",
                                      "system32", "format", "diskpart"]):
            return "ABORT"

        # RETRY conditions — transient errors
        if retry_count < self.MAX_RETRIES:
            if any(k in err_l for k in ["timeout", "timed out", "connection", "unavailable",
                                          "not responding", "network", "server error"]):
                return "RETRY"

        # SKIP conditions — element/app not found
        if any(k in err_l for k in ["not found", "no window", "element not found",
                                      "not installed", "not running", "no results"]):
            return "SKIP"

        # REPLAN — logic error, need new approach
        if any(k in err_l for k in ["wrong", "unexpected", "failed", "error",
                                      "exception", "invalid"]) and retry_count >= 1:
            return "REPLAN"

        # Default: RETRY if haven't exceeded limit
        if retry_count < self.MAX_RETRIES:
            return "RETRY"

        return "SKIP"

    def generate_fix(self, step_desc, error_msg, tool_name, tool_args):
        """
        Generate alternative approach when step fails.
        Returns (new_tool_name, new_args) or None if can't fix.
        """
        err_l = error_msg.lower()
        step_l = step_desc.lower()

        # Can't find window — try focus first
        if "not found" in err_l and tool_name in ("find_and_click_element", "type_in_element"):
            app_name = tool_args.get("window_title", "")
            if app_name:
                return ("focus_window", {"title": app_name})

        # Keyboard type failed — try clipboard paste
        if tool_name == "keyboard_type" and "error" in err_l:
            text = tool_args.get("text", "")
            return ("keyboard_paste_text", {"text": text})

        # Click failed — try keyboard shortcut
        if tool_name == "mouse_click" and "error" in err_l:
            return ("keyboard_press", {"key": "enter"})

        # Shell command timed out — try shorter version
        if tool_name == "run_shell_command" and "timed out" in err_l:
            cmd = tool_args.get("command", "")
            if cmd:
                return ("run_shell_command", {"command": cmd[:100]})

        return None


# ═══════════════════════════════════════════════════════════════════════════════
# FILE CONTROLLER — Dedicated file management
# ═══════════════════════════════════════════════════════════════════════════════
class FileController:
    """
    Full file management: write, read, list, delete, move, copy, find, disk_usage.
    Mark-XXX style file_controller.py — but integrated in Python.
    """
    DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
    DOCS    = os.path.join(os.path.expanduser("~"), "Documents")
    DOWN    = os.path.join(os.path.expanduser("~"), "Downloads")

    def _resolve(self, path):
        """Resolve path — supports ~, relative, Desktop/, etc."""
        if not path:
            return self.DESKTOP
        p = os.path.expanduser(path)
        if not os.path.isabs(p):
            # Check common shortcuts
            lower = path.lower()
            if lower.startswith("desktop"):
                p = os.path.join(self.DESKTOP, path[7:].lstrip("/\\"))
            elif lower.startswith("documents") or lower.startswith("docs"):
                p = os.path.join(self.DOCS, re.sub(r'^(documents?|docs)', '', path, flags=re.I).lstrip("/\\"))
            elif lower.startswith("downloads"):
                p = os.path.join(self.DOWN, path[9:].lstrip("/\\"))
            else:
                p = os.path.join(os.path.expanduser("~"), path)
        return p

    def write_file(self, path, content, mode="w"):
        """Write content to file. mode: w (overwrite) or a (append)."""
        try:
            p = self._resolve(path)
            os.makedirs(os.path.dirname(p) if os.path.dirname(p) else '.', exist_ok=True)
            with open(p, mode, encoding='utf-8') as f:
                f.write(content)
            return f"File written: {p} ({len(content)} chars)"
        except Exception as e:
            return f"write_file error: {e}"

    def read_file(self, path, max_chars=5000):
        """Read file content."""
        try:
            p = self._resolve(path)
            if not os.path.exists(p):
                return f"File not found: {p}"
            size = os.path.getsize(p)
            with open(p, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read(max_chars)
            if size > max_chars:
                content += f"\n... [truncated — {size} bytes total]"
            return f"FILE: {p}\n{content}"
        except Exception as e:
            return f"read_file error: {e}"

    def list_files(self, path="", pattern="*", show_hidden=False):
        """List files in a directory."""
        try:
            p = self._resolve(path) if path else os.path.expanduser("~")
            if not os.path.isdir(p):
                return f"Not a directory: {p}"
            items = []
            for item in sorted(glob.glob(os.path.join(p, pattern))):
                name = os.path.basename(item)
                if not show_hidden and name.startswith('.'):
                    continue
                stat = os.stat(item)
                kind = "DIR" if os.path.isdir(item) else "FILE"
                size = f"{stat.st_size:,}B" if kind == "FILE" else ""
                items.append(f"[{kind}] {name} {size}".strip())
            return f"LISTING: {p}\n" + "\n".join(items[:50]) if items else f"Empty: {p}"
        except Exception as e:
            return f"list_files error: {e}"

    def delete_file(self, path, confirm=True):
        """Delete file or empty directory."""
        try:
            p = self._resolve(path)
            if not os.path.exists(p):
                return f"Not found: {p}"
            # Safety: never delete system paths
            blocked = ["system32", "windows", "program files", "appdata\\roaming\\microsoft"]
            if any(b in p.lower() for b in blocked):
                return f"BLOCKED: Cannot delete system path: {p}"
            if os.path.isdir(p):
                shutil.rmtree(p)
                return f"Directory deleted: {p}"
            else:
                os.remove(p)
                return f"File deleted: {p}"
        except Exception as e:
            return f"delete_file error: {e}"

    def move_file(self, src, dst):
        """Move/rename file or directory."""
        try:
            s = self._resolve(src)
            d = self._resolve(dst)
            os.makedirs(os.path.dirname(d) if os.path.dirname(d) else '.', exist_ok=True)
            shutil.move(s, d)
            return f"Moved: {s} → {d}"
        except Exception as e:
            return f"move_file error: {e}"

    def copy_file(self, src, dst):
        """Copy file or directory."""
        try:
            s = self._resolve(src)
            d = self._resolve(dst)
            os.makedirs(os.path.dirname(d) if os.path.dirname(d) else '.', exist_ok=True)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
            return f"Copied: {s} → {d}"
        except Exception as e:
            return f"copy_file error: {e}"

    def find_files(self, name_pattern, search_dir="", file_type=""):
        """Find files matching pattern. Optionally filter by extension."""
        try:
            base = self._resolve(search_dir) if search_dir else os.path.expanduser("~")
            results = []
            pattern = f"**/{name_pattern}" if "**" not in name_pattern else name_pattern
            for p in Path(base).glob(pattern):
                if file_type and not str(p).lower().endswith(file_type.lower()):
                    continue
                results.append(str(p))
                if len(results) >= 30:
                    break
            if not results:
                return f"No files found matching '{name_pattern}' in {base}"
            return "FOUND:\n" + "\n".join(results)
        except Exception as e:
            return f"find_files error: {e}"

    def disk_usage(self, path=""):
        """Get disk usage stats for a path."""
        try:
            p = self._resolve(path) if path else "C:/"
            usage = shutil.disk_usage(p)
            total_gb = usage.total / 1e9
            used_gb  = usage.used  / 1e9
            free_gb  = usage.free  / 1e9
            pct      = (usage.used / usage.total) * 100
            return (f"DISK: {p}\n"
                    f"Total: {total_gb:.1f} GB\n"
                    f"Used:  {used_gb:.1f} GB ({pct:.0f}%)\n"
                    f"Free:  {free_gb:.1f} GB")
        except Exception as e:
            return f"disk_usage error: {e}"

    def create_folder(self, path):
        """Create a new directory."""
        try:
            p = self._resolve(path)
            os.makedirs(p, exist_ok=True)
            return f"Folder created: {p}"
        except Exception as e:
            return f"create_folder error: {e}"

    def get_file_info(self, path):
        """Get detailed info about a file."""
        try:
            p = self._resolve(path)
            if not os.path.exists(p):
                return f"Not found: {p}"
            stat = os.stat(p)
            info = {
                "path":     p,
                "type":     "directory" if os.path.isdir(p) else "file",
                "size":     f"{stat.st_size:,} bytes",
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "created":  datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
            }
            return json.dumps(info, indent=2)
        except Exception as e:
            return f"get_file_info error: {e}"


# ═══════════════════════════════════════════════════════════════════════════════
# BROWSER CONTROLLER — Playwright real browser automation
# ═══════════════════════════════════════════════════════════════════════════════
class BrowserController:
    """
    Real browser automation via Playwright.
    Supports: go_to, click, type, scroll, get_text, press, screenshot, evaluate.
    Falls back to Chrome subprocess if Playwright not installed.
    """
    def __init__(self):
        self._pw   = None
        self._br   = None
        self._page = None

    def _ensure(self):
        """Start Playwright browser if not already running."""
        if not PLAYWRIGHT:
            return False
        if self._pw is None:
            try:
                self._pw = sync_playwright().start()
                self._br = self._pw.chromium.launch(headless=False, args=["--start-maximized"])
                self._page = self._br.new_page()
                return True
            except Exception as e:
                self._pw = None
                return False
        if self._page is None or self._page.is_closed():
            try:
                self._page = self._br.new_page()
            except Exception:
                return False
        return True

    def browser_goto(self, url):
        """Navigate to a URL in the browser."""
        if not url.startswith("http"):
            url = "https://" + url
        if not self._ensure():
            # Fallback: open in system browser
            webbrowser.open(url)
            return f"Opened in system browser: {url}"
        try:
            self._page.goto(url, timeout=15000)
            return f"Navigated to: {url}"
        except Exception as e:
            return f"browser_goto error: {e}"

    def browser_click(self, selector="", text="", x=None, y=None):
        """Click element by CSS selector, text content, or coordinates."""
        if not self._ensure():
            return "Playwright not available"
        try:
            if selector:
                self._page.click(selector, timeout=8000)
                return f"Clicked selector: {selector}"
            elif text:
                self._page.get_by_text(text).first.click(timeout=8000)
                return f"Clicked text: {text}"
            elif x is not None and y is not None:
                self._page.mouse.click(float(x), float(y))
                return f"Clicked at ({x}, {y})"
            return "No selector/text/coords provided"
        except Exception as e:
            return f"browser_click error: {e}"

    def browser_type(self, selector="", text="", clear_first=True):
        """Type text into a browser input field."""
        if not self._ensure():
            return "Playwright not available"
        try:
            if clear_first:
                self._page.fill(selector, text, timeout=8000)
            else:
                self._page.type(selector, text, timeout=8000)
            return f"Typed in '{selector}': {text[:50]}"
        except Exception as e:
            return f"browser_type error: {e}"

    def browser_scroll(self, direction="down", amount=300):
        """Scroll the browser page."""
        if not self._ensure():
            return "Playwright not available"
        try:
            dy = int(amount) if direction == "down" else -int(amount)
            self._page.mouse.wheel(0, dy)
            return f"Scrolled {direction} by {amount}px"
        except Exception as e:
            return f"browser_scroll error: {e}"

    def browser_get_text(self, selector="body"):
        """Get text content from browser page or element."""
        if not self._ensure():
            return "Playwright not available"
        try:
            if selector == "body" or not selector:
                text = self._page.inner_text("body")
            else:
                text = self._page.inner_text(selector, timeout=5000)
            return f"PAGE TEXT:\n{text[:3000]}"
        except Exception as e:
            return f"browser_get_text error: {e}"

    def browser_press(self, key):
        """Press a keyboard key in the browser."""
        if not self._ensure():
            return "Playwright not available"
        try:
            self._page.keyboard.press(key)
            return f"Pressed: {key}"
        except Exception as e:
            return f"browser_press error: {e}"

    def browser_screenshot(self):
        """Take screenshot of the browser page."""
        if not self._ensure():
            return "Playwright not available"
        try:
            path = os.path.join(os.path.expanduser("~"), "Desktop", f"browser_{int(time.time())}.png")
            self._page.screenshot(path=path)
            return f"Browser screenshot saved: {path}"
        except Exception as e:
            return f"browser_screenshot error: {e}"

    def browser_evaluate(self, js_code):
        """Execute JavaScript in the browser page."""
        if not self._ensure():
            return "Playwright not available"
        try:
            result = self._page.evaluate(js_code)
            return f"JS result: {json.dumps(result)[:500]}"
        except Exception as e:
            return f"browser_evaluate error: {e}"

    def browser_get_url(self):
        """Get current browser URL."""
        if not self._ensure():
            return "Playwright not available"
        try:
            return f"CURRENT URL: {self._page.url}"
        except Exception as e:
            return f"browser_get_url error: {e}"

    def browser_wait_for(self, selector="", text="", timeout_ms=8000):
        """Wait for element or text to appear."""
        if not self._ensure():
            return "Playwright not available"
        try:
            if selector:
                self._page.wait_for_selector(selector, timeout=timeout_ms)
                return f"Element appeared: {selector}"
            elif text:
                self._page.wait_for_function(
                    f"document.body.innerText.includes('{text}')",
                    timeout=timeout_ms
                )
                return f"Text appeared: {text}"
            return "No selector/text provided"
        except Exception as e:
            return f"browser_wait_for error: {e}"

    def browser_close(self):
        """Close the browser."""
        try:
            if self._page and not self._page.is_closed():
                self._page.close()
            if self._br:
                self._br.close()
            if self._pw:
                self._pw.stop()
            self._pw = self._br = self._page = None
            return "Browser closed"
        except Exception as e:
            return f"browser_close error: {e}"


# ═══════════════════════════════════════════════════════════════════════════════
# DESKTOP MANAGER — Organize, clean, wallpaper, stats
# ═══════════════════════════════════════════════════════════════════════════════
class DesktopManager:
    """
    Desktop organization:
    - organize_by_type: sorts files into folders (Images, Documents, etc.)
    - organize_by_date: sorts files into YYYY-MM folders
    - clean_desktop: archives old files to a folder
    - set_wallpaper: change desktop wallpaper
    - desktop_stats: count files/folders on desktop
    """
    DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")

    TYPE_MAP = {
        "Images":    [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico"],
        "Videos":    [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"],
        "Music":     [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
        "Documents": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".rtf"],
        "Archives":  [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"],
        "Code":      [".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".java", ".cpp", ".c"],
        "Shortcuts": [".lnk", ".url"],
    }

    def organize_by_type(self, path=""):
        """Organize desktop files into type-based subfolders."""
        try:
            base = path or self.DESKTOP
            moved = []
            for item in os.listdir(base):
                item_path = os.path.join(base, item)
                if os.path.isdir(item_path):
                    continue
                ext = os.path.splitext(item)[1].lower()
                folder = "Others"
                for cat, exts in self.TYPE_MAP.items():
                    if ext in exts:
                        folder = cat
                        break
                dest_dir = os.path.join(base, folder)
                os.makedirs(dest_dir, exist_ok=True)
                dest_path = os.path.join(dest_dir, item)
                # Don't overwrite
                if not os.path.exists(dest_path):
                    shutil.move(item_path, dest_path)
                    moved.append(f"{item} → {folder}/")
            return f"Organized {len(moved)} files:\n" + "\n".join(moved[:20]) if moved else "No files to organize"
        except Exception as e:
            return f"organize_by_type error: {e}"

    def organize_by_date(self, path=""):
        """Organize files into YYYY-MM date folders."""
        try:
            base = path or self.DESKTOP
            moved = []
            for item in os.listdir(base):
                item_path = os.path.join(base, item)
                if os.path.isdir(item_path):
                    continue
                mtime = os.path.getmtime(item_path)
                folder = datetime.fromtimestamp(mtime).strftime("%Y-%m")
                dest_dir = os.path.join(base, folder)
                os.makedirs(dest_dir, exist_ok=True)
                dest_path = os.path.join(dest_dir, item)
                if not os.path.exists(dest_path):
                    shutil.move(item_path, dest_path)
                    moved.append(f"{item} → {folder}/")
            return f"Organized {len(moved)} files by date:\n" + "\n".join(moved[:20]) if moved else "Nothing to organize"
        except Exception as e:
            return f"organize_by_date error: {e}"

    def clean_desktop(self, archive_name="Desktop_Archive"):
        """Archive old desktop files to a dated folder."""
        try:
            base = self.DESKTOP
            arch_dir = os.path.join(base, f"{archive_name}_{datetime.now().strftime('%Y%m%d')}")
            os.makedirs(arch_dir, exist_ok=True)
            moved = []
            for item in os.listdir(base):
                item_path = os.path.join(base, item)
                if os.path.isdir(item_path):
                    continue
                ext = os.path.splitext(item)[1].lower()
                if ext in [".lnk", ".url"]:
                    continue  # keep shortcuts
                dest = os.path.join(arch_dir, item)
                if not os.path.exists(dest):
                    shutil.move(item_path, dest)
                    moved.append(item)
            return f"Archived {len(moved)} files to {arch_dir}" if moved else "Desktop already clean"
        except Exception as e:
            return f"clean_desktop error: {e}"

    def desktop_stats(self):
        """Count files and folders on desktop."""
        try:
            items  = os.listdir(self.DESKTOP)
            files  = [i for i in items if os.path.isfile(os.path.join(self.DESKTOP, i))]
            dirs   = [i for i in items if os.path.isdir(os.path.join(self.DESKTOP, i))]
            exts   = {}
            for f in files:
                e = os.path.splitext(f)[1].lower() or "(no ext)"
                exts[e] = exts.get(e, 0) + 1
            top_ext = sorted(exts.items(), key=lambda x: -x[1])[:5]
            return (f"DESKTOP STATS:\n"
                    f"Files: {len(files)}\nFolders: {len(dirs)}\n"
                    f"Top types: {', '.join(f'{e}({n})' for e,n in top_ext)}")
        except Exception as e:
            return f"desktop_stats error: {e}"

    def set_wallpaper(self, path_or_url):
        """Set desktop wallpaper from local path or URL."""
        try:
            img_path = path_or_url
            # If URL — download it first
            if path_or_url.startswith("http"):
                import urllib.request
                tmp = os.path.join(os.environ.get("TEMP", os.getcwd()), "jarvis_wallpaper.jpg")
                urllib.request.urlretrieve(path_or_url, tmp)
                img_path = tmp

            img_path = os.path.abspath(img_path)
            if not os.path.exists(img_path):
                return f"Image not found: {img_path}"

            # Windows SPI_SETDESKWALLPAPER
            import ctypes
            result = ctypes.windll.user32.SystemParametersInfoW(20, 0, img_path, 3)
            if result:
                return f"Wallpaper set: {img_path}"
            else:
                return "Failed to set wallpaper (SPI error)"
        except Exception as e:
            return f"set_wallpaper error: {e}"


# ═══════════════════════════════════════════════════════════════════════════════
# REMINDER SYSTEM — Windows Task Scheduler integration
# ═══════════════════════════════════════════════════════════════════════════════
class ReminderManager:
    """
    Windows Task Scheduler-based reminders.
    Create, list, delete scheduled reminders.
    Falls back to a simple timed notification if Task Scheduler fails.
    """
    PREFIX = "JARVIS_Reminder_"

    def set_reminder(self, message, when_str):
        """
        Set a reminder. when_str examples:
        - "in 5 minutes"
        - "at 14:30"
        - "tomorrow 09:00"
        - "2024-12-25 08:00"
        """
        try:
            run_time = self._parse_time(when_str)
            if not run_time:
                return f"Could not parse time: '{when_str}'"

            task_name = f"{self.PREFIX}{uuid.uuid4().hex[:8]}"
            time_str  = run_time.strftime("%H:%M")
            date_str  = run_time.strftime("%Y/%m/%d")

            # PowerShell notification script
            ps_notify = (
                f"Add-Type -AssemblyName System.Windows.Forms;"
                f"[System.Windows.Forms.MessageBox]::Show('{message}', 'JARVIS Reminder', "
                f"[System.Windows.Forms.MessageBoxButtons]::OK, "
                f"[System.Windows.Forms.MessageBoxIcon]::Information)"
            )
            # Escape for XML
            ps_clean = message.replace("'", "").replace('"', "")

            # Create task via schtasks
            cmd = (
                f'schtasks /create /tn "{task_name}" /tr '
                f'"powershell -WindowStyle Hidden -Command \\"'
                f'Add-Type -AssemblyName System.Windows.Forms; '
                f'[System.Windows.Forms.MessageBox]::Show(\\"{ps_clean}\\", \\"JARVIS Reminder\\")\\"" '
                f'/sc once /sd {date_str} /st {time_str} /f'
            )
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return f"Reminder set: '{message}' at {run_time.strftime('%Y-%m-%d %H:%M')}"
            else:
                # Fallback: threading-based reminder
                delay = (run_time - datetime.now()).total_seconds()
                if delay > 0:
                    threading.Timer(delay, self._notify, args=[message]).start()
                    return f"Reminder set (in-memory): '{message}' in {int(delay)}s"
                return f"Time is in the past: {run_time}"
        except Exception as e:
            return f"set_reminder error: {e}"

    def _parse_time(self, text):
        """Parse natural time expressions to datetime."""
        now = datetime.now()
        text = text.strip().lower()

        # "in X minutes/hours"
        m = re.match(r"in (\d+)\s*(min|minute|hour|hr|second|sec)", text)
        if m:
            val = int(m.group(1))
            unit = m.group(2)
            if unit.startswith("h"):
                return datetime.fromtimestamp(now.timestamp() + val * 3600)
            elif unit.startswith("s"):
                return datetime.fromtimestamp(now.timestamp() + val)
            else:
                return datetime.fromtimestamp(now.timestamp() + val * 60)

        # "at HH:MM" or "HH:MM"
        m = re.search(r"(\d{1,2}):(\d{2})", text)
        if m:
            h, mn = int(m.group(1)), int(m.group(2))
            dt = now.replace(hour=h, minute=mn, second=0, microsecond=0)
            if "tomorrow" in text:
                from datetime import timedelta
                dt += timedelta(days=1)
            elif dt <= now:
                from datetime import timedelta
                dt += timedelta(days=1)
            return dt

        # Full date "YYYY-MM-DD HH:MM"
        try:
            return datetime.strptime(text, "%Y-%m-%d %H:%M")
        except ValueError:
            pass

        return None

    def _notify(self, message):
        """Show notification via PowerShell."""
        try:
            ps = (
                f'Add-Type -AssemblyName System.Windows.Forms; '
                f'[System.Windows.Forms.MessageBox]::Show("{message}", "JARVIS Reminder")'
            )
            subprocess.Popen(['powershell', '-WindowStyle', 'Hidden', '-Command', ps])
        except Exception:
            pass

    def list_reminders(self):
        """List all JARVIS reminders in Task Scheduler."""
        try:
            cmd = f'schtasks /query /fo csv /nh | findstr /i "{self.PREFIX}"'
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=8)
            lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
            if not lines:
                return "No reminders set."
            tasks = []
            for line in lines[:20]:
                parts = line.strip('"').split('","')
                if parts:
                    tasks.append(f"• {parts[0]} — {parts[1] if len(parts) > 1 else ''}")
            return "REMINDERS:\n" + "\n".join(tasks)
        except Exception as e:
            return f"list_reminders error: {e}"

    def delete_reminder(self, task_name_or_all=""):
        """Delete a reminder or all JARVIS reminders."""
        try:
            if task_name_or_all.lower() == "all":
                cmd = f'schtasks /delete /tn "{self.PREFIX}*" /f'
                subprocess.run(cmd, shell=True, capture_output=True, timeout=8)
                return "All JARVIS reminders deleted."
            else:
                tn = task_name_or_all if task_name_or_all.startswith(self.PREFIX) else f"{self.PREFIX}{task_name_or_all}"
                cmd = f'schtasks /delete /tn "{tn}" /f'
                r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=8)
                return f"Deleted: {tn}" if r.returncode == 0 else f"Not found: {tn}"
        except Exception as e:
            return f"delete_reminder error: {e}"


# ═══════════════════════════════════════════════════════════════════════════════
# PYTHON TOOLS — Har tool ek self-contained Python function hai
# Gemini sirf params extract karta hai, baaki sab Python handle karta hai
# New tool add karna: function banao + PythonTools.REGISTRY mein register karo
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# PYTHON TOOLS — Screen-aware, self-contained automation
# Each tool: checks window state → acts → returns result
# No blind execution. Every tool knows what's on screen before acting.
# Add new tool: 1) write function  2) add to REGISTRY  3) add to skillsDB.js
# ═══════════════════════════════════════════════════════════════════════════════

class PythonTools:

    # ── Shared helpers ────────────────────────────────────────────────────────
    @staticmethod
    def _is_window_open(title_fragment: str) -> bool:
        """Return True if any open window title contains title_fragment."""
        if GW:
            try:
                return any(
                    title_fragment.lower() in (w.title or '').lower()
                    for w in gw.getAllWindows()
                    if w.title
                )
            except Exception:
                pass
        # Fallback: tasklist
        try:
            r = subprocess.run(
                f'tasklist /fi "imagename eq {title_fragment}.exe" /fo csv /nh',
                shell=True, capture_output=True, text=True, timeout=4,
            )
            return title_fragment.lower() in r.stdout.lower()
        except Exception:
            return False

    @staticmethod
    def _focus_window(title_fragment: str) -> bool:
        """Focus an existing window. Return True on success."""
        if GW:
            try:
                wins = [w for w in gw.getAllWindows()
                        if title_fragment.lower() in (w.title or '').lower()]
                if wins:
                    w = wins[0]
                    if w.isMinimized:
                        w.restore()
                        time.sleep(0.3)
                    w.activate()
                    time.sleep(0.4)
                    return True
            except Exception:
                pass
        # PowerShell fallback
        try:
            ps = f'$wsh=New-Object -ComObject WScript.Shell; $wsh.AppActivate("{title_fragment}")'
            subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                           capture_output=True, timeout=5)
            time.sleep(0.4)
            return True
        except Exception:
            return False

    @staticmethod
    def _chrome_ready() -> str:
        """
        Ensure Chrome is open and focused.
        Returns: 'focused' | 'opened' | 'error'
        """
        if not AG:
            return 'error'

        # Already open → just focus
        if PythonTools._is_window_open('Chrome') or PythonTools._is_window_open('chrome'):
            ok = PythonTools._focus_window('Chrome')
            if ok:
                print("[PythonTools] Chrome already open → focused")
                return 'focused'

        # Not open → open via Start Menu
        print("[PythonTools] Chrome not open → opening via Start Menu")
        try:
            pyautogui.press('win')
            time.sleep(0.7)
            pyautogui.write('Chrome', interval=0.05)
            time.sleep(0.6)
            pyautogui.press('enter')
            time.sleep(2.8)   # Chrome needs time to load
            return 'opened'
        except Exception as e:
            print(f"[PythonTools] Chrome open error: {e}")
            return 'error'

    @staticmethod
    def _address_bar_search(query: str) -> bool:
        """
        Open Chrome address bar and type a search query.
        Returns True on success.
        """
        if not AG:
            return False
        try:
            pyautogui.hotkey('ctrl', 'l')   # Focus address bar
            time.sleep(0.45)
            pyautogui.hotkey('ctrl', 'a')   # Clear any existing text
            time.sleep(0.15)
            pyautogui.write(query, interval=0.04)
            time.sleep(0.3)
            pyautogui.press('enter')
            time.sleep(1.6)   # Page load
            return True
        except Exception as e:
            print(f"[PythonTools] address_bar_search error: {e}")
            return False

    # ── REGISTRY ─────────────────────────────────────────────────────────────
    # Tool add karne ka tarika:
    # 1) Is class mein @staticmethod function banao  (args: dict) -> str
    # 2) REGISTRY mein register karo: 'tool_id': your_function
    # 3) skillsDB.js mein PYTHON_TOOLS mein entry banao
    # Example:
    #   @staticmethod
    #   def my_tool(args: dict) -> str:
    #       city = args.get('city', 'Pakistan')
    #       # ... do automation ...
    #       return "Done, Sir."
    #   REGISTRY = { 'my_tool': my_tool }
    REGISTRY: dict = {}

    @classmethod
    def execute(cls, tool_name: str, args: dict) -> str:
        fn = cls.REGISTRY.get(tool_name)
        if fn is None:
            return f"No Python tool registered for '{tool_name}'. Add it in PythonTools.REGISTRY and skillsDB.js."
        try:
            return fn(args)
        except Exception as e:
            return f"Python tool '{tool_name}' crashed: {e}"



# ═══════════════════════════════════════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════════════════════════════════════
class Config:
    def __init__(self):
        self._d = {"website_url": ""}
        try:
            if os.path.exists(CFG): self._d.update(json.load(open(CFG)))
        except: pass
    def save(self):
        try: json.dump(self._d, open(CFG,"w"), indent=2)
        except: pass
    @property
    def website_url(self): return self._d.get("website_url","")
    @website_url.setter
    def website_url(self, v): self._d["website_url"]=v; self.save()


# ═══════════════════════════════════════════════════════════════════════════════
# SYSTEM CONTROLLER — All PC tools (original + new)
# ═══════════════════════════════════════════════════════════════════════════════
class SysCtrl:
    AM = {
        "chrome":[r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                  os.path.join(os.getenv("LOCALAPPDATA",""),r"Google\Chrome\Application\chrome.exe")],
        "google chrome":[r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                         r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
        "firefox":[r"C:\Program Files\Mozilla Firefox\firefox.exe"],
        "notepad":["notepad.exe"],"calculator":["calc.exe"],"paint":["mspaint.exe"],
        "explorer":["explorer.exe"],"file explorer":["explorer.exe"],
        "task manager":["taskmgr.exe"],"cmd":["cmd.exe"],"powershell":["powershell.exe"],
        "spotify":[os.path.join(os.getenv("APPDATA",""),r"Spotify\Spotify.exe")],
        "vlc":[r"C:\Program Files\VideoLAN\VLC\vlc.exe"],
        "vscode":[os.path.join(os.getenv("LOCALAPPDATA",""),r"Programs\Microsoft VS Code\Code.exe")],
        "vs code":[os.path.join(os.getenv("LOCALAPPDATA",""),r"Programs\Microsoft VS Code\Code.exe")],
        "word":[r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"],
        "excel":[r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE"],
        "powerpoint":[r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE"],
        "whatsapp":[
            os.path.join(os.getenv("LOCALAPPDATA",""),r"WhatsApp\WhatsApp.exe"),
            os.path.join(os.getenv("APPDATA",""),r"WhatsApp\WhatsApp.exe"),
        ],
        "telegram":[
            os.path.join(os.getenv("APPDATA",""),r"Telegram Desktop\Telegram.exe"),
            os.path.join(os.getenv("LOCALAPPDATA",""),r"Telegram Desktop\Telegram.exe"),
        ],
        "discord":[os.path.join(os.getenv("LOCALAPPDATA",""),r"Discord\Update.exe")],
        "zoom":[os.path.join(os.getenv("APPDATA",""),r"Zoom\bin\Zoom.exe")],
        "slack":[os.path.join(os.getenv("APPDATA",""),r"Slack\slack.exe")],
        "steam":[r"C:\Program Files (x86)\Steam\Steam.exe"],
        "obs":[r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"],
        "edge":[r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    }

    def __init__(self):
        self.file_ctrl   = FileController()
        self.browser     = BrowserController()
        self.desktop_mgr = DesktopManager()
        self.reminder    = ReminderManager()
        self.memory      = MemoryManager()
        self.task_queue  = TaskQueue()
        self.err_handler = ErrorHandler()

    def _chrome(self, url):
        for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                  os.path.join(os.getenv("LOCALAPPDATA",""),r"Google\Chrome\Application\chrome.exe")]:
            if os.path.exists(p): subprocess.Popen([p, url]); return
        webbrowser.open(url)

    def open_application(self, name):
        nl = name.lower()
        for key, paths in self.AM.items():
            if key in nl:
                for p in paths:
                    if os.path.exists(p): subprocess.Popen([p]); return f"Opened {name}"
                try: subprocess.Popen(key, shell=True); return f"Launched {name}"
                except: pass
        try: subprocess.Popen(name, shell=True); return f"Launched {name}"
        except Exception as e: return f"Error: {e}"

    def open_url(self, url):
        if not url.startswith("http"): url = "https://" + url
        self._chrome(url); return f"Opened {url}"

    def search_youtube(self, q):
        self._chrome(f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}")
        return f"YouTube search: {q}"

    def mouse_move(self, x, y):
        if not AG: return "PyAutoGUI unavailable"
        try:
            pyautogui.moveTo(int(float(x)), int(float(y)), duration=0.15)
            return f"Mouse moved to ({x}, {y})"
        except Exception as e: return f"mouse_move error: {e}"

    def mouse_click(self, x, y, button="left"):
        if not AG: return "PyAutoGUI unavailable"
        try:
            ix, iy = int(float(x)), int(float(y))
            btn = str(button).lower()
            if btn == "double":
                pyautogui.doubleClick(ix, iy); return f"Double-clicked at ({ix}, {iy})"
            elif btn == "right":
                pyautogui.rightClick(ix, iy);  return f"Right-clicked at ({ix}, {iy})"
            else:
                pyautogui.click(ix, iy);        return f"Left-clicked at ({ix}, {iy})"
        except Exception as e: return f"mouse_click error: {e}"

    def scroll(self, x=None, y=None, direction="down", amount=3):
        if not AG: return "PyAutoGUI unavailable"
        try:
            clicks = max(1, min(20, int(float(amount)) if amount else 3))
            if x is not None and y is not None:
                pyautogui.moveTo(int(float(x)), int(float(y)), duration=0.1)
            scroll_val = -clicks if str(direction).lower() == "down" else clicks
            pyautogui.scroll(scroll_val)
            return f"Scrolled {direction} by {clicks}"
        except Exception as e: return f"scroll error: {e}"

    def keyboard_type(self, text):
        if not AG: return "PyAutoGUI unavailable"
        try:
            if any(ord(c) > 127 for c in text):
                clip_result = self.write_to_clipboard(text)
                if "error" in clip_result.lower(): return clip_result
                pyautogui.hotkey('ctrl', 'v')
                return f"Typed (clipboard): {text[:60]}"
            pyautogui.write(text, interval=0.03)
            return f"Typed: {text}"
        except Exception as e: return f"keyboard_type error: {e}"

    def keyboard_paste_text(self, text):
        """Type text via clipboard — always reliable for any language."""
        result = self.write_to_clipboard(text)
        if "error" in result.lower(): return result
        if AG:
            pyautogui.hotkey('ctrl', 'v')
            return f"Pasted: {text[:60]}"
        return "PyAutoGUI unavailable"

    def keyboard_press(self, key):
        if AG:
            if '+' in key:
                parts = [p.strip() for p in key.split('+')]
                pyautogui.hotkey(*parts); return f"Pressed combo: {key}"
            else:
                pyautogui.press(key); return f"Pressed: {key}"
        return "PyAutoGUI unavailable"

    def take_screenshot(self):
        if AG:
            p = os.path.join(os.path.expanduser("~"), "Desktop", f"jarvis_{int(time.time())}.png")
            pyautogui.screenshot(p); return f"Screenshot saved: {p}"
        return "PyAutoGUI unavailable"

    def get_screenshot_data(self):
        frame = capture_frame(quality=70, max_width=1280)
        if frame: return json.dumps({"data": frame, "format": "jpeg_base64"})
        return json.dumps({"error": "Screen capture unavailable"})

    def get_system_info(self):
        d = {"os": f"{platform.system()} {platform.release()}", "host": socket.gethostname()}
        if PS:
            m = psutil.virtual_memory()
            dp = "C:/" if platform.system() == "Windows" else "/"
            d.update(cpu=f"{psutil.cpu_percent()}%",
                     ram=f"{m.used/1e9:.1f}/{m.total/1e9:.1f}GB",
                     disk=f"{psutil.disk_usage(dp).free/1e9:.1f}GB free")
        return json.dumps(d)

    def run_shell_command(self, cmd):
        # Safety: block dangerous commands
        BLOCKED = ["rm -rf /", "format c:", "diskpart", "del /s /q c:\\windows",
                   "rd /s /q c:\\windows", "shutdown /f", ":(){ :|: & };:"]
        cmd_l = cmd.lower()
        if any(b in cmd_l for b in BLOCKED):
            return f"BLOCKED: Dangerous command refused: {cmd[:80]}"
        try:
            r = subprocess.run(
                cmd, shell=True, capture_output=True, text=True, timeout=15,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if platform.system() == "Windows" else 0
            )
            out = (r.stdout or '').strip()
            err = (r.stderr or '').strip()
            if out and err: return f"{out}\n[STDERR]: {err}"
            return out or err or "Done (no output)"
        except subprocess.TimeoutExpired: return f"Command timed out: {cmd[:60]}"
        except Exception as e: return str(e)

    EXE_MAP = {
        "chrome":"chrome.exe","google chrome":"chrome.exe","firefox":"firefox.exe",
        "edge":"msedge.exe","notepad":"notepad.exe","calculator":"calc.exe",
        "paint":"mspaint.exe","explorer":"explorer.exe","file explorer":"explorer.exe",
        "task manager":"taskmgr.exe","cmd":"cmd.exe","command prompt":"cmd.exe",
        "powershell":"powershell.exe","spotify":"Spotify.exe","vlc":"vlc.exe",
        "vscode":"code.exe","vs code":"code.exe","visual studio code":"code.exe",
        "word":"winword.exe","excel":"excel.exe","powerpoint":"powerpnt.exe",
        "teams":"teams.exe","discord":"discord.exe","slack":"slack.exe",
        "zoom":"zoom.exe","telegram":"telegram.exe","whatsapp":"whatsapp.exe",
    }

    def _get_exe(self, name):
        nl = name.lower()
        for key, val in self.EXE_MAP.items():
            if key in nl: return val
        if name.endswith(".exe"): return name
        return name + ".exe"

    def _is_running(self, exe):
        r = subprocess.run(f'tasklist /fi "imagename eq {exe}" /fo csv /nh',
                           shell=True, capture_output=True, text=True)
        return exe.lower() in r.stdout.lower()

    def _wait_closed(self, exe, timeout=2.5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self._is_running(exe): return True
            time.sleep(0.3)
        return False

    def close_application(self, name):
        exe = self._get_exe(name)
        if GW:
            all_wins = gw.getAllWindows()
            wins = [w for w in all_wins if name.lower() in w.title.lower() and w.title]
            if wins:
                try: wins[0].close(); time.sleep(0.5)
                except: pass
        subprocess.run(f"taskkill /im {exe}", shell=True, capture_output=True)
        if self._wait_closed(exe, timeout=2.0):
            return f"CONFIRMED: {name} is fully closed."
        subprocess.run(f"taskkill /f /im {exe}", shell=True, capture_output=True)
        if self._wait_closed(exe, timeout=2.0):
            return f"CONFIRMED: {name} force-killed."
        return f"WARNING: {name} could not be closed."

    def get_running_processes(self, name=""):
        if name:
            exe = self._get_exe(name)
            running = self._is_running(exe)
            win_open = False
            if GW:
                wins = [w for w in gw.getAllWindows() if name.lower() in w.title.lower() and w.title]
                win_open = len(wins) > 0
            if running or win_open: return f"RUNNING: '{name}' is currently running"
            return f"NOT RUNNING: '{name}' is not running"
        r = subprocess.run('tasklist /fo csv /nh', shell=True, capture_output=True, text=True, timeout=10)
        procs = []
        for line in r.stdout.splitlines()[:40]:
            parts = line.strip('"').split('","')
            if parts: procs.append(parts[0])
        return json.dumps(procs)

    def minimize_window(self, title=""):
        if title and GW:
            wins = [w for w in gw.getAllWindows() if title.lower() in w.title.lower() and w.title]
            if wins:
                try: wins[0].minimize(); return f"Minimized: {wins[0].title}"
                except: pass
        if AG: pyautogui.hotkey('win', 'down'); return "Minimized active window"
        return "PyAutoGUI unavailable"

    def maximize_window(self, title=""):
        if title and GW:
            wins = [w for w in gw.getAllWindows() if title.lower() in w.title.lower() and w.title]
            if wins:
                try: wins[0].maximize(); return f"Maximized: {wins[0].title}"
                except: pass
        if AG: pyautogui.hotkey('win', 'up'); return "Maximized active window"
        return "PyAutoGUI unavailable"

    def list_open_windows(self):
        if GW:
            wins = [w.title for w in gw.getAllWindows() if w.title.strip()]
            return json.dumps(wins)
        r = subprocess.run(
            'powershell "Get-Process | Where-Object {$_.MainWindowTitle} | Select-Object -ExpandProperty MainWindowTitle"',
            shell=True, capture_output=True, text=True, timeout=10)
        return json.dumps([l.strip() for l in r.stdout.splitlines() if l.strip()])

    def get_active_window(self):
        if GW:
            try:
                aw = gw.getActiveWindow()
                if aw and aw.title.strip(): return f"ACTIVE WINDOW: {aw.title}"
            except: pass
        try:
            cmd = (
                'powershell -NoProfile -Command "Add-Type -TypeDefinition \\"'
                'using System; using System.Runtime.InteropServices;'
                'public class WinAPI { [DllImport(\\"user32.dll\\")] public static extern IntPtr GetForegroundWindow();'
                '[DllImport(\\"user32.dll\\", CharSet=CharSet.Auto)] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder s, int m); }\\";'
                '$h = [WinAPI]::GetForegroundWindow();'
                '$s = New-Object System.Text.StringBuilder 256;'
                '[WinAPI]::GetWindowText($h, $s, 256) | Out-Null;'
                'Write-Output $s.ToString()"'
            )
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=5)
            title = r.stdout.strip()
            if title: return f"ACTIVE WINDOW: {title}"
        except: pass
        return "ACTIVE WINDOW: Unable to determine"

    def wait_seconds(self, seconds=1):
        s = min(max(float(seconds), 0.1), 30)
        time.sleep(s); return f"Waited {s:.1f} seconds"

    def read_clipboard(self):
        try:
            r = subprocess.run('powershell "Get-Clipboard"', shell=True, capture_output=True, text=True, timeout=5)
            text = r.stdout.strip()
            return f"CLIPBOARD: {text[:500]}" if text else "CLIPBOARD: (empty)"
        except Exception as e: return f"Clipboard error: {e}"

    def write_to_clipboard(self, text):
        try:
            import pyperclip; pyperclip.copy(str(text)); return f"Clipboard set: {str(text)[:60]}"
        except: pass
        try:
            encoded = base64.b64encode(str(text).encode('utf-16-le')).decode('ascii')
            ps = (f"$bytes = [System.Convert]::FromBase64String('{encoded}');"
                  "$text = [System.Text.Encoding]::Unicode.GetString($bytes);"
                  "Set-Clipboard -Value $text")
            subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=6)
            return f"Clipboard set (PS): {str(text)[:60]}"
        except Exception as e: return f"Clipboard write error: {e}"

    def get_screen_text(self):
        info = {}
        if GW:
            try:
                wins = [w.title for w in gw.getAllWindows() if w.title.strip()]
                info['open_windows'] = wins[:10]
                aw = gw.getActiveWindow()
                if aw: info['active_window'] = aw.title
            except: pass
        info['timestamp'] = datetime.now().strftime("%H:%M:%S")
        return json.dumps(info)

    def read_screen_text(self):
        try:
            import pytesseract
            if platform.system() == "Windows":
                for p in [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                          r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]:
                    if os.path.exists(p):
                        pytesseract.pytesseract.tesseract_cmd = p; break
            if PIL_OK:
                img = ImageGrab.grab()
                text = pytesseract.image_to_string(img, config='--psm 11')
                clean = '\n'.join(l for l in text.splitlines() if l.strip())
                if clean: return f"SCREEN TEXT:\n{clean[:2000]}"
        except: pass
        # Fallback: UI Automation
        try:
            ps = (
                'Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes;'
                '$el=[System.Windows.Automation.AutomationElement]::RootElement;'
                '$cond=New-Object System.Windows.Automation.PropertyCondition('
                '[System.Windows.Automation.AutomationElement]::IsTextPatternAvailableProperty,$true);'
                '$elems=$el.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond);'
                '$parts=@();foreach($e in $elems){'
                'try{$tp=$e.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern);'
                '$parts+=$tp.DocumentRange.GetText(300)}catch{}};$parts -join "`n"'
            )
            r = subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                               capture_output=True, text=True, timeout=8)
            text = r.stdout.strip()
            if text: return f"SCREEN TEXT:\n{text[:2000]}"
        except: pass
        return f"SCREEN TEXT (limited):\n{self.get_screen_text()}"

    def web_search(self, query, max_results=5):
        if not DDG:
            return json.dumps({"error": "duckduckgo_search not installed"})
        try:
            results = []
            with DDGS() as ddgs:
                for r in ddgs.text(query.strip(), max_results=max(1, min(10, int(max_results)))):
                    results.append({"title": r.get("title",""), "body": r.get("body",""), "url": r.get("href","")})
            formatted = "\n\n".join(
                f"[{i+1}] {r['title']}\n{r['body'][:300]}\nSource: {r['url']}"
                for i, r in enumerate(results))
            return json.dumps({"results": results, "formatted": formatted.strip()})
        except Exception as e: return json.dumps({"error": f"Search failed: {e}"})

    def find_and_click_element(self, window_title, element_text="", control_type="Button"):
        if not PWA: return "pywinauto not installed"
        try:
            desktop = Desktop(backend="uia")
            wins = desktop.windows(title_re=f".*{window_title}.*")
            if not wins: return f"Window '{window_title}' not found"
            win = wins[0]; win.set_focus(); time.sleep(0.3)
            kwargs = {"control_type": control_type}
            if element_text: kwargs["title_re"] = f".*{element_text}.*"
            elements = win.descendants(**kwargs)
            if not elements: return f"Element '{element_text}' not found"
            el = elements[0]; el.click_input()
            return f"Clicked: '{el.window_text()}'"
        except Exception as e: return f"find_and_click_element error: {e}"

    def get_window_elements(self, window_title, control_type=""):
        if not PWA: return "pywinauto not installed"
        try:
            desktop = Desktop(backend="uia")
            wins = desktop.windows(title_re=f".*{window_title}.*")
            if not wins: return json.dumps({"error": f"Window '{window_title}' not found"})
            win = wins[0]
            kwargs = {}
            if control_type: kwargs["control_type"] = control_type
            elements = win.descendants(**kwargs)
            items = []
            for el in elements[:40]:
                try: items.append({"text": el.window_text()[:60], "type": el.element_info.control_type, "enabled": el.is_enabled()})
                except: pass
            return json.dumps({"window": win.window_text(), "elements": items})
        except Exception as e: return json.dumps({"error": str(e)})

    def type_in_element(self, window_title, element_text, text_to_type):
        if not PWA: return "pywinauto not installed"
        try:
            desktop = Desktop(backend="uia")
            wins = desktop.windows(title_re=f".*{window_title}.*")
            if not wins: return f"Window '{window_title}' not found"
            win = wins[0]; win.set_focus(); time.sleep(0.2)
            edits = win.descendants(control_type="Edit")
            target = None
            if element_text:
                for ed in edits:
                    try:
                        if element_text.lower() in (ed.window_text() or '').lower():
                            target = ed; break
                    except: pass
            if not target and edits: target = edits[0]
            if not target: return f"No input field found in '{window_title}'"
            target.click_input(); time.sleep(0.1)
            target.type_keys(text_to_type, with_spaces=True)
            return f"Typed in '{window_title}': {text_to_type[:40]}"
        except Exception as e: return f"type_in_element error: {e}"

    def get_process_events(self, since_seconds=15):
        try:
            secs = max(5, min(120, int(float(since_seconds or 15))))
            ps_running = (
                'Get-Process | Where-Object {$_.MainWindowTitle -ne ""} | '
                'Select-Object ProcessName, MainWindowTitle | '
                'ForEach-Object { "$($_.ProcessName): $($_.MainWindowTitle)" } | '
                'Select-Object -First 25'
            )
            r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps_running],
                               capture_output=True, text=True, timeout=6)
            running = [l.strip() for l in r.stdout.splitlines() if l.strip()]
            parts = []
            if running: parts.append('OPEN_WINDOWS: ' + ' | '.join(running[:15]))
            return '\n'.join(parts) if parts else 'No process data'
        except Exception as e: return f'process_events unavailable: {e}'

    def get_installed_apps(self):
        apps = set()
        try:
            import winreg
            for hive, path in [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]:
                try:
                    key = winreg.OpenKey(hive, path)
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            sub = winreg.OpenKey(key, winreg.EnumKey(key, i))
                            name, _ = winreg.QueryValueEx(sub, "DisplayName")
                            if name and name.strip(): apps.add(name.strip())
                        except: pass
                except: pass
        except: pass
        return json.dumps({"count": len(apps), "apps": sorted(list(apps))[:150]})

    def focus_window(self, title):
        if not title: return "Error: title required"
        tl = title.lower()
        if GW:
            try:
                wins = [w for w in gw.getAllWindows() if tl in w.title.lower() and w.title.strip()]
                if wins:
                    w = wins[0]
                    if w.isMinimized: w.restore(); time.sleep(0.2)
                    w.activate(); time.sleep(0.3)
                    return f"Focused: {w.title}"
            except: pass
        try:
            ps = f'$wsh = New-Object -ComObject WScript.Shell; $wsh.AppActivate("{title}")'
            subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=5)
            return f"Focused (PS): {title}"
        except Exception as e: return f"focus_window error: {e}"

    def execute_python(self, code):
        import sys as _sys, io as _io, traceback as _tb
        old_out, old_err = _sys.stdout, _sys.stderr
        _sys.stdout = _io.StringIO(); _sys.stderr = _io.StringIO()
        try:
            exec(code, {"__builtins__": __builtins__, "os": os, "json": json,
                        "subprocess": subprocess, "time": time, "datetime": datetime})
            out = _sys.stdout.getvalue(); err = _sys.stderr.getvalue()
            return ((out or "(no output)") + (f"\nSTDERR: {err}" if err else ""))[:1500]
        except Exception as e:
            return f"Python error: {type(e).__name__}: {e}"
        finally:
            _sys.stdout = old_out; _sys.stderr = old_err

    # ── Task Queue tools ─────────────────────────────────────────────────────
    def enqueue_task(self, name, payload_json, priority_str="normal"):
        """Enqueue a task with priority."""
        p_map = {"high": TaskPriority.HIGH, "normal": TaskPriority.NORMAL, "low": TaskPriority.LOW}
        priority = p_map.get(priority_str.lower(), TaskPriority.NORMAL)
        try:
            payload = json.loads(payload_json) if isinstance(payload_json, str) else payload_json
        except: payload = {"raw": payload_json}
        task = self.task_queue.enqueue(name, payload, priority)
        return json.dumps(task.to_dict())

    def cancel_task(self, task_id):
        return self.task_queue.cancel(task_id)

    def list_tasks(self):
        return json.dumps(self.task_queue.list_tasks())

    def clear_task_queue(self):
        return self.task_queue.clear()

    # ── Memory tools ─────────────────────────────────────────────────────────
    def memory_set(self, key, value, category="user"):
        return self.memory.set(key, value, category)

    def memory_get(self, key="", category="user"):
        result = self.memory.get(key, category)
        return json.dumps(result) if isinstance(result, dict) else str(result) if result else "Not found"

    def memory_get_all(self):
        return self.memory.get_all()

    def memory_delete(self, key, category="user"):
        return self.memory.delete(key, category)

    def memory_clear(self):
        return self.memory.clear_all()

    def memory_context(self):
        """Get memory context string for AI injection."""
        return self.memory.get_context_string()

    # ── Error handler tools ───────────────────────────────────────────────────
    def error_decide(self, task_name, step_desc, error_msg, retry_count=0):
        """Get error recovery decision."""
        decision = self.err_handler.decide(task_name, step_desc, error_msg, int(retry_count))
        fix = self.err_handler.generate_fix(step_desc, error_msg, task_name, {})
        return json.dumps({"decision": decision, "fix": fix})

    # ─────────────────────────────────────────────────────────────────────────
    # MASTER TOOL DISPATCHER
    # ─────────────────────────────────────────────────────────────────────────
    def execute(self, name, args):
        try:
            return {
                # ── Original PC Tools ────────────────────────────────────────
                "open_application":      lambda: self.open_application(args.get("name", "")),
                "open_url":              lambda: self.open_url(args.get("url", "")),
                "search_youtube":        lambda: self.search_youtube(args.get("query", "")),
                "mouse_click":           lambda: self.mouse_click(args.get("x",0), args.get("y",0), args.get("button","left")),
                "mouse_move":            lambda: self.mouse_move(args.get("x",0), args.get("y",0)),
                "scroll":                lambda: self.scroll(args.get("x"), args.get("y"), args.get("direction","down"), args.get("amount",3)),
                "focus_window":          lambda: self.focus_window(args.get("title","")),
                "execute_python":        lambda: self.execute_python(args.get("code","")),
                "read_screen_text":      lambda: self.read_screen_text(),
                "keyboard_type":         lambda: self.keyboard_type(args.get("text","")),
                "keyboard_paste_text":   lambda: self.keyboard_paste_text(args.get("text","")),
                "keyboard_press":        lambda: self.keyboard_press(args.get("key","")),
                "take_screenshot":       lambda: self.take_screenshot(),
                "get_screenshot_data":   lambda: self.get_screenshot_data(),
                "get_process_events":    lambda: self.get_process_events(args.get("since_seconds",15)),
                "get_system_info":       lambda: self.get_system_info(),
                "run_shell_command":     lambda: self.run_shell_command(args.get("command","")),
                "close_application":     lambda: self.close_application(args.get("name","")),
                "minimize_window":       lambda: self.minimize_window(args.get("title","")),
                "maximize_window":       lambda: self.maximize_window(args.get("title","")),
                "list_open_windows":     lambda: self.list_open_windows(),
                "get_running_processes": lambda: self.get_running_processes(args.get("name","")),
                "get_active_window":     lambda: self.get_active_window(),
                "wait_seconds":          lambda: self.wait_seconds(args.get("seconds",1)),
                "read_clipboard":        lambda: self.read_clipboard(),
                "write_to_clipboard":    lambda: self.write_to_clipboard(args.get("text","")),
                "get_screen_text":       lambda: self.get_screen_text(),
                "get_installed_apps":    lambda: self.get_installed_apps(),
                "web_search":            lambda: self.web_search(args.get("query",""), args.get("max_results",5)),
                "find_and_click_element":lambda: self.find_and_click_element(args.get("window_title",""), args.get("element_text",""), args.get("control_type","Button")),
                "get_window_elements":   lambda: self.get_window_elements(args.get("window_title",""), args.get("control_type","")),
                "type_in_element":       lambda: self.type_in_element(args.get("window_title",""), args.get("element_text",""), args.get("text_to_type", args.get("text",""))),

                # ── NEW: File Controller ─────────────────────────────────────
                "write_file":    lambda: self.file_ctrl.write_file(args.get("path",""), args.get("content",""), args.get("mode","w")),
                "read_file":     lambda: self.file_ctrl.read_file(args.get("path",""), args.get("max_chars",5000)),
                "list_files":    lambda: self.file_ctrl.list_files(args.get("path",""), args.get("pattern","*")),
                "delete_file":   lambda: self.file_ctrl.delete_file(args.get("path","")),
                "move_file":     lambda: self.file_ctrl.move_file(args.get("src",""), args.get("dst","")),
                "copy_file":     lambda: self.file_ctrl.copy_file(args.get("src",""), args.get("dst","")),
                "find_files":    lambda: self.file_ctrl.find_files(args.get("name_pattern","*"), args.get("search_dir",""), args.get("file_type","")),
                "disk_usage":    lambda: self.file_ctrl.disk_usage(args.get("path","")),
                "create_folder": lambda: self.file_ctrl.create_folder(args.get("path","")),
                "get_file_info": lambda: self.file_ctrl.get_file_info(args.get("path","")),

                # ── NEW: Browser Controller (Playwright) ─────────────────────
                "browser_goto":        lambda: self.browser.browser_goto(args.get("url","")),
                "browser_click":       lambda: self.browser.browser_click(args.get("selector",""), args.get("text",""), args.get("x"), args.get("y")),
                "browser_type":        lambda: self.browser.browser_type(args.get("selector",""), args.get("text",""), args.get("clear_first",True)),
                "browser_scroll":      lambda: self.browser.browser_scroll(args.get("direction","down"), args.get("amount",300)),
                "browser_get_text":    lambda: self.browser.browser_get_text(args.get("selector","body")),
                "browser_press":       lambda: self.browser.browser_press(args.get("key","Enter")),
                "browser_screenshot":  lambda: self.browser.browser_screenshot(),
                "browser_evaluate":    lambda: self.browser.browser_evaluate(args.get("code","")),
                "browser_get_url":     lambda: self.browser.browser_get_url(),
                "browser_wait_for":    lambda: self.browser.browser_wait_for(args.get("selector",""), args.get("text",""), args.get("timeout_ms",8000)),
                "browser_close":       lambda: self.browser.browser_close(),

                # ── NEW: Desktop Manager ──────────────────────────────────────
                "desktop_organize_type": lambda: self.desktop_mgr.organize_by_type(args.get("path","")),
                "desktop_organize_date": lambda: self.desktop_mgr.organize_by_date(args.get("path","")),
                "desktop_clean":         lambda: self.desktop_mgr.clean_desktop(args.get("archive_name","Desktop_Archive")),
                "desktop_stats":         lambda: self.desktop_mgr.desktop_stats(),
                "set_wallpaper":         lambda: self.desktop_mgr.set_wallpaper(args.get("path_or_url","")),

                # ── NEW: Reminders ────────────────────────────────────────────
                "set_reminder":    lambda: self.reminder.set_reminder(args.get("message",""), args.get("when","")),
                "list_reminders":  lambda: self.reminder.list_reminders(),
                "delete_reminder": lambda: self.reminder.delete_reminder(args.get("task_name_or_all", args.get("task_name","all"))),

                # ── NEW: Persistent Memory ────────────────────────────────────
                "memory_set":     lambda: self.memory_set(args.get("key",""), args.get("value",""), args.get("category","user")),
                "memory_get":     lambda: self.memory_get(args.get("key",""), args.get("category","user")),
                "memory_get_all": lambda: self.memory_get_all(),
                "memory_delete":  lambda: self.memory_delete(args.get("key",""), args.get("category","user")),
                "memory_clear":   lambda: self.memory_clear(),
                "memory_context": lambda: self.memory_context(),

                # ── NEW: Task Queue ───────────────────────────────────────────
                "enqueue_task":    lambda: self.enqueue_task(args.get("name",""), args.get("payload","{}"), args.get("priority","normal")),
                "cancel_task":     lambda: self.cancel_task(args.get("task_id","")),
                "list_tasks":      lambda: self.list_tasks(),
                "clear_task_queue":lambda: self.clear_task_queue(),

                # ── NEW: Error Recovery ────────────────────────────────────────
                "error_decide":    lambda: self.error_decide(args.get("task_name",""), args.get("step_desc",""), args.get("error_msg",""), args.get("retry_count",0)),

                # ── PYTHON TOOLS — self-contained Python automation ───────────
                # Gemini extracts params, Python handles ALL steps internally
                "python_tool":     lambda: PythonTools.execute(args.get("tool",""), args),

            }.get(name, lambda: f"Unknown tool: {name}")()
        except Exception as e:
            return f"Error executing {name}: {e}"


# ═══════════════════════════════════════════════════════════════════════════════
# SCREEN CAPTURE HELPER
# ═══════════════════════════════════════════════════════════════════════════════
def capture_frame(quality=55, max_width=1280):
    if not PIL_OK: return None
    try:
        img = ImageGrab.grab()
        w, h = img.size
        if w > max_width:
            ratio = max_width / w
            img = img.resize((max_width, int(h * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except: return None


# ═══════════════════════════════════════════════════════════════════════════════
# WINDOW ACTIVITY MONITOR
# ═══════════════════════════════════════════════════════════════════════════════
class WindowMonitor(threading.Thread):
    POLL_INTERVAL = 1.2

    def __init__(self, on_event):
        super().__init__(daemon=True)
        self._on_event    = on_event
        self._stop_evt    = threading.Event()
        self._prev_wins   = set()
        self._prev_active = ''
        self._prev_states = {}

    def stop(self): self._stop_evt.set()

    def run(self):
        self._stop_evt.wait(2.0)
        while not self._stop_evt.is_set():
            try: self._poll()
            except: pass
            self._stop_evt.wait(self.POLL_INTERVAL)

    def _get_active_title(self):
        if GW:
            try:
                aw = gw.getActiveWindow()
                return aw.title.strip() if aw and aw.title.strip() else ''
            except: pass
        return ''

    _IGNORE_TITLES = {
        'program manager', 'windows shell experience host',
        'microsoft text input application', 'settings',
        'application frame host', 'system tray overflow',
        'touch keyboard', 'windows input experience',
    }

    def _get_all_windows(self):
        if not GW: return {}
        try:
            wins = {}
            for w in gw.getAllWindows():
                t = (w.title or '').strip()
                if t and t.lower() not in self._IGNORE_TITLES:
                    wins[t] = w
            return wins
        except: return {}

    def _app_name(self, title):
        for sep in [' - ', ' – ', ' | ', ' — ']:
            if sep in title:
                parts = title.split(sep)
                return parts[-1].strip()
        return title[:40]

    def _poll(self):
        wins_map   = self._get_all_windows()
        curr_wins  = set(wins_map.keys())
        active_now = self._get_active_title()

        for title in curr_wins - self._prev_wins:
            self._on_event({"event": "window_opened", "title": title,
                            "app": self._app_name(title), "summary": f"New window: {title}"})

        for title in self._prev_wins - curr_wins:
            self._on_event({"event": "window_closed", "title": title,
                            "app": self._app_name(title), "summary": f"Closed: {title}"})

        for title, win in wins_map.items():
            try:
                is_min = win.isMinimized; is_max = win.isMaximized
            except: continue
            prev_min, prev_max = self._prev_states.get(title, (None, None))
            if prev_min is None:
                self._prev_states[title] = (is_min, is_max); continue
            if is_min and not prev_min:
                self._on_event({"event": "window_minimized", "title": title,
                                "app": self._app_name(title), "summary": f"Minimized: {title}"})
            elif not is_min and prev_min:
                self._on_event({"event": "window_restored", "title": title,
                                "app": self._app_name(title), "summary": f"Restored: {title}"})
            if is_max and not prev_max:
                self._on_event({"event": "window_maximized", "title": title,
                                "app": self._app_name(title), "summary": f"Maximized: {title}"})
            self._prev_states[title] = (is_min, is_max)

        for title in list(self._prev_states.keys()):
            if title not in curr_wins: del self._prev_states[title]

        if active_now and active_now != self._prev_active:
            self._on_event({"event": "window_focused", "title": active_now,
                            "app": self._app_name(active_now), "summary": f"Switched to: {active_now}"})

        self._prev_wins   = curr_wins
        self._prev_active = active_now


# ═══════════════════════════════════════════════════════════════════════════════
# WEBSOCKET SERVER
# ═══════════════════════════════════════════════════════════════════════════════
class PCServer(QThread):
    sig_log      = pyqtSignal(str, str)
    sig_stat     = pyqtSignal(str)
    sig_on       = pyqtSignal()
    sig_off      = pyqtSignal()
    sig_screen   = pyqtSignal(bool)
    sig_activity = pyqtSignal(dict)

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl     = ctrl
        self.running  = False
        self._loop    = None
        self._clients = set()
        self._monitor = None

    def run(self):
        _com_init_thread()
        self.running = True
        self._loop   = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        import concurrent.futures
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=8)
        self._loop.set_default_executor(executor)
        self._monitor = WindowMonitor(self._on_activity_event)
        self._monitor.start()
        try:
            self._loop.run_until_complete(self._serve())
        except Exception as e:
            self.sig_log.emit("ERROR", str(e))
        finally:
            self.running = False
            self.sig_off.emit()

    async def _serve(self):
        self._free_port()
        await asyncio.sleep(0.2)
        serve_kwargs = dict(max_size=10*1024*1024, ping_interval=25, ping_timeout=40, compression=None)
        try:
            import inspect
            sig = inspect.signature(websockets.serve)
            if 'reuse_address' in sig.parameters:
                serve_kwargs['reuse_address'] = True
        except: pass
        async with websockets.serve(self._handle, "0.0.0.0", WS_PORT, **serve_kwargs):
            self.sig_stat.emit(f"PC Tool Server ready — port {WS_PORT}")
            self.sig_log.emit("SYSTEM", f"WebSocket listening on ws://0.0.0.0:{WS_PORT}")
            self.sig_log.emit("SYSTEM", "Waiting for JARVIS website...")
            await asyncio.Future()

    def _free_port(self):
        if platform.system() == "Windows":
            try:
                r = subprocess.run(f"netstat -ano | findstr :{WS_PORT}",
                                   shell=True, capture_output=True, text=True)
                for line in r.stdout.splitlines():
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        pid = int(parts[-1])
                        if pid > 0:
                            subprocess.run(f"taskkill /F /PID {pid}", shell=True, capture_output=True)
            except: pass

    async def _handle(self, ws):
        addr = getattr(ws, 'remote_address', ('?', 0))
        self.sig_on.emit()
        self.sig_log.emit("SYSTEM", f"Website connected from {addr[0]}")
        self._clients.add(ws)
        loop = asyncio.get_running_loop()
        screen_task = None

        # Send memory context on connect — AI can use it immediately
        mem_ctx = self.ctrl.memory.get_context_string()
        try:
            await ws.send(json.dumps({"type": "memory_context", "data": mem_ctx}))
        except: pass

        async def screen_loop(fps=1.0):
            interval = 1.0 / max(0.1, min(fps, 5.0))
            self.sig_log.emit("SYSTEM", f"Screen stream at {fps} FPS")
            self.sig_screen.emit(True)
            try:
                while True:
                    b64 = await loop.run_in_executor(None, capture_frame)
                    if b64:
                        try: await ws.send(json.dumps({"type": "screen_frame", "data": b64}))
                        except: break
                    await asyncio.sleep(interval)
            except asyncio.CancelledError: pass
            finally:
                self.sig_screen.emit(False)
                self.sig_log.emit("SYSTEM", "Screen stream stopped")

        try:
            async for raw in ws:
                try: msg = json.loads(raw)
                except:
                    self.sig_log.emit("ERROR", f"Bad JSON: {raw[:80]}")
                    continue

                msg_type  = msg.get("type", "")
                tool_id   = msg.get("id", "")
                tool_name = msg.get("name", "")
                tool_args = msg.get("args", {})

                if msg_type == "screen_start":
                    if screen_task and not screen_task.done():
                        screen_task.cancel(); await asyncio.sleep(0.1)
                    fps = min(max(float(msg.get("fps", 1.0)), 0.1), 5.0)
                    screen_task = asyncio.create_task(screen_loop(fps))

                elif msg_type == "screen_stop":
                    if screen_task and not screen_task.done():
                        screen_task.cancel()
                    screen_task = None

                elif tool_name:
                    self.sig_log.emit("TOOL", f"{tool_name}({json.dumps(tool_args)[:60]})")
                    # python_tool needs more time — Chrome open + page load can take 10-15s
                    _tool_timeout = 45.0 if tool_name == 'python_tool' else 15.0
                    async def _exec_tool(tid, tname, targs, timeout=_tool_timeout):
                        try:
                            res = await asyncio.wait_for(
                                loop.run_in_executor(None, self.ctrl.execute, tname, targs),
                                timeout=timeout,
                            )
                        except asyncio.TimeoutError: res = f"{tname} timed out after {timeout}s"
                        except Exception as e: res = f"Error: {e}"
                        self.sig_log.emit("TOOL", f"→ {str(res)[:80]}")
                        try:
                            await ws.send(json.dumps({"type": "tool_result", "id": tid, "result": res}))
                        except: pass
                    asyncio.create_task(_exec_tool(tool_id, tool_name, tool_args))

        except websockets.exceptions.ConnectionClosed as e:
            self.sig_log.emit("SYSTEM", f"Website disconnected (code {e.code})")
        except Exception as e:
            self.sig_log.emit("ERROR", f"Handler: {e}")
        finally:
            if screen_task and not screen_task.done():
                screen_task.cancel()
            self._clients.discard(ws)
            self.sig_off.emit(); self.sig_screen.emit(False)
            self.sig_log.emit("SYSTEM", "Waiting for next connection...")

    _SENSITIVE = (
        'apikey', 'api_key', 'gemini', 'model', 'system_instruction',
        'contents', 'generationconfig', 'websocket listening',
        'waiting for jarvis', 'trycloudflare', 'cloudflared', 'wss://', 'ws://',
    )

    def broadcast_log(self, sender, text):
        if not self._loop or not self._clients: return
        tl = text.lower()
        if any(k in tl for k in self._SENSITIVE): return
        if sender == 'SYSTEM' and any(k in tl for k in ('websocket','listening','waiting','welcome','starting','cloudflare','tunnel')): return
        safe_text = text[:120]
        msg = json.dumps({"type": "pc_log", "sender": sender, "text": safe_text})
        async def _send():
            dead = set()
            for ws in list(self._clients):
                try: await ws.send(msg)
                except: dead.add(ws)
            self._clients -= dead
        asyncio.run_coroutine_threadsafe(_send(), self._loop)

    def broadcast_activity(self, event_dict):
        if not self._loop or not self._clients: return
        msg = json.dumps({"type": "pc_activity", **event_dict, "ts": time.time()})
        async def _send():
            dead = set()
            for ws in list(self._clients):
                try: await ws.send(msg)
                except: dead.add(ws)
            self._clients -= dead
        asyncio.run_coroutine_threadsafe(_send(), self._loop)

    def _on_activity_event(self, event_dict):
        self.sig_log.emit("ACTIVITY", event_dict.get("summary", ""))
        self.broadcast_activity(event_dict)

    def stop(self):
        self.running = False
        if self._monitor: self._monitor.stop(); self._monitor = None
        if self._loop and self._loop.is_running():
            async def _cancel():
                tasks = [t for t in asyncio.all_tasks(self._loop) if not t.done()]
                for t in tasks: t.cancel()
                if tasks: await asyncio.gather(*tasks, return_exceptions=True)
            try: asyncio.run_coroutine_threadsafe(_cancel(), self._loop).result(timeout=2)
            except: pass
            self._loop.call_soon_threadsafe(self._loop.stop)
        self.quit(); self.wait(5000)


# ═══════════════════════════════════════════════════════════════════════════════
# TUNNEL MANAGER
# ═══════════════════════════════════════════════════════════════════════════════
class TunnelManager(QThread):
    sig_url = pyqtSignal(str)
    sig_log = pyqtSignal(str, str)

    def __init__(self): super().__init__(); self._proc = None

    def run(self):
        _com_init_thread()
        cf = self._find_cloudflared()
        if not cf:
            self.sig_log.emit("SYSTEM", "cloudflared not found — downloading...")
            cf = self._download_cloudflared()
            if not cf: self.sig_log.emit("ERROR", "Could not get cloudflared."); return
        self.sig_log.emit("SYSTEM", "Starting Cloudflare tunnel...")
        try:
            self._proc = subprocess.Popen(
                [cf, "tunnel", "--url", f"http://localhost:{WS_PORT}"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            for line in self._proc.stdout:
                line = line.strip()
                m = re.search(r"https://[\w\-]+\.trycloudflare\.com", line)
                if m:
                    url = m.group(0)
                    ws_url = url.replace("https://", "wss://")
                    self.sig_log.emit("SYSTEM", f"Tunnel live: {ws_url}")
                    self.sig_url.emit(ws_url)
        except Exception as e:
            self.sig_log.emit("ERROR", f"Tunnel error: {e}")

    def _find_cloudflared(self):
        for path in [
            r"C:\Program Files\cloudflared\cloudflared.exe",
            r"C:\cloudflared\cloudflared.exe",
            os.path.join(os.path.expanduser("~"), "cloudflared.exe"),
            "cloudflared", "cloudflared.exe",
        ]:
            try:
                r = subprocess.run([path, "--version"], capture_output=True, timeout=5)
                if r.returncode == 0: return path
            except: pass
        return None

    def _download_cloudflared(self):
        save = os.path.join(os.path.expanduser("~"), "cloudflared.exe")
        try:
            import urllib.request
            urllib.request.urlretrieve(
                "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
                save
            )
            self.sig_log.emit("SYSTEM", "cloudflared downloaded OK")
            return save
        except Exception as e:
            self.sig_log.emit("ERROR", f"Download failed: {e}")
            return None

    def stop(self):
        if self._proc:
            try: self._proc.terminate()
            except: pass
        self.quit(); self.wait(3000)


# ═══════════════════════════════════════════════════════════════════════════════
# HUD WIDGET (PyQt5 canvas — unchanged)
# ═══════════════════════════════════════════════════════════════════════════════
class HUD(QWidget):
    def __init__(self, p=None):
        super().__init__(p)
        self.setFixedSize(200, 200)
        self.bars   = [0.04] * 60
        self.tgt    = [0.04] * 60
        self.rot    = 0.0; self.pulse = 0.0
        self.active = False; self.status = "OFFLINE"
        self.sc     = QColor(C["dim"])
        t = QTimer(self); t.timeout.connect(self._tick); t.start(33)

    def set_active(self, on, lbl=""):
        self.active = on
        self.status = (lbl or ("ONLINE" if on else "OFFLINE")).upper()
        self.sc     = QColor(C["cyan"] if on else C["dim"])
        self.update()

    def _tick(self):
        self.rot   = (self.rot + 0.8) % 360
        self.pulse = (self.pulse + 0.06) % (2 * math.pi)
        for i in range(len(self.bars)):
            if self.active:
                self.bars[i] += (self.tgt[i] - self.bars[i]) * 0.3
            else:
                self.bars[i] = 0.04 + 0.02 * abs(math.sin(time.time() * 1.2 + i * 0.2))
        self.update()

    def paintEvent(self, _):
        p  = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        cx = self.width()//2; cy = self.height()//2; R = min(cx, cy) - 4
        bg = QRadialGradient(cx, cy, R)
        bg.setColorAt(0, QColor("#0a1528")); bg.setColorAt(1, QColor(C["bg"]))
        p.fillRect(self.rect(), QBrush(bg))
        sc = self.sc
        # Outer rings
        for i, (r2, w2, a2) in enumerate([(R-2,1.5,.6),(R-12,1.2,.4),(R-22,1.0,.3)]):
            p.setPen(QPen(QColor(sc.red(), sc.green(), sc.blue(), int(255*a2*(0.4 if not self.active else 1.0))), w2))
            p.drawArc(cx-r2, cy-r2, 2*r2, 2*r2, int(self.rot*16 + i*30*16), int(270*16))
        # Bars
        for i, h in enumerate(self.bars):
            angle = math.radians(self.rot + i * 6)
            r_in = R - 28; r_out = r_in + h * 18
            x1 = cx + r_in * math.cos(angle); y1 = cy + r_in * math.sin(angle)
            x2 = cx + r_out * math.cos(angle); y2 = cy + r_out * math.sin(angle)
            alpha = int(200 * h + 40) if self.active else 30
            p.setPen(QPen(QColor(sc.red(), sc.green(), sc.blue(), alpha), 1.5))
            p.drawLine(int(x1), int(y1), int(x2), int(y2))
        # Center
        r_c = 18
        grad = QRadialGradient(cx, cy, r_c)
        grad.setColorAt(0, QColor(C["dcyan"] if self.active else C["bg"]))
        grad.setColorAt(1, QColor(C["bg"]))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(sc, 1.5))
        p.drawEllipse(cx-r_c, cy-r_c, 2*r_c, 2*r_c)
        # Status text
        p.setPen(QPen(sc))
        p.setFont(QFont("Orbitron", 6, QFont.Bold))
        p.drawText(QRect(0, cy+r_c+4, self.width(), 20), Qt.AlignCenter, self.status)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN WINDOW
# ═══════════════════════════════════════════════════════════════════════════════
class Win(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg    = Config()
        self.ctrl   = SysCtrl()
        self.srv    = None
        self.tunnel = None
        self.setWindowTitle(f"{APP} PC Server  |  S4 Agent  |  {CREATOR}")
        self.setMinimumSize(820, 580)

        root = QWidget(); root.setObjectName("R")
        self.setCentralWidget(root)
        lo = QVBoxLayout(root); lo.setContentsMargins(0,0,0,0); lo.setSpacing(0)

        self._tb(lo)
        body = QWidget(); body.setObjectName("B")
        body_lo = QHBoxLayout(body); body_lo.setContentsMargins(0,0,0,0); body_lo.setSpacing(0)
        self._left(body_lo)
        self._right(body_lo)
        lo.addWidget(body, 1)
        self._ft(lo)
        self._css()
        QTimer.singleShot(400, self._auto)

        # Update memory sessions count
        self.ctrl.memory.new_session()

    def _tb(self, lo):
        bar = QWidget(); bar.setObjectName("TB"); bar.setFixedHeight(46)
        h = QHBoxLayout(bar); h.setContentsMargins(14, 0, 14, 0)
        # Logo
        title = QLabel(f"◈  {APP}  ◈  S4 AGENT  ◈  {CREATOR}")
        title.setFont(QFont("Orbitron", 10, QFont.Bold))
        title.setStyleSheet(f"color:{C['cyan']};letter-spacing:3px")
        h.addWidget(title); h.addStretch()
        # New tools badge
        badge = QLabel("✦ UPGRADED: Agent + Memory + Files + Browser + Desktop + Reminders")
        badge.setFont(QFont("Courier New", 8))
        badge.setStyleSheet(f"color:{C['g']};letter-spacing:1px")
        h.addWidget(badge)
        lo.addWidget(bar)

    def _left(self, lo):
        w = QWidget(); w.setFixedWidth(310)
        p = QVBoxLayout(w); p.setContentsMargins(10,10,10,10); p.setSpacing(8)

        # HUD
        self.hud = HUD(); hud_wrap = QWidget()
        hw = QHBoxLayout(hud_wrap); hw.addStretch(); hw.addWidget(self.hud); hw.addStretch()
        p.addWidget(hud_wrap)

        # Status
        self._hdr(p, "STATUS")
        self.lst = QLabel("OFFLINE")
        self.lst.setFont(QFont("Courier New", 9, QFont.Bold))
        self.lst.setStyleSheet(f"color:{C['dim']};letter-spacing:2px")
        p.addWidget(self.lst)
        self.scr_lbl = QLabel("  SCREEN OFF")
        self.scr_lbl.setFont(QFont("Courier New", 8))
        self.scr_lbl.setStyleSheet(f"color:{C['dim']}")
        p.addWidget(self.scr_lbl)

        # Memory status
        mem_ctx = self.ctrl.memory.get_context_string()
        sessions = self.ctrl.memory._data.get("sessions", 0)
        self.mem_lbl = QLabel(f"  MEMORY: Session #{sessions}")
        self.mem_lbl.setFont(QFont("Courier New", 8))
        self.mem_lbl.setStyleSheet(f"color:{C['y']};letter-spacing:1px")
        p.addWidget(self.mem_lbl)

        # Tunnel URL
        self._hdr(p, "TUNNEL URL")
        self.url_lbl = QLabel("Not started yet")
        self.url_lbl.setFont(QFont("Courier New", 8))
        self.url_lbl.setStyleSheet(f"color:{C['cyan']};word-wrap:break-word")
        self.url_lbl.setWordWrap(True); p.addWidget(self.url_lbl)

        # Buttons
        self.srv_btn = QPushButton("▶  START SERVER + TUNNEL")
        self.srv_btn.setFont(QFont("Courier New", 9, QFont.Bold))
        self.srv_btn.setStyleSheet(
            f"QPushButton{{background:{C['dcyan']};border:1px solid {C['cyan']};color:{C['cyan']};"
            f"border-radius:5px;padding:8px}}"
            f"QPushButton:hover{{background:{C['cyan']};color:{C['bg']}}}")
        self.srv_btn.clicked.connect(self._toggle); p.addWidget(self.srv_btn)

        cp_btn = QPushButton("⎘  COPY URL")
        cp_btn.setFont(QFont("Courier New", 8))
        cp_btn.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid {C['border']};color:{C['t2']};"
            f"border-radius:5px;padding:7px}}"
            f"QPushButton:hover{{background:{C['cyan']};color:{C['bg']}}}")
        cp_btn.clicked.connect(self._copy_url); p.addWidget(cp_btn)

        wb = QPushButton("⌘  OPEN JARVIS WEBSITE")
        wb.setFont(QFont("Courier New", 8))
        wb.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid {C['border']};color:{C['t2']};"
            f"border-radius:5px;padding:7px}}"
            f"QPushButton:hover{{background:{C['cyan']};color:{C['bg']}}}")
        wb.clicked.connect(self._open_website); p.addWidget(wb)

        # Capabilities
        p.addSpacing(6); self._hdr(p, "NEW CAPABILITIES")
        tools_lbl = QLabel(
            "✓ File Controller (read/write/copy/move/find)\n"
            f"{'✓' if PLAYWRIGHT else '⚠'} Browser Automation (Playwright)\n"
            "✓ Desktop Manager (organize/wallpaper)\n"
            "✓ Reminders (Task Scheduler)\n"
            "✓ Persistent Memory (cross-session)\n"
            "✓ Task Queue (priority + cancel)\n"
            "✓ Error Recovery (RETRY/SKIP/REPLAN)\n"
            "── Base PC Tools ──\n"
            "✓ Open Apps / URLs / YouTube\n"
            "✓ Mouse + Keyboard + Screenshot\n"
            "✓ Shell + Python Exec\n"
            "✓ Window Management\n"
            "✓ Web Search (DuckDuckGo)\n"
            f"{'✓' if PWA else '✗'} UI Element Control\n"
            f"{'✓' if PIL_OK else '✗'} Screen Streaming 1 FPS\n"
            f"── Python Tool Skills: {len(PythonTools.REGISTRY)} registered ──\n"
            "Add skills via PythonTools.REGISTRY + skillsDB.js")
        tools_lbl.setFont(QFont("Courier New", 8))
        tools_lbl.setStyleSheet(f"color:{C['text']};line-height:1.5"); p.addWidget(tools_lbl)

        if not PLAYWRIGHT:
            pw_note = QLabel("⚠ Playwright: pip install playwright\n   then: playwright install chromium")
            pw_note.setFont(QFont("Courier New", 7))
            pw_note.setStyleSheet(f"color:{C['y']}"); p.addWidget(pw_note)

        p.addStretch()
        lo.addWidget(w)

    def _right(self, lo):
        w = QWidget(); p = QVBoxLayout(w); p.setContentsMargins(0,0,0,0); p.setSpacing(0)

        hdr = QWidget(); hdr.setObjectName("P"); hdr.setFixedHeight(32)
        hh = QHBoxLayout(hdr); hh.setContentsMargins(12,0,12,0)
        self._hdr_i(hh, "◈  JARVIS S4 AGENT LOG  ◈  TOOLS + MEMORY + ERROR RECOVERY")
        p.addWidget(hdr)

        self.chat = QTextEdit(); self.chat.setReadOnly(True); self.chat.setObjectName("CL")
        p.addWidget(self.chat, 1)
        lo.addWidget(w, 1)

    def _ft(self, lo):
        bar = QWidget(); bar.setFixedHeight(22)
        h = QHBoxLayout(bar); h.setContentsMargins(12,0,12,0)
        self.ft = QLabel(f"  {APP} PC Server  |  S4 Agent  |  Tools+Memory+Browser+Files+Reminders  |  {CREATOR}")
        self.ft.setFont(QFont("Courier New", 8)); self.ft.setStyleSheet(f"color:{C['t2']}")
        self.cl = QLabel(); self.cl.setFont(QFont("Courier New", 8)); self.cl.setStyleSheet(f"color:{C['dim']}")
        h.addWidget(self.ft); h.addStretch(); h.addWidget(self.cl); lo.addWidget(bar)
        t = QTimer(self)
        t.timeout.connect(lambda: self.cl.setText(datetime.now().strftime("%Y.%m.%d  %H:%M:%S")))
        t.start(1000)

    def _hdr(self, lo, txt):
        l = QLabel(f"  {txt}"); l.setFont(QFont("Courier New", 8, QFont.Bold))
        l.setStyleSheet(f"color:{C['cyan']}"); lo.addWidget(l)
        f = QFrame(); f.setFrameShape(QFrame.HLine)
        f.setStyleSheet(f"background:{C['border']}"); lo.addWidget(f)

    def _hdr_i(self, lo, txt):
        l = QLabel(f"  {txt}"); l.setFont(QFont("Courier New", 8, QFont.Bold))
        l.setStyleSheet(f"color:{C['cyan']}"); lo.addWidget(l); lo.addStretch()

    def _css(self):
        self.setStyleSheet(
            f"#R{{background:{C['bg']};border:1px solid {C['border']};border-radius:8px}}"
            f"#TB{{background:{C['bg2']};border-radius:8px 8px 0 0}}"
            f"#B{{background:{C['bg']}}}"
            f"#P{{background:{C['panel']};border:1px solid {C['border']};border-radius:6px}}"
            f"#CL{{background:{C['bg2']};color:{C['text']};border:1px solid {C['border']};"
            f"border-radius:5px;padding:8px}}"
            f"QScrollBar:vertical{{background:{C['bg']};width:4px;border:none}}"
            f"QScrollBar::handle:vertical{{background:{C['border']};border-radius:2px}}"
            f"QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0}}")

    def _log(self, sender, text):
        ts  = datetime.now().strftime("%H:%M:%S")
        col = {
            "SYSTEM":   C["g"],
            "TOOL":     C["blue"],
            "ERROR":    C["r"],
            "MEMORY":   C["y"],
            "ACTIVITY": C["t2"],
        }.get(sender, C["t2"])
        self.chat.insertHtml(
            f'<span style="color:{col};font-family:Courier New;font-size:9px">'
            f'<b>[{ts}] {sender}:</b> {text}</span><br>')
        sb = self.chat.verticalScrollBar(); sb.setValue(sb.maximum())

    def _on_screen_toggle(self, on):
        if on:
            self.scr_lbl.setText("  SCREEN ●")
            self.scr_lbl.setStyleSheet(f"color:{C['g']};font-weight:bold")
        else:
            self.scr_lbl.setText("  SCREEN OFF")
            self.scr_lbl.setStyleSheet(f"color:{C['dim']}")

    def _auto(self):
        self._log("SYSTEM", f"Welcome Sir. J.A.R.V.I.S S4 Agent starting — Session #{self.ctrl.memory._data.get('sessions',0)}")
        self._log("SYSTEM", "Architecture: S4 | Planner+Executor+ErrorHandler+TaskQueue")
        self._log("MEMORY", f"Persistent memory loaded — {len(self.ctrl.memory._data.get('user',{}))} user facts, {len(self.ctrl.memory._data.get('facts',[]))} learned facts")
        self._log("SYSTEM", f"Python Tools: {len(PythonTools.REGISTRY)} registered — add via PythonTools.REGISTRY + skillsDB.js")
        if not PIL_OK:  self._log("ERROR", "Pillow not installed — Screen capture unavailable")
        if not AG:      self._log("ERROR", "PyAutoGUI not installed — Mouse/keyboard unavailable")
        if not PLAYWRIGHT: self._log("SYSTEM", "Playwright not installed — Browser automation limited. Run: pip install playwright && playwright install chromium")
        self._start()

    def _toggle(self):
        if self.srv and self.srv.running: self._stop()
        else: self._start()

    def _start(self):
        self._log("SYSTEM", "Starting server + tunnel...")
        self.srv_btn.setText("⏹  STOP SERVER")
        self.srv = PCServer(self.ctrl)
        self.srv.sig_log.connect(self._log)
        self.srv.sig_log.connect(lambda s, t: self.srv.broadcast_log(s, t))
        self.srv.sig_stat.connect(lambda s: self.ft.setText(f"  {s}"))
        self.srv.sig_on.connect(lambda: (
            self.lst.setText("CONNECTED"),
            self.lst.setStyleSheet(f"color:{C['g']};font-weight:bold"),
            self.hud.set_active(True, "ONLINE")))
        self.srv.sig_off.connect(self._offline)
        self.srv.sig_screen.connect(self._on_screen_toggle)
        self.srv.start()
        self.tunnel = TunnelManager()
        self.tunnel.sig_log.connect(self._log)
        self.tunnel.sig_url.connect(self._on_tunnel_url)
        self.tunnel.start()

    def _stop(self):
        if self.tunnel: self.tunnel.stop(); self.tunnel = None
        if self.srv:    self.srv.stop();    self.srv    = None
        self._offline()

    def _offline(self):
        self.lst.setText("OFFLINE"); self.lst.setStyleSheet(f"color:{C['dim']}")
        self.hud.set_active(False, "OFFLINE")
        self.srv_btn.setText("▶  START SERVER + TUNNEL")
        self.scr_lbl.setText("  SCREEN OFF"); self.scr_lbl.setStyleSheet(f"color:{C['dim']}")

    def _on_tunnel_url(self, url):
        self.url_lbl.setText(url); self.cfg.website_url = url
        self._log("SYSTEM", f"Tunnel ready → {url}")
        self._log("SYSTEM", "Paste this URL in JARVIS website Settings!")
        QTimer.singleShot(300, lambda: self._ps_copy(url, auto=True))

    def _ps_copy(self, url, auto=False):
        try:
            encoded = base64.b64encode(url.encode('utf-16-le')).decode('ascii')
            ps = (f"$b=[System.Convert]::FromBase64String('{encoded}');"
                  "$t=[System.Text.Encoding]::Unicode.GetString($b);"
                  "Set-Clipboard -Value $t")
            r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps],
                               capture_output=True, timeout=6)
            if r.returncode == 0:
                label = "✓ URL auto-copied!" if auto else "✓ URL copied!"
                self._log("SYSTEM", label); return
        except: pass
        try:
            QApplication.clipboard().setText(url); self._log("SYSTEM", "✓ URL copied!")
        except: self._log("SYSTEM", f"⚠ Manually copy: {url[:80]}")

    def _copy_url(self):
        url = self.url_lbl.text()
        if url and url != "Not started yet": self._ps_copy(url, auto=False)

    def _open_website(self): webbrowser.open("https://jarvis-haseeb.vercel.app")

    def closeEvent(self, e):
        if self.tunnel: self.tunnel.stop()
        if self.srv:    self.srv.stop()
        e.accept()


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    for a in ("AA_EnableHighDpiScaling", "AA_UseHighDpiPixmaps"):
        if hasattr(Qt, a): QApplication.setAttribute(getattr(Qt, a), True)
    app = QApplication(sys.argv); app.setApplicationName(APP)
    pal = QPalette()
    for role, col in [
        (QPalette.Window, C["bg"]), (QPalette.WindowText, C["text"]),
        (QPalette.Base, C["bg2"]), (QPalette.Text, C["text"]),
        (QPalette.Highlight, C["dcyan"]), (QPalette.HighlightedText, C["cyan"]),
    ]:
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    win = Win(); win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()