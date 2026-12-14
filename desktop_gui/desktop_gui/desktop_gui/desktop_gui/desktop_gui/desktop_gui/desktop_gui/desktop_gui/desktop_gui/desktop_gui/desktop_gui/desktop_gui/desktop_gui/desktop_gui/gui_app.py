"""
交易员扮演法智能分析平台 (Trader Role-Play Analyzer) - 纯原生 PySide6 现代化中文桌面 GUI
100% 覆盖并深化原项目全部视图、图表、扮演学习训练舱、AI 预测、五维画像、仓位时间线与五大工具脚本，
集成多数据源 API 配置中心、本地(Ollama/LM Studio/vLLM)与主流云端大模型中心、本地兼容 API 服务与在线热更新。
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import sys
import threading
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal, QObject
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QSystemTrayIcon,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .data_sources import DataSourceManager
from .icon_gen import ensure_app_icons
from .llm_providers import LLMProviderManager
from .local_api_server import LocalAPIServer
from .trader_engine import (
    DEMO_SESSIONS,
    TraderAnalyzerEngine,
    format_cn_datetime,
    format_duration,
    format_symbol,
    parse_iso_timestamp,
)
from .updater import AutoUpdater
from .version import APP_DISPLAY_NAME, APP_ID, APP_NAME, APP_VERSION, GITHUB_REPO, UPSTREAM_REPO


# ==================== 异步工作信号桥 ====================
class WorkerSignals(QObject):
    finished = Signal(str, object)


# ==================== 1. 原生高性能 K 线与买卖标记图表组件 ====================
class CandlestickChartWidget(QWidget):
    """
    纯原生 QPainter 多周期 K 线图表 (100% 替代 Lightweight Charts TVChart.tsx)
    支持：
    - 阴阳 K 线柱、上下影线、底部成交量柱状图、MA20 均线
    - BUY (翡翠绿上箭头 ▲) 与 SELL (玫瑰红下箭头 ▼) 交易执行标记与价格标签
    - 鼠标悬浮十字准星与 OHLCV + 成交明细浮层
    """

    def __init__(self, parent: QWidget | None = None, min_height: int = 340):
        super().__init__(parent)
        self.setMinimumHeight(min_height)
        self.setMouseTracking(True)
        self.candles: list[dict[str, Any]] = []
        self.markers: list[dict[str, Any]] = []
        self.title: str = "BTCUSD 多周期 K 线与交易执行标记"
        self._hover_idx: int = -1

    def set_chart_data(
        self,
        candles: list[dict[str, Any]],
        markers: list[dict[str, Any]] | None = None,
        title: str | None = None,
    ) -> None:
        self.candles = candles or []
        self.markers = markers or []
        if title:
            self.title = title
        self._hover_idx = -1
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if not self.candles:
            return
        w = self.width()
        left_pad = 16
        right_pad = 78
        plot_w = max(10, w - left_pad - right_pad)
        mx = event.position().x()
        if left_pad <= mx <= left_pad + plot_w:
            ratio = (mx - left_pad) / float(plot_w)
            idx = int(ratio * len(self.candles))
            idx = max(0, min(len(self.candles) - 1, idx))
            if idx != self._hover_idx:
                self._hover_idx = idx
                self.update()
        elif self._hover_idx != -1:
            self._hover_idx = -1
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        # 背景卡片
        bg_rect = QRectF(0, 0, w, h)
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.setBrush(QBrush(QColor("#0D1526")))
        painter.drawRoundedRect(bg_rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        if not self.candles:
            painter.setPen(QColor("#64748B"))
            painter.setFont(QFont("Microsoft YaHei", 10))
            painter.drawText(bg_rect, Qt.AlignmentFlag.AlignCenter, "暂无 K 线数据")
            return

        left_pad = 16
        right_pad = 82
        top_pad = 36
        bot_pad = 28
        vol_h = int((h - top_pad - bot_pad) * 0.18)
        price_h = (h - top_pad - bot_pad) - vol_h - 8
        plot_w = max(20, w - left_pad - right_pad)

        # 顶部标题与图例
        painter.setPen(QColor("#E2E8F0"))
        painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        painter.drawText(left_pad, 23, self.title)

        legend_x = max(left_pad + 260, w - right_pad - 270)
        painter.setFont(QFont("Microsoft YaHei", 8))
        painter.setPen(QColor("#10B981"))
        painter.drawText(legend_x, 22, "▲ 买入开多/平空")
        painter.setPen(QColor("#F43F5E"))
        painter.drawText(legend_x + 100, 22, "▼ 卖出开空/平多")
        painter.setPen(QColor("#38BDF8"))
        painter.drawText(legend_x + 200, 22, "— MA20均线")

        highs = [c["high"] for c in self.candles]
        lows = [c["low"] for c in self.candles]
        vols = [c.get("volume", 0.0) for c in self.candles]
        max_p = max(highs)
        min_p = min(lows)
        if abs(max_p - min_p) < 1e-6:
            max_p += 10.0
            min_p -= 10.0
        pad_p = (max_p - min_p) * 0.08
        max_p += pad_p
        min_p = max(0.0, min_p - pad_p)
        max_v = max(vols) or 1.0

        def price_to_y(p: float) -> float:
            return top_pad + price_h * (1.0 - (p - min_p) / (max_p - min_p))

        # 网格线与右侧价格刻度
        grid_pen = QPen(QColor(51, 65, 85, 110), 1, Qt.PenStyle.DashLine)
        painter.setFont(QFont("Consolas", 8))
        for i in range(5):
            gy = top_pad + (price_h / 4.0) * i
            gp = max_p - (max_p - min_p) * (i / 4.0)
            painter.setPen(grid_pen)
            painter.drawLine(int(left_pad), int(gy), int(left_pad + plot_w), int(gy))
            painter.setPen(QColor("#94A3B8"))
            painter.drawText(int(left_pad + plot_w + 6), int(gy + 4), f"${gp:,.0f}")

        n = len(self.candles)
        step_x = plot_w / float(n)
        body_w = max(2.0, min(14.0, step_x * 0.68))

        # 建立时间戳 -> 像素X/Y映射供买卖标记使用
        time_to_idx: dict[int, int] = {}
        ma_points: list[QPointF] = []
        closes = [c["close"] for c in self.candles]

        vol_top = top_pad + price_h + 8
        for i, c in enumerate(self.candles):
            time_to_idx[c["time"]] = i
            cx = left_pad + (i + 0.5) * step_x
            is_up = c["close"] >= c["open"]
            col = QColor("#10B981") if is_up else QColor("#F43F5E")

            y_high = price_to_y(c["high"])
            y_low = price_to_y(c["low"])
            y_open = price_to_y(c["open"])
            y_close = price_to_y(c["close"])

            painter.setPen(QPen(col, 1.1))
            painter.drawLine(QPointF(cx, y_high), QPointF(cx, y_low))

            b_top = min(y_open, y_close)
            b_h = max(1.5, abs(y_close - y_open))
            painter.setBrush(QBrush(col))
            painter.drawRect(QRectF(cx - body_w / 2.0, b_top, body_w, b_h))

            # 底部成交量柱
            v_ratio = (c.get("volume", 0.0) / max_v) if max_v > 0 else 0.0
            vh = max(1.0, vol_h * v_ratio)
            vol_col = QColor(16, 185, 129, 95) if is_up else QColor(244, 63, 94, 95)
            painter.fillRect(QRectF(cx - body_w / 2.0, vol_top + vol_h - vh, body_w, vh), vol_col)

            # MA20
            w_start = max(0, i - 19)
            ma_val = sum(closes[w_start : i + 1]) / (i - w_start + 1)
            ma_points.append(QPointF(cx, price_to_y(ma_val)))

        # 绘制 MA20 均线
        if len(ma_points) >= 2:
            ma_path = QPainterPath()
            ma_path.moveTo(ma_points[0])
            for pt in ma_points[1:]:
                ma_path.lineTo(pt)
            painter.setPen(QPen(QColor("#38BDF8"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(ma_path)

        # 底部时间轴刻度
        painter.setPen(QColor("#64748B"))
        painter.setFont(QFont("Consolas", 8))
        tick_count = min(6, n)
        for t_i in range(tick_count):
            c_idx = min(n - 1, int(t_i * (n - 1) / max(1, tick_count - 1)))
            cx = left_pad + (c_idx + 0.5) * step_x
            dt_str = datetime.fromtimestamp(self.candles[c_idx]["time"], tz=timezone.utc).strftime("%Y-%m-%d")
            painter.drawText(int(cx - 28), int(h - 8), dt_str)

        # 绘制 BUY / SELL 交易执行箭头标记
        for m in self.markers:
            idx = time_to_idx.get(m.get("time"))
            if idx is None:
                # 找最近索引
                m_t = m.get("time", 0)
                idx = min(range(n), key=lambda k: abs(self.candles[k]["time"] - m_t))
            c = self.candles[idx]
            cx = left_pad + (idx + 0.5) * step_x
            is_buy = m.get("shape") == "arrowUp" or m.get("side") == "buy"
            if is_buy:
                ay = min(top_pad + price_h - 4, price_to_y(c["low"]) + 12)
                poly = QPolygonF([
                    QPointF(cx, ay - 9),
                    QPointF(cx - 6, ay + 2),
                    QPointF(cx + 6, ay + 2),
                ])
                painter.setPen(QPen(QColor("#064E3B"), 1))
                painter.setBrush(QBrush(QColor("#10B981")))
                painter.drawPolygon(poly)
            else:
                ay = max(top_pad + 10, price_to_y(c["high"]) - 12)
                poly = QPolygonF([
                    QPointF(cx, ay + 9),
                    QPointF(cx - 6, ay - 2),
                    QPointF(cx + 6, ay - 2),
                ])
                painter.setPen(QPen(QColor("#881337"), 1))
                painter.setBrush(QBrush(QColor("#F43F5E")))
                painter.drawPolygon(poly)

        # 鼠标悬浮十字线与详情浮框
        if 0 <= self._hover_idx < n:
            hc = self.candles[self._hover_idx]
            hcx = left_pad + (self._hover_idx + 0.5) * step_x
            hcy = price_to_y(hc["close"])
            cross_pen = QPen(QColor(56, 189, 248, 150), 1, Qt.PenStyle.DashLine)
            painter.setPen(cross_pen)
            painter.drawLine(int(hcx), int(top_pad), int(hcx), int(top_pad + price_h + vol_h))
            painter.drawLine(int(left_pad), int(hcy), int(left_pad + plot_w), int(hcy))

            dt_txt = datetime.fromtimestamp(hc["time"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
            info = (
                f"{dt_txt} | 开:{hc['open']:,.1f} 高:{hc['high']:,.1f} "
                f"低:{hc['low']:,.1f} 收:{hc['close']:,.1f} 量:{hc.get('volume', 0):,.0f}"
            )
            matched_m = [m for m in self.markers if time_to_idx.get(m.get("time")) == self._hover_idx]
            if matched_m:
                info += f" | 🎯 {matched_m[-1].get('text', '')}"

            box_w = min(plot_w - 10, len(info) * 6.8 + 20)
            painter.setPen(QPen(QColor("#38BDF8"), 1))
            painter.setBrush(QBrush(QColor(15, 23, 42, 230)))
            painter.drawRoundedRect(QRectF(left_pad + 8, top_pad + 6, box_w, 24), 6, 6)
            painter.setPen(QColor("#F8FAFC"))
            painter.setFont(QFont("Microsoft YaHei", 8))
            painter.drawText(int(left_pad + 16), int(top_pad + 22), info)


# ==================== 2. 原生权益曲线图表组件 (EquityCurve.tsx) ====================
class EquityCurveWidget(QWidget):
    """纯原生 QPainter 钱包余额权益曲线与峰值回撤可视化组件"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(230)
        self.points: list[dict[str, Any]] = []
        self.summary: dict[str, Any] = {}

    def set_equity_data(self, equity_payload: dict[str, Any]) -> None:
        self.points = equity_payload.get("equityCurve", [])
        self.summary = equity_payload
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        rect = QRectF(0, 0, w, h)
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.setBrush(QBrush(QColor("#0D1526")))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        painter.setPen(QColor("#E2E8F0"))
        painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        painter.drawText(16, 24, "📈 账户权益曲线 (Equity Curve - BTC)")

        if not self.points:
            return

        end_bal = self.summary.get("endBalance", 0.0)
        chg_pct = self.summary.get("changePercent", 0.0)
        peak_bal = self.summary.get("peakBalance", 0.0)
        max_dd = self.summary.get("maxDrawdownPercent", 0.0)

        painter.setFont(QFont("Microsoft YaHei", 8))
        painter.setPen(QColor("#10B981" if chg_pct >= 0 else "#F43F5E"))
        painter.drawText(
            w - 310,
            24,
            f"当前: {end_bal:.4f} BTC ({chg_pct:+.1f}%) | 峰值: {peak_bal:.4f} | 最大回撤: -{max_dd:.2f}%",
        )

        left_pad, right_pad, top_pad, bot_pad = 16, 70, 38, 26
        plot_w = max(20, w - left_pad - right_pad)
        plot_h = max(20, h - top_pad - bot_pad)

        vals = [p["balance"] for p in self.points]
        min_v = min(vals)
        max_v = max(vals)
        if abs(max_v - min_v) < 1e-6:
            max_v += 0.1
            min_v = max(0.0, min_v - 0.1)

        n = len(self.points)
        pts: list[QPointF] = []
        for i, p in enumerate(self.points):
            px = left_pad + (i / max(1, n - 1)) * plot_w
            py = top_pad + plot_h * (1.0 - (p["balance"] - min_v) / (max_v - min_v))
            pts.append(QPointF(px, py))

        # 渐变填充区
        area_path = QPainterPath()
        area_path.moveTo(QPointF(pts[0].x(), top_pad + plot_h))
        for pt in pts:
            area_path.lineTo(pt)
        area_path.lineTo(QPointF(pts[-1].x(), top_pad + plot_h))
        area_path.closeSubpath()

        grad = QLinearGradient(0, top_pad, 0, top_pad + plot_h)
        grad.setColorAt(0.0, QColor(59, 130, 246, 120))
        grad.setColorAt(1.0, QColor(59, 130, 246, 5))
        painter.fillPath(area_path, QBrush(grad))

        # 曲线本体
        line_path = QPainterPath()
        line_path.moveTo(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)
        painter.setPen(QPen(QColor("#3B82F6"), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line_path)

        # 右侧刻度
        painter.setFont(QFont("Consolas", 8))
        painter.setPen(QColor("#94A3B8"))
        for i in range(4):
            gy = top_pad + (plot_h / 3.0) * i
            gv = max_v - (max_v - min_v) * (i / 3.0)
            painter.drawText(int(left_pad + plot_w + 6), int(gy + 4), f"{gv:.3f}")


# ==================== 3. 原生月度盈亏柱状图组件 (MonthlyPnLChart.tsx) ====================
class MonthlyPnLChartWidget(QWidget):
    """纯原生 QPainter 月度已实现盈亏柱状图组件"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(230)
        self.monthly_data: list[dict[str, Any]] = []

    def set_monthly_data(self, data: list[dict[str, Any]]) -> None:
        self.monthly_data = data[-18:] if data else []
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        rect = QRectF(0, 0, w, h)
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.setBrush(QBrush(QColor("#0D1526")))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        painter.setPen(QColor("#E2E8F0"))
        painter.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        painter.drawText(16, 24, "📊 月度已实现盈亏归因 (Monthly PnL - BTC)")

        if not self.monthly_data:
            return

        total_pnl = sum(d["pnl"] for d in self.monthly_data)
        win_months = sum(1 for d in self.monthly_data if d["pnl"] > 0)
        painter.setFont(QFont("Microsoft YaHei", 8))
        painter.setPen(QColor("#10B981" if total_pnl >= 0 else "#F43F5E"))
        painter.drawText(
            w - 260,
            24,
            f"合计: {total_pnl:+.4f} BTC | 盈利月份: {win_months}/{len(self.monthly_data)}",
        )

        left_pad, right_pad, top_pad, bot_pad = 16, 20, 40, 28
        plot_w = max(20, w - left_pad - right_pad)
        plot_h = max(20, h - top_pad - bot_pad)
        zero_y = top_pad + plot_h * 0.55

        painter.setPen(QPen(QColor("#334155"), 1))
        painter.drawLine(left_pad, int(zero_y), left_pad + plot_w, int(zero_y))

        max_abs = max(abs(d["pnl"]) for d in self.monthly_data) or 0.01
        n = len(self.monthly_data)
        step_x = plot_w / float(n)
        bar_w = max(6.0, min(26.0, step_x * 0.62))

        painter.setFont(QFont("Consolas", 7))
        for i, d in enumerate(self.monthly_data):
            cx = left_pad + (i + 0.5) * step_x
            pnl = d["pnl"]
            bh = (abs(pnl) / max_abs) * (plot_h * 0.42)
            bh = max(2.0, bh)
            if pnl >= 0:
                col = QColor("#10B981")
                by = zero_y - bh
            else:
                col = QColor("#F43F5E")
                by = zero_y

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(col))
            painter.drawRoundedRect(QRectF(cx - bar_w / 2.0, by, bar_w, bh), 3, 3)

            if i % max(1, n // 6) == 0 or i == n - 1:
                painter.setPen(QColor("#64748B"))
                painter.drawText(int(cx - 16), int(h - 8), d["month"][2:])


# ==================== 4. 24小时交易活跃度分布图组件 ====================
class HourActivityChartWidget(QWidget):
    """渲染交易员 24 小时 UTC 订单活跃度分布图"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(175)
        self.hour_dist: dict[str, int] = {}

    def set_distribution(self, hour_dist: dict[str, int]) -> None:
        self.hour_dist = {str(k): int(v) for k, v in (hour_dist or {}).items()}
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        rect = QRectF(0, 0, w, h)
        painter.setPen(QPen(QColor("#1E293B"), 1))
        painter.setBrush(QBrush(QColor("#0D1526")))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        painter.setPen(QColor("#E2E8F0"))
        painter.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
        painter.drawText(14, 22, "🕒 24 小时交易活跃度分布 (UTC 时段成交热力柱)")

        vals = [self.hour_dist.get(str(hr), 0) for hr in range(24)]
        max_v = max(vals) if vals and max(vals) > 0 else 1
        peak_hr = vals.index(max(vals)) if vals else 14

        left_pad, right_pad, top_pad, bot_pad = 14, 14, 34, 24
        plot_w = max(20, w - left_pad - right_pad)
        plot_h = max(20, h - top_pad - bot_pad)
        step_x = plot_w / 24.0
        bar_w = max(4.0, step_x * 0.68)

        painter.setFont(QFont("Consolas", 7))
        for hr in range(24):
            v = vals[hr]
            bh = max(2.0, (v / float(max_v)) * plot_h)
            cx = left_pad + (hr + 0.5) * step_x
            by = top_pad + plot_h - bh
            col = QColor("#F59E0B") if hr == peak_hr else QColor("#38BDF8")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(col))
            painter.drawRoundedRect(QRectF(cx - bar_w / 2.0, by, bar_w, bh), 2, 2)
            if hr % 2 == 0:
                painter.setPen(QColor("#94A3B8"))
                painter.drawText(int(cx - 7), int(h - 7), f"{hr:02d}h")


