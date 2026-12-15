"""
生成 256px 多尺寸 Windows 应用图标 (.ico 与 .png)
"""
import os
import struct
import zlib
from pathlib import Path


def _create_rgba_image(size: int) -> bytes:
    """使用纯 Python 渲染金融 K 线 + AI 智脑徽章高清 RGBA 位图，零外部依赖"""
    pixels = bytearray(size * size * 4)
    cx = size / 2.0
    cy = size / 2.0
    radius = size * 0.46
    corner = size * 0.22

    for y in range(size):
        for x in range(size):
            idx = (y * size + x) * 4
            # 圆角矩形边界判定
            dx = max(abs(x - cx) - (radius - corner), 0.0)
            dy = max(abs(y - cy) - (radius - corner), 0.0)
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > corner:
                continue

            # 抗锯齿边缘
            alpha = 255
            if dist > corner - 1.2:
                alpha = int(max(0.0, min(1.0, corner - dist + 0.2)) * 255)

            # 深空蓝渐变背景 (#0B1120 -> #1E293B)
            nx = x / float(size)
            ny = y / float(size)
            r = int(11 + 18 * nx + 10 * (1 - ny))
            g = int(17 + 26 * ny + 12 * nx)
            b = int(32 + 45 * (nx + ny) * 0.5)

            # 顶部微光边框
            if abs(dist - (corner - 1.5)) < 1.3:
                r = min(255, r + 35)
                g = min(255, g + 65)
                b = min(255, b + 95)

            # 绘制 3 根 K 线柱 (左红、中绿、右大阳线)
            candles = [
                # (center_x, body_top, body_bot, wick_top, wick_bot, color_rgb)
                (0.27, 0.48, 0.68, 0.38, 0.76, (244, 63, 94)),    # 玫瑰红阴线
                (0.50, 0.36, 0.60, 0.26, 0.70, (16, 185, 129)),   # 翡翠绿阳线
                (0.73, 0.22, 0.54, 0.14, 0.64, (56, 189, 248)),   # 天际青主升阳线
            ]
            body_half_w = 0.068
            wick_half_w = 0.016

            for ccx, b_top, b_bot, w_top, w_bot, col in candles:
                if abs(nx - ccx) <= body_half_w and b_top <= ny <= b_bot:
                    r, g, b = col
                    # 柱体高光
                    if nx < ccx:
                        r = min(255, r + 22)
                        g = min(255, g + 22)
                        b = min(255, b + 22)
                elif abs(nx - ccx) <= wick_half_w and w_top <= ny <= w_bot:
                    r, g, b = col

            # 绘制底部金色权益上升曲线
            curve_y = 0.80 - 0.18 * (nx ** 1.35) - 0.04 * (nx * (1 - nx) * 4)
            if abs(ny - curve_y) < 0.024 and 0.16 <= nx <= 0.86:
                r, g, b = (250, 204, 21)

            pixels[idx] = r
            pixels[idx + 1] = g
            pixels[idx + 2] = b
            pixels[idx + 3] = alpha

    return bytes(pixels)


def _encode_png(width: int, height: int, rgba: bytes) -> bytes:
    """将 RGBA 字节流编码为标准 PNG"""
    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        raw_rows.extend(rgba[y * stride : (y + 1) * stride])

    def make_chunk(chunk_type: bytes, data: bytes) -> bytes:
        chunk = struct.pack(">I", len(data)) + chunk_type + data
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return chunk + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + make_chunk(b"IHDR", ihdr)
        + make_chunk(b"IDAT", idat)
        + make_chunk(b"IEND", b"")
    )


def ensure_app_icons(base_dir: str | Path | None = None) -> tuple[str, str]:
    """生成多尺寸 .ico (16/24/32/48/64/128/256) 与 256px .png 图标"""
    if base_dir is None:
        base_dir = Path(__file__).resolve().parent.parent
    else:
        base_dir = Path(base_dir)

    assets_dir = base_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    ico_path = assets_dir / "app_icon.ico"
    png_path = assets_dir / "app_icon.png"

    if ico_path.exists() and png_path.exists() and ico_path.stat().st_size > 1024:
        return str(ico_path), str(png_path)

    sizes = [16, 24, 32, 48, 64, 128, 256]
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        rgba = _create_rgba_image(sz)
        png_data = _encode_png(sz, sz, rgba)
        png_blobs.append((sz, png_data))
        if sz == 256:
            png_path.write_bytes(png_data)

    # 封装多尺寸 ICO 文件头
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    directory = bytearray()
    payload = bytearray()

    for sz, blob in png_blobs:
        w_byte = 0 if sz >= 256 else sz
        h_byte = 0 if sz >= 256 else sz
        directory.extend(
            struct.pack(
                "<BBBBHHII",
                w_byte,
                h_byte,
                0,
                0,
                1,
                32,
                len(blob),
                offset,
            )
        )
        payload.extend(blob)
        offset += len(blob)

    ico_path.write_bytes(header + bytes(directory) + bytes(payload))
    return str(ico_path), str(png_path)


if __name__ == "__main__":
    ico, png = ensure_app_icons()
    print(f"Generated icons:\n  ICO: {ico}\n  PNG: {png}")
