"""
番茄钟 — Tkinter 桌面版
全 Canvas 绘制，所有 UI 直接画在背景图上，实现"透明"效果
"""
import tkinter as tk
from PIL import Image, ImageTk, ImageEnhance
import os

try:
    import winsound
    def play_sound():
        winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)
except ImportError:
    def play_sound():
        print("\a", end="", flush=True)


# ── 配置 ──────────────────────────────────────────────────
WORK_MIN = 120
SHORT_BREAK_MIN = 5
LONG_BREAK_MIN = 15
LONG_BREAK_INTERVAL = 4

WIN_W = 320
WIN_H = 420

COLOR_WORK = "#e74c3c"
COLOR_SHORT_BREAK = "#2ecc71"
COLOR_LONG_BREAK = "#3498db"


class PomodoroTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("番茄钟")
        self.root.geometry(f"{WIN_W}x{WIN_H}")
        self.root.resizable(False, False)
        self.root.configure(bg="#000000")

        # ── 状态 ──
        self.remaining_seconds = WORK_MIN * 60
        self.total_seconds = WORK_MIN * 60
        self.running = False
        self.paused = False
        self.current_session = "work"
        self.session_count = 0
        self.after_id = None
        self._btn_disabled = {}
        self._btn_orig_colors = {}

        # ── 加载封面图 ──
        self._load_cover_image()

        # ── 构建 UI（全 Canvas）──
        self._build_canvas()
        self._update_display()

    # ═══════════════════════════════════════════════════════════
    #  封面图片
    # ═══════════════════════════════════════════════════════════
    def _load_cover_image(self):
        img_path = os.path.join(os.path.dirname(__file__), "pomodoro_bg.jpg")
        if not os.path.exists(img_path):
            self.bg_photo = None
            return

        pil_img = Image.open(img_path)

        # 居中裁剪为 3:4
        target_ratio = 3 / 4
        img_w, img_h = pil_img.size
        img_ratio = img_w / img_h
        if img_ratio > target_ratio:
            new_w = int(img_h * target_ratio)
            left = (img_w - new_w) // 2
            pil_img = pil_img.crop((left, 0, left + new_w, img_h))
        else:
            new_h = int(img_w / target_ratio)
            top = (img_h - new_h) // 2
            pil_img = pil_img.crop((0, top, img_w, top + new_h))

        # 缩放到窗口
        pil_img = pil_img.resize((WIN_W, WIN_H), Image.LANCZOS)

        # 微降亮度，让白色文字更清晰
        enhancer = ImageEnhance.Brightness(pil_img)
        pil_img = enhancer.enhance(0.7)

        self.bg_photo = ImageTk.PhotoImage(pil_img)

    # ═══════════════════════════════════════════════════════════
    #  全 Canvas 构建
    # ═══════════════════════════════════════════════════════════
    def _build_canvas(self):
        self.cv = tk.Canvas(
            self.root, width=WIN_W, height=WIN_H,
            bg="#000000", highlightthickness=0
        )
        self.cv.pack()

        # ── 背景图 ──
        if self.bg_photo:
            self.cv.create_image(WIN_W // 2, WIN_H // 2, image=self.bg_photo)

        # ── 标题底条 ──
        self.cv.create_rectangle(
            WIN_W // 2 - 90, 20,
            WIN_W // 2 + 90, 50,
            fill="#111122", outline=""
        )

        # ── 标题 ──
        self.cv_title = self.cv.create_text(
            WIN_W // 2, 36,
            text="🍅 番茄钟",
            font=("Microsoft YaHei UI", 20, "bold"),
            fill="#ffffff",
            anchor="center"
        )

        # ── 阶段标签 ──
        self.cv_session = self.cv.create_text(
            WIN_W // 2, 62,
            text="工作时间",
            font=("Microsoft YaHei UI", 11),
            fill="#cccccc",
            anchor="center"
        )

        # ── 计时器暗色底盘 ──
        self.ring_r = 80
        self.ring_cx = WIN_W // 2
        self.ring_cy = 162
        # 底座圆
        self.cv.create_oval(
            self.ring_cx - self.ring_r - 8, self.ring_cy - self.ring_r - 8,
            self.ring_cx + self.ring_r + 8, self.ring_cy + self.ring_r + 8,
            fill="#111122", outline=""
        )
        # 圆弧底色圈
        self.cv.create_oval(
            self.ring_cx - self.ring_r, self.ring_cy - self.ring_r,
            self.ring_cx + self.ring_r, self.ring_cy + self.ring_r,
            outline="#333355", width=6
        )

        # 计时数字
        self.cv_timer = self.cv.create_text(
            self.ring_cx, self.ring_cy,
            text="120:00",
            font=("Consolas", 38, "bold"),
            fill="#ffffff",
            anchor="center"
        )

        # ── 进度条 ──
        bar_y = self.ring_cy + self.ring_r + 16
        bar_w = 260
        bar_h = 6
        bar_x = (WIN_W - bar_w) // 2

        self.bar_x = bar_x
        self.bar_y = bar_y
        self.bar_w = bar_w
        self.bar_h = bar_h

        # 进度条底色
        self.cv.create_rectangle(
            bar_x, bar_y, bar_x + bar_w, bar_y + bar_h,
            fill="#333355", outline="", tags="bar_bg"
        )
        # 进度条填充
        self.bar_fill = self.cv.create_rectangle(
            bar_x, bar_y, bar_x, bar_y + bar_h,
            fill=COLOR_WORK, outline="", tags="bar_fill"
        )

        # ── 番茄计数 ──
        self.cv_count = self.cv.create_text(
            WIN_W // 2, bar_y + 22,
            text="已完成: 0 个番茄",
            font=("Microsoft YaHei UI", 10),
            fill="#cccccc",
            anchor="center"
        )

        # ── 按钮 ──
        btn_y = bar_y + 48
        btn_w = 78
        btn_h = 32
        btn_gap = 10

        # 开始按钮
        bx1 = WIN_W // 2 - btn_w - btn_gap // 2
        self._make_btn("btn_start", bx1, btn_y, btn_w, btn_h, "▶ 开始", "#ffffff", "#27ae60")
        # 暂停按钮
        bx2 = WIN_W // 2 + btn_gap // 2
        self._make_btn("btn_pause", bx2, btn_y, btn_w, btn_h, "⏸ 暂停", "#ffffff", "#e67e22")

        # 重置按钮
        btn_y2 = btn_y + btn_h + 8
        self._make_btn("btn_reset", bx1, btn_y2, btn_w, btn_h, "↺ 重置", "#cccccc", "#444466")
        # 跳过按钮
        self._make_btn("btn_skip", bx2, btn_y2, btn_w, btn_h, "⏭ 跳过", "#cccccc", "#444466")

        # ── 跳过阶段文字 ──
        self.cv_skip_label = self.cv.create_text(
            WIN_W // 2, btn_y2 + btn_h + 18,
            text="跳过当前阶段",
            font=("Microsoft YaHei UI", 9),
            fill="#8888aa",
            anchor="center",
            activefill="#cccccc"
        )
        self.cv.tag_bind(self.cv_skip_label, "<Button-1>", lambda e: self.skip())

        # ── 窗口置顶 ──
        self.ontop_var = tk.BooleanVar(value=True)
        self.root.attributes("-topmost", True)
        self.cv_ontop = self.cv.create_text(
            WIN_W // 2, btn_y2 + btn_h + 40,
            text="✓ 窗口置顶",
            font=("Microsoft YaHei UI", 9),
            fill="#8888aa",
            anchor="center",
            activefill="#cccccc"
        )
        self.cv.tag_bind(self.cv_ontop, "<Button-1>", lambda e: self._toggle_ontop())

    # ── 绘制按钮（纯 Canvas，无 Widget）──
    def _make_btn(self, tag, x, y, w, h, text, text_color, bg_color):
        """在 Canvas 上绘制一个矩形按钮"""
        self.cv.create_rectangle(
            x, y, x + w, y + h,
            fill=bg_color, outline="",
            tags=(tag, tag + "_rect")
        )
        self.cv.create_text(
            x + w // 2, y + h // 2,
            text=text,
            font=("Microsoft YaHei UI", 11, "bold"),
            fill=text_color,
            anchor="center",
            tags=(tag, tag + "_text")
        )

    def _bind_btn(self, tag, callback):
        """给按钮绑定点击 + 悬停效果"""
        items = self.cv.find_withtag(tag)
        rects = self.cv.find_withtag(tag + "_rect")
        orig_color = self.cv.itemcget(rects[0], "fill") if rects else "#333333"
        for item in items:
            self.cv.tag_bind(item, "<Button-1>",
                lambda e, cb=callback, t=tag: self._btn_click(t, cb))
            self.cv.tag_bind(item, "<Enter>",
                lambda e, t=tag, oc=orig_color: self._btn_hover(t, oc, True))
            self.cv.tag_bind(item, "<Leave>",
                lambda e, t=tag, oc=orig_color: self._btn_hover(t, oc, False))

    def _btn_click(self, tag, callback):
        """按钮点击（仅启用状态可点）"""
        if self._btn_disabled.get(tag, False):
            return
        callback()

    def _btn_hover(self, tag, orig_color, entering):
        """悬停时加亮"""
        if self._btn_disabled.get(tag, False):
            return
        rects = self.cv.find_withtag(tag + "_rect")
        if not rects:
            return
        if entering:
            # 颜色加亮 20%
            self.cv.itemconfig(rects[0], fill=self._lighten(orig_color, 0.2))
        else:
            self.cv.itemconfig(rects[0], fill=orig_color)

    @staticmethod
    def _lighten(hex_color, factor):
        """将 hex 颜色加亮 factor（0~1）"""
        hex_color = hex_color.lstrip("#")
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        r = min(255, int(r + (255 - r) * factor))
        g = min(255, int(g + (255 - g) * factor))
        b = min(255, int(b + (255 - b) * factor))
        return f"#{r:02x}{g:02x}{b:02x}"

    def _bind_buttons(self):
        self._bind_btn("btn_start", self.start)
        self._bind_btn("btn_pause", self.pause)
        self._bind_btn("btn_reset", self.reset)
        self._bind_btn("btn_skip", self.skip)

    # ═══════════════════════════════════════════════════════════
    #  计时器逻辑
    # ═══════════════════════════════════════════════════════════
    def start(self):
        if self.running and not self.paused:
            return
        if self.paused:
            self.paused = False
        else:
            self.running = True
        self._update_btn_states()
        self._tick()

    def pause(self):
        self.paused = True
        self.running = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self._update_btn_states()

    def reset(self):
        self.running = False
        self.paused = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self._set_session_times()
        self._update_display()
        self._update_btn_states()

    def skip(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.running = False
        self.paused = False
        self._transition()

    def _tick(self):
        if not self.running or self.paused:
            return
        if self.remaining_seconds <= 0:
            self._transition()
            return
        self.remaining_seconds -= 1
        self._update_display()
        self.after_id = self.root.after(1000, self._tick)

    def _transition(self):
        play_sound()
        self.root.bell()
        if self.current_session == "work":
            self.session_count += 1
            if self.session_count % LONG_BREAK_INTERVAL == 0:
                self.current_session = "long_break"
            else:
                self.current_session = "short_break"
        else:
            self.current_session = "work"
        self._set_session_times()
        self.running = False
        self.paused = False
        self._update_btn_states()
        self._update_display()
        try:
            self.root.attributes("-topmost", True)
        except Exception:
            pass

    def _set_session_times(self):
        if self.current_session == "work":
            self.total_seconds = WORK_MIN * 60
            self.remaining_seconds = WORK_MIN * 60
            self.cv.itemconfig(self.cv_session, text="工作时间")
            self.cv.itemconfig(self.cv_title, text="🍅 番茄钟")
        elif self.current_session == "short_break":
            self.total_seconds = SHORT_BREAK_MIN * 60
            self.remaining_seconds = SHORT_BREAK_MIN * 60
            self.cv.itemconfig(self.cv_session, text="短休息")
            self.cv.itemconfig(self.cv_title, text="☕ 休息一下")
        else:
            self.total_seconds = LONG_BREAK_MIN * 60
            self.remaining_seconds = LONG_BREAK_MIN * 60
            self.cv.itemconfig(self.cv_session, text="长休息")
            self.cv.itemconfig(self.cv_title, text="🎉 长休息")

    def _update_display(self):
        mins = self.remaining_seconds // 60
        secs = self.remaining_seconds % 60
        time_str = f"{mins:02d}:{secs:02d}"
        self.cv.itemconfig(self.cv_timer, text=time_str)

        elapsed = self.total_seconds - self.remaining_seconds
        pct = elapsed / self.total_seconds if self.total_seconds else 0

        # 更新进度条
        fill_x = self.bar_x + int(self.bar_w * pct)
        self.cv.coords(self.bar_fill, self.bar_x, self.bar_y, fill_x, self.bar_y + self.bar_h)

        # 更新进度条颜色
        bar_color = self._session_color()
        self.cv.itemconfig(self.bar_fill, fill=bar_color)

        self.cv.itemconfig(self.cv_count, text=f"已完成: {self.session_count} 个番茄")

        # 更新圆弧进度
        self.cv.delete("arc")
        if self.total_seconds:
            extent = pct * 360
            arc_r = self.ring_r - 4  # 进度弧略小于底圈
            self.cv.create_arc(
                self.ring_cx - arc_r, self.ring_cy - arc_r,
                self.ring_cx + arc_r, self.ring_cy + arc_r,
                start=90, extent=-extent,
                outline=bar_color, width=5,
                style="arc", tags="arc"
            )

    def _session_color(self):
        """当前阶段对应的颜色"""
        return {
            "work": COLOR_WORK,
            "short_break": COLOR_SHORT_BREAK,
            "long_break": COLOR_LONG_BREAK,
        }.get(self.current_session, COLOR_WORK)

    def _update_btn_states(self):
        """更新按钮可见文字状态"""
        # 用颜色变化表示禁用/启用
        if self.running and not self.paused:
            self._set_btn_enabled("btn_start", False)
            self._set_btn_enabled("btn_pause", True)
            self._set_btn_enabled("btn_reset", True)
        elif self.paused:
            self._set_btn_enabled("btn_start", True, "▶ 继续")
            self._set_btn_enabled("btn_pause", False)
            self._set_btn_enabled("btn_reset", True)
        else:
            self._set_btn_enabled("btn_start", True, "▶ 开始")
            self._set_btn_enabled("btn_pause", False)
            self._set_btn_enabled("btn_reset", False)

    def _set_btn_enabled(self, tag, enabled, text=None):
        """设置按钮启用/禁用状态"""
        self._btn_disabled[tag] = not enabled
        rects = self.cv.find_withtag(tag + "_rect")
        texts = self.cv.find_withtag(tag + "_text")
        if not enabled:
            if rects:
                orig = self.cv.itemcget(rects[0], "fill")
                self._btn_orig_colors[tag] = orig
                self.cv.itemconfig(rects[0], fill="#555555")
            if texts:
                self.cv.itemconfig(texts[0], fill="#888888")
        else:
            if rects and tag in self._btn_orig_colors:
                self.cv.itemconfig(rects[0], fill=self._btn_orig_colors[tag])
            if texts:
                self.cv.itemconfig(texts[0], fill="#ffffff")
            if text and texts:
                self.cv.itemconfig(texts[0], text=text)

    def _toggle_ontop(self):
        new_val = not self.ontop_var.get()
        self.ontop_var.set(new_val)
        self.root.attributes("-topmost", new_val)
        self.cv.itemconfig(
            self.cv_ontop,
            text="✓ 窗口置顶" if new_val else "✗ 窗口置顶",
            fill="#8888aa" if new_val else "#664444"
        )


def main():
    root = tk.Tk()
    app = PomodoroTimer(root)
    # 在 mainloop 前绑定按钮事件（此时所有 Canvas 元素已创建）
    app._bind_buttons()
    root.mainloop()


if __name__ == "__main__":
    main()
