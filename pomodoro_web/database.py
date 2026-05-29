"""
番茄钟数据库层
使用 SQLite 存储任务、番茄记录和设置
"""
import sqlite3
from pathlib import Path
from datetime import datetime

# 数据库文件放在项目根目录
DB_PATH = Path(__file__).parent.parent / "pomodoro.db"


def get_db() -> sqlite3.Connection:
    """获取数据库连接，首次调用时自动建表并插入默认数据"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row  # 让查询结果可以通过列名访问
    conn.execute("PRAGMA foreign_keys = ON")
    _init_tables(conn)
    return conn


def _init_tables(conn: sqlite3.Connection):
    """建表（如果不存在）+ 插入默认数据（如果为空）"""
    # ── 设置表 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    # ── 任务表 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            archived   INTEGER DEFAULT 0
        )
    """)

    # ── 番茄记录表 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pomodoro_records (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id          INTEGER,
            session_type     TEXT NOT NULL,
            started_at       TIMESTAMP NOT NULL,
            ended_at         TIMESTAMP NOT NULL,
            duration_seconds INTEGER NOT NULL,
            completed        INTEGER DEFAULT 1,
            FOREIGN KEY (task_id) REFERENCES tasks(id)
        )
    """)

    # 插入默认设置（如果为空）
    cursor = conn.execute("SELECT COUNT(*) FROM settings")
    if cursor.fetchone()[0] == 0:
        defaults = [
            ("work_min", "120"),
            ("short_break_min", "5"),
            ("long_break_min", "15"),
            ("long_break_interval", "4"),
        ]
        conn.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?)", defaults
        )

    # 插入默认任务（如果为空）
    cursor = conn.execute("SELECT COUNT(*) FROM tasks")
    if cursor.fetchone()[0] == 0:
        conn.execute("INSERT INTO tasks (name) VALUES (?)", ("未分类",))

    conn.commit()


# ── 设置相关操作 ──

def get_settings(conn: sqlite3.Connection) -> dict:
    """获取所有设置为字典"""
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


def update_settings(conn: sqlite3.Connection, data: dict):
    """更新设置，data 为 {key: value} 字典"""
    for key, value in data.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, str(value), str(value)),
        )
    conn.commit()


# ── 任务相关操作 ──

def get_tasks(conn: sqlite3.Connection) -> list[dict]:
    """获取所有活跃任务，附带每个任务完成的番茄数"""
    rows = conn.execute("""
        SELECT t.id, t.name, t.created_at,
               COUNT(pr.id) AS pomodoro_count
        FROM tasks t
        LEFT JOIN pomodoro_records pr
            ON pr.task_id = t.id
            AND pr.session_type = 'work'
            AND pr.completed = 1
        WHERE t.archived = 0
        GROUP BY t.id
        ORDER BY t.id DESC
    """).fetchall()
    return [dict(row) for row in rows]


def create_task(conn: sqlite3.Connection, name: str) -> dict:
    """创建新任务，返回任务信息"""
    cursor = conn.execute(
        "INSERT INTO tasks (name) VALUES (?)", (name,)
    )
    conn.commit()
    return {"id": cursor.lastrowid, "name": name, "pomodoro_count": 0}


def update_task(conn: sqlite3.Connection, task_id: int, name: str):
    """重命名任务"""
    conn.execute("UPDATE tasks SET name = ? WHERE id = ?", (name, task_id))
    conn.commit()


def archive_task(conn: sqlite3.Connection, task_id: int):
    """归档任务（软删除）"""
    conn.execute("UPDATE tasks SET archived = 1 WHERE id = ?", (task_id,))
    conn.commit()


# ── 记录相关操作 ──

def record_session(
    conn: sqlite3.Connection,
    task_id: int | None,
    session_type: str,
    duration_seconds: int,
    completed: int = 1,
):
    """记录一个完成的阶段"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 计算开始时间
    from datetime import timedelta
    started = (datetime.now() - timedelta(seconds=duration_seconds)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    cursor = conn.execute(
        """INSERT INTO pomodoro_records
           (task_id, session_type, started_at, ended_at, duration_seconds, completed)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (task_id, session_type, started, now, duration_seconds, completed),
    )
    conn.commit()
    return cursor.lastrowid


def get_stats(conn: sqlite3.Connection) -> dict:
    """获取统计数据：今日番茄数、总计、按任务统计、最近记录"""
    today = datetime.now().strftime("%Y-%m-%d")

    # 今日完成的工作番茄数
    today_count = conn.execute(
        """SELECT COUNT(*) FROM pomodoro_records
           WHERE session_type = 'work'
           AND completed = 1
           AND date(ended_at) = ?""",
        (today,),
    ).fetchone()[0]

    # 总完成的工作番茄数
    total_count = conn.execute(
        """SELECT COUNT(*) FROM pomodoro_records
           WHERE session_type = 'work' AND completed = 1"""
    ).fetchone()[0]

    # 按任务统计（仅工作阶段）
    by_task = conn.execute("""
        SELECT t.name AS task_name, COUNT(pr.id) AS count
        FROM tasks t
        LEFT JOIN pomodoro_records pr
            ON pr.task_id = t.id
            AND pr.session_type = 'work'
            AND pr.completed = 1
        GROUP BY t.id
        ORDER BY count DESC
    """).fetchall()

    # 最近 10 条记录
    recent = conn.execute("""
        SELECT pr.id, t.name AS task_name, pr.session_type,
               pr.ended_at, pr.duration_seconds, pr.completed
        FROM pomodoro_records pr
        LEFT JOIN tasks t ON t.id = pr.task_id
        ORDER BY pr.ended_at DESC
        LIMIT 10
    """).fetchall()

    return {
        "today_pomodoros": today_count,
        "total_pomodoros": total_count,
        "by_task": [dict(row) for row in by_task],
        "recent_sessions": [
            {
                **dict(row),
                "duration_minutes": row["duration_seconds"] // 60,
            }
            for row in recent
        ],
    }
