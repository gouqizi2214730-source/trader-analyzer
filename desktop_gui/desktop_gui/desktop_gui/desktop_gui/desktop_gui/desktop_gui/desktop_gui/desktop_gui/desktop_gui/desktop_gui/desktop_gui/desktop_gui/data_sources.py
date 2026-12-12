"""
多数据源 API 配置中心 (data_sources.py)
支持：
1. BitMEX 实盘只读 API (XBTUSD/ETHUSD 成交、订单、钱包流水与 K 线导出)
2. BitMEX 模拟盘 Testnet API
3. Binance 币安合约 API (U本位/币本位合约历史交易导出)
4. Hyperliquid 链上永续合约聪明钱追踪 API (支持任意 0x 交易员地址免密钥复盘)
5. OKX 欧易衍生品 API
6. Bybit 衍生品 API
7. CoinGecko 宏观加密行情 API
8. 本地 CSV 历史数据仓库映射
支持可视化配置、.env.local 双向同步及一键连通性测试
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

DEFAULT_DATASOURCES: list[dict[str, Any]] = [
    {
        "id": "bitmex",
        "name": "BitMEX 衍生品交易所 (核心数据源)",
        "category": "合约交易所",
        "base_url": "https://www.bitmex.com/api/v1",
        "env_key": "BITMEX_API_KEY",
        "env_secret": "BITMEX_API_SECRET",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "XBTUSD",
        "enabled": True,
        "requires_key": False,
        "description": "原项目核心交易所，支持公共 K 线免密钥下载及只读 API 导出成交(Executions)、委托(Orders)与钱包(Wallet)流水",
    },
    {
        "id": "bitmex_testnet",
        "name": "BitMEX Testnet 模拟交易网",
        "category": "模拟盘数据源",
        "base_url": "https://testnet.bitmex.com/api/v1",
        "env_key": "BITMEX_TESTNET_API_KEY",
        "env_secret": "BITMEX_TESTNET_API_SECRET",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "XBTUSD",
        "enabled": True,
        "requires_key": False,
        "description": "BitMEX 官方模拟盘接口，适合零成本练习交易员扮演法与实盘复盘",
    },
    {
        "id": "hyperliquid",
        "name": "Hyperliquid 链上聪明钱追踪 (免密钥)",
        "category": "链上衍生品",
        "base_url": "https://api.hyperliquid.xyz/info",
        "env_key": "HYPERLIQUID_TRADER_ADDRESS",
        "env_secret": "",
        "api_key": "0x0000000000000000000000000000000000000000",
        "api_secret": "",
        "symbol_default": "BTC-USD",
        "enabled": True,
        "requires_key": False,
        "description": "输入任意 Hyperliquid 顶级交易员 0x 钱包地址，直接免密钥拉取其链上永续合约开平仓记录进行扮演学习",
    },
    {
        "id": "binance",
        "name": "Binance 币安合约 (USDⓈ-M / COIN-M)",
        "category": "合约交易所",
        "base_url": "https://fapi.binance.com",
        "env_key": "BINANCE_API_KEY",
        "env_secret": "BINANCE_API_SECRET",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "BTCUSDT",
        "enabled": True,
        "requires_key": False,
        "description": "支持币安公共 K 线免密钥获取及只读 API 账户历史交易与资金费率同步",
    },
    {
        "id": "okx",
        "name": "OKX 欧易永续/交割合约",
        "category": "合约交易所",
        "base_url": "https://www.okx.com",
        "env_key": "OKX_API_KEY",
        "env_secret": "OKX_API_SECRET",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "BTC-USDT-SWAP",
        "enabled": True,
        "requires_key": False,
        "description": "支持欧易 V5 公共行情及只读 API 历史成交账单导入",
    },
    {
        "id": "bybit",
        "name": "Bybit 统一交易账户 API",
        "category": "合约交易所",
        "base_url": "https://api.bybit.com",
        "env_key": "BYBIT_API_KEY",
        "env_secret": "BYBIT_API_SECRET",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "BTCUSDT",
        "enabled": True,
        "requires_key": False,
        "description": "支持 Bybit V5 反向与线性永续合约历史成交及 K 线同步",
    },
    {
        "id": "coingecko",
        "name": "CoinGecko 全球加密宏观行情",
        "category": "宏观行情",
        "base_url": "https://api.coingecko.com/api/v3",
        "env_key": "COINGECKO_API_KEY",
        "env_secret": "",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "bitcoin",
        "enabled": True,
        "requires_key": False,
        "description": "提供宏观市值、波动率与多币种参考基准行情",
    },
    {
        "id": "local_csv",
        "name": "本地 CSV / JSON 历史交易数据仓库",
        "category": "本地归档",
        "base_url": "file://local_workspace",
        "env_key": "LOCAL_DATA_DIR",
        "env_secret": "",
        "api_key": "",
        "api_secret": "",
        "symbol_default": "XBTUSD",
        "enabled": True,
        "requires_key": False,
        "description": "管理本地 bitmex_executions.csv、bitmex_orders.csv、bitmex_wallet_history.csv、trader_profile_analysis.json 及 data/ohlcv/",
    },
]


class DataSourceManager:
    """管理所有外部交易所与本地数据源配置、.env.local 持久化及连通性测试"""

    def __init__(self, workspace_dir: str | Path | None = None):
        if workspace_dir is None:
            self.workspace_dir = Path(__file__).resolve().parent.parent
        else:
            self.workspace_dir = Path(workspace_dir)

        self.user_cfg_dir = Path.home() / ".trader_analyzer"
        self.user_cfg_dir.mkdir(parents=True, exist_ok=True)
        self.config_file = self.user_cfg_dir / "datasources.json"
        self.env_file = self.workspace_dir / ".env.local"
        self.sources: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        self.sources = {item["id"]: dict(item) for item in DEFAULT_DATASOURCES}
        self.sources["local_csv"]["api_key"] = str(self.workspace_dir)

        if self.config_file.exists():
            try:
                saved = json.loads(self.config_file.read_text(encoding="utf-8"))
                for sid, sdata in saved.items():
                    if sid in self.sources and isinstance(sdata, dict):
                        self.sources[sid].update(sdata)
            except Exception:
                pass

        # 读取 .env.local 环境变量覆盖
        if self.env_file.exists():
            try:
                for line in self.env_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    for src in self.sources.values():
                        if src.get("env_key") == k and v:
                            src["api_key"] = v
                        elif src.get("env_secret") == k and v:
                            src["api_secret"] = v
            except Exception:
                pass

    def save(self) -> None:
        try:
            self.config_file.write_text(
                json.dumps(self.sources, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass
        self._sync_env_local()

    def _sync_env_local(self) -> None:
        lines = [
            "# Trader Role-Play Analyzer (.env.local) - 自动同步生成",
            "BACKEND_URL=http://127.0.0.1:8787",
        ]
        for src in self.sources.values():
            ek = src.get("env_key")
            es = src.get("env_secret")
            if ek and src.get("api_key"):
                lines.append(f"{ek}={src['api_key']}")
            if es and src.get("api_secret"):
                lines.append(f"{es}={src['api_secret']}")
        try:
            self.env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception:
            try:
                fallback_env = self.user_cfg_dir / ".env.local"
                fallback_env.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except Exception:
                pass

    def list_sources(self) -> list[dict[str, Any]]:
        return list(self.sources.values())

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        return self.sources.get(source_id)

    def update_source(
        self,
        source_id: str,
        api_key: str | None = None,
        api_secret: str | None = None,
        base_url: str | None = None,
        symbol_default: str | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        if source_id not in self.sources:
            raise KeyError(f"未知数据源: {source_id}")
        src = self.sources[source_id]
        if api_key is not None:
            src["api_key"] = api_key.strip()
        if api_secret is not None:
            src["api_secret"] = api_secret.strip()
        if base_url is not None and base_url.strip():
            src["base_url"] = base_url.strip()
        if symbol_default is not None and symbol_default.strip():
            src["symbol_default"] = symbol_default.strip()
        if enabled is not None:
            src["enabled"] = bool(enabled)
        self.save()
        return src

    def test_connectivity(self, source_id: str) -> dict[str, Any]:
        src = self.sources.get(source_id)
        if not src:
            return {"ok": False, "source_id": source_id, "message": "未找到该数据源"}

        t0 = time.time()
        if source_id == "local_csv":
            target_dir = Path(src.get("api_key") or self.workspace_dir)
            files_found = [
                f for f in [
                    "bitmex_executions.csv",
                    "bitmex_orders.csv",
                    "bitmex_wallet_history.csv",
                    "bitmex_account_summary.json",
                    "trader_profile_analysis.json",
                ]
                if (target_dir / f).exists()
            ]
            ohlcv_cnt = len(list((target_dir / "data" / "ohlcv").glob("*.csv"))) if (target_dir / "data" / "ohlcv").exists() else 0
            return {
                "ok": len(files_found) >= 3,
                "source_id": source_id,
                "latency_ms": int((time.time() - t0) * 1000),
                "message": f"本地数据仓库就绪: 核心文件 {len(files_found)}/5 个，OHLCV K线文件 {ohlcv_cnt} 个 ({target_dir})",
            }

        probe_map = {
            "bitmex": f"{src['base_url'].rstrip('/')}/instrument?symbol=XBTUSD&count=1",
            "bitmex_testnet": f"{src['base_url'].rstrip('/')}/instrument?symbol=XBTUSD&count=1",
            "binance": f"{src['base_url'].rstrip('/')}/fapi/v1/ticker/price?symbol=BTCUSDT",
            "okx": f"{src['base_url'].rstrip('/')}/api/v5/market/ticker?instId=BTC-USDT-SWAP",
            "bybit": f"{src['base_url'].rstrip('/')}/v5/market/tickers?category=linear&symbol=BTCUSDT",
            "coingecko": f"{src['base_url'].rstrip('/')}/ping",
            "hyperliquid": src["base_url"],
        }
        url = probe_map.get(source_id, src["base_url"])
        try:
            if source_id == "hyperliquid":
                body = json.dumps({"type": "allMids"}).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=body,
                    headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
                    method="POST",
                )
            else:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                )
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = resp.read().decode("utf-8", errors="replace")[:160]
            ms = int((time.time() - t0) * 1000)
            return {
                "ok": True,
                "source_id": source_id,
                "latency_ms": ms,
                "message": f"✅ {src['name']} 连通正常 ({ms} ms) | 响应摘要: {payload[:90]}",
            }
        except Exception as e:
            ms = int((time.time() - t0) * 1000)
            return {
                "ok": False,
                "source_id": source_id,
                "latency_ms": ms,
                "message": f"⚠️ {src['name']} 在线请求受限 ({e})，可随时使用本地 CSV 离线分析模式",
            }
