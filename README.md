# 交易员扮演法智能分析平台 (Trader Role-Play Analyzer) v2.1.0 — Windows 本地专业安装版

![Version](https://img.shields.io/badge/Version-2.1.0-0284C7)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-10B981)
![GUI](https://img.shields.io/badge/GUI-PySide6%20Fluent%20Dark%20HiDPI-38BDF8)
![LLM](https://img.shields.io/badge/LLM-Ollama%20%7C%20vLLM%20%7C%20DeepSeek%20%7C%20Qwen-A855F7)

通过扮演优秀交易员来学习实战交易策略的智能分析平台 —— 已深化升级为**纯原生全中文 Windows 桌面客户端 (`TraderAnalyzer-Setup-win64.exe`)**，100% 完整保留原项目全部核心算法与五大工具脚本，并新增**多数据源 API 配置中心**、**本地免密钥 (Ollama / LM Studio / vLLM) 与主流云端大模型智能导师**、**本地 HTTP/OpenAI 兼容 API 网关 (`127.0.0.1:8787`)** 以及**自动同步上游与在线热更新**能力。

---

## 📦 一键下载与安装 (Windows 10 / 11 64位)

前往本项目 **[GitHub Releases 页面](https://github.com/gouqizi2214730-source/trader-analyzer/releases/latest)** 下载最新标准安装包：

- **安装包文件名**：`TraderAnalyzer-Setup-win64.exe`
- **安装特性**：
  - 标准 Windows 安装向导（支持自定义安装目录、自动创建桌面快捷方式与开始菜单入口、控制面板标准卸载程序）
  - 基于 PyInstaller `--onedir` 目录式打包，秒级启动、无单文件解压延迟、无后台黑窗闪烁
  - 内置开箱即用的 **43,021 笔真实 BitMEX 交易员历史画像档案 (`+89.60 BTC` 累计净盈利)** 与完整多周期演示数据集，安装后无需任何前置配置即可直接进入扮演学习与 K 线复盘

---

## 🌟 九大核心功能模块 (100% 原项目特性覆盖 + 桌面深化升级)

### 1. 📊 数据概览与多周期 K 线主图
- **账户资产与实时持仓横幅**：直观展示账户保证金余额、可用保证金、未实现盈亏，以及当前持仓方向 (`LONG/SHORT`)、数量、开仓均价与强平参考价。
- **8 维核心绩效卡片**：累计已实现盈亏、净资金费率（收取/支付明细）、交易胜率、盈亏比 (Profit Factor)、聚合交易总笔数、日均交易频次、委托成交率、限价单占比与撤单率。
- **原生高性能交互图表**：
  - **账户权益曲线 (Equity Curve)**：展示 BTC 钱包余额演变、初始余额、峰值余额与最大回撤率。
  - **月度盈亏柱状图 (Monthly PnL)**：按月统计已实现盈亏与资金费率贡献。
  - **多周期 K 线主图 (`1m` / `5m` / `15m` / `30m` / `1h` / `4h` / `1d` / `1w`)**：内置 MA20 均线、成交量副图、十字准星浮层，并在 K 线上精准标注每一笔 **买入 (`▲ 翡翠绿`)** 与 **卖出 (`▼ 玫瑰红`)** 执行点位。

### 2. 🎮 扮演学习训练舱 (Role-Play Learning)
- 支持 **真实历史仓位实战** 与 **精选演示教程 (`DEMO_SESSIONS`)** 一键切换。
- **盲测市场情境**：仅展示截至决策时间点之前的 K 线走势切片、当前价格与当前持仓状态（空仓状态 / 持有多头 / 持有空头），严防未来函数剧透。
- **交易员思路提示 & 实时评分**：可随时展开交易员思路提示，点击 `🟢 买入/做多`、`🔴 卖出/做空` 或 `🟡 观望/持有` 后即时揭晓交易员真实操作并累计判断准确率，支持 `0.5x ~ 3x` 自动播放。
- **🤖 AI 导师深度点评**：一键调用本地或云端大模型，深度拆解交易员在该 K 线位置的挂单意图、分批加减仓比例与止盈逻辑。

### 3. 🧠 AI 操作预测中心 (AI Action Prediction)
- 基于交易员历史仓位特征（RSI-14、24 小时价格变化率、均线偏离度）进行相似历史行情聚类检索。
- 输出预测下一步操作（买入 / 卖出 / 观望）、预测置信度、5 项结构化预测理由、历史模式分布统计以及 Top 相似历史情况对照表，并支持调用大模型生成量化挂单执行计划。

### 4. 👤 交易员五维画像分析 (Trader Profile)
- 支持切换 **真实 BitMEX 43,021 笔历史订单画像档案 (`trader_profile_analysis.json`)** 与 **当前本地 CSV 实时重算画像 (`analyze_trader_profile.py`)**。
- 全景展示风险偏好（激进型/稳健型/保守型）、交易频率（低频波段/日内高频）、限价单纪律评分、持仓耐心评分、夏普比率、最大回撤、**24 小时 UTC 交易活跃度分布图**、核心优势、待改进点、适合学习人群及 **AI 机构级画像诊断报告**。

### 5. 📈 仓位历史与生命周期时间线 (Position Sessions & Timeline)
- 100% 复刻 `lib/position_calculator.ts` 仓位生命周期重建算法：精准支持 **反向合约 (`XBTUSD`)** 与 **线性合约 (`ETHUSD`)** 盈亏核算，并自动识别与拆分 **多空直接反手 (`Position Flip`)**。
- 点击任意一笔仓位会话，即可联动展示该笔仓位专属的 **聚焦 K 线切片** 与 **逐笔加减仓时间线 (`变动前持仓 -> 变动后持仓`)**。

### 6. 📋 交易记录与原项目五大工具脚本
- 四大明细数据表：**聚合交易记录 (Trades)**、**原始成交执行 (Executions)**、**历史委托订单 (Orders)**、**钱包与资金费率流水 (Wallet & Funding)**。
- 原项目 5 大 CLI/Node 脚本全部内置为一键图形化工具：
  1. `generate_demo_data`：一键生成/重置完整演示数据
  2. `verify_positions`：运行逐笔仓位追踪与多空反手闭合校验报告
  3. `download_ohlcv`：从 BitMEX 公共 REST 接口下载多周期 K 线
  4. `analyze_trader_profile`：重新计算交易员画像并导出 JSON
  5. `verify_exchange`：校验交易所只读 API 连通性与 `api-expires=300s` 时间同步

### 7. 🔌 多数据源 API 配置中心
- 可视化配置并自动同步 `.env.local`：支持 **BitMEX 实盘**、**BitMEX Testnet 模拟盘**、**Hyperliquid 链上聪明钱追踪 (`0x` 钱包地址免密钥拉取)**、**Binance 币安合约**、**OKX 欧易**、**Bybit**、**CoinGecko** 与 **本地 CSV 仓库**，提供单源与批量连通性巡检。

### 8. 🤖 本地/云端大模型与本地兼容 API 服务 (`127.0.0.1:8787`)
- **本地免密钥推理**：支持 **Ollama** (`127.0.0.1:11434/v1`)、**LM Studio** (`127.0.0.1:1234/v1`)、**vLLM / LocalAI** (`127.0.0.1:8000/v1`)。
- **主流云端大模型**：支持 **DeepSeek**、**通义千问 (DashScope)**、**硅基流动 (SiliconFlow)**、**智谱清言 (GLM)**、**月之暗面 (Moonshot/Kimi)**、**OpenAI**、**Anthropic Claude**、**Google Gemini** 与 **OpenRouter**。
- **内置本地兼容服务端**：启动后自动在后台监听 `http://127.0.0.1:8787`，同时暴露 OpenAI 兼容接口 (`/health`, `/v1/models`, `/v1/chat/completions`) 与原项目后端全部接口 (`/api/trades`, `/api/ohlcv`, `/api/profile`, `/api/predict/action`, `/api/test/connection`)。

### 9. 🔄 自动更新与上游同步
- 支持在应用内一键检查 GitHub Releases 最新 `TraderAnalyzer-Setup-win64.exe` 安装包并在线升级，同时通过 GitHub Actions 每日定时自动同步上游 [`mao168/trader-analyzer`](https://github.com/mao168/trader-analyzer) 更新。

---

## 🛠️ 本地开发与打包指南

```bash
# 1. 安装桌面端依赖
pip install -r requirements-desktop.txt

# 2. 启动纯原生中文桌面客户端
python launcher.py

# 3. 运行 8 阶段全链路自动化自检 (CI 验证使用)
python launcher.py --mode self-test
```

## 许可证

MIT License
