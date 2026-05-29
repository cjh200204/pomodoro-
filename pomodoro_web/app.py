"""
番茄钟 Web 版 — Flask 后端
"""
from flask import Flask, render_template, request, jsonify
import database

app = Flask(__name__)


@app.teardown_appcontext
def close_db(exception=None):
    """请求结束后关闭数据库连接"""
    pass


# ── 页面路由 ──

@app.route("/")
def index():
    """返回单页 HTML"""
    return render_template("index.html")


# ── 计时器信息 ──

@app.route("/api/timer/info")
def timer_info():
    """获取当前计时器所需信息"""
    conn = database.get_db()
    try:
        settings = database.get_settings(conn)
        # 从数据库查询已完成的 session 数量来计算当前阶段
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM pomodoro_records WHERE session_type = 'work' AND completed = 1"
        ).fetchone()
        session_count = row["cnt"]

        return jsonify({
            "session_type": "work",
            "session_count": session_count,
            "settings": settings,
        })
    finally:
        conn.close()


# ── 记录阶段完成 ──

@app.route("/api/sessions", methods=["POST"])
def record_session():
    """记录一个完成的阶段"""
    data = request.get_json()
    conn = database.get_db()
    try:
        record_id = database.record_session(
            conn,
            task_id=data.get("task_id"),
            session_type=data["session_type"],
            duration_seconds=data["duration_seconds"],
            completed=data.get("completed", 1),
        )
        return jsonify({"id": record_id, "message": "记录成功"})
    finally:
        conn.close()


# ── 任务 CRUD ──

@app.route("/api/tasks", methods=["GET", "POST"])
def tasks():
    """获取任务列表 或 创建新任务"""
    conn = database.get_db()
    try:
        if request.method == "GET":
            tasks_list = database.get_tasks(conn)
            return jsonify(tasks_list)
        else:
            data = request.get_json()
            task = database.create_task(conn, data["name"])
            return jsonify(task), 201
    finally:
        conn.close()


@app.route("/api/tasks/<int:task_id>", methods=["PUT", "DELETE"])
def task_detail(task_id):
    """更新或删除指定任务"""
    conn = database.get_db()
    try:
        if request.method == "PUT":
            data = request.get_json()
            database.update_task(conn, task_id, data["name"])
            return jsonify({"message": "任务已更新"})
        else:
            database.archive_task(conn, task_id)
            return jsonify({"message": "任务已归档"})
    finally:
        conn.close()


# ── 统计数据 ──

@app.route("/api/stats")
def stats():
    """获取统计数据"""
    conn = database.get_db()
    try:
        return jsonify(database.get_stats(conn))
    finally:
        conn.close()


# ── 设置 ──

@app.route("/api/settings", methods=["GET", "PUT"])
def settings():
    """获取或更新设置"""
    conn = database.get_db()
    try:
        if request.method == "GET":
            return jsonify(database.get_settings(conn))
        else:
            data = request.get_json()
            database.update_settings(conn, data)
            return jsonify(database.get_settings(conn))
    finally:
        conn.close()


# ── 启动入口 ──

if __name__ == "__main__":
    import webbrowser
    import threading

    # 延迟 1 秒后打开浏览器
    def open_browser():
        webbrowser.open("http://127.0.0.1:5000")

    threading.Timer(1.0, open_browser).start()

    print("=" * 40)
    print("  番茄钟 Web 版已启动！")
    print("  浏览器访问: http://127.0.0.1:5000")
    print("  按 Ctrl+C 停止服务器")
    print("=" * 40)

    app.run(host="127.0.0.1", port=5000, debug=False)
