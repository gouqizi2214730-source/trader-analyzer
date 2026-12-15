"""
本地后台 HTTP 与 OpenAI 兼容 API 服务端 (local_api_server.py)
默认监听 127.0.0.1:8787，在后台守护线程中运行，提供：
1. 标准技能规范接口：
   - GET  /health
   - GET  /v1/models
   - POST /v1/chat/completions
   - GET  /api/providers
   - GET  /api/datasources
2. 原项目 Next.js + FastAPI 100% 兼容接口：
   - GET  /api/trades (支持 ?type=stats | equity | funding | sessions | chart=true | sessionId=...)
   - GET  /api/ohlcv (支持 ?symbol=BTCUSD&timeframe=1d)
   - GET  /api/profile
   - POST /api/test/connection & /api/backend/test
   - POST /api/predict/action & /api/backend/predict
   - POST /api/analyze/profile & /api/backend/profile
"""
from __future__ import annotations

import json
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .data_sources import DataSourceManager
from .llm_providers import LLMProviderManager
from .trader_engine import TraderAnalyzerEngine
from .version import APP_DISPLAY_NAME, APP_NAME, APP_VERSION, DEFAULT_API_HOST, DEFAULT_API_PORT


class LocalAPIServer:
    """后台非阻塞 HTTP API 服务，兼具 OpenAI 兼容网关与原项目 FastAPI 后端全部端点"""

    def __init__(
        self,
        engine: TraderAnalyzerEngine,
        ds_manager: DataSourceManager,
        llm_manager: LLMProviderManager,
        host: str = DEFAULT_API_HOST,
        port: int = DEFAULT_API_PORT,
    ):
        self.engine = engine
        self.ds_manager = ds_manager
        self.llm_manager = llm_manager
        self.host = host
        self.port = self._find_available_port(host, port)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @staticmethod
    def _find_available_port(host: str, preferred_port: int) -> int:
        for p in range(preferred_port, preferred_port + 20):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind((host, p))
                    return p
                except OSError:
                    continue
        return preferred_port

    def start(self) -> int:
        if self._httpd is not None:
            return self.port

        outer = self

        class RequestHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                # 静默处理 HTTP 访问日志，防止控制台闪烁
                pass

            def _send_json(self, payload: Any, status: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self) -> None:
                self._send_json({"ok": True}, 200)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                path = parsed.path.rstrip("/") or "/"
                qs = urllib.parse.parse_qs(parsed.query)

                if path in ("/", "/health"):
                    self._send_json({
                        "status": "ok",
                        "app": APP_NAME,
                        "display_name": APP_DISPLAY_NAME,
                        "version": APP_VERSION,
                        "port": outer.port,
                        "active_llm": outer.llm_manager.get_active_provider()["id"],
                    })
                    return

                if path == "/v1/models":
                    models = []
                    for p in outer.llm_manager.list_providers():
                        for m in p.get("models", []):
                            models.append({
                                "id": f"{p['id']}:{m}",
                                "object": "model",
                                "owned_by": p["id"],
                            })
                    self._send_json({"object": "list", "data": models})
                    return

                if path == "/api/providers":
                    self._send_json({
                        "active_provider_id": outer.llm_manager.active_provider_id,
                        "providers": outer.llm_manager.list_providers(),
                    })
                    return

                if path == "/api/datasources":
                    self._send_json({"datasources": outer.ds_manager.list_sources()})
                    return

                if path == "/api/profile":
                    mode = qs.get("mode", ["real_archive"])[0]
                    self._send_json(outer.engine.get_trader_profile(mode=mode))
                    return

                if path == "/api/ohlcv":
                    symbol = qs.get("symbol", ["BTCUSD"])[0]
                    timeframe = qs.get("timeframe", ["1d"])[0]
                    res = outer.engine.get_ohlcv_and_markers(symbol, timeframe)
                    self._send_json({
                        "candles": res["candles"],
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "count": len(res["candles"]),
                    })
                    return

                if path == "/api/trades":
                    t_type = qs.get("type", [""])[0]
                    symbol = qs.get("symbol", ["BTCUSD"])[0]
                    timeframe = qs.get("timeframe", ["1d"])[0]
                    page = int(qs.get("page", ["1"])[0])
                    limit = int(qs.get("limit", ["50"])[0])
                    session_id = qs.get("sessionId", [""])[0]
                    chart_flag = qs.get("chart", [""])[0]

                    if chart_flag == "true":
                        res = outer.engine.get_ohlcv_and_markers(symbol, timeframe)
                        self._send_json({"candles": res["candles"], "markers": res["markers"]})
                        return
                    if t_type == "stats":
                        self._send_json({
                            "stats": outer.engine.calculate_trading_stats(),
                            "account": outer.engine.load_account_summary(),
                        })
                        return
                    if t_type == "equity":
                        self._send_json(outer.engine.get_equity_curve())
                        return
                    if t_type == "funding":
                        self._send_json({"fundingHistory": outer.engine.get_funding_history()})
                        return
                    if t_type == "sessions":
                        sessions = outer.engine.get_position_sessions(symbol)
                        start = (page - 1) * limit
                        self._send_json({
                            "sessions": sessions[start : start + limit],
                            "total": len(sessions),
                            "page": page,
                            "limit": limit,
                        })
                        return
                    if session_id:
                        sessions = outer.engine.get_position_sessions()
                        found = next((s for s in sessions if s["id"] == session_id), None)
                        if found:
                            self._send_json({"session": found})
                        else:
                            self._send_json({"error": "Session not found"}, 404)
                        return

                    all_trades = outer.engine.load_trades()
                    start = (page - 1) * limit
                    self._send_json({
                        "trades": all_trades[start : start + limit],
                        "total": len(all_trades),
                        "page": page,
                        "limit": limit,
                    })
                    return

                self._send_json({"error": f"Not found: {path}"}, 404)

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                path = parsed.path.rstrip("/") or "/"
                length = int(self.headers.get("Content-Length") or 0)
                raw_body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
                try:
                    body = json.loads(raw_body) if raw_body else {}
                except Exception:
                    body = {}

                if path == "/v1/chat/completions":
                    messages = body.get("messages", [{"role": "user", "content": "请分析当前交易员画像与策略"}])
                    provider_id = body.get("provider_id")
                    model = body.get("model")
                    res = outer.llm_manager.chat_completion(messages, provider_id=provider_id, model=model)
                    self._send_json({
                        "id": "chatcmpl-trader-analyzer",
                        "object": "chat.completion",
                        "model": res["model"],
                        "provider": res["provider"],
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": res["content"]},
                                "finish_reason": "stop",
                            }
                        ],
                    })
                    return

                if path in ("/api/test/connection", "/api/backend/test"):
                    exchange = body.get("exchange", "bitmex")
                    api_key = body.get("api_key", "")
                    api_secret = body.get("api_secret", "")
                    res = outer.engine.verify_exchange_api(exchange, api_key, api_secret)
                    self._send_json(res, 200 if res.get("ok") else 400)
                    return

                if path in ("/api/predict/action", "/api/backend/predict"):
                    symbol = body.get("symbol", "BTCUSD").replace("/", "")
                    cur_px = body.get("current_price")
                    res = outer.engine.predict_next_action(symbol=symbol, current_price=cur_px)
                    self._send_json(res)
                    return

                if path in ("/api/analyze/profile", "/api/backend/profile"):
                    mode = body.get("mode", "real_archive")
                    self._send_json(outer.engine.get_trader_profile(mode=mode))
                    return

                self._send_json({"error": f"Unsupported POST endpoint: {path}"}, 404)

        self._httpd = ThreadingHTTPServer((self.host, self.port), RequestHandler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="TraderAnalyzerLocalAPI", daemon=True)
        self._thread.start()
        return self.port

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
