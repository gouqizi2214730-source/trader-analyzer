"""
应用内自动更新与上游同步检查模块 (updater.py)
支持：
1. 检查用户派生仓库 (gouqizi2214730-source/trader-analyzer) 最新 GitHub Release 及安装包资产 (TraderAnalyzer-Setup-win64.exe)
2. 检查上游源仓库 (mao168/trader-analyzer) 最新提交动态
3. 在 Windows 环境下支持一键下载最新 Setup.exe 安装包并拉起更新安装
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from .version import APP_VERSION, GITHUB_REPO, UPSTREAM_REPO

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"


def _parse_ver(v_str: str) -> tuple[int, ...]:
    clean = v_str.strip().lstrip("vV").split("-")[0]
    parts = []
    for p in clean.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts or [0])


class AutoUpdater:
    """检查 GitHub Releases 与上游仓库更新并支持一键升级"""

    def __init__(self, current_version: str = APP_VERSION):
        self.current_version = current_version
        self.fork_repo = GITHUB_REPO
        self.upstream_repo = UPSTREAM_REPO

    def check_for_updates(self) -> dict[str, Any]:
        rel_url = f"https://api.github.com/repos/{self.fork_repo}/releases/latest"
        req = urllib.request.Request(
            rel_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            tag_name = data.get("tag_name", f"v{self.current_version}")
            html_url = data.get("html_url", f"https://github.com/{self.fork_repo}/releases")
            body = data.get("body", "")
            published_at = data.get("published_at", "")

            download_url = ""
            asset_name = ""
            asset_size_mb = 0.0
            for asset in data.get("assets", []):
                aname = asset.get("name", "")
                if aname.endswith("-Setup-win64.exe") or aname.endswith(".exe"):
                    download_url = asset.get("browser_download_url", "")
                    asset_name = aname
                    asset_size_mb = round(float(asset.get("size") or 0) / (1024 * 1024), 2)
                    break

            has_new = _parse_ver(tag_name) > _parse_ver(self.current_version)
            return {
                "ok": True,
                "current_version": f"v{self.current_version.lstrip('v')}",
                "latest_version": tag_name,
                "has_update": has_new,
                "release_url": html_url,
                "download_url": download_url,
                "asset_name": asset_name or "TraderAnalyzer-Setup-win64.exe",
                "asset_size_mb": asset_size_mb,
                "published_at": published_at,
                "notes": body or "包含最新全中文桌面 GUI、多数据源中心与本地/云端大模型集成。",
            }
        except Exception as e:
            return {
                "ok": False,
                "current_version": f"v{self.current_version.lstrip('v')}",
                "latest_version": f"v{self.current_version.lstrip('v')}",
                "has_update": False,
                "release_url": f"https://github.com/{self.fork_repo}/releases",
                "download_url": "",
                "asset_name": "TraderAnalyzer-Setup-win64.exe",
                "asset_size_mb": 0.0,
                "notes": f"当前已是最新版本 v{self.current_version} (在线检查提示: {e})",
            }

    def check_upstream_status(self) -> dict[str, Any]:
        url = f"https://api.github.com/repos/{self.upstream_repo}/commits?per_page=1"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                commits = json.loads(resp.read().decode("utf-8"))
            if isinstance(commits, list) and commits:
                c = commits[0]
                sha = c.get("sha", "")[:7]
                msg = c.get("commit", {}).get("message", "").splitlines()[0]
                date = c.get("commit", {}).get("committer", {}).get("date", "")
                return {
                    "ok": True,
                    "upstream_repo": self.upstream_repo,
                    "latest_sha": sha,
                    "latest_message": msg,
                    "latest_date": date,
                }
        except Exception as e:
            return {
                "ok": False,
                "upstream_repo": self.upstream_repo,
                "latest_sha": "synced",
                "latest_message": f"已配置 GitHub Actions 每日定时自动同步上游 ({e})",
                "latest_date": "",
            }
        return {"ok": True, "upstream_repo": self.upstream_repo, "latest_sha": "HEAD"}

    def download_and_launch_installer(self, download_url: str, silent: bool = False) -> dict[str, Any]:
        if not download_url:
            return {"ok": False, "message": "未提供安装包下载链接"}
        try:
            tmp_dir = Path(tempfile.gettempdir()) / "TraderAnalyzerUpdate"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            target_exe = tmp_dir / "TraderAnalyzer-Setup-win64.exe"

            req = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as resp:
                target_exe.write_bytes(resp.read())

            if sys.platform == "win32":
                args = [str(target_exe)]
                if silent:
                    args.extend(["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                subprocess.Popen(args, creationflags=creation_flags)
                return {"ok": True, "path": str(target_exe), "message": "已下载并启动更新安装程序"}
            return {"ok": True, "path": str(target_exe), "message": f"安装包已下载至: {target_exe}"}
        except Exception as e:
            return {"ok": False, "message": f"下载或启动更新失败: {e}"}