# ==================== 5. 主窗口实现 ====================
class TraderAnalyzerMainWindow(QMainWindow):
    """交易员扮演法智能分析平台 主桌面客户端窗口"""

    def __init__(
        self,
        engine: TraderAnalyzerEngine,
        ds_manager: DataSourceManager,
        llm_manager: LLMProviderManager,
        api_server: LocalAPIServer,
        updater: AutoUpdater,
    ):
        super().__init__()
        self.engine = engine
        self.ds_manager = ds_manager
        self.llm_manager = llm_manager
        self.api_server = api_server
        self.updater = updater

        self.selected_symbol = "BTCUSD"
        self.selected_timeframe = "1d"
        self.selected_session: dict[str, Any] | None = None

        # 扮演学习状态
        self.rp_is_demo = False
        self.rp_session_idx = 0
        self.rp_trade_idx = 0
        self.rp_show_answer = False
        self.rp_show_hint = True
        self.rp_user_guess: str | None = None
        self.rp_score_correct = 0
        self.rp_score_total = 0
        self.rp_timer = QTimer(self)
        self.rp_timer.timeout.connect(self._on_roleplay_next)

        self.signals = WorkerSignals()
        self.signals.finished.connect(self._on_async_task_done)

        self.ico_path, self.png_path = ensure_app_icons(self.engine.data_dir)
        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{APP_VERSION} — 顶级交易员扮演学习 · AI 预测 · 五维画像")
        self.setWindowIcon(QIcon(self.ico_path))

        self._apply_screen_adaptive_geometry()
        self._apply_dark_stylesheet()
        self._build_ui()
        self._setup_system_tray()
        self._bind_win32_taskbar_icon()

        # 初始化加载全部数据视图
        self.refresh_all_views()

    def _apply_screen_adaptive_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_w = min(1480, max(1060, int(avail.width() * 0.92)))
            target_h = min(920, max(680, int(avail.height() * 0.90)))
            self.resize(target_w, target_h)
            self.move(
                avail.x() + (avail.width() - target_w) // 2,
                avail.y() + (avail.height() - target_h) // 2,
            )
        else:
            self.resize(1380, 860)

    def _bind_win32_taskbar_icon(self) -> None:
        if sys.platform != "win32":
            return
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
            hwnd = int(self.winId())
            WM_SETICON = 0x0080
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010
            hicon = ctypes.windll.user32.LoadImageW(0, self.ico_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
            if hicon:
                ctypes.windll.user32.SendMessageW(hwnd, WM_SETICON, 0, hicon)
                ctypes.windll.user32.SendMessageW(hwnd, WM_SETICON, 1, hicon)
        except Exception:
            pass

    def _apply_dark_stylesheet(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #0B1120;
                color: #E2E8F0;
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif;
                font-size: 13px;
            }
            QFrame#TopHeaderCard, QFrame#SectionCard, QFrame#StatCard {
                background-color: #131C31;
                border: 1px solid #1E293B;
                border-radius: 10px;
            }
            QFrame#StatCard:hover {
                border: 1px solid #38BDF8;
            }
            QTabWidget::pane {
                border: 1px solid #1E293B;
                border-radius: 10px;
                background-color: #0F172A;
                top: -1px;
            }
            QTabBar::tab {
                background-color: #131C31;
                color: #94A3B8;
                border: 1px solid #1E293B;
                border-bottom: none;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                padding: 9px 15px;
                margin-right: 4px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background-color: #1E293B;
                color: #38BDF8;
                border-top: 2px solid #38BDF8;
            }
            QTabBar::tab:hover:!selected {
                background-color: #17223B;
                color: #E2E8F0;
            }
            QPushButton {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 7px;
                padding: 7px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38BDF8;
            }
            QPushButton#PrimaryBtn {
                background-color: #0284C7;
                border-color: #38BDF8;
                color: #FFFFFF;
            }
            QPushButton#PrimaryBtn:hover {
                background-color: #0369A1;
            }
            QPushButton#BuyBtn {
                background-color: rgba(16, 185, 129, 0.18);
                border: 2px solid #10B981;
                color: #34D399;
                font-size: 15px;
                padding: 12px;
            }
            QPushButton#BuyBtn:hover {
                background-color: rgba(16, 185, 129, 0.32);
            }
            QPushButton#SellBtn {
                background-color: rgba(244, 63, 94, 0.18);
                border: 2px solid #F43F5E;
                color: #FB7185;
                font-size: 15px;
                padding: 12px;
            }
            QPushButton#SellBtn:hover {
                background-color: rgba(244, 63, 94, 0.32);
            }
            QPushButton#HoldBtn {
                background-color: rgba(245, 158, 11, 0.18);
                border: 2px solid #F59E0B;
                color: #FBBF24;
                font-size: 15px;
                padding: 12px;
            }
            QPushButton#HoldBtn:hover {
                background-color: rgba(245, 158, 11, 0.32);
            }
            QLineEdit, QComboBox, QTextEdit {
                background-color: #090E1A;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
            }
            QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
                border-color: #38BDF8;
            }
            QTableWidget {
                background-color: #0D1526;
                alternate-background-color: #111A2E;
                color: #E2E8F0;
                border: 1px solid #1E293B;
                border-radius: 8px;
                gridline-color: #1E293B;
            }
            QHeaderView::section {
                background-color: #162038;
                color: #94A3B8;
                padding: 7px 10px;
                border: none;
                border-bottom: 1px solid #1E293B;
                font-weight: bold;
            }
            QProgressBar {
                background-color: #090E1A;
                border: 1px solid #1E293B;
                border-radius: 5px;
                text-align: center;
                color: #F8FAFC;
                height: 14px;
            }
            QProgressBar::chunk {
                background-color: #10B981;
                border-radius: 4px;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
            """
        )

    # ==================== 构建顶部栏与九大核心功能页签 ====================
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 10, 12, 10)
        root_layout.setSpacing(10)

        # 顶部响应式双行控制栏
        header_card = QFrame()
        header_card.setObjectName("TopHeaderCard")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 10, 16, 10)

        title_col = QVBoxLayout()
        title_lbl = QLabel(f"✨ {APP_DISPLAY_NAME} v{APP_VERSION}")
        title_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #38BDF8;")
        sub_lbl = QLabel(
            f"通过扮演顶级交易员学习实战策略 · 本地 API 网关: http://127.0.0.1:{self.api_server.port} · 数据源: {self.engine.data_dir.name}"
        )
        sub_lbl.setStyleSheet("font-size: 12px; color: #94A3B8;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        header_layout.addLayout(title_col, 1)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)

        ctrl_row.addWidget(QLabel("交易标的:"))
        self.symbol_combo = QComboBox()
        self.symbol_combo.addItems(["BTCUSD", "ETHUSD"])
        self.symbol_combo.currentTextChanged.connect(self._on_symbol_changed)
        ctrl_row.addWidget(self.symbol_combo)

        ctrl_row.addWidget(QLabel("K线周期:"))
        self.tf_combo = QComboBox()
        self.tf_combo.addItems(["1d", "4h", "1h", "30m", "15m", "5m", "1m", "1w"])
        self.tf_combo.currentTextChanged.connect(self._on_timeframe_changed)
        ctrl_row.addWidget(self.tf_combo)

        btn_reload = QPushButton("🔄 刷新全量数据")
        btn_reload.setObjectName("PrimaryBtn")
        btn_reload.clicked.connect(self.refresh_all_views)
        ctrl_row.addWidget(btn_reload)

        btn_api_cfg = QPushButton("🔌 配置交易所 API")
        btn_api_cfg.clicked.connect(lambda: self.tabs.setCurrentIndex(6))
        ctrl_row.addWidget(btn_api_cfg)

        btn_llm_cfg = QPushButton("🤖 本地/云端大模型")
        btn_llm_cfg.clicked.connect(lambda: self.tabs.setCurrentIndex(7))
        ctrl_row.addWidget(btn_llm_cfg)

        header_layout.addLayout(ctrl_row)
        root_layout.addWidget(header_card)

        # 九大原生功能页签
        self.tabs = QTabWidget()
        root_layout.addWidget(self.tabs, 1)

        self.tabs.addTab(self._wrap_scroll(self._build_tab_overview()), "📊 数据概览与K线")
        self.tabs.addTab(self._wrap_scroll(self._build_tab_roleplay()), "🎮 扮演学习训练舱")
        self.tabs.addTab(self._wrap_scroll(self._build_tab_prediction()), "🧠 AI 操作预测")
        self.tabs.addTab(self._wrap_scroll(self._build_tab_profile()), "👤 交易员五维画像")
        self.tabs.addTab(self._build_tab_positions(), "📈 仓位历史与时间线")
        self.tabs.addTab(self._build_tab_trades_and_scripts(), "📋 交易记录与工具箱")
        self.tabs.addTab(self._build_tab_datasources(), "🔌 数据源 API 中心")
        self.tabs.addTab(self._build_tab_llm_center(), "🤖 大模型与本地 API")
        self.tabs.addTab(self._build_tab_updater(), "🔄 自动更新与关于")

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(
            f"就绪 | 本地兼容 API 服务运行于 http://127.0.0.1:{self.api_server.port} | 已加载真实 BitMEX 画像与多周期历史数据"
        )

    @staticmethod
    def _wrap_scroll(widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        return scroll

    @staticmethod
    def _create_kpi_card(title: str, value: str, subtitle: str = "", accent: str = "#38BDF8") -> tuple[QFrame, QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("StatCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: bold;")
        v_lbl = QLabel(value)
        v_lbl.setStyleSheet(f"color: {accent}; font-size: 19px; font-weight: 800;")
        s_lbl = QLabel(subtitle)
        s_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
        lay.addWidget(t_lbl)
        lay.addWidget(v_lbl)
        lay.addWidget(s_lbl)
        return card, v_lbl, s_lbl

    # ==================== Tab 1: 数据概览与 K 线主图 ====================
    def _build_tab_overview(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        # 账户保证金与当前持仓概览横幅 (对应 StatsOverview.tsx Account Banner)
        acc_card = QFrame()
        acc_card.setObjectName("SectionCard")
        acc_lay = QHBoxLayout(acc_card)
        acc_lay.setContentsMargins(16, 12, 16, 12)
        self.lbl_account_banner = QLabel("加载账户资产概览中...")
        self.lbl_account_banner.setStyleSheet("font-size: 13px; color: #E2E8F0;")
        self.lbl_account_banner.setWordWrap(True)
        acc_lay.addWidget(self.lbl_account_banner, 1)
        layout.addWidget(acc_card)

        # 8 张核心绩效指标卡片 (对应 StatsOverview.tsx Performance & Activity)
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.kpi_labels: dict[str, tuple[QLabel, QLabel]] = {}
        kpi_defs = [
            ("realized_pnl", "累计已实现盈亏 (Realized PnL)", "+0.0000 BTC", "净盈亏归因", "#10B981"),
            ("net_funding", "净资金费率 (Net Funding)", "+0.0000 BTC", "支付/收取明细", "#38BDF8"),
            ("win_rate", "交易胜率 (Win Rate)", "0.0%", "盈利/亏损笔数", "#10B981"),
            ("profit_factor", "盈亏比 (Profit Factor)", "0.00", "平均盈利 / 平均亏损", "#A855F7"),
            ("total_trades", "聚合交易总笔数 (Total Trades)", "0", "活跃交易天数", "#38BDF8"),
            ("avg_trades_day", "日均交易频次 (Trades/Day)", "0.0", "含多空分批建仓", "#F59E0B"),
            ("fill_rate", "委托成交率 (Fill Rate)", "0.0%", "成交 / 总委托单", "#10B981"),
            ("limit_ratio", "限价单比例 (Limit Order %)", "0.0%", "限价 / 市价 / 撤单率", "#38BDF8"),
        ]
        for idx, (key, title, val, sub, col) in enumerate(kpi_defs):
            card, v_lbl, s_lbl = self._create_kpi_card(title, val, sub, col)
            self.kpi_labels[key] = (v_lbl, s_lbl)
            kpi_grid.addWidget(card, idx // 4, idx % 4)
        layout.addLayout(kpi_grid)

        # 权益曲线 + 月度盈亏 并排图表
        charts_row = QHBoxLayout()
        charts_row.setSpacing(12)
        self.overview_equity_chart = EquityCurveWidget()
        self.overview_monthly_chart = MonthlyPnLChartWidget()
        charts_row.addWidget(self.overview_equity_chart, 1)
        charts_row.addWidget(self.overview_monthly_chart, 1)
        layout.addLayout(charts_row)

        # 多周期 K 线主图 (含 BUY / SELL 买卖执行标记)
        self.overview_kline_chart = CandlestickChartWidget(min_height=380)
        layout.addWidget(self.overview_kline_chart)
        return page

    # ==================== Tab 2: 扮演学习训练舱 (TraderRolePlay.tsx) ====================
    def _build_tab_roleplay(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        # 顶部控制与计分栏
        top_bar = QFrame()
        top_bar.setObjectName("SectionCard")
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(14, 10, 14, 10)

        self.lbl_rp_score = QLabel("🏆 判断得分: 0 / 0 (准确率: 0%)")
        self.lbl_rp_score.setStyleSheet("font-size: 15px; font-weight: 800; color: #FBBF24;")
        tb_lay.addWidget(self.lbl_rp_score)

        self.lbl_rp_progress = QLabel("🕒 当前进度: 仓位 1/1 · 交易 1/1")
        self.lbl_rp_progress.setStyleSheet("font-size: 13px; color: #38BDF8; margin-left: 14px;")
        tb_lay.addWidget(self.lbl_rp_progress)
        tb_lay.addStretch(1)

        self.btn_rp_mode = QPushButton("✨ 切换精选演示教程模式")
        self.btn_rp_mode.clicked.connect(self._on_roleplay_toggle_demo)
        tb_lay.addWidget(self.btn_rp_mode)

        tb_lay.addWidget(QLabel("自动播放倍速:"))
        self.combo_rp_speed = QComboBox()
        self.combo_rp_speed.addItems(["0.5x", "1x", "2x", "3x"])
        self.combo_rp_speed.setCurrentText("1x")
        self.combo_rp_speed.currentTextChanged.connect(self._on_roleplay_speed_changed)
        tb_lay.addWidget(self.combo_rp_speed)

        btn_prev = QPushButton("⏮ 上一笔")
        btn_prev.clicked.connect(self._on_roleplay_prev)
        tb_lay.addWidget(btn_prev)

        self.btn_rp_play = QPushButton("▶ 自动播放")
        self.btn_rp_play.setObjectName("PrimaryBtn")
        self.btn_rp_play.clicked.connect(self._on_roleplay_toggle_play)
        tb_lay.addWidget(self.btn_rp_play)

        btn_next = QPushButton("下一笔 ⏭")
        btn_next.clicked.connect(self._on_roleplay_next)
        tb_lay.addWidget(btn_next)

        btn_reset = QPushButton("↺ 重置进度")
        btn_reset.clicked.connect(self._on_roleplay_reset)
        tb_lay.addWidget(btn_reset)
        layout.addWidget(top_bar)

        # 中部：左侧市场情境 + 决策前 K 线切片 | 右侧用户扮演判断面板
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        left_col = QVBoxLayout()
        ctx_card = QFrame()
        ctx_card.setObjectName("SectionCard")
        ctx_lay = QVBoxLayout(ctx_card)
        ctx_lay.setContentsMargins(16, 12, 16, 12)
        self.lbl_rp_context = QLabel("加载市场情境中...")
        self.lbl_rp_context.setWordWrap(True)
        self.lbl_rp_context.setStyleSheet("font-size: 13px; line-height: 1.5;")
        ctx_lay.addWidget(self.lbl_rp_context)

        hint_row = QHBoxLayout()
        self.btn_rp_hint = QPushButton("👁 隐藏交易员思路提示")
        self.btn_rp_hint.clicked.connect(self._on_roleplay_toggle_hint)
        hint_row.addWidget(self.btn_rp_hint)
        btn_ai_tutor = QPushButton("🤖 请 AI 导师深度拆解本笔交易心法")
        btn_ai_tutor.setObjectName("PrimaryBtn")
        btn_ai_tutor.clicked.connect(self._on_roleplay_ask_ai_tutor)
        hint_row.addWidget(btn_ai_tutor)
        hint_row.addStretch(1)
        ctx_lay.addLayout(hint_row)

        self.lbl_rp_hint = QLabel("")
        self.lbl_rp_hint.setWordWrap(True)
        self.lbl_rp_hint.setStyleSheet(
            "background-color: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.35); "
            "border-radius: 8px; padding: 10px; color: #FDE68A;"
        )
        ctx_lay.addWidget(self.lbl_rp_hint)
        left_col.addWidget(ctx_card)

        self.rp_kline_chart = CandlestickChartWidget(min_height=280)
        left_col.addWidget(self.rp_kline_chart)
        mid_row.addLayout(left_col, 3)

        # 右侧：你的判断 (买入 / 卖出 / 观望) + 答案揭晓 + AI 导师点评
        right_card = QFrame()
        right_card.setObjectName("SectionCard")
        right_lay = QVBoxLayout(right_card)
        right_lay.setContentsMargins(16, 14, 16, 14)
        right_lay.setSpacing(10)

        hdr = QLabel("⚡ 你的扮演判断 (在盲测情境下猜测交易员下一步)")
        hdr.setStyleSheet("font-size: 14px; font-weight: bold; color: #E2E8F0;")
        right_lay.addWidget(hdr)

        self.btn_guess_buy = QPushButton("🟢 买入 / 做多 (BUY / LONG)")
        self.btn_guess_buy.setObjectName("BuyBtn")
        self.btn_guess_buy.clicked.connect(lambda: self._on_roleplay_guess("buy"))
        right_lay.addWidget(self.btn_guess_buy)

        self.btn_guess_sell = QPushButton("🔴 卖出 / 做空 (SELL / SHORT)")
        self.btn_guess_sell.setObjectName("SellBtn")
        self.btn_guess_sell.clicked.connect(lambda: self._on_roleplay_guess("sell"))
        right_lay.addWidget(self.btn_guess_sell)

        self.btn_guess_hold = QPushButton("🟡 观望 / 持有 (HOLD / WAIT)")
        self.btn_guess_hold.setObjectName("HoldBtn")
        self.btn_guess_hold.clicked.connect(lambda: self._on_roleplay_guess("hold"))
        right_lay.addWidget(self.btn_guess_hold)

        self.lbl_rp_answer = QLabel("👆 请点击上方按钮做出你的交易决策...")
        self.lbl_rp_answer.setWordWrap(True)
        self.lbl_rp_answer.setStyleSheet(
            "background-color: #090E1A; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; font-size: 13px;"
        )
        right_lay.addWidget(self.lbl_rp_answer)

        self.lbl_rp_session_info = QLabel("")
        self.lbl_rp_session_info.setWordWrap(True)
        self.lbl_rp_session_info.setStyleSheet(
            "background-color: #0D1526; border: 1px solid #1E293B; border-radius: 8px; padding: 10px; color: #94A3B8;"
        )
        right_lay.addWidget(self.lbl_rp_session_info)

        self.txt_rp_ai_comment = QTextEdit()
        self.txt_rp_ai_comment.setReadOnly(True)
        self.txt_rp_ai_comment.setMinimumHeight(130)
        self.txt_rp_ai_comment.setPlaceholderText("点击「请 AI 导师深度拆解本笔交易心法」，由本地或云端大模型分析该交易员在此处的挂单逻辑与仓位管理精髓...")
        right_lay.addWidget(self.txt_rp_ai_comment, 1)

        mid_row.addWidget(right_card, 2)
        layout.addLayout(mid_row)
        return page

    # ==================== Tab 3: AI 操作预测中心 (AIPrediction.tsx) ====================
    def _build_tab_prediction(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        ctrl_card = QFrame()
        ctrl_card.setObjectName("SectionCard")
        c_lay = QHBoxLayout(ctrl_card)
        c_lay.setContentsMargins(16, 12, 16, 12)

        t_lbl = QLabel("🧠 AI 操作预测中心 — 基于交易员历史模式聚类、RSI/动量特征匹配与大模型推演")
        t_lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #38BDF8;")
        c_lay.addWidget(t_lbl, 1)

        c_lay.addWidget(QLabel("模拟当前价格($):"))
        self.inp_pred_price = QLineEdit("62500")
        self.inp_pred_price.setFixedWidth(100)
        c_lay.addWidget(self.inp_pred_price)

        c_lay.addWidget(QLabel("当前 RSI(14):"))
        self.inp_pred_rsi = QLineEdit("28.5")
        self.inp_pred_rsi.setFixedWidth(75)
        c_lay.addWidget(self.inp_pred_rsi)

        btn_run_pred = QPushButton("🔄 获取历史模式预测")
        btn_run_pred.setObjectName("PrimaryBtn")
        btn_run_pred.clicked.connect(self._on_run_prediction)
        c_lay.addWidget(btn_run_pred)

        btn_llm_pred = QPushButton("🤖 调用大模型深度推演")
        btn_llm_pred.clicked.connect(self._on_run_llm_prediction)
        c_lay.addWidget(btn_llm_pred)
        layout.addWidget(ctrl_card)

        top_split = QHBoxLayout()
        top_split.setSpacing(12)

        # 左侧主要预测结论 + 理由
        pred_card = QFrame()
        pred_card.setObjectName("SectionCard")
        p_lay = QVBoxLayout(pred_card)
        p_lay.setContentsMargins(16, 14, 16, 14)
        self.lbl_pred_main = QLabel("准备就绪")
        self.lbl_pred_main.setWordWrap(True)
        self.lbl_pred_main.setStyleSheet("font-size: 14px;")
        p_lay.addWidget(self.lbl_pred_main)
        top_split.addWidget(pred_card, 3)

        # 右侧模式统计
        stats_card = QFrame()
        stats_card.setObjectName("SectionCard")
        s_lay = QVBoxLayout(stats_card)
        s_lay.setContentsMargins(16, 14, 16, 14)
        self.lbl_pred_stats = QLabel("加载模式统计中...")
        self.lbl_pred_stats.setWordWrap(True)
        s_lay.addWidget(self.lbl_pred_stats)
        top_split.addWidget(stats_card, 2)
        layout.addLayout(top_split)

        # 相似历史情况表格
        sim_card = QFrame()
        sim_card.setObjectName("SectionCard")
        sim_lay = QVBoxLayout(sim_card)
        sim_lay.setContentsMargins(14, 12, 14, 12)
        sim_lay.addWidget(QLabel("📜 检索出的最相似历史行情切片 (Similar Historical Situations):"))
        self.tbl_similar = QTableWidget(0, 7)
        self.tbl_similar.setHorizontalHeaderLabels([
            "历史时间", "交易员操作", "当时价格 ($)", "该笔会话盈亏 ($)", "特征相似度", "当时 RSI(14)", "24h 价格变化",
        ])
        self.tbl_similar.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_similar.setAlternatingRowColors(True)
        self.tbl_similar.setMinimumHeight(210)
        sim_lay.addWidget(self.tbl_similar)

        self.txt_pred_llm = QTextEdit()
        self.txt_pred_llm.setReadOnly(True)
        self.txt_pred_llm.setMinimumHeight(130)
        self.txt_pred_llm.setPlaceholderText("点击上方「调用大模型深度推演」，结合相似历史模式生成挂单区间与止损盈亏比方案...")
        sim_lay.addWidget(self.txt_pred_llm)
        layout.addWidget(sim_card)
        return page

    # ==================== Tab 4: 交易员五维画像 (TraderProfile.tsx) ====================
    def _build_tab_profile(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        bar = QFrame()
        bar.setObjectName("SectionCard")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(16, 10, 16, 10)
        b_lay.addWidget(QLabel("👤 交易员画像数据源模式:"))
        self.combo_profile_mode = QComboBox()
        self.combo_profile_mode.addItems([
            "真实 BitMEX 43,021 笔历史订单画像档案 (trader_profile_analysis.json)",
            "当前本地 CSV 交易仓库实时重算画像 (analyze_trader_profile.py)",
        ])
        self.combo_profile_mode.currentIndexChanged.connect(self._refresh_profile_tab)
        b_lay.addWidget(self.combo_profile_mode, 1)

        btn_recalc = QPushButton("🔄 重新分析并保存画像 JSON")
        btn_recalc.clicked.connect(self._on_reanalyze_profile)
        b_lay.addWidget(btn_recalc)

        btn_ai_diag = QPushButton("🤖 生成大模型五维诊断研报")
        btn_ai_diag.setObjectName("PrimaryBtn")
        btn_ai_diag.clicked.connect(self._on_profile_ai_diagnosis)
        b_lay.addWidget(btn_ai_diag)
        layout.addWidget(bar)

        # 头部风格总结卡片
        summary_card = QFrame()
        summary_card.setObjectName("SectionCard")
        sum_lay = QVBoxLayout(summary_card)
        sum_lay.setContentsMargins(16, 14, 16, 14)
        self.lbl_profile_header = QLabel("正在加载交易员画像...")
        self.lbl_profile_header.setWordWrap(True)
        sum_lay.addWidget(self.lbl_profile_header)
        layout.addWidget(summary_card)

        # 8 张核心画像指标卡
        p_grid = QGridLayout()
        p_grid.setSpacing(10)
        self.profile_kpis: dict[str, tuple[QLabel, QLabel]] = {}
        p_defs = [
            ("win_rate", "历史胜率 (Win Rate)", "35.67%", "以大盈亏比取胜", "#10B981"),
            ("profit_factor", "盈亏比 (Profit Factor)", "2.42", "均盈 0.0708 / 均亏 0.0292 BTC", "#38BDF8"),
            ("sharpe", "夏普比率 (Sharpe Ratio)", "1.68", "风险调整后收益", "#A855F7"),
            ("max_dd", "最大回撤 (Max Drawdown)", "14.2%", "权益峰值最大回落", "#F43F5E"),
            ("total_pnl", "累计净盈利 (Total PnL)", "+89.60 BTC", "13,932 笔结算交易", "#10B981"),
            ("trading_days", "累计交易天数", "2,032 天", "日均 15.28 笔成交", "#38BDF8"),
            ("limit_pct", "限价单挂单比例", "81.60%", "纪律评分 80/100", "#F59E0B"),
            ("active_hour", "最活跃黄金时段", "14:00 UTC", "最活跃日: 周五 (Fri)", "#38BDF8"),
        ]
        for idx, (k, t, v, s, col) in enumerate(p_defs):
            card, v_lbl, s_lbl = self._create_kpi_card(t, v, s, col)
            self.profile_kpis[k] = (v_lbl, s_lbl)
            p_grid.addWidget(card, idx // 4, idx % 4)
        layout.addLayout(p_grid)

        # 24小时交易时段分布图
        self.profile_hour_chart = HourActivityChartWidget()
        layout.addWidget(self.profile_hour_chart)

        # 优势 / 待改进 / 适合学习人群 / AI 诊断报告
        bottom_split = QHBoxLayout()
        bottom_split.setSpacing(12)

        sw_card = QFrame()
        sw_card.setObjectName("SectionCard")
        sw_lay = QVBoxLayout(sw_card)
        sw_lay.setContentsMargins(16, 12, 16, 12)
        self.lbl_profile_details = QLabel("")
        self.lbl_profile_details.setWordWrap(True)
        sw_lay.addWidget(self.lbl_profile_details)
        bottom_split.addWidget(sw_card, 1)

        ai_card = QFrame()
        ai_card.setObjectName("SectionCard")
        ai_lay = QVBoxLayout(ai_card)
        ai_lay.setContentsMargins(16, 12, 16, 12)
        ai_lay.addWidget(QLabel("📋 AI 机构级交易员画像深度诊断报告:"))
        self.txt_profile_ai = QTextEdit()
        self.txt_profile_ai.setReadOnly(True)
        self.txt_profile_ai.setMinimumHeight(180)
        ai_lay.addWidget(self.txt_profile_ai)
        bottom_split.addWidget(ai_card, 1)

        layout.addLayout(bottom_split)
        return page

    # ==================== Tab 5: 仓位历史与交易时间线 (PositionSessionList & PositionDetail) ====================
    def _build_tab_positions(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        filter_bar = QFrame()
        filter_bar.setObjectName("SectionCard")
        f_lay = QHBoxLayout(filter_bar)
        f_lay.setContentsMargins(14, 8, 14, 8)
        f_lay.addWidget(QLabel("📈 仓位会话列表 (点击任意一行即可在右侧/下方查看该笔仓位专属 K 线切片与加减仓时间线):"))
        f_lay.addStretch(1)
        f_lay.addWidget(QLabel("方向筛选:"))
        self.combo_pos_side = QComboBox()
        self.combo_pos_side.addItems(["全部方向", "LONG (多头)", "SHORT (空头)"])
        self.combo_pos_side.currentIndexChanged.connect(self._refresh_positions_tab)
        f_lay.addWidget(self.combo_pos_side)
        layout.addWidget(filter_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # 上部：仓位会话总表
        self.tbl_sessions = QTableWidget(0, 11)
        self.tbl_sessions.setHorizontalHeaderLabels([
            "会话 ID", "标的", "方向", "状态", "开仓时间", "平仓时间",
            "开仓均价 ($)", "平仓均价 ($)", "最大持仓量", "持仓时长", "净盈亏 (XBT)",
        ])
        self.tbl_sessions.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_sessions.setAlternatingRowColors(True)
        self.tbl_sessions.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_sessions.itemSelectionChanged.connect(self._on_session_row_selected)
        splitter.addWidget(self.tbl_sessions)

        # 下部：选中仓位的 K 线放大图 + 逐笔加减仓时间线 (PositionDetail.tsx)
        detail_widget = QWidget()
        d_lay = QHBoxLayout(detail_widget)
        d_lay.setContentsMargins(0, 4, 0, 0)
        d_lay.setSpacing(10)

        self.pos_detail_chart = CandlestickChartWidget(min_height=260)
        d_lay.addWidget(self.pos_detail_chart, 3)

        timeline_card = QFrame()
        timeline_card.setObjectName("SectionCard")
        tl_lay = QVBoxLayout(timeline_card)
        tl_lay.setContentsMargins(12, 10, 12, 10)
        self.lbl_pos_detail_header = QLabel("请选择上方任意仓位会话查看逐笔时间线明细")
        self.lbl_pos_detail_header.setWordWrap(True)
        self.lbl_pos_detail_header.setStyleSheet("font-weight: bold; color: #38BDF8;")
        tl_lay.addWidget(self.lbl_pos_detail_header)

        self.tbl_pos_timeline = QTableWidget(0, 6)
        self.tbl_pos_timeline.setHorizontalHeaderLabels([
            "时间", "操作", "成交价 ($)", "数量", "变动前持仓", "变动后持仓",
        ])
        self.tbl_pos_timeline.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_pos_timeline.setAlternatingRowColors(True)
        tl_lay.addWidget(self.tbl_pos_timeline)
        d_lay.addWidget(timeline_card, 2)

        splitter.addWidget(detail_widget)
        splitter.setSizes([320, 340])
        layout.addWidget(splitter, 1)
        return page

    # ==================== Tab 6: 交易记录与原项目五大配套工具箱 ====================
    def _build_tab_trades_and_scripts(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # 顶部五大配套脚本一键执行面板
        tools_card = QFrame()
        tools_card.setObjectName("SectionCard")
        t_lay = QHBoxLayout(tools_card)
        t_lay.setContentsMargins(14, 10, 14, 10)
        t_lay.addWidget(QLabel("🛠️ 原项目配套工具集:"))

        btn_gen_demo = QPushButton("⚡ 生成/重置完整演示数据 (generate_demo_data)")
        btn_gen_demo.clicked.connect(self._on_tool_generate_demo)
        t_lay.addWidget(btn_gen_demo)

        btn_verify_pos = QPushButton("🔍 仓位追踪与多空反手校验 (verify_positions)")
        btn_verify_pos.setObjectName("PrimaryBtn")
        btn_verify_pos.clicked.connect(self._on_tool_verify_positions)
        t_lay.addWidget(btn_verify_pos)

        btn_dl_ohlcv = QPushButton("📥 下载 BitMEX 公共 K 线 (download_ohlcv)")
        btn_dl_ohlcv.clicked.connect(self._on_tool_download_ohlcv)
        t_lay.addWidget(btn_dl_ohlcv)

        btn_verify_ex = QPushButton("🔐 校验交易所时间同步 (verify_exchange)")
        btn_verify_ex.clicked.connect(self._on_tool_verify_exchange)
        t_lay.addWidget(btn_verify_ex)

        btn_import_csv = QPushButton("📂 导入自定义 CSV")
        btn_import_csv.clicked.connect(self._on_tool_import_csv)
        t_lay.addWidget(btn_import_csv)
        t_lay.addStretch(1)
        layout.addWidget(tools_card)

        sub_tabs = QTabWidget()

        # 子表1: 聚合交易记录 (TradeList.tsx)
        self.tbl_trades = QTableWidget(0, 7)
        self.tbl_trades.setHorizontalHeaderLabels([
            "成交时间", "交易标的", "方向与合单数", "成交均价 ($)", "成交数量", "合约价值 (BTC)", "手续费 (BTC)",
        ])
        self.tbl_trades.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_trades.setAlternatingRowColors(True)
        sub_tabs.addTab(self.tbl_trades, "📊 聚合交易记录 (Trades)")

        # 子表2: 原始成交执行明细 (bitmex_executions.csv)
        self.tbl_executions = QTableWidget(0, 8)
        self.tbl_executions.setHorizontalHeaderLabels([
            "执行ID (execID)", "订单ID (orderID)", "标的", "方向", "成交数量", "成交价 ($)", "订单类型", "成交时间",
        ])
        self.tbl_executions.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_executions.setAlternatingRowColors(True)
        sub_tabs.addTab(self.tbl_executions, "⚡ 原始成交执行 (Executions)")

        # 子表3: 历史委托订单 (bitmex_orders.csv)
        self.tbl_orders = QTableWidget(0, 8)
        self.tbl_orders.setHorizontalHeaderLabels([
            "订单ID", "标的", "方向", "类型 (Limit/Market)", "委托数量", "委托价格", "订单状态", "委托时间",
        ])
        self.tbl_orders.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_orders.setAlternatingRowColors(True)
        sub_tabs.addTab(self.tbl_orders, "📋 历史委托订单 (Orders)")

        # 子表4: 钱包与资金费率流水 (bitmex_wallet_history.csv)
        self.tbl_wallet = QTableWidget(0, 6)
        self.tbl_wallet.setHorizontalHeaderLabels([
            "流水ID", "类型 (RealisedPNL/Funding)", "金额 (BTC)", "手续费 (BTC)", "变动后钱包余额 (BTC)", "结算时间",
        ])
        self.tbl_wallet.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_wallet.setAlternatingRowColors(True)
        sub_tabs.addTab(self.tbl_wallet, "💰 钱包与资金费率流水 (Wallet)")

        # 子表5: 脚本运行输出控制台
        self.txt_script_output = QTextEdit()
        self.txt_script_output.setReadOnly(True)
        self.txt_script_output.setStyleSheet("font-family: Consolas, 'Microsoft YaHei'; font-size: 12px;")
        sub_tabs.addTab(self.txt_script_output, "🖥️ 脚本校验与同步日志")
        self.trades_sub_tabs = sub_tabs

        layout.addWidget(sub_tabs, 1)
        return page

    # ==================== Tab 7: 数据源 API 配置中心 ====================
    def _build_tab_datasources(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        top_split = QHBoxLayout()
        top_split.setSpacing(12)

        self.tbl_datasources = QTableWidget(0, 5)
        self.tbl_datasources.setHorizontalHeaderLabels(["数据源 ID", "名称", "类别", "默认标的", "密钥状态"])
        self.tbl_datasources.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_datasources.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_datasources.itemSelectionChanged.connect(self._on_ds_selected)
        top_split.addWidget(self.tbl_datasources, 3)

        edit_card = QFrame()
        edit_card.setObjectName("SectionCard")
        e_lay = QVBoxLayout(edit_card)
        e_lay.setContentsMargins(16, 14, 16, 14)
        e_lay.setSpacing(8)

        self.lbl_ds_title = QLabel("🔌 数据源参数配置 (自动同步 .env.local)")
        self.lbl_ds_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #38BDF8;")
        e_lay.addWidget(self.lbl_ds_title)

        e_lay.addWidget(QLabel("接口地址 (Base URL):"))
        self.inp_ds_url = QLineEdit()
        e_lay.addWidget(self.inp_ds_url)

        e_lay.addWidget(QLabel("默认交易对 / 标的:"))
        self.inp_ds_symbol = QLineEdit()
        e_lay.addWidget(self.inp_ds_symbol)

        e_lay.addWidget(QLabel("只读 API Key / 链上钱包地址 (0x...):"))
        self.inp_ds_key = QLineEdit()
        self.inp_ds_key.setPlaceholderText("输入只读 API Key 或 Hyperliquid 0x 交易员地址")
        e_lay.addWidget(self.inp_ds_key)

        e_lay.addWidget(QLabel("API Secret (仅本地加密存储，不上传任何第三方):"))
        self.inp_ds_secret = QLineEdit()
        self.inp_ds_secret.setEchoMode(QLineEdit.EchoMode.Password)
        e_lay.addWidget(self.inp_ds_secret)

        btn_row = QHBoxLayout()
        btn_save_ds = QPushButton("💾 保存并写入 .env.local")
        btn_save_ds.setObjectName("PrimaryBtn")
        btn_save_ds.clicked.connect(self._on_save_datasource)
        btn_row.addWidget(btn_save_ds)

        btn_test_ds = QPushButton("⚡ 测试当前数据源连通性")
        btn_test_ds.clicked.connect(self._on_test_datasource)
        btn_row.addWidget(btn_test_ds)

        btn_test_all_ds = QPushButton("🌐 批量巡检全部数据源")
        btn_test_all_ds.clicked.connect(self._on_test_all_datasources)
        btn_row.addWidget(btn_test_all_ds)
        e_lay.addLayout(btn_row)

        self.txt_ds_log = QTextEdit()
        self.txt_ds_log.setReadOnly(True)
        self.txt_ds_log.setPlaceholderText("数据源连通性测试与 .env.local 同步结果将在此显示...")
        e_lay.addWidget(self.txt_ds_log, 1)

        top_split.addWidget(edit_card, 2)
        layout.addLayout(top_split, 1)
        return page

    # ==================== Tab 8: 本地与云端大模型中心 + 本地兼容 API 服务 ====================
    def _build_tab_llm_center(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        split = QHBoxLayout()
        split.setSpacing(12)

        # 左侧：模型配置
        cfg_card = QFrame()
        cfg_card.setObjectName("SectionCard")
        c_lay = QVBoxLayout(cfg_card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(8)

        c_lay.addWidget(QLabel("🤖 选择大模型推理提供商 (支持本地免密钥 Ollama / LM Studio / vLLM 与主流云厂商):"))
        self.combo_llm_provider = QComboBox()
        for p in self.llm_manager.list_providers():
            tag = "[本地免密钥]" if p["is_local"] else "[云端API]"
            self.combo_llm_provider.addItem(f"{tag} {p['name']}", p["id"])
        self.combo_llm_provider.currentIndexChanged.connect(self._on_llm_provider_changed)
        c_lay.addWidget(self.combo_llm_provider)

        c_lay.addWidget(QLabel("OpenAI 兼容接口地址 (Base URL):"))
        self.inp_llm_url = QLineEdit()
        c_lay.addWidget(self.inp_llm_url)

        c_lay.addWidget(QLabel("API Key (本地 Ollama / LM Studio / vLLM 免填):"))
        self.inp_llm_key = QLineEdit()
        self.inp_llm_key.setEchoMode(QLineEdit.EchoMode.Password)
        c_lay.addWidget(self.inp_llm_key)

        c_lay.addWidget(QLabel("默认模型名称 (Model ID):"))
        self.combo_llm_model = QComboBox()
        self.combo_llm_model.setEditable(True)
        c_lay.addWidget(self.combo_llm_model)

        b_row = QHBoxLayout()
        btn_save_llm = QPushButton("💾 保存并设为当前激活模型")
        btn_save_llm.setObjectName("PrimaryBtn")
        btn_save_llm.clicked.connect(self._on_save_llm_provider)
        b_row.addWidget(btn_save_llm)

        btn_test_llm = QPushButton("🔍 探测模型服务 & 自动拉取模型列表")
        btn_test_llm.clicked.connect(self._on_test_llm_provider)
        b_row.addWidget(btn_test_llm)
        c_lay.addLayout(b_row)

        api_box = QLabel(
            f"🌐 内置本地 HTTP & OpenAI 兼容服务端已启动: http://127.0.0.1:{self.api_server.port}\n"
            f"• GET  http://127.0.0.1:{self.api_server.port}/health\n"
            f"• GET  http://127.0.0.1:{self.api_server.port}/v1/models\n"
            f"• POST http://127.0.0.1:{self.api_server.port}/v1/chat/completions\n"
            f"• GET  http://127.0.0.1:{self.api_server.port}/api/trades?type=stats\n"
            f"• GET  http://127.0.0.1:{self.api_server.port}/api/ohlcv?symbol=BTCUSD&timeframe=1d\n"
            f"• GET  http://127.0.0.1:{self.api_server.port}/api/profile"
        )
        api_box.setStyleSheet(
            "background-color: #090E1A; border: 1px solid #1E293B; border-radius: 8px; "
            "padding: 10px; font-family: Consolas, 'Microsoft YaHei'; font-size: 11px; color: #38BDF8;"
        )
        c_lay.addWidget(api_box)
        c_lay.addStretch(1)
        split.addWidget(cfg_card, 2)

        # 右侧：交易员 AI 策略研报对话工作台
        chat_card = QFrame()
        chat_card.setObjectName("SectionCard")
        ch_lay = QVBoxLayout(chat_card)
        ch_lay.setContentsMargins(16, 14, 16, 14)
        ch_lay.addWidget(QLabel("💬 交易员扮演法 · AI 量化策略对话实验室:"))

        self.txt_llm_chat_history = QTextEdit()
        self.txt_llm_chat_history.setReadOnly(True)
        ch_lay.addWidget(self.txt_llm_chat_history, 1)

        q_row = QHBoxLayout()
        self.inp_llm_prompt = QLineEdit()
        self.inp_llm_prompt.setPlaceholderText("输入问题，例如：请结合该交易员 81.6% 限价单比例与 2.42 盈亏比，设计一套 BTC 波段挂单方案...")
        self.inp_llm_prompt.returnPressed.connect(self._on_send_llm_chat)
        q_row.addWidget(self.inp_llm_prompt, 1)

        btn_send = QPushButton("🚀 发送推演")
        btn_send.setObjectName("PrimaryBtn")
        btn_send.clicked.connect(self._on_send_llm_chat)
        q_row.addWidget(btn_send)
        ch_lay.addLayout(q_row)

        split.addWidget(chat_card, 3)
        layout.addLayout(split, 1)
        self._load_llm_provider_to_form(self.llm_manager.active_provider_id)
        return page

    # ==================== Tab 9: 自动更新与关于 ====================
    def _build_tab_updater(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        card = QFrame()
        card.setObjectName("SectionCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(20, 18, 20, 18)
        c_lay.setSpacing(10)

        title = QLabel(f"🚀 {APP_DISPLAY_NAME} (Windows 64位本地专业安装包版 v{APP_VERSION})")
        title.setStyleSheet("font-size: 17px; font-weight: bold; color: #38BDF8;")
        c_lay.addWidget(title)

        desc = QLabel(
            f"• 当前版本: v{APP_VERSION}\n"
            f"• 发行仓库: https://github.com/{GITHUB_REPO}\n"
            f"• 上游源仓库: https://github.com/{UPSTREAM_REPO} (已配置 GitHub Actions 每日定时自动同步上游更新)\n"
            f"• 本地运行日志: {Path.home() / '.trader_analyzer' / 'app.log'}"
        )
        desc.setStyleSheet("color: #94A3B8; line-height: 1.6;")
        c_lay.addWidget(desc)

        btn_row = QHBoxLayout()
        btn_chk_upd = QPushButton("🔍 检查 GitHub Releases 最新安装包")
        btn_chk_upd.setObjectName("PrimaryBtn")
        btn_chk_upd.clicked.connect(self._on_check_updates)
        btn_row.addWidget(btn_chk_upd)

        btn_chk_up = QPushButton("🔄 检查上游仓库 (mao168/trader-analyzer) 同步状态")
        btn_chk_up.clicked.connect(self._on_check_upstream)
        btn_row.addWidget(btn_chk_up)

        btn_open_rel = QPushButton("🌐 打开 GitHub Releases 下载页")
        btn_open_rel.clicked.connect(lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}/releases"))
        btn_row.addWidget(btn_open_rel)
        btn_row.addStretch(1)
        c_lay.addLayout(btn_row)

        self.txt_updater_log = QTextEdit()
        self.txt_updater_log.setReadOnly(True)
        c_lay.addWidget(self.txt_updater_log, 1)

        layout.addWidget(card, 1)
        return page

    # ==================== 系统托盘常驻 ====================
    def _setup_system_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(QIcon(self.ico_path), self)
        self.tray_icon.setToolTip(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        menu = QMenu()
        act_show = QAction("打开主界面", self)
        act_show.triggered.connect(self.showNormal)
        act_quit = QAction("退出程序", self)
        act_quit.triggered.connect(QApplication.instance().quit)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()

    # ==================== 数据刷新与交互逻辑 ====================
    def refresh_all_views(self) -> None:
        self.engine.invalidate_cache()
        self._refresh_overview_tab()
        self._refresh_roleplay_tab()
        self._on_run_prediction()
        self._refresh_profile_tab()
        self._refresh_positions_tab()
        self._refresh_trades_tab()
        self._refresh_datasources_tab()

    def _on_symbol_changed(self, sym: str) -> None:
        self.selected_symbol = sym
        self._refresh_overview_tab()
        self._refresh_positions_tab()

    def _on_timeframe_changed(self, tf: str) -> None:
        self.selected_timeframe = tf
        self._refresh_overview_tab()
        if self.selected_session:
            self._update_session_detail_view(self.selected_session)

    def _refresh_overview_tab(self) -> None:
        stats = self.engine.calculate_trading_stats()
        account = self.engine.load_account_summary()
        equity = self.engine.get_equity_curve()
        ohlcv = self.engine.get_ohlcv_and_markers(self.selected_symbol, self.selected_timeframe)

        if account:
            w = account.get("wallet", {})
            pos_list = account.get("positions", [])
            pos_txt = "当前无持仓 (FLAT)"
            if pos_list:
                p0 = pos_list[0]
                side_cn = "🟢 多头 (LONG)" if float(p0.get("currentQty") or 0) > 0 else "🔴 空头 (SHORT)"
                pos_txt = (
                    f"{p0.get('displaySymbol', 'BTCUSD')} {side_cn} | "
                    f"持仓量: {abs(float(p0.get('currentQty') or 0)):,.0f} 张 | "
                    f"开仓均价: ${float(p0.get('avgEntryPrice') or 0):,.1f} | "
                    f"强平参考价: ${float(p0.get('liquidationPrice') or 0):,.1f}"
                )
            self.lbl_account_banner.setText(
                f"💼 <b>账户保证金余额:</b> <span style='color:#38BDF8;font-size:16px;font-weight:bold;'>"
                f"{float(w.get('marginBalance') or 0):.4f} BTC</span> &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>可用保证金:</b> {float(w.get('availableMargin') or 0):.4f} BTC &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>未实现盈亏:</b> <span style='color:#10B981;font-weight:bold;'>"
                f"{float(w.get('unrealisedPnl') or 0):+.4f} BTC</span> &nbsp;&nbsp;|&nbsp;&nbsp; "
                f"<b>实时持仓:</b> {pos_txt}"
            )

        self.kpi_labels["realized_pnl"][0].setText(f"{stats['totalRealizedPnl']:+.4f} BTC")
        self.kpi_labels["realized_pnl"][1].setText(f"净盈亏(含费率): {stats['netPnl']:+.4f} BTC")
        self.kpi_labels["net_funding"][0].setText(f"{stats['totalFunding']:+.4f} BTC")
        self.kpi_labels["net_funding"][1].setText(f"收: +{stats['fundingReceived']:.4f} | 付: -{stats['fundingPaid']:.4f}")
        self.kpi_labels["win_rate"][0].setText(f"{stats['winRate']:.1f}%")
        self.kpi_labels["win_rate"][1].setText(f"盈利 {stats['winningTrades']} 笔 / 亏损 {stats['losingTrades']} 笔")
        pf_val = "∞" if stats["profitFactor"] >= 99 else f"{stats['profitFactor']:.2f}"
        self.kpi_labels["profit_factor"][0].setText(pf_val)
        self.kpi_labels["profit_factor"][1].setText(f"均盈 {stats['avgWin']:.4f} / 均亏 {stats['avgLoss']:.4f} BTC")
        self.kpi_labels["total_trades"][0].setText(f"{stats['totalTrades']:,}")
        self.kpi_labels["total_trades"][1].setText(f"跨越 {stats['tradingDays']} 个活跃交易日")
        self.kpi_labels["avg_trades_day"][0].setText(f"{stats['avgTradesPerDay']:.1f} 笔/日")
        self.kpi_labels["avg_trades_day"][1].setText(f"累计手续费: {stats['totalFees']:.4f} BTC")
        self.kpi_labels["fill_rate"][0].setText(f"{stats['fillRate']:.1f}%")
        self.kpi_labels["fill_rate"][1].setText(f"成交 {stats['filledOrders']:,} / 总委托 {stats['totalOrders']:,}")
        self.kpi_labels["limit_ratio"][0].setText(f"{stats['limitOrderPercent']:.1f}%")
        self.kpi_labels["limit_ratio"][1].setText(
            f"限价 {stats['limitOrders']:,} | 市价 {stats['marketOrders']:,} | 撤单 {stats['cancelRate']:.1f}%"
        )

        self.overview_equity_chart.set_equity_data(equity)
        self.overview_monthly_chart.set_monthly_data(stats["monthlyPnl"])
        self.overview_kline_chart.set_chart_data(
            ohlcv["candles"],
            ohlcv["markers"],
            title=f"{self.selected_symbol} [{self.selected_timeframe.upper()}] 价格走势与交易员买卖执行标记 (共 {len(ohlcv['markers'])} 处标记)",
        )

    # ==================== 扮演学习训练舱交互 ====================
    def _get_active_roleplay_sessions(self) -> list[dict[str, Any]]:
        if self.rp_is_demo:
            return DEMO_SESSIONS
        real_sessions = self.engine.get_position_sessions(self.selected_symbol)
        return real_sessions if real_sessions else DEMO_SESSIONS

    def _refresh_roleplay_tab(self) -> None:
        sessions = self._get_active_roleplay_sessions()
        if not sessions:
            return
        self.rp_session_idx = max(0, min(self.rp_session_idx, len(sessions) - 1))
        cur_sess = sessions[self.rp_session_idx]
        trades = cur_sess.get("trades", [])
        self.rp_trade_idx = max(0, min(self.rp_trade_idx, max(0, len(trades) - 1)))
        cur_trade = trades[self.rp_trade_idx] if trades else None

        acc_pct = round(self.rp_score_correct / self.rp_score_total * 100) if self.rp_score_total > 0 else 0
        self.lbl_rp_score.setText(f"🏆 判断得分: {self.rp_score_correct} / {self.rp_score_total} (准确率: {acc_pct}%)")
        mode_tag = "[精选演示教程]" if self.rp_is_demo else f"[真实历史仓位 · {cur_sess.get('displaySymbol', 'BTCUSD')}]"
        self.lbl_rp_progress.setText(
            f"{mode_tag} 仓位 {self.rp_session_idx + 1}/{len(sessions)} · 交易节点 {self.rp_trade_idx + 1}/{len(trades)}"
        )

        if not cur_trade:
            return

        is_new_pos = self.rp_trade_idx == 0
        prior_trades = trades[: self.rp_trade_idx]
        running_size = sum(
            float(t["amount"]) if t["side"] == "buy" else -float(t["amount"])
            for t in prior_trades
        )

        if is_new_pos:
            state_badge = "<span style='color:#38BDF8;font-weight:bold;'>空仓状态 (寻找首笔建仓入场机会)</span>"
        elif running_size > 0:
            state_badge = f"<span style='color:#10B981;font-weight:bold;'>持有多头仓位 (LONG): {abs(running_size):,.0f} 张</span>"
        else:
            state_badge = f"<span style='color:#F43F5E;font-weight:bold;'>持有空头仓位 (SHORT): {abs(running_size):,.0f} 张</span>"

        self.lbl_rp_context.setText(
            f"🎯 <b>当前市场情境 (盲测决策点):</b><br>"
            f"• <b>交易标的:</b> {cur_sess.get('displaySymbol', 'BTCUSD')} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>当前市场价格:</b> <span style='color:#F8FAFC;font-size:17px;font-weight:bold;'>${float(cur_trade['price']):,.1f}</span><br>"
            f"• <b>决策时间点:</b> {format_cn_datetime(cur_trade['datetime'])} UTC<br>"
            f"• <b>当前账户持仓状态:</b> {state_badge}"
        )

        if is_new_pos:
            hint_txt = "💡 交易员思路提示：这是一个新仓位周期的起点，交易员正在关键支撑/阻力位挂限价单寻找高盈亏比入场点。观察左侧 K 线前序走势的回踩结构。"
        elif cur_sess.get("side") == "long":
            hint_txt = "💡 交易员思路提示：交易员当前处于多头波段周期中，根据价格所处位置，可能逢回调分批限价加仓摊薄成本，或在冲高阻力位分批止盈平仓。"
        else:
            hint_txt = "💡 交易员思路提示：交易员当前处于空头波段周期中，可能逢反弹加空，或在急跌超卖区域分批买入平空锁定利润。"

        self.lbl_rp_hint.setText(hint_txt)
        self.lbl_rp_hint.setVisible(self.rp_show_hint)

        # 更新决策前 K 线切片 (仅展示截至当前交易时间点之前的 K 线，避免剧透后续走势)
        ohlcv = self.engine.get_ohlcv_and_markers(cur_sess.get("displaySymbol", "BTCUSD"), "1h")
        all_candles = ohlcv["candles"]
        t_sec = int(parse_iso_timestamp(cur_trade["datetime"]))
        before_candles = [c for c in all_candles if c["time"] <= t_sec]
        if len(before_candles) < 15:
            before_candles = all_candles[:45]
        else:
            before_candles = before_candles[-55:]

        prior_markers = self.engine._build_chart_markers(
            before_candles,
            prior_trades if not self.rp_show_answer else trades[: self.rp_trade_idx + 1],
            "1h",
        )
        self.rp_kline_chart.set_chart_data(
            before_candles,
            prior_markers,
            title=f"扮演盲测 K 线切片 (截至 {format_cn_datetime(cur_trade['datetime'])[:16]})",
        )

        pnl_val = float(cur_sess.get("realizedPnl") or cur_sess.get("netPnl") or 0.0)
        self.lbl_rp_session_info.setText(
            f"📌 <b>当前所在仓位周期信息:</b> "
            f"方向: {'多头 (LONG)' if cur_sess.get('side') == 'long' else '空头 (SHORT)'} | "
            f"最大规模: {float(cur_sess.get('maxSize') or 0):,.0f} 张 | "
            f"本周期总交易笔数: {cur_sess.get('tradeCount', len(trades))} 笔 | "
            f"周期最终已实现盈亏: {pnl_val:+.4f} BTC"
        )

    def _on_roleplay_guess(self, guess: str) -> None:
        if self.rp_show_answer:
            return
        sessions = self._get_active_roleplay_sessions()
        if not sessions:
            return
        cur_sess = sessions[self.rp_session_idx]
        trades = cur_sess.get("trades", [])
        if not trades:
            return
        cur_trade = trades[self.rp_trade_idx]
        actual = cur_trade["side"].lower()

        self.rp_user_guess = guess
        self.rp_show_answer = True
        self.rp_score_total += 1
        is_correct = guess == actual
        if is_correct:
            self.rp_score_correct += 1

        actual_cn = "🟢 买入 / 做多 (BUY)" if actual == "buy" else "🔴 卖出 / 做空 (SELL)"
        guess_cn = {"buy": "买入/做多", "sell": "卖出/做空", "hold": "观望/持有"}.get(guess, guess)

        if is_correct:
            self.lbl_rp_answer.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.18); border: 1px solid #10B981; border-radius: 8px; padding: 12px; color: #A7F3D0;"
            )
            self.lbl_rp_answer.setText(
                f"✅ <b>判断正确！你与顶级交易员的操作完全一致！</b><br>"
                f"• 你的选择: <b>{guess_cn}</b><br>"
                f"• 交易员真实操作: <b>{actual_cn}</b> — 成交数量 <b>{float(cur_trade['amount']):,.0f}</b> 张 @ <b>${float(cur_trade['price']):,.1f}</b>"
            )
        else:
            self.lbl_rp_answer.setStyleSheet(
                "background-color: rgba(244, 63, 94, 0.18); border: 1px solid #F43F5E; border-radius: 8px; padding: 12px; color: #FECDD3;"
            )
            self.lbl_rp_answer.setText(
                f"❌ <b>判断偏差 — 看看交易员是如何操作的：</b><br>"
                f"• 你的选择: <b>{guess_cn}</b><br>"
                f"• 交易员真实操作: <b>{actual_cn}</b> — 成交数量 <b>{float(cur_trade['amount']):,.0f}</b> 张 @ <b>${float(cur_trade['price']):,.1f}</b>"
            )
        self._refresh_roleplay_tab()

    def _on_roleplay_next(self) -> None:
        sessions = self._get_active_roleplay_sessions()
        if not sessions:
            return
        cur_sess = sessions[self.rp_session_idx]
        trades = cur_sess.get("trades", [])
        if self.rp_trade_idx + 1 < len(trades):
            self.rp_trade_idx += 1
        elif self.rp_session_idx + 1 < len(sessions):
            self.rp_session_idx += 1
            self.rp_trade_idx = 0
        else:
            self.rp_timer.stop()
            self.btn_rp_play.setText("▶ 自动播放")
        self.rp_show_answer = False
        self.rp_user_guess = None
        self.lbl_rp_answer.setStyleSheet(
            "background-color: #090E1A; border: 1px solid #1E293B; border-radius: 8px; padding: 12px;"
        )
        self.lbl_rp_answer.setText("👆 请点击上方按钮做出你的交易决策...")
        self._refresh_roleplay_tab()

    def _on_roleplay_prev(self) -> None:
        sessions = self._get_active_roleplay_sessions()
        if not sessions:
            return
        if self.rp_trade_idx > 0:
            self.rp_trade_idx -= 1
        elif self.rp_session_idx > 0:
            self.rp_session_idx -= 1
            prev_trades = sessions[self.rp_session_idx].get("trades", [])
            self.rp_trade_idx = max(0, len(prev_trades) - 1)
        self.rp_show_answer = False
        self.rp_user_guess = None
        self._refresh_roleplay_tab()

    def _on_roleplay_reset(self) -> None:
        self.rp_timer.stop()
        self.btn_rp_play.setText("▶ 自动播放")
        self.rp_session_idx = 0
        self.rp_trade_idx = 0
        self.rp_show_answer = False
        self.rp_user_guess = None
        self.rp_score_correct = 0
        self.rp_score_total = 0
        self._refresh_roleplay_tab()

    def _on_roleplay_toggle_demo(self) -> None:
        self.rp_is_demo = not self.rp_is_demo
        self.btn_rp_mode.setText("🔙 返回真实历史仓位模式" if self.rp_is_demo else "✨ 切换精选演示教程模式")
        self._on_roleplay_reset()

    def _on_roleplay_toggle_hint(self) -> None:
        self.rp_show_hint = not self.rp_show_hint
        self.btn_rp_hint.setText("👁 隐藏交易员思路提示" if self.rp_show_hint else "👁 显示交易员思路提示")
        self.lbl_rp_hint.setVisible(self.rp_show_hint)

    def _on_roleplay_toggle_play(self) -> None:
        if self.rp_timer.isActive():
            self.rp_timer.stop()
            self.btn_rp_play.setText("▶ 自动播放")
        else:
            spd = float(self.combo_rp_speed.currentText().rstrip("x") or 1.0)
            self.rp_timer.start(int(3000 / spd))
            self.btn_rp_play.setText("⏸ 暂停播放")

    def _on_roleplay_speed_changed(self, txt: str) -> None:
        if self.rp_timer.isActive():
            spd = float(txt.rstrip("x") or 1.0)
            self.rp_timer.start(int(3000 / spd))

    def _on_roleplay_ask_ai_tutor(self) -> None:
        sessions = self._get_active_roleplay_sessions()
        if not sessions:
            return
        cur_sess = sessions[self.rp_session_idx]
        trades = cur_sess.get("trades", [])
        if not trades:
            return
        cur_trade = trades[self.rp_trade_idx]
        prompt = (
            f"请作为交易员扮演法导师，点评以下真实交易决策：\n"
            f"标的：{cur_sess.get('displaySymbol', 'BTCUSD')}，仓位周期方向：{cur_sess.get('side')}，"
            f"第 {self.rp_trade_idx + 1}/{len(trades)} 笔交易，时间：{cur_trade['datetime']}，"
            f"价格：${cur_trade['price']}，交易员操作：{cur_trade['side'].upper()} {cur_trade['amount']} 张。\n"
            f"为什么交易员在此处采取该操作？普通学习者应该如何模仿其仓位管理与挂单节奏？"
        )
        self.txt_rp_ai_comment.setPlainText("🤖 正在调用大模型生成交易员扮演导师点评...")
        self._run_async_llm("rp_tutor", prompt)

    # ==================== Tab 3: AI 操作预测逻辑 ====================
    def _on_run_prediction(self) -> None:
        try:
            px = float(self.inp_pred_price.text() or 62500.0)
        except ValueError:
            px = 62500.0
        try:
            rsi = float(self.inp_pred_rsi.text() or 28.5)
        except ValueError:
            rsi = 28.5

        res = self.engine.predict_next_action(self.selected_symbol, current_price=px, custom_rsi=rsi)
        pred = res["prediction"]
        act = pred["action"].lower()
        act_cn = "🟢 买入 / 做多 (BUY)" if act == "buy" else ("🔴 卖出 / 做空 (SELL)" if act == "sell" else "🟡 观望 (HOLD)")
        col = "#10B981" if act == "buy" else ("#F43F5E" if act == "sell" else "#F59E0B")

        reasons_html = "".join(f"<li>✅ {r}</li>" for r in pred["reasoning"])
        self.lbl_pred_main.setText(
            f"<div style='margin-bottom:8px;'>"
            f"<b>预测下一步操作:</b> <span style='color:{col};font-size:20px;font-weight:900;'>{act_cn}</span>"
            f" &nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp; "
            f"<b>预测置信度:</b> <span style='color:#38BDF8;font-size:20px;font-weight:900;'>{pred['confidence']}</span>"
            f"</div>"
            f"<b>✨ 核心预测理由:</b><ul style='margin-top:6px;line-height:1.6;'>{reasons_html}</ul>"
        )

        pstats = res["pattern_stats"]
        dist = pstats["action_distribution"]
        avg_pnl = pstats["avg_pnl_by_action"]
        self.lbl_pred_stats.setText(
            f"📊 <b>历史模式学习库统计:</b><br><br>"
            f"• <b>累计提取交易员决策模式数:</b> <span style='color:#38BDF8;font-size:17px;font-weight:bold;'>{pstats['total_patterns']}</span> 个<br>"
            f"• <b>历史操作分布:</b> 买入 <b style='color:#10B981;'>{dist['buy']}</b> 次 | "
            f"卖出 <b style='color:#F43F5E;'>{dist['sell']}</b> 次 | 观望 <b style='color:#F59E0B;'>{dist['hold']}</b> 次<br>"
            f"• <b>各操作历史平均盈亏:</b> 买入 <b style='color:#10B981;'>${avg_pnl['buy']:+.2f}</b> | "
            f"卖出 <b style='color:#10B981;'>${avg_pnl['sell']:+.2f}</b><br>"
            f"• <b>样本时间跨度:</b> {pstats['date_range']['start']} ~ {pstats['date_range']['end']}"
        )

        sims = res["similar_situations"]
        self.tbl_similar.setRowCount(len(sims))
        for r_idx, s in enumerate(sims):
            s_act = "🟢 买入 (BUY)" if s["action"] == "buy" else "🔴 卖出 (SELL)"
            vals = [
                s["timestamp"],
                s_act,
                f"${s['price']:,.1f}",
                f"${s['pnl']:+,.2f}",
                s["similarity"],
                s["market_context"]["rsi"],
                s["market_context"]["price_change_24h"],
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_similar.setItem(r_idx, c_idx, item)

    def _on_run_llm_prediction(self) -> None:
        self._on_run_prediction()
        prompt = (
            f"请根据交易员历史模式预测结果，为标的 {self.selected_symbol} (当前价格 ${self.inp_pred_price.text()}，"
            f"RSI={self.inp_pred_rsi.text()}) 制定一份包含限价挂单点位、分批仓位比例与止损止盈位置的下一步操作计划。"
        )
        self.txt_pred_llm.setPlainText("🤖 正在调用大模型推演下一步交易方案...")
        self._run_async_llm("pred_llm", prompt)

    # ==================== Tab 4: 交易员画像逻辑 ====================
    def _refresh_profile_tab(self) -> None:
        mode = "real_archive" if self.combo_profile_mode.currentIndex() == 0 else "live_csv"
        prof = self.engine.get_trader_profile(mode=mode)
        raw = prof.get("raw", {})
        bs = raw.get("basic_stats", {})
        pnl = raw.get("pnl_analysis", {})
        tf = raw.get("trading_frequency", {})
        ds = raw.get("discipline_scores", {})
        tp = raw.get("trading_patterns", {})
        summ = raw.get("summary", {})

        self.lbl_profile_header.setText(
            f"🏆 <b>交易员类型定位:</b> <span style='color:#38BDF8;font-size:17px;font-weight:bold;'>"
            f"{summ.get('trader_type', '大胆型波段交易者')}</span> &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>风险等级:</b> <span style='color:#F43F5E;font-weight:bold;'>{summ.get('risk_level', '高风险')}</span> &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>频率类型:</b> {summ.get('frequency_level', '低频交易者')} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>纪律评级:</b> <span style='color:#10B981;font-weight:bold;'>{summ.get('discipline_level', '高度自律')}</span> "
            f"(综合评分: {summ.get('overall_score', 6.2)}/10)<br>"
            f"📌 <b>数据来源:</b> {prof.get('source_label', '')} — {prof['profile']['summary']}"
        )

        self.profile_kpis["win_rate"][0].setText(prof["performance"]["win_rate"])
        self.profile_kpis["win_rate"][1].setText(f"盈利 {pnl.get('winning_trades', 0):,} / 亏损 {pnl.get('losing_trades', 0):,} 笔")
        self.profile_kpis["profit_factor"][0].setText(prof["performance"]["profit_factor"])
        self.profile_kpis["profit_factor"][1].setText(
            f"均盈 {pnl.get('avg_win_btc', 0):.4f} / 均亏 {pnl.get('avg_loss_btc', 0):.4f} BTC"
        )
        self.profile_kpis["sharpe"][0].setText(prof["performance"]["sharpe_ratio"])
        self.profile_kpis["max_dd"][0].setText(prof["performance"]["max_drawdown"])
        self.profile_kpis["total_pnl"][0].setText(f"+{float(pnl.get('total_pnl_btc', 0)):.2f} BTC")
        self.profile_kpis["total_pnl"][1].setText(f"共 {int(pnl.get('total_trades', 0)):,} 笔已实现盈亏结算")
        self.profile_kpis["trading_days"][0].setText(f"{int(tf.get('total_trading_days', 0)):,} 天")
        self.profile_kpis["trading_days"][1].setText(
            f"日均 {tf.get('daily_avg_trades', 0)} 笔 | 间隔 {tf.get('avg_trade_interval_minutes', 0)} 分钟"
        )
        self.profile_kpis["limit_pct"][0].setText(f"{ds.get('limit_order_ratio', 0)}%")
        self.profile_kpis["limit_pct"][1].setText(
            f"纪律 {prof['trading_behavior']['discipline_score']} | 耐心 {prof['trading_behavior']['patience_score']}"
        )
        self.profile_kpis["active_hour"][0].setText(f"{tp.get('most_active_hour', 14)}:00 UTC")
        self.profile_kpis["active_hour"][1].setText(f"最活跃星期: {tp.get('most_active_day', 'Fri')}")

        self.profile_hour_chart.set_distribution(tp.get("hour_distribution", {}))

        strengths = "<br>".join(f"✅ {s}" for s in prof["profile"]["strengths"])
        weaknesses = "<br>".join(f"⚠️ {w}" for w in prof["profile"]["weaknesses"])
        suitable = " · ".join(prof["profile"]["suitable_for"])
        advice = "<br>".join(f"💡 {a}" for a in summ.get("advice", []))

        self.lbl_profile_details.setText(
            f"<b>🌟 核心优势 (Core Strengths):</b><br>{strengths}<br><br>"
            f"<b>🔍 待改进点 (Areas to Watch):</b><br>{weaknesses}<br><br>"
            f"<b>👥 适合学习人群:</b> {suitable}<br><br>"
            f"<b>🧭 量化系统建议:</b><br>{advice}"
        )

    def _on_reanalyze_profile(self) -> None:
        self.combo_profile_mode.setCurrentIndex(1)
        self._refresh_profile_tab()
        self.status_bar.showMessage("已基于当前本地 CSV 重新计算交易员五维画像")

    def _on_profile_ai_diagnosis(self) -> None:
        prof = self.engine.get_trader_profile(
            mode="real_archive" if self.combo_profile_mode.currentIndex() == 0 else "live_csv"
        )
        prompt = f"请针对以下交易员五维画像数据生成一份深度量化诊断与学习指南：\n{json.dumps(prof['profile'], ensure_ascii=False)}"
        self.txt_profile_ai.setPlainText("🤖 正在调用大模型生成五维画像诊断研报...")
        self._run_async_llm("profile_ai", prompt)

    # ==================== Tab 5: 仓位历史与时间线 ====================
    def _refresh_positions_tab(self) -> None:
        sessions = self.engine.get_position_sessions(self.selected_symbol)
        side_filter = self.combo_pos_side.currentIndex()
        if side_filter == 1:
            sessions = [s for s in sessions if s["side"] == "long"]
        elif side_filter == 2:
            sessions = [s for s in sessions if s["side"] == "short"]

        self._displayed_sessions = sessions
        self.tbl_sessions.setRowCount(len(sessions))
        for r_idx, s in enumerate(sessions):
            side_txt = "🟢 LONG (多)" if s["side"] == "long" else "🔴 SHORT (空)"
            status_txt = "已平仓 (CLOSED)" if s["status"] == "closed" else "持仓中 (OPEN)"
            vals = [
                s["id"],
                s["displaySymbol"],
                side_txt,
                status_txt,
                format_cn_datetime(s["openTime"]),
                format_cn_datetime(s["closeTime"]) if s["closeTime"] else "持仓中",
                f"${s['avgEntryPrice']:,.1f}",
                f"${s['avgExitPrice']:,.1f}" if s["avgExitPrice"] > 0 else "-",
                f"{s['maxSize']:,.0f}",
                format_duration(s["durationMs"]),
                f"{s['netPnl']:+.6f} XBT",
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c_idx == 10:
                    item.setForeground(QBrush(QColor("#10B981" if s["netPnl"] >= 0 else "#F43F5E")))
                self.tbl_sessions.setItem(r_idx, c_idx, item)

        if sessions:
            self.tbl_sessions.selectRow(0)

    def _on_session_row_selected(self) -> None:
        rows = self.tbl_sessions.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if 0 <= idx < len(getattr(self, "_displayed_sessions", [])):
            sess = self._displayed_sessions[idx]
            self.selected_session = sess
            self._update_session_detail_view(sess)

    def _update_session_detail_view(self, sess: dict[str, Any]) -> None:
        ohlcv = self.engine.get_ohlcv_and_markers(sess["displaySymbol"], "1h", selected_session=sess)
        self.pos_detail_chart.set_chart_data(
            ohlcv["candles"],
            ohlcv["markers"],
            title=f"仓位会话 [{sess['id']}] 生命周期 K 线切片与加减仓标记 ({sess['side'].upper()} 最大 {sess['maxSize']:,.0f} 张)",
        )

        self.lbl_pos_detail_header.setText(
            f"📌 仓位 [{sess['id']}] | 方向: {sess['side'].upper()} | "
            f"开仓均价: ${sess['avgEntryPrice']:,.1f} -> 平仓均价: ${sess['avgExitPrice']:,.1f} | "
            f"净盈亏: {sess['netPnl']:+.6f} XBT | 手续费: {sess['totalFees']:.6f} XBT"
        )

        trades = sess.get("trades", [])
        self.tbl_pos_timeline.setRowCount(len(trades))
        for r_idx, t in enumerate(trades):
            vals = [
                format_cn_datetime(t["datetime"]),
                "🟢 买入 (BUY)" if t["side"] == "buy" else "🔴 卖出 (SELL)",
                f"${t['price']:,.1f}",
                f"{t['amount']:,.0f}",
                f"{t.get('positionBefore', 0):,.0f}",
                f"{t.get('positionAfter', 0):,.0f}",
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_pos_timeline.setItem(r_idx, c_idx, item)

    # ==================== Tab 6: 交易记录与工具箱 ====================
    def _refresh_trades_tab(self) -> None:
        trades = self.engine.load_trades()
        self.tbl_trades.setRowCount(min(300, len(trades)))
        for r_idx, t in enumerate(reversed(trades[-300:])):
            val_btc = abs(float(t["cost"])) / 100000000.0
            fee_btc = float(t["fee"]["cost"]) / 100000000.0
            fills = f" ({t.get('executionCount', 1)} 笔合单)" if t.get("executionCount", 1) > 1 else ""
            vals = [
                format_cn_datetime(t["datetime"]),
                t["displaySymbol"],
                ("🟢 BUY" if t["side"] == "buy" else "🔴 SELL") + fills,
                f"${t['price']:,.1f}",
                f"{t['amount']:,.0f}",
                f"{val_btc:.6f}",
                f"{fee_btc:+.6f}",
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_trades.setItem(r_idx, c_idx, item)

        execs = self.engine.load_executions()
        self.tbl_executions.setRowCount(min(300, len(execs)))
        for r_idx, e in enumerate(reversed(execs[-300:])):
            vals = [
                e["execID"], e["orderID"], e["displaySymbol"], e["side"],
                f"{e['lastQty']:,.0f}", f"${e['lastPx']:,.1f}", e["ordType"], format_cn_datetime(e["timestamp"]),
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_executions.setItem(r_idx, c_idx, item)

        orders = self.engine.load_orders()
        self.tbl_orders.setRowCount(min(300, len(orders)))
        for r_idx, o in enumerate(reversed(orders[-300:])):
            vals = [
                o["orderID"], o["displaySymbol"], o["side"], o["ordType"],
                f"{o['orderQty']:,.0f}", f"${o['price']:,.1f}" if o["price"] else "市价",
                o["ordStatus"], format_cn_datetime(o["timestamp"]),
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_orders.setItem(r_idx, c_idx, item)

        wallet = self.engine.load_wallet_history()
        self.tbl_wallet.setRowCount(min(300, len(wallet)))
        for r_idx, w in enumerate(reversed(wallet[-300:])):
            amt_btc = w["amount"] / 100000000.0
            fee_btc = w["fee"] / 100000000.0
            bal_btc = w["walletBalance"] / 100000000.0 if w["walletBalance"] > 10000 else w["walletBalance"]
            vals = [
                w["transactID"], w["transactType"], f"{amt_btc:+.6f}",
                f"{fee_btc:.6f}", f"{bal_btc:.4f}", format_cn_datetime(w["timestamp"]),
            ]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_wallet.setItem(r_idx, c_idx, item)

    def _on_tool_generate_demo(self) -> None:
        res = self.engine.generate_complete_demo_data(days=180)
        self.refresh_all_views()
        self.trades_sub_tabs.setCurrentIndex(4)
        self.txt_script_output.setPlainText(
            f"✅ [generate_demo_data.py] 完整演示数据已重新生成！\n"
            f"• 成交执行记录: {res['executions']} 笔\n"
            f"• 历史委托记录: {res['orders']} 笔\n"
            f"• 钱包与费率流水: {res['wallet_entries']} 笔\n"
            f"• 生成文件清单:\n  " + "\n  ".join(res["files"])
        )

    def _on_tool_verify_positions(self) -> None:
        report = self.engine.verify_positions_report(self.selected_symbol, limit=200)
        self.trades_sub_tabs.setCurrentIndex(4)
        self.txt_script_output.setPlainText(report)

    def _on_tool_download_ohlcv(self) -> None:
        self.trades_sub_tabs.setCurrentIndex(4)
        self.txt_script_output.setPlainText("📥 正在连接 BitMEX 公共行情网关下载 XBTUSD / ETHUSD 多周期 K 线数据...")
        def job():
            return self.engine.download_ohlcv_from_bitmex_public()
        self._run_bg_job("dl_ohlcv", job)

    def _on_tool_verify_exchange(self) -> None:
        self.trades_sub_tabs.setCurrentIndex(4)
        src = self.ds_manager.get_source("bitmex") or {}
        self.txt_script_output.setPlainText("🔐 正在执行 verify_exchange 连通性与 api-expires=300s 签名时间偏移校准...")
        def job():
            return self.engine.verify_exchange_api("bitmex", src.get("api_key", ""), src.get("api_secret", ""))
        self._run_bg_job("verify_ex", job)

    def _on_tool_import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择要导入的 BitMEX 成交或订单 CSV 文件", str(self.engine.data_dir), "CSV Files (*.csv);;JSON Files (*.json)"
        )
        if not path:
            return
        src_p = Path(path)
        dest_p = self.engine.data_dir / src_p.name
        if src_p.resolve() != dest_p.resolve():
            dest_p.write_bytes(src_p.read_bytes())
        self.refresh_all_views()
        QMessageBox.information(self, "导入成功", f"已成功导入数据文件: {dest_p.name} 并刷新全部图表与仓位会话！")

    # ==================== Tab 7: 数据源 API 中心逻辑 ====================
    def _refresh_datasources_tab(self) -> None:
        sources = self.ds_manager.list_sources()
        self.tbl_datasources.setRowCount(len(sources))
        for r_idx, s in enumerate(sources):
            has_k = "已配置密钥/地址" if s.get("api_key") else "公共免密钥模式"
            vals = [s["id"], s["name"], s["category"], s["symbol_default"], has_k]
            for c_idx, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                self.tbl_datasources.setItem(r_idx, c_idx, item)
        if sources and not self.tbl_datasources.selectedItems():
            self.tbl_datasources.selectRow(0)

    def _on_ds_selected(self) -> None:
        rows = self.tbl_datasources.selectionModel().selectedRows()
        if not rows:
            return
        sid = self.tbl_datasources.item(rows[0].row(), 0).text()
        src = self.ds_manager.get_source(sid)
        if not src:
            return
        self._current_ds_id = sid
        self.lbl_ds_title.setText(f"🔌 配置数据源: {src['name']}")
        self.inp_ds_url.setText(src.get("base_url", ""))
        self.inp_ds_symbol.setText(src.get("symbol_default", ""))
        self.inp_ds_key.setText(src.get("api_key", ""))
        self.inp_ds_secret.setText(src.get("api_secret", ""))

    def _on_save_datasource(self) -> None:
        sid = getattr(self, "_current_ds_id", "bitmex")
        self.ds_manager.update_source(
            sid,
            api_key=self.inp_ds_key.text(),
            api_secret=self.inp_ds_secret.text(),
            base_url=self.inp_ds_url.text(),
            symbol_default=self.inp_ds_symbol.text(),
        )
        self._refresh_datasources_tab()
        self.txt_ds_log.append(f"💾 已保存 [{sid}] 配置并自动同步至 .env.local")

    def _on_test_datasource(self) -> None:
        sid = getattr(self, "_current_ds_id", "bitmex")
        self._on_save_datasource()
        self.txt_ds_log.append(f"⏳ 正在测试 [{sid}] 连通性...")
        self._run_bg_job("test_ds", lambda: self.ds_manager.test_connectivity(sid))

    def _on_test_all_datasources(self) -> None:
        self.txt_ds_log.append("🌐 正在并发巡检全部 8 个数据源接口...")
        def job():
            return [self.ds_manager.test_connectivity(s["id"]) for s in self.ds_manager.list_sources()]
        self._run_bg_job("test_all_ds", job)

    # ==================== Tab 8: 大模型中心逻辑 ====================
    def _load_llm_provider_to_form(self, provider_id: str) -> None:
        p = self.llm_manager.providers.get(provider_id)
        if not p:
            return
        self.inp_llm_url.setText(p.get("base_url", ""))
        self.inp_llm_key.setText(p.get("api_key", ""))
        self.combo_llm_model.clear()
        self.combo_llm_model.addItems(p.get("models", []))
        self.combo_llm_model.setCurrentText(p.get("default_model", ""))

    def _on_llm_provider_changed(self, idx: int) -> None:
        pid = self.combo_llm_provider.itemData(idx)
        if pid:
            self._load_llm_provider_to_form(pid)

    def _on_save_llm_provider(self) -> None:
        pid = self.combo_llm_provider.currentData()
        if not pid:
            return
        self.llm_manager.update_provider(
            pid,
            base_url=self.inp_llm_url.text(),
            api_key=self.inp_llm_key.text(),
            default_model=self.combo_llm_model.currentText(),
        )
        self.llm_manager.set_active_provider(pid)
        self.txt_llm_chat_history.append(f"💾 已保存并将 [{pid}] 设为当前默认大模型提供商 (模型: {self.combo_llm_model.currentText()})")

    def _on_test_llm_provider(self) -> None:
        self._on_save_llm_provider()
        pid = self.combo_llm_provider.currentData()
        self.txt_llm_chat_history.append(f"🔍 正在探测 [{pid}] 模型推理端点...")
        self._run_bg_job("test_llm", lambda: self.llm_manager.test_provider(pid))

    def _on_send_llm_chat(self) -> None:
        q = self.inp_llm_prompt.text().strip()
        if not q:
            q = "请结合该交易员 81.6% 限价单比例与 2.42 盈亏比，分析如何提升波段持仓耐心？"
        self.inp_llm_prompt.clear()
        self.txt_llm_chat_history.append(f"\n🧑 [你]: {q}\n🤖 [正在思考推演...]")
        self._run_async_llm("chat_lab", q)

    # ==================== Tab 9: 自动更新逻辑 ====================
    def _on_check_updates(self) -> None:
        self.txt_updater_log.append("🔍 正在检查 GitHub Releases 最新版本...")
        self._run_bg_job("chk_upd", self.updater.check_for_updates)

    def _on_check_upstream(self) -> None:
        self.txt_updater_log.append("🔄 正在检查上游源仓库 (mao168/trader-analyzer) 最新提交...")
        self._run_bg_job("chk_upstream", self.updater.check_upstream_status)

    # ==================== 后台线程调度 ====================
    def _run_async_llm(self, tag: str, prompt: str) -> None:
        messages = [
            {"role": "system", "content": "你是一位精通 BitMEX 永续合约、订单流与交易员扮演法复盘的资深量化交易导师。请用结构清晰的专业中文回答。"},
            {"role": "user", "content": prompt},
        ]
        self._run_bg_job(tag, lambda: self.llm_manager.chat_completion(messages))

    def _run_bg_job(self, tag: str, fn) -> None:
        def runner():
            try:
                res = fn()
            except Exception as e:
                res = {"error": str(e)}
            self.signals.finished.emit(tag, res)
        threading.Thread(target=runner, daemon=True).start()

    def _on_async_task_done(self, tag: str, res: Any) -> None:
        if tag == "rp_tutor" and isinstance(res, dict):
            self.txt_rp_ai_comment.setMarkdown(f"**[{res.get('provider', 'AI')} · {res.get('model', '')}]**\n\n{res.get('content', '')}")
        elif tag == "pred_llm" and isinstance(res, dict):
            self.txt_pred_llm.setMarkdown(f"**[{res.get('provider', 'AI')} · {res.get('model', '')}]**\n\n{res.get('content', '')}")
        elif tag == "profile_ai" and isinstance(res, dict):
            self.txt_profile_ai.setMarkdown(f"**[{res.get('provider', 'AI')} · {res.get('model', '')}]**\n\n{res.get('content', '')}")
        elif tag == "chat_lab" and isinstance(res, dict):
            self.txt_llm_chat_history.append(f"🤖 [{res.get('provider', 'AI')}]:\n{res.get('content', '')}\n")
        elif tag == "dl_ohlcv" and isinstance(res, dict):
            self.txt_script_output.setPlainText(res.get("log", "下载完成"))
            self.refresh_all_views()
        elif tag == "verify_ex" and isinstance(res, dict):
            self.txt_script_output.setPlainText(json.dumps(res, ensure_ascii=False, indent=2))
        elif tag == "test_ds" and isinstance(res, dict):
            self.txt_ds_log.append(res.get("message", ""))
        elif tag == "test_all_ds" and isinstance(res, list):
            for item in res:
                self.txt_ds_log.append(item.get("message", ""))
        elif tag == "test_llm" and isinstance(res, dict):
            self.txt_llm_chat_history.append(res.get("message", ""))
            pid = self.combo_llm_provider.currentData()
            if pid:
                self._load_llm_provider_to_form(pid)
        elif tag == "chk_upd" and isinstance(res, dict):
            self.txt_updater_log.append(json.dumps(res, ensure_ascii=False, indent=2))
        elif tag == "chk_upstream" and isinstance(res, dict):
            self.txt_updater_log.append(json.dumps(res, ensure_ascii=False, indent=2))
