"""任务调度器：维护笔记队列，支持间隔发送和定时发送两种模式。"""
from __future__ import annotations

import json
import threading
import time
import traceback
from datetime import datetime, timedelta
from typing import List, Optional

from config import DEFAULT_INTERVAL_MINUTES, QUEUE_FILE, STATE_FILE
from image_render import build_images
from llm_generator import Note, generate_notes
from xhs_publisher import publish_note


class JobState:
    """发帖任务全局状态（内存 + 落盘）。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.running: bool = False
        self.topic: str = ""
        self.mode: str = "interval"
        self.interval_minutes: int = DEFAULT_INTERVAL_MINUTES
        self.schedule_times: List[str] = []
        self.queue: List[dict] = []
        self.posted: List[dict] = []
        self.last_error: str = ""
        self.next_post_at: Optional[str] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_evt = threading.Event()
        self._load()

    def _load(self):
        if QUEUE_FILE.exists():
            try:
                self.queue = json.loads(QUEUE_FILE.read_text("utf-8"))
            except Exception:
                self.queue = []
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text("utf-8"))
                self.topic = data.get("topic", "")
                self.mode = data.get("mode", "interval")
                self.interval_minutes = int(data.get("interval_minutes", DEFAULT_INTERVAL_MINUTES))
                self.schedule_times = data.get("schedule_times", [])
                self.posted = data.get("posted", [])
            except Exception:
                pass

    def _persist(self):
        QUEUE_FILE.write_text(json.dumps(self.queue, ensure_ascii=False, indent=2), "utf-8")
        STATE_FILE.write_text(
            json.dumps(
                {
                    "topic": self.topic,
                    "mode": self.mode,
                    "interval_minutes": self.interval_minutes,
                    "schedule_times": self.schedule_times,
                    "posted": self.posted[-200:],
                },
                ensure_ascii=False, indent=2,
            ),
            "utf-8",
        )

    def add_notes(self, notes: List[Note]) -> int:
        added = 0
        with self.lock:
            for note in notes:
                self.queue.append({
                    "title": note.title, "content": note.content,
                    "tags": note.tags, "images": [],
                })
                added += 1
            self._persist()
        return added

    def clear_queue(self):
        with self.lock:
            self.queue.clear()
            self._persist()

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "running": self.running,
                "topic": self.topic,
                "mode": self.mode,
                "interval_minutes": self.interval_minutes,
                "schedule_times": self.schedule_times,
                "queue_size": len(self.queue),
                "posted_count": len(self.posted),
                "next_post_at": self.next_post_at,
                "last_error": self.last_error,
                "queue_preview": [
                    {"title": q["title"], "content": q["content"][:60] + "..."}
                    for q in self.queue[:5]
                ],
                "posted_recent": self.posted[-10:][::-1],
            }

    def start(self, topic: str, mode: str = "interval",
              interval_minutes: int = 60, schedule_times: Optional[List[str]] = None):
        with self.lock:
            if self.running:
                raise RuntimeError("任务已在运行中")
            self.topic = topic
            self.mode = mode
            self.interval_minutes = max(1, int(interval_minutes))
            self.schedule_times = schedule_times or []
            self.running = True
            self._stop_evt.clear()
            self._persist()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        with self.lock:
            self.running = False
            self.next_post_at = None
            self._stop_evt.set()

    def _loop(self):
        try:
            if self.mode == "schedule":
                self._loop_schedule()
            else:
                self._loop_interval()
        finally:
            with self.lock:
                self.running = False
                self.next_post_at = None

    def _loop_interval(self):
        is_first = True
        while not self._stop_evt.is_set():
            if not is_first:
                wait_seconds = self.interval_minutes * 60
                next_time = datetime.now() + timedelta(seconds=wait_seconds)
                with self.lock:
                    self.next_post_at = next_time.strftime("%Y-%m-%d %H:%M:%S")
                if not self._sleep_until(wait_seconds):
                    break
            is_first = False
            if not self._post_one():
                break

    def _loop_schedule(self):
        while not self._stop_evt.is_set():
            next_dt = self._calc_next_schedule_time()
            if next_dt is None:
                with self.lock:
                    self.last_error = "没有设置有效的定时时间"
                break

            with self.lock:
                self.next_post_at = next_dt.strftime("%Y-%m-%d %H:%M:%S")

            wait_seconds = (next_dt - datetime.now()).total_seconds()
            if wait_seconds > 0:
                if not self._sleep_until(wait_seconds):
                    break

            if not self._post_one():
                break

    def _calc_next_schedule_time(self) -> Optional[datetime]:
        if not self.schedule_times:
            return None
        now = datetime.now()
        candidates = []
        for time_str in self.schedule_times:
            try:
                hour, minute = map(int, time_str.strip().split(":"))
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
                candidates.append(target)
            except (ValueError, IndexError):
                continue
        return min(candidates) if candidates else None

    def _sleep_until(self, total_seconds: float) -> bool:
        """分段休眠，返回 False 表示被中断。"""
        slept = 0.0
        while slept < total_seconds and not self._stop_evt.is_set():
            time.sleep(min(2, total_seconds - slept))
            slept += 2
        return not self._stop_evt.is_set()

    def _post_one(self) -> bool:
        """从队列取一条并发布。返回 False 表示队列空应停止。"""
        with self.lock:
            if not self.queue:
                self.last_error = "队列为空，已自动停止。请生成内容后再启动。"
                return False
            item = self.queue.pop(0)
            self._persist()

        try:
            images = build_images(item["title"], item["content"])
            publish_note(item["title"], item["content"], item["tags"], images)
            with self.lock:
                self.posted.append({
                    "title": item["title"],
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
                self.last_error = ""
                self._persist()
        except Exception as exc:
            error_detail = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-500:]}"
            with self.lock:
                self.last_error = error_detail
                self.queue.append(item)
                self._persist()
            time.sleep(10)
        return True


job_state = JobState()


def generate_and_enqueue(topic: str, count: int = 20) -> int:
    """生成笔记并加入队列。"""
    notes = generate_notes(topic, count)
    return job_state.add_notes(notes)
