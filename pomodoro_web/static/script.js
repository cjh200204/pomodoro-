/**
 * 番茄钟 Web 版 — 前端逻辑
 * 计时器使用 Date.now() 时间戳补偿算法，不依赖 setInterval 精度
 */

// ── 全局状态 ──
const state = {
    sessionType: "work",        // "work" | "short_break" | "long_break"
    sessionCount: 0,            // 已完成的工作番茄数
    totalSeconds: 120 * 60,     // 当前阶段总秒数
    remainingSeconds: 120 * 60, // 剩余秒数
    timerState: "idle",         // "idle" | "running" | "paused"
    startedAt: null,            // 计时开始的时间戳 (Date.now())
    elapsedBeforePause: 0,      // 暂停前已经过的秒数
    selectedTaskId: null,       // 当前选中的任务 ID
    tickInterval: null,         // setInterval 句柄
    settings: {},               // 当前设置
};

// ── DOM 引用 ──
const $ = (id) => document.getElementById(id);

// ── 常量 ──
const CIRCUMFERENCE = 2 * Math.PI * 88; // SVG 圆环周长 (r=88)
const PHASE_LABELS = {
    work: "工作时间",
    short_break: "短休息",
    long_break: "长休息",
};
const PHASE_EMOJIS = {
    work: "🍅 番茄钟",
    short_break: "☕ 休息一下",
    long_break: "🎉 长休息",
};

// ── 初始化 ──
async function init() {
    // 初始化 SVG 圆环
    const ring = $("progressRing");
    ring.setAttribute("stroke-dasharray", CIRCUMFERENCE);
    ring.setAttribute("stroke-dashoffset", "0");

    // 并行加载初始数据
    const [infoRes, tasksRes, statsRes] = await Promise.all([
        fetch("/api/timer/info").then(r => r.json()),
        fetch("/api/tasks").then(r => r.json()),
        fetch("/api/stats").then(r => r.json()),
    ]);

    // 应用计时器信息
    state.sessionCount = infoRes.session_count;
    state.settings = infoRes.settings;
    applySettings();

    // 渲染任务列表
    renderTasks(tasksRes);
    if (tasksRes.length > 0 && !state.selectedTaskId) {
        state.selectedTaskId = tasksRes[0].id;
        updateTaskSelectionDOM();
    }

    // 渲染统计
    renderStats(statsRes);

    // 请求通知权限
    if ("Notification" in window && Notification.permission === "default") {
        Notification.requestPermission();
    }

    // 更新显示
    updateTimerDisplay();
    updateButtonStates();
    updatePhaseUI();

    // 绑定事件
    bindEvents();
}

// ── 设置应用 ──
function applySettings() {
    state.totalSeconds = parseInt(state.settings.work_min) * 60;
    state.remainingSeconds = state.totalSeconds;
}

// ── 计时器核心 ──
function startTimer() {
    if (state.timerState === "running") return;

    if (state.timerState === "paused") {
        // 从暂停恢复
        state.startedAt = Date.now();
        state.timerState = "running";
    } else {
        // 新开始
        state.startedAt = Date.now();
        state.elapsedBeforePause = 0;
        state.timerState = "running";
    }

    updateButtonStates();
    state.tickInterval = setInterval(tick, 250); // 250ms 刷新，保证后台恢复时快速修正
}

function pauseTimer() {
    if (state.timerState !== "running") return;
    state.elapsedBeforePause += (Date.now() - state.startedAt) / 1000;
    state.timerState = "paused";
    clearInterval(state.tickInterval);
    updateButtonStates();
}

function resetTimer() {
    clearInterval(state.tickInterval);
    state.timerState = "idle";
    state.remainingSeconds = state.totalSeconds;
    state.startedAt = null;
    state.elapsedBeforePause = 0;
    updateTimerDisplay();
    updateButtonStates();
    updateProgressRing(0);
}

function skipPhase() {
    clearInterval(state.tickInterval);
    state.timerState = "idle";
    onPhaseComplete(true); // skipped = true
    updateButtonStates();
}

function tick() {
    if (state.timerState !== "running") return;

    const elapsed = state.elapsedBeforePause + (Date.now() - state.startedAt) / 1000;
    state.remainingSeconds = Math.max(0, Math.round(state.totalSeconds - elapsed));

    const progress = state.totalSeconds > 0
        ? Math.min(1, elapsed / state.totalSeconds)
        : 0;
    updateTimerDisplay();
    updateProgressRing(progress);

    if (state.remainingSeconds <= 0) {
        clearInterval(state.tickInterval);
        state.timerState = "idle";
        onPhaseComplete(false); // skipped = false
        updateButtonStates();
    }
}

