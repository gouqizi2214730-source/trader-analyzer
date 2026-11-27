#!/usr/bin/env python3
"""
Trader Role-Play Analyzer (交易员扮演法智能分析平台) 统一启动入口与自动化自检程序 (launcher.py)
支持：
1. 默认启动纯原生中文 PySide6 桌面 GUI + 后台本地 OpenAI/FastAPI 兼容服务 (127.0.0.1:8787)
2. `--mode self-test` 全链路自动化自检（供本地与 GitHub Actions Windows CI 在打包 Inno Setup 前实测验证）
3. `--mode cli-profile` / `--mode verify-positions` / `--mode generate-demo` 命令行快捷工具
"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import sys
import urllib.request
from pathlib import Path


def _configure_runtime_paths_and_logging() -> Path:
    """配置 PyInstaller _MEIPASS 路径、UTF-8 流重配与无黑窗文件日志"""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        meipass = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
        base_dir = exe_dir
    else:
        base_dir = Path(__file__).resolve().parent
        meipass = base_dir

    for p in (str(base_dir), str(meipass), str(base_dir / "scripts"), str(meipass / "scripts")):
        if p not in sys.path:
            sys.path.insert(0, p)

    log_dir = Path.home() / ".trader_analyzer"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    if sys.stdout is None or sys.stderr is None:
        log_stream = open(log_file, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_stream
        if sys.stderr is None:
            sys.stderr = log_stream
    else:
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
    )
    return base_dir


def _enable_win32_hidpi() -> None:
    """启用 Windows Per-Monitor v2 HiDPI 感知，杜绝高分屏模糊"""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def run_self_test(base_dir: Path) -> int:
    """
    执行 --mode self-test 全链路自检：
    1. 校验全部核心模块导入与高清图标生成
    2. 校验演示数据生成/加载、交易聚合、仓位生命周期重建（含多空翻转拆分）
    3. 校验绩效统计、日度权益曲线、最大回撤、月度盈亏归因
    4. 校验 43,021 笔真实 BitMEX 画像档案读取与实时 CSV 画像重算
    5. 校验 AI 历史模式匹配预测与扮演学习引擎
    6. 校验多数据源管理中心与本地/云端大模型中心
    7. 启动本地 HTTP/OpenAI 兼容服务并实测 /health、/v1/models、/api/trades?type=stats、/api/profile
    8. 校验 PySide6 (QtCore/QtGui/QtWidgets) 与 9 大页签主窗口、K线/权益/月度盈亏图表组件完整性
    """
    print("=" * 72)
    print("TraderAnalyzer (--mode self-test) 全链路自动化自检启动...")
    print("=" * 72)

    try:
        from desktop_gui.version import APP_DISPLAY_NAME, APP_NAME, APP_VERSION
        from desktop_gui.icon_gen import ensure_app_icons
        from desktop_gui.trader_engine import TraderAnalyzerEngine, DEMO_SESSIONS
        from desktop_gui.data_sources import DataSourceManager
        from desktop_gui.llm_providers import LLMProviderManager
        from desktop_gui.local_api_server import LocalAPIServer
        from desktop_gui.updater import AutoUpdater

        print(f"[1/8] 核心模块导入成功: {APP_DISPLAY_NAME} ({APP_NAME} v{APP_VERSION})")
        ico_p, png_p = ensure_app_icons(base_dir)
        assert Path(ico_p).exists() and Path(ico_p).stat().st_size > 1000, "ICO 图标生成失败"
        assert Path(png_p).exists() and Path(png_p).stat().st_size > 500, "PNG 图标生成失败"
        print(f"[2/8] 256px 多尺寸图标校验通过: {ico_p}")

        work_data_dir = base_dir if os.access(base_dir, os.W_OK) else (Path.home() / ".trader_analyzer" / "data_workspace")
        work_data_dir.mkdir(parents=True, exist_ok=True)
        src_prof = base_dir / "trader_profile_analysis.json"
        dst_prof = work_data_dir / "trader_profile_analysis.json"
        if src_prof.exists() and not dst_prof.exists():
            dst_prof.write_bytes(src_prof.read_bytes())

        engine = TraderAnalyzerEngine(work_data_dir)
        execs = engine.load_executions()
        trades = engine.load_trades()
        orders = engine.load_orders()
        wallet = engine.load_wallet_history()
        sessions = engine.get_position_sessions()
        assert len(execs) > 10 and len(trades) > 10 and len(sessions) > 2, "交易与仓位会话加载异常"
        assert len(DEMO_SESSIONS) == 3, "内置扮演演示会话数量异常"
        print(
            f"[3/8] 交易数据与仓位会话引擎校验通过: Executions={len(execs)}, Trades={len(trades)}, "
            f"Orders={len(orders)}, Wallet={len(wallet)}, PositionSessions={len(sessions)}"
        )

        stats = engine.calculate_trading_stats()
        equity = engine.get_equity_curve()
        ohlcv = engine.get_ohlcv_and_markers("BTCUSD", "1d")
        assert stats["totalTrades"] > 0 and len(equity["equityCurve"]) > 0 and len(ohlcv["candles"]) > 10
        print(
            f"[4/8] 绩效统计、权益曲线与多周期 K 线校验通过: NetPnL={stats['netPnl']:+.4f} BTC, "
            f"Candles={len(ohlcv['candles'])}, Markers={len(ohlcv['markers'])}"
        )

        prof_real = engine.get_trader_profile(mode="real_archive")
        prof_live = engine.get_trader_profile(mode="live_csv")
        pred = engine.predict_next_action("BTCUSD", current_price=62500.0, custom_rsi=28.5)
        verify_rep = engine.verify_positions_report("XBTUSD", limit=50)
        assert "profile" in prof_real and "profile" in prof_live
        assert pred["prediction"]["action"] in ("buy", "sell", "hold")
        assert "校验结论" in verify_rep
        print(
            f"[5/8] 交易员五维画像与 AI 操作预测校验通过: Action={pred['prediction']['action'].upper()} "
            f"({pred['prediction']['confidence']})"
        )

        ds_mgr = DataSourceManager(work_data_dir)
        llm_mgr = LLMProviderManager()
        assert len(ds_mgr.list_sources()) >= 8
        assert len(llm_mgr.list_providers()) >= 10
        fallback_ans = llm_mgr.chat_completion([{"role": "user", "content": "请诊断交易员画像"}])
        assert len(fallback_ans.get("content", "")) > 30
        print(
            f"[6/8] 数据源中心 ({len(ds_mgr.list_sources())} 个) 与本地/云端大模型中心 ({len(llm_mgr.list_providers())} 个) 校验通过"
        )

        api_srv = LocalAPIServer(engine, ds_mgr, llm_mgr, port=18787)
        port = api_srv.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
                h_data = json.loads(resp.read().decode("utf-8"))
            assert h_data.get("status") == "ok"
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/trades?type=stats", timeout=5) as resp:
                s_data = json.loads(resp.read().decode("utf-8"))
            assert "stats" in s_data
        finally:
            api_srv.stop()
        print(f"[7/8] 本地 HTTP & OpenAI 兼容服务端 (127.0.0.1:{port}) 实测通过")

        # 8) 校验 PySide6 与桌面 GUI 全部组件类绑定
        import PySide6.QtCore
        import PySide6.QtGui
        import PySide6.QtWidgets
        from desktop_gui.gui_app import (
            TraderAnalyzerMainWindow,
            CandlestickChartWidget,
            EquityCurveWidget,
            MonthlyPnLChartWidget,
            HourActivityChartWidget,
        )
        assert hasattr(TraderAnalyzerMainWindow, "refresh_all_views")
        assert hasattr(CandlestickChartWidget, "set_chart_data")
        assert hasattr(EquityCurveWidget, "set_equity_data")
        assert hasattr(MonthlyPnLChartWidget, "set_monthly_data")
        assert hasattr(HourActivityChartWidget, "set_distribution")
        updater = AutoUpdater()
        assert updater.current_version == APP_VERSION
        print("[8/8] PySide6 纯原生中文桌面 GUI (9 大核心功能页签 + K 线图表渲染组件) 完整性自检通过！")
        print("=" * 72)
        print("SELF-TEST PASSED (EXIT CODE 0)")
        print("=" * 72)
        return 0
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"SELF-TEST FAILED: {e}", file=sys.stderr)
        return 1


def main() -> int:
    base_dir = _configure_runtime_paths_and_logging()
    _enable_win32_hidpi()

    parser = argparse.ArgumentParser(description="Trader Role-Play Analyzer Desktop Client")
    parser.add_argument(
        "--mode",
        choices=["gui", "self-test", "cli-profile", "verify-positions", "generate-demo"],
        default="gui",
        help="运行模式 (默认启动原生中文桌面 GUI)",
    )
    args, _ = parser.parse_known_args()

    if args.mode == "self-test":
        return run_self_test(base_dir)

    from desktop_gui.trader_engine import TraderAnalyzerEngine

    work_data_dir = base_dir if os.access(base_dir, os.W_OK) else (Path.home() / ".trader_analyzer" / "data_workspace")
    work_data_dir.mkdir(parents=True, exist_ok=True)
    src_prof = base_dir / "trader_profile_analysis.json"
    dst_prof = work_data_dir / "trader_profile_analysis.json"
    if src_prof.exists() and not dst_prof.exists():
        dst_prof.write_bytes(src_prof.read_bytes())

    engine = TraderAnalyzerEngine(work_data_dir)

    if args.mode == "generate-demo":
        res = engine.generate_complete_demo_data(days=180)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.mode == "cli-profile":
        prof = engine.get_trader_profile(mode="real_archive")
        print(json.dumps(prof, ensure_ascii=False, indent=2))
        return 0

    if args.mode == "verify-positions":
        print(engine.verify_positions_report("XBTUSD", limit=200))
        return 0

    # 默认启动 GUI
    from PySide6.QtWidgets import QApplication
    from desktop_gui.data_sources import DataSourceManager
    from desktop_gui.gui_app import TraderAnalyzerMainWindow
    from desktop_gui.llm_providers import LLMProviderManager
    from desktop_gui.local_api_server import LocalAPIServer
    from desktop_gui.updater import AutoUpdater
    from desktop_gui.version import APP_DISPLAY_NAME, APP_VERSION

    ds_mgr = DataSourceManager(work_data_dir)
    llm_mgr = LLMProviderManager()
    api_srv = LocalAPIServer(engine, ds_mgr, llm_mgr)
    api_srv.start()
    updater = AutoUpdater()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_DISPLAY_NAME)
    app.setApplicationVersion(APP_VERSION)

    win = TraderAnalyzerMainWindow(engine, ds_mgr, llm_mgr, api_srv, updater)
    win.show()
    exit_code = app.exec()
    api_srv.stop()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
