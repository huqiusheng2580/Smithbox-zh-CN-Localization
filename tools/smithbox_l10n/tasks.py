"""后台任务总线：线程执行 + 进度推送，保证 UI 不卡死。"""

import threading
import time
import traceback
from datetime import datetime


class TaskContext(object):
    def __init__(self, bus, task_id):
        self._bus = bus
        self.task_id = task_id

    def progress(self, message, current=0, total=0):
        self._bus._emit(self.task_id, message=message, current=current, total=total)

    def should_stop(self):
        return self._bus._stop.is_set()

    def checkpoint(self):
        if self.should_stop():
            raise TaskCancelled()


class TaskCancelled(Exception):
    pass


class TaskBus(object):
    def __init__(self, notifier=None):
        self.notifier = notifier
        self._lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()
        self._state = {"status": "idle", "title": "", "message": "", "current": 0, "total": 0}
        self._logs = []
        self._last_push = 0.0
        self._current_id = 0

    # ------------------------------------------------------------- 状态
    @property
    def running(self):
        return self._state.get("status") == "running"

    def snapshot(self):
        with self._lock:
            data = dict(self._state)
            data["logs"] = list(self._logs[-120:])
        return data

    def push(self, force=False):
        if not self.notifier:
            return
        now = time.time()
        if not force and now - self._last_push < 0.15:
            return
        self._last_push = now
        try:
            self.notifier(self.snapshot())
        except Exception:
            pass

    def _emit(self, task_id, message=None, current=None, total=None, status=None):
        with self._lock:
            if task_id != self._current_id:
                return
            if message is not None:
                self._state["message"] = message
                self._logs.append("%s  %s" % (datetime.now().strftime("%H:%M:%S"), message))
            if current is not None:
                self._state["current"] = current
            if total is not None:
                self._state["total"] = total
            if status is not None:
                self._state["status"] = status
        self.push(force=status is not None)

    # ------------------------------------------------------------- 控制
    def start(self, title, func):
        if self.running:
            raise RuntimeError("已有任务在运行：%s" % self._state.get("title"))
        self._stop.clear()
        self._current_id += 1
        task_id = self._current_id
        with self._lock:
            self._logs = []
            self._state = {"status": "running", "title": title, "message": "启动", "current": 0, "total": 0}
        self.push(force=True)

        def wrapper():
            context = TaskContext(self, task_id)
            try:
                result = func(context)
                with self._lock:
                    self._state["result"] = result
                self._emit(task_id, message="完成", status="done")
            except TaskCancelled:
                self._emit(task_id, message="已停止", status="cancelled")
            except Exception as exc:
                with self._lock:
                    self._state["error"] = "%s\n%s" % (exc, traceback.format_exc(limit=6))
                self._emit(task_id, message="失败：%s" % exc, status="error")

        self._thread = threading.Thread(target=wrapper, daemon=True)
        self._thread.start()
        return task_id

    def stop(self):
        if self.running:
            self._stop.set()
            return True
        return False