async function onPhaseComplete(skipped) {
    playSound();

    // 桌面通知
    if (Notification.permission === "granted") {
        const label = PHASE_LABELS[state.sessionType];
        new Notification("番茄钟", {
            body: `"${label}" 阶段结束！`,
            silent: true,
        });
    }

    if (state.sessionType === "work") {
        state.sessionCount++;
        const durationSeconds = skipped ? 0 : state.totalSeconds - state.remainingSeconds;

        // 记录到后端
        try {
            await fetch("/api/sessions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    task_id: state.selectedTaskId,
                    session_type: "work",
                    duration_seconds: durationSeconds,
                    completed: skipped ? 0 : 1,
                }),
            });
        } catch (e) {
            console.error("记录失败:", e);
        }
    }

    // 切换到下一阶段
    if (state.sessionType === "work") {
        const interval = parseInt(state.settings.long_break_interval) || 4;
        if (state.sessionCount % interval === 0) {
            state.sessionType = "long_break";
            state.totalSeconds = parseInt(state.settings.long_break_min) * 60;
        } else {
            state.sessionType = "short_break";
            state.totalSeconds = parseInt(state.settings.short_break_min) * 60;
        }
    } else {
        state.sessionType = "work";
        state.totalSeconds = parseInt(state.settings.work_min) * 60;
    }

    state.remainingSeconds = state.totalSeconds;
    state.startedAt = null;
    state.elapsedBeforePause = 0;
    state.timerState = "idle";
    updatePhaseUI();
    updateTimerDisplay();
    updateProgressRing(0);
    $("lblCount").textContent = `已完成: ${state.sessionCount} 个番茄`;

    // 刷新统计和任务列表
    try {
        const [tasksRes, statsRes] = await Promise.all([
            fetch("/api/tasks").then(r => r.json()),
            fetch("/api/stats").then(r => r.json()),
        ]);
        renderTasks(tasksRes);
        renderStats(statsRes);
    } catch (e) {
        console.error("刷新数据失败:", e);
    }
}

// ── 显示更新 ──
function updateTimerDisplay() {
    const mins = Math.floor(state.remainingSeconds / 60);
    const secs = state.remainingSeconds % 60;
    $("timerText").textContent = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;

    // 更新浏览器标签页标题
    document.title = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")} - 番茄钟`;
}

function updateProgressRing(progress) {
    const ring = $("progressRing");
    const offset = CIRCUMFERENCE * (1 - progress);
    ring.setAttribute("stroke-dashoffset", offset);

    // 更新圆环颜色
    const color = getPhaseColor();
    ring.setAttribute("stroke", color);

    // 更新进度条
    const bar = $("progressBar");
    bar.value = progress * 100;
    bar.className = "progress-bar " + state.sessionType;
}

function getPhaseColor() {
    const colors = {
        work: "#e74c3c",
        short_break: "#2ecc71",
        long_break: "#3498db",
    };
    return colors[state.sessionType] || "#e74c3c";
}

function updatePhaseUI() {
    $("lblSession").textContent = PHASE_LABELS[state.sessionType];
    $("headerTitle").textContent = PHASE_EMOJIS[state.sessionType];
    $("lblCount").textContent = `已完成: ${state.sessionCount} 个番茄`;
}

function updateButtonStates() {
    const btnStart = $("btnStart");
    const btnPause = $("btnPause");
    const btnReset = $("btnReset");

    switch (state.timerState) {
        case "idle":
            btnStart.disabled = false;
            btnStart.textContent = "▶ 开始";
            btnPause.disabled = true;
            btnReset.disabled = true;
            break;
        case "running":
            btnStart.disabled = true;
            btnPause.disabled = false;
            btnReset.disabled = false;
            break;
        case "paused":
            btnStart.disabled = false;
            btnStart.textContent = "▶ 继续";
            btnPause.disabled = true;
            btnReset.disabled = false;
            break;
    }
}

// ── 任务管理 ──
function renderTasks(tasks) {
    const list = $("taskList");
    list.innerHTML = "";

    tasks.forEach(task => {
        const li = document.createElement("li");
        li.setAttribute("data-id", task.id);
        if (task.id === state.selectedTaskId) {
            li.classList.add("selected");
        }

        li.innerHTML = `
            <span class="task-name">${escapeHtml(task.name)}</span>
            <span class="task-count">${task.pomodoro_count} 🍅</span>
            <span class="task-actions">
                <button class="btn-rename" title="重命名">✏</button>
                <button class="btn-archive" title="归档">🗑</button>
            </span>
        `;

        // 点击选中任务
        li.addEventListener("click", (e) => {
            // 忽略按钮点击
            if (e.target.closest(".btn-rename") || e.target.closest(".btn-archive")) return;
            state.selectedTaskId = task.id;
            updateTaskSelectionDOM();
        });

        // 重命名按钮
        li.querySelector(".btn-rename").addEventListener("click", () => {
            const newName = prompt("重命名为：", task.name);
            if (newName && newName.trim()) {
                renameTask(task.id, newName.trim());
            }
        });

        // 归档按钮
        li.querySelector(".btn-archive").addEventListener("click", async () => {
            if (!confirm(`确定归档任务"${task.name}"？`)) return;
            await fetch(`/api/tasks/${task.id}`, { method: "DELETE" });
            if (state.selectedTaskId === task.id) {
                state.selectedTaskId = null;
            }
            await refreshTasks();
        });

        list.appendChild(li);
    });
}

