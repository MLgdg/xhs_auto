"""Flask 后端：Web 页面 + API。"""
from __future__ import annotations

import threading
import traceback

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

from config import DEFAULT_GENERATE_COUNT, DEFAULT_INTERVAL_MINUTES
from scheduler import generate_and_enqueue, job_state
from xhs_publisher import browser_alive, check_cookie, login_xhs, shutdown_browser

app = Flask(__name__, template_folder="templates", static_folder="static")
CORS(app)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    data = job_state.snapshot()
    data["cookie_valid"] = check_cookie()
    data["browser_alive"] = browser_alive()
    return jsonify(data)


@app.route("/api/login", methods=["POST"])
def api_login():
    """触发扫码登录（会弹出浏览器）。"""
    def run_login():
        try:
            login_xhs()
        except Exception:
            traceback.print_exc()

    threading.Thread(target=run_login, daemon=True).start()
    return jsonify({"ok": True, "msg": "已触发登录，请在弹出的浏览器中扫码"})


@app.route("/api/check_cookie")
def api_check_cookie():
    valid = check_cookie()
    return jsonify({"ok": True, "valid": valid})


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(force=True) or {}
    topic = (data.get("topic") or "").strip()
    count = int(data.get("count") or DEFAULT_GENERATE_COUNT)
    if not topic:
        return jsonify({"ok": False, "msg": "请填写主题"}), 400
    try:
        added = generate_and_enqueue(topic, count)
        return jsonify({"ok": True, "added": added, "msg": f"已生成 {added} 条加入队列"})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"ok": False, "msg": f"生成失败: {exc}"}), 500


@app.route("/api/start", methods=["POST"])
def api_start():
    data = request.get_json(force=True) or {}
    topic = (data.get("topic") or job_state.topic).strip()
    mode = data.get("mode", "interval")
    interval = int(data.get("interval_minutes") or DEFAULT_INTERVAL_MINUTES)
    schedule_times = data.get("schedule_times") or []

    if not topic:
        return jsonify({"ok": False, "msg": "请填写主题"}), 400

    try:
        job_state.start(topic, mode=mode, interval_minutes=interval, schedule_times=schedule_times)
        if mode == "schedule":
            msg = f"已启动定时模式，每日 {', '.join(schedule_times)} 自动发帖"
        else:
            msg = f"已启动间隔模式，每 {interval} 分钟发一条"
        return jsonify({"ok": True, "msg": msg})
    except Exception as exc:
        return jsonify({"ok": False, "msg": str(exc)}), 400


@app.route("/api/stop", methods=["POST"])
def api_stop():
    job_state.stop()
    return jsonify({"ok": True, "msg": "已停止"})


@app.route("/api/clear", methods=["POST"])
def api_clear():
    job_state.clear_queue()
    return jsonify({"ok": True, "msg": "队列已清空"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5500, debug=False)
