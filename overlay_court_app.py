import sys
import ctypes
from ctypes import c_void_p
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from PySide6.QtCore import QPointF, Qt, QRect, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QKeySequence, QPainter, QPen, QShortcut, QRegion
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform.startswith("win")
MAC_OBJC_AVAILABLE = False
if IS_MAC:
    try:
        import objc
        from AppKit import (
            NSFloatingWindowLevel,
            NSScreenSaverWindowLevel,
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
        )
        MAC_OBJC_AVAILABLE = True
    except Exception:
        MAC_OBJC_AVAILABLE = False

if IS_WINDOWS:
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    HWND_TOPMOST = -1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040
    SWP_NOOWNERZORDER = 0x0200


Point = Tuple[float, float]


@dataclass
class OverlayState:
    points: List[Point]
    mode: str
    active: bool
    click_through: bool


class CourtOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.state = OverlayState(points=[], mode="9", active=False, click_through=False)
        self.control_panel = None
        self.drag_point_index = None
        self.mode_transparency = {"9": 30, "6": 30, "slot": 30}

        self.setWindowTitle("Court Overlay")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Window
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        self._topmost_timer = None
        if IS_WINDOWS:
            self._topmost_timer = QTimer(self)
            self._topmost_timer.setInterval(1000)
            self._topmost_timer.timeout.connect(self._enforce_windows_topmost)

    def begin(self, mode: str, stable_mode: bool = False):
        self.state.mode = mode
        self.state.points = []
        self.drag_point_index = None
        self.state.active = True
        self.set_click_through(False)

        # Show on the screen where the cursor currently exists.
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is not None:
            target_geometry = screen.availableGeometry() if stable_mode else screen.geometry()
            self.setGeometry(target_geometry)
        if stable_mode:
            self.showMaximized()
        else:
            self.showFullScreen()
            self._apply_mac_fullscreen_overlay_hints()
        self._apply_windows_overlay_hints()
        self.raise_()
        self._bring_controller_front()
        self._update_controller_hole_mask()
        if self._topmost_timer is not None:
            self._topmost_timer.start()

    def stop(self, clear: bool):
        self.state.active = False
        self.drag_point_index = None
        if clear:
            self.state.points = []
        self.set_click_through(False)
        if self._topmost_timer is not None:
            self._topmost_timer.stop()
        self.hide()

    def set_click_through(self, enabled: bool):
        self.state.click_through = enabled
        # Keep input handling stable on macOS app bundles.
        # `Qt.WindowTransparentForInput` can remain latched in some environments,
        # so we rely on mouse-event transparency only.
        self.setAttribute(Qt.WA_TransparentForMouseEvents, enabled)
        self._set_native_mouse_passthrough(enabled)
        # Apply change reliably on macOS by recreating shown state.
        self.hide()
        self.show()
        self._apply_mac_fullscreen_overlay_hints()
        self._apply_windows_overlay_hints()
        self.raise_()
        self._bring_controller_front()
        self._update_controller_hole_mask()
        self.update()

    def enter_edit_mode(self):
        # Force overlay to receive mouse events again.
        self.set_click_through(False)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self._apply_windows_overlay_hints()
        self._bring_controller_front()
        self._update_controller_hole_mask()

    def _bring_controller_front(self):
        if self.control_panel is None or not self.control_panel.isVisible():
            return
        if hasattr(self.control_panel, "_apply_mac_controller_hints"):
            self.control_panel._apply_mac_controller_hints()
        self.control_panel.show()
        self.control_panel.raise_()
        self.control_panel.activateWindow()
        self.control_panel.setFocus()

    def _set_native_mouse_passthrough(self, enabled: bool):
        if IS_WINDOWS:
            self._set_windows_extended_style(enabled)
            return
        if not (IS_MAC and MAC_OBJC_AVAILABLE):
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            ns_window.setIgnoresMouseEvents_(bool(enabled))
        except Exception:
            pass

    def _set_windows_extended_style(self, click_through: bool):
        if not IS_WINDOWS:
            return
        hwnd = int(self.winId())
        if hwnd == 0:
            return
        try:
            user32 = ctypes.windll.user32
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            if click_through:
                ex_style |= WS_EX_TRANSPARENT
            else:
                ex_style &= ~WS_EX_TRANSPARENT
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
        except Exception:
            pass

    def _update_controller_hole_mask(self):
        # Always punch a hole where controller exists so button clicks are never swallowed.
        if self.control_panel is None or not self.control_panel.isVisible():
            self.clearMask()
            return
        panel_geo = self.control_panel.frameGeometry()
        top_left = self.mapFromGlobal(panel_geo.topLeft())
        bottom_right = self.mapFromGlobal(panel_geo.bottomRight())
        hole = QRect(top_left, bottom_right).adjusted(-6, -6, 6, 6)
        region = QRegion(self.rect())
        region = region.subtracted(QRegion(hole))
        self.setMask(region)

    def _apply_windows_overlay_hints(self):
        if not IS_WINDOWS:
            return
        self._set_windows_extended_style(self.state.click_through)
        self._enforce_windows_topmost()

    def _enforce_windows_topmost(self):
        if not IS_WINDOWS or not self.isVisible():
            return
        hwnd = int(self.winId())
        if hwnd == 0:
            return
        try:
            user32 = ctypes.windll.user32
            user32.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOOWNERZORDER,
            )
        except Exception:
            pass

    def mousePressEvent(self, event):
        if not self.state.active or self.state.click_through:
            return
        if event.button() != Qt.LeftButton:
            return

        # Ignore clicks on top of the controller window.
        if self.control_panel is not None and self.control_panel.isVisible():
            gp = event.globalPosition().toPoint()
            if self.control_panel.frameGeometry().contains(gp):
                return

        p = event.position()
        px, py = float(p.x()), float(p.y())

        if len(self.state.points) == 4:
            # In re-edit mode, always pick the nearest corner for easier dragging.
            self.drag_point_index = self._nearest_point_index((px, py))
            if self.drag_point_index is not None:
                # Allow click-only correction, not only drag.
                self.state.points[self.drag_point_index] = (px, py)
                self.update()
            return

        self.state.points.append((px, py))

        if len(self.state.points) == 4:
            self.state.points = self._order_points(self.state.points)
            # 4点確定後は固定表示して、背後アプリを操作可能にする
            self.set_click_through(True)

        self.update()

    def mouseMoveEvent(self, event):
        if not self.state.active or self.state.click_through:
            return
        if self.drag_point_index is None:
            return

        p = event.position()
        x = max(0.0, min(float(p.x()), float(self.width() - 1)))
        y = max(0.0, min(float(p.y()), float(self.height() - 1)))
        self.state.points[self.drag_point_index] = (x, y)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.drag_point_index is not None:
            self.drag_point_index = None
            self.update()

    def paintEvent(self, _):
        if not self.state.active:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Show dark tint only while editing points; hide it in operation mode.
        if not self.state.click_through:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 35))

        # Markers are only shown while editing to avoid visual residue in operation mode.
        if not self.state.click_through:
            # Keep edit handles clearly visible regardless of grid transparency.
            marker_pen = QPen(QColor(0, 229, 255, 220), 2)
            painter.setPen(marker_pen)
            for idx, (x, y) in enumerate(self.state.points, start=1):
                painter.drawEllipse(QPointF(x, y), 6, 6)
                painter.drawText(int(x) + 10, int(y) - 10, str(idx))

        if len(self.state.points) < 2:
            return

        line_pen = QPen(self._line_color_for_mode(self.state.mode), 4)
        painter.setPen(line_pen)

        if len(self.state.points) == 4:
            pts = self.state.points
            for i in range(4):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % 4]
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))

            for p1, p2 in self._projected_lines(pts, self.state.mode):
                painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))

            if self.state.mode == "slot":
                guide_pen = QPen(self._slot_guide_color(), 3, Qt.DashLine)
                painter.setPen(guide_pen)
                for p1, p2 in self._slot_vertical_guides(pts, 9):
                    painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))

    def set_mode_transparency(self, mode: str, transparency_percent: int):
        self.mode_transparency[mode] = max(0, min(100, int(transparency_percent)))
        self.update()

    def _line_color_for_mode(self, mode: str) -> QColor:
        transparency = self.mode_transparency.get(mode, 30)
        alpha = int(255 * (1.0 - (transparency / 100.0)))
        alpha = max(0, min(255, alpha))
        return QColor(255, 42, 42, alpha)

    def _slot_guide_color(self) -> QColor:
        base = self._line_color_for_mode("slot")
        # Keep guides subtler than main slot lines.
        guide_alpha = int(base.alpha() * 0.67)
        return QColor(255, 42, 42, guide_alpha)

    def _apply_mac_fullscreen_overlay_hints(self):
        if not (IS_MAC and MAC_OBJC_AVAILABLE):
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            behavior = int(ns_window.collectionBehavior())
            behavior |= int(NSWindowCollectionBehaviorCanJoinAllSpaces)
            behavior |= int(NSWindowCollectionBehaviorMoveToActiveSpace)
            behavior |= int(NSWindowCollectionBehaviorFullScreenAuxiliary)
            ns_window.setCollectionBehavior_(behavior)
            # Keep overlay above target app but below controller window.
            ns_window.setLevel_(int(NSFloatingWindowLevel))
        except Exception:
            # Keep running even if bridge fails on some macOS/Qt combinations.
            pass

    def _projected_lines(self, quad: List[Point], mode: str):
        src_quad = np.array(
            [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
            dtype=np.float32,
        )
        dst_quad = np.array(quad, dtype=np.float32)
        h = self._compute_homography(src_quad, dst_quad)

        # Four selected corners represent the full court (18m x 9m).
        # So each mode is expanded across both sides.
        if mode == "9":
            # 3x3 per side => full court 3x6 (18 zones)
            unit_lines = self._grid_lines(3, 6)
        elif mode == "6":
            # 3x2 per side => full court 3x4 (12 zones)
            unit_lines = self._grid_lines(3, 4)
        else:
            # 1m x 9 lanes across court width
            unit_lines = self._slot_lines(9)

        out = []
        for a, b in unit_lines:
            p1 = self._project_point(h, a)
            p2 = self._project_point(h, b)
            out.append((p1, p2))
        return out

    def _grid_lines(self, cols: int, rows: int):
        lines = []
        for i in range(1, cols):
            x = i / cols
            lines.append(((x, 0.0), (x, 1.0)))
        for j in range(1, rows):
            y = j / rows
            lines.append(((0.0, y), (1.0, y)))
        return lines

    def _slot_lines(self, n: int):
        lines = []
        for i in range(1, n):
            x = i / n
            lines.append(((x, 0.0), (x, 1.0)))
        return lines

    def _slot_vertical_guides(self, quad: List[Point], n: int):
        # From each slot boundary midpoint, draw a vertical (screen-up) dashed guide.
        src_quad = np.array(
            [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
            dtype=np.float32,
        )
        dst_quad = np.array(quad, dtype=np.float32)
        h = self._compute_homography(src_quad, dst_quad)

        tl, tr, br, bl = [np.array(p, dtype=np.float32) for p in quad]
        court_h = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) * 0.5
        extend_len = court_h * 0.845  # 0.65 x 1.3

        guides = []
        # Include outer lines as well (0..9 => 10 boundaries for 9 slots)
        for i in range(0, n + 1):
            x = i / n
            # Midpoint of each slot boundary in court coordinates.
            mid = np.array(self._project_point(h, (x, 0.5)), dtype=np.float32)
            end = np.array([mid[0], mid[1] - extend_len], dtype=np.float32)
            guides.append(
                (
                    (float(mid[0]), float(mid[1])),
                    (float(end[0]), float(end[1])),
                )
            )
        return guides

    def _compute_homography(self, src_quad: np.ndarray, dst_quad: np.ndarray) -> np.ndarray:
        # Solve homography H so that dst ~ H * src (in homogeneous coordinates).
        a = []
        for (x, y), (u, v) in zip(src_quad, dst_quad):
            a.append([-x, -y, -1.0, 0.0, 0.0, 0.0, x * u, y * u, u])
            a.append([0.0, 0.0, 0.0, -x, -y, -1.0, x * v, y * v, v])
        a = np.asarray(a, dtype=np.float64)
        _, _, vt = np.linalg.svd(a)
        h = vt[-1].reshape(3, 3)
        if abs(h[2, 2]) > 1e-12:
            h /= h[2, 2]
        return h.astype(np.float32)

    def _project_point(self, h: np.ndarray, p: Point) -> Point:
        x, y = p
        vec = np.array([x, y, 1.0], dtype=np.float32)
        out = h @ vec
        w = float(out[2]) if abs(float(out[2])) > 1e-12 else 1e-12
        return (float(out[0] / w), float(out[1] / w))

    def _order_points(self, points: List[Point]) -> List[Point]:
        # Normalize clicked points to: top-left, top-right, bottom-right, bottom-left.
        pts = np.array(points, dtype=np.float32)
        idx = np.argsort(pts[:, 1])
        top = pts[idx[:2]]
        bottom = pts[idx[2:]]

        top = top[np.argsort(top[:, 0])]
        bottom = bottom[np.argsort(bottom[:, 0])]

        tl, tr = top[0], top[1]
        bl, br = bottom[0], bottom[1]
        return [
            (float(tl[0]), float(tl[1])),
            (float(tr[0]), float(tr[1])),
            (float(br[0]), float(br[1])),
            (float(bl[0]), float(bl[1])),
        ]

    def _nearest_point_index(self, p: Point):
        if not self.state.points:
            return None
        px, py = p
        best_idx = 0
        best_d2 = float("inf")
        for idx, (x, y) in enumerate(self.state.points):
            d2 = (x - px) ** 2 + (y - py) ** 2
            if d2 < best_d2:
                best_idx = idx
                best_d2 = d2
        return best_idx


class ControlPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.overlay = CourtOverlay()
        self.overlay.control_panel = self

        self.setWindowTitle("Court Grid Overlay Controller")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Window)
        self.resize(700, 145)

        self.mode = QComboBox()
        self.mode.addItem("9分割（両コート18区画）", "9")
        self.mode.addItem("6分割（両コート12区画）", "6")
        self.mode.addItem("スロット（全コート）", "slot")
        self.stable_mode = QCheckBox("安定モード（mac推奨）")
        self.stable_mode.setChecked(IS_MAC)

        self.opacity_all = self._build_opacity_spin(30)
        self.opacity_all.valueChanged.connect(self.on_opacity_change_all)

        if IS_MAC and not MAC_OBJC_AVAILABLE:
            self.status = QLabel("macOS完全フルスクリーン重ね表示には pyobjc が必要です。`pip install -r requirements.txt` 後に再起動してください。")
        elif IS_WINDOWS:
            self.status = QLabel("Windows全画面は対応済みです。表示されない場合は対象アプリを「ボーダーレス全画面/ウィンドウ最大化」にしてください。")
        else:
            self.status = QLabel("開始後、コート全体の四隅を4点クリック（順番は自由）")

        self.btn_start = QPushButton("オーバーレイ開始")
        self.btn_start.clicked.connect(self.start_overlay)

        btn_stop = QPushButton("止める")
        btn_stop.clicked.connect(self.stop_overlay)

        self.btn_operate = QPushButton("操作優先: OFF")
        self.btn_operate.clicked.connect(self.toggle_operate_mode)

        row = QHBoxLayout()
        row.addWidget(QLabel("区画:"))
        row.addWidget(self.mode)
        row.addWidget(self.stable_mode)
        row.addWidget(self.btn_start)
        row.addWidget(self.btn_operate)
        row.addWidget(btn_stop)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel("透過度(%):"))
        opacity_row.addWidget(self.opacity_all)
        opacity_row.addWidget(QLabel("（全モード共通）"))
        opacity_row.addWidget(QLabel("※ 0=不透明 / 100=見えない"))

        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addLayout(opacity_row)
        layout.addWidget(self.status)

        self._apply_initial_opacity()
        self._setup_shortcuts()
        self._apply_mac_controller_hints()
        self._refresh_start_button_text()
        self._refresh_operate_button_text()

    def _build_opacity_spin(self, default_value: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(0, 95)
        spin.setValue(default_value)
        spin.setSuffix("%")
        spin.setFixedWidth(74)
        return spin

    def _apply_initial_opacity(self):
        self.on_opacity_change_all(self.opacity_all.value())

    def on_opacity_change_all(self, value: int):
        for mode in ("9", "6", "slot"):
            self.overlay.set_mode_transparency(mode, value)

    def _setup_shortcuts(self):
        # Works while controller window has focus.
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.start_overlay)
        QShortcut(QKeySequence("Ctrl+T"), self, activated=self.toggle_operate_mode)
        QShortcut(QKeySequence("Escape"), self, activated=self.stop_overlay)

    def _apply_mac_controller_hints(self):
        if not (IS_MAC and MAC_OBJC_AVAILABLE):
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            behavior = int(ns_window.collectionBehavior())
            behavior |= int(NSWindowCollectionBehaviorCanJoinAllSpaces)
            behavior |= int(NSWindowCollectionBehaviorMoveToActiveSpace)
            behavior |= int(NSWindowCollectionBehaviorFullScreenAuxiliary)
            ns_window.setCollectionBehavior_(behavior)
            # Controller must stay above overlay to remain clickable.
            ns_window.setLevel_(int(NSScreenSaverWindowLevel))
        except Exception:
            pass

    def start_overlay(self):
        mode = self.mode.currentData()
        use_stable_mode = self.stable_mode.isChecked()
        if not self.overlay.state.active:
            self.overlay.begin(mode, stable_mode=use_stable_mode)
            if use_stable_mode:
                self.status.setText("安定モードで開始しました（同じSpace内で重ね表示）。")
            else:
                self.status.setText("4点指定後に線を固定表示し、背後アプリを操作できます。")
            self._refresh_start_button_text()
            self._refresh_operate_button_text()
            return

        # In operation mode, re-edit is intentionally blocked.
        # User should switch 操作優先 to OFF first.
        if len(self.overlay.state.points) == 4 and self.overlay.state.click_through:
            self.status.setText("再設定するには先に「操作優先: ON」をOFFへ切り替えてください。")
            self._refresh_start_button_text()
            self._refresh_operate_button_text()
            return

        if len(self.overlay.state.points) == 4 and not self.overlay.state.click_through:
            self.overlay.state.mode = mode
            self.overlay.state.points = self.overlay._order_points(self.overlay.state.points)
            self.overlay.set_click_through(True)
            self.overlay.drag_point_index = None
            self.overlay.update()
            self.status.setText("設定を反映しました。背後の分析ソフトを操作できます。")
            self._refresh_start_button_text()
            self._refresh_operate_button_text()
            return

        self.overlay.state.mode = mode
        self.status.setText("4点を指定してください。")
        self._refresh_start_button_text()
        self._refresh_operate_button_text()

    def toggle_operate_mode(self):
        if not self.overlay.state.active:
            return
        new_value = not self.overlay.state.click_through
        if new_value:
            if len(self.overlay.state.points) < 4:
                self.status.setText("操作優先ONには4点の設定が必要です。")
                self._refresh_operate_button_text()
                return
            self.overlay.state.points = self.overlay._order_points(self.overlay.state.points)
            self.overlay.set_click_through(True)
            self.overlay.drag_point_index = None
            self.overlay.update()
            self.status.setText("操作優先ON: 背後の分析ソフトを直接操作できます。")
        else:
            self.overlay.enter_edit_mode()
            self.overlay.drag_point_index = None
            self.overlay.update()
            self.status.setText("操作優先OFF: 再設定できます（点をクリック/ドラッグ）。")
        self._refresh_start_button_text()
        self._refresh_operate_button_text()

    def stop_overlay(self):
        self.overlay.stop(clear=True)
        self.status.setText("オーバーレイを停止しました。")
        self._refresh_start_button_text()
        self._refresh_operate_button_text()

    def _refresh_start_button_text(self):
        if not self.overlay.state.active:
            self.btn_start.setText("オーバーレイ開始")
            return
        if len(self.overlay.state.points) == 4 and not self.overlay.state.click_through:
            self.btn_start.setText("設定を反映")
            return
        self.btn_start.setText("再設定")

    def _refresh_operate_button_text(self):
        if not self.overlay.state.active or not self.overlay.state.click_through:
            self.btn_operate.setText("操作優先: OFF")
        else:
            self.btn_operate.setText("操作優先: ON")

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.overlay.state.active:
            self.overlay._bring_controller_front()
            self.overlay._update_controller_hole_mask()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.overlay.state.active:
            self.overlay._bring_controller_front()
            self.overlay._update_controller_hole_mask()


def main():
    app = QApplication(sys.argv)
    panel = ControlPanel()
    panel.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