function updateTaskSelectionDOM() {
    document.querySelectorAll(".task-list li").forEach(li => {
        const taskId = parseInt(li.getAttribute("data-id"));
        if (taskId === state.selectedTaskId) {
            li.classList.add("selected");
        } else {
            li.classList.remove("selected");
        }
    });
}

async function addTask() {
    const input = $("inputTaskName");
    const name = input.value.trim();
    if (!name) return;

    try {
        const res = await fetch("/api/tasks", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name }),
        });
        const task = await res.json();
        state.selectedTaskId = task.id;
        input.value = "";
        await refreshTasks();
    } catch (e) {
        console.error("添加任务失败:", e);
    }
}

async function renameTask(taskId, name) {
    try {
        await fetch(`/api/tasks/${taskId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name }),
        });
        await refreshTasks();
    } catch (e) {
        console.error("重命名失败:", e);
    }
}

async function refreshTasks() {
    try {
        const tasks = await fetch("/api/tasks").then(r => r.json());
        renderTasks(tasks);

        // 如果当前选中任务不存在，选第一个
        if (tasks.length > 0) {
            const found = tasks.find(t => t.id === state.selectedTaskId);
            if (!found) {
                state.selectedTaskId = tasks[0].id;
            }
        } else {
            state.selectedTaskId = null;
        }
        updateTaskSelectionDOM();
    } catch (e) {
        console.error("刷新任务失败:", e);
    }
}

// ── 统计渲染 ──
function renderStats(data) {
    $("statToday").textContent = data.today_pomodoros;
    $("statTotal").textContent = data.total_pomodoros;

    // 按任务统计
    const list = $("taskStats");
    list.innerHTML = "";
    data.by_task.forEach(item => {
        const li = document.createElement("li");
        li.innerHTML = `<span>${escapeHtml(item.task_name)}</span><span>${item.count}</span>`;
        list.appendChild(li);
    });

    // 最近记录
    const tbody = $("historyBody");
    tbody.innerHTML = "";
    data.recent_sessions.forEach(s => {
        const tr = document.createElement("tr");
        const typeLabel = PHASE_LABELS[s.session_type] || s.session_type;
        const statusIcon = s.completed ? "✅" : "❌";
        tr.innerHTML = `
            <td>${escapeHtml(s.ended_at)}</td>
            <td>${escapeHtml(s.task_name || "-")}</td>
            <td>${typeLabel}</td>
            <td>${s.duration_minutes} 分钟</td>
            <td>${statusIcon}</td>
        `;
        tbody.appendChild(tr);
    });
}

// ── 设置管理 ──
function openSettings() {
    $("settingWork").value = state.settings.work_min || 120;
    $("settingShortBreak").value = state.settings.short_break_min || 5;
    $("settingLongBreak").value = state.settings.long_break_min || 15;
    $("settingInterval").value = state.settings.long_break_interval || 4;
    $("modalOverlay").classList.add("show");
}

function closeSettings() {
    $("modalOverlay").classList.remove("show");
}

async function saveSettings() {
    const data = {
        work_min: $("settingWork").value,
        short_break_min: $("settingShortBreak").value,
        long_break_min: $("settingLongBreak").value,
        long_break_interval: $("settingInterval").value,
    };

    try {
        const res = await fetch("/api/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(data),
        });
        state.settings = await res.json();
        applySettings();
        resetTimer();
        closeSettings();
    } catch (e) {
        console.error("保存设置失败:", e);
        alert("保存设置失败，请检查后端是否运行");
    }
}

// ── 声音通知 ──
function playSound() {
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        // 三连音提示
        [600, 800, 1000].forEach((freq, i) => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.frequency.value = freq;
            osc.type = "sine";
            const startTime = ctx.currentTime + i * 0.15;
            gain.gain.setValueAtTime(0.3, startTime);
            gain.gain.exponentialRampToValueAtTime(0.001, startTime + 0.2);
            osc.start(startTime);
            osc.stop(startTime + 0.2);
        });
    } catch (e) {
        // 静默失败
    }
}

// ── 事件绑定 ──
function bindEvents() {
    $("btnStart").addEventListener("click", startTimer);
    $("btnPause").addEventListener("click", pauseTimer);
    $("btnReset").addEventListener("click", resetTimer);
    $("btnSkip").addEventListener("click", skipPhase);
    $("btnAddTask").addEventListener("click", addTask);
    $("btnSettings").addEventListener("click", openSettings);
    $("btnSaveSettings").addEventListener("click", saveSettings);
    $("btnCancelSettings").addEventListener("click", closeSettings);

    // 回车添加任务
    $("inputTaskName").addEventListener("keydown", (e) => {
        if (e.key === "Enter") addTask();
    });

    // 点击遮罩关闭设置
    $("modalOverlay").addEventListener("click", (e) => {
        if (e.target === $("modalOverlay")) closeSettings();
    });

    // 页面可见性变化时，立即刷新计时器显示
    document.addEventListener("visibilitychange", () => {
        if (document.hidden === false && state.timerState === "running") {
            tick();
        }
    });
}

// ── 工具函数 ──
function escapeHtml(str) {
    if (!str) return "";
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

// ── 启动 ──
document.addEventListener("DOMContentLoaded", init);
