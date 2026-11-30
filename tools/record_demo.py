"""Capture live CLI stdout and encode terminal replay demo.gif and demo.mp4 via ffmpeg."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
VIDEO_DIR = REPO_ROOT / "docs" / "video"

COMMANDS: list[tuple[str, list[str]]] = [
    (
        "Default 50k POs: 54.12% wrongful blame ($2.95M), triggers exit code 2",
        [
            sys.executable,
            "-m",
            "otif_attribution_ledger.cli",
            "audit",
            "--policy",
            "config/default_policy.yaml",
        ],
    ),
    (
        "Zero carrier/DC disruption baseline: 0.00% wrongful blame, exit code 0",
        [
            sys.executable,
            "-m",
            "otif_attribution_ledger.cli",
            "audit",
            "--policy",
            "config/default_policy.yaml",
            "--carrier-scale",
            "0.0",
        ],
    ),
]


def _render_frame(title: str, cmd_str: str, lines: list[str], code: int | None) -> Image.Image:
    img = Image.new("RGB", (980, 500), color=(11, 19, 43))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 980, 36], fill=(28, 37, 65))
    draw.ellipse([16, 12, 28, 24], fill=(239, 68, 68))
    draw.ellipse([36, 12, 48, 24], fill=(245, 158, 11))
    draw.ellipse([56, 12, 68, 24], fill=(34, 197, 94))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 14)
        font_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 14)
    except OSError:
        font = font_b = ImageFont.load_default()

    draw.text((88, 10), f"otif-attribution-ledger | {title}", fill=(203, 213, 225), font=font_b)
    draw.text((22, 52), f"$ {cmd_str}", fill=(52, 211, 153), font=font_b)

    y = 84
    for line in lines[:20]:
        col = (226, 232, 240)
        if "MISATTRIBUTION_ALERT" in line or "wrongful" in line.lower():
            col = (248, 113, 113)
        elif "CLEAN" in line:
            col = (52, 211, 153)
        elif "Compound" in line:
            col = (251, 191, 36)
        draw.text((22, y), line[:108], fill=col, font=font)
        y += 19
    if code is not None:
        c = (52, 211, 153) if code == 0 else (248, 113, 113)
        draw.text((22, 466), f"[exit code: {code}]", fill=c, font=font_b)
    return img


def main() -> int:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    subprocess.run(
        [sys.executable, "-c", "import otif_attribution_ledger"],
        cwd=REPO_ROOT,
        env=env,
        check=True,
    )

    manifest: list[dict[str, object]] = []
    frames: list[Image.Image] = []
    for title, cmd in COMMANDS:
        t0 = time.monotonic()
        proc = subprocess.run(cmd, cwd=REPO_ROOT, env=env, capture_output=True, text=True)
        elapsed = round(time.monotonic() - t0, 3)
        disp = "python3 " + " ".join(cmd[1:])
        out_lines = proc.stdout.strip().splitlines()
        manifest.append(
            {
                "title": title,
                "command": disp,
                "exit_code": proc.returncode,
                "wall_time_sec": elapsed,
            }
        )
        frames.append(_render_frame(title, disp, [], None))
        for step in range(4, len(out_lines) + 1, 3):
            frames.append(_render_frame(title, disp, out_lines[:step], None))
        end_frame = _render_frame(title, disp, out_lines, proc.returncode)
        for _ in range(10):
            frames.append(end_frame)

    (VIDEO_DIR / "manifest.json").write_text(
        json.dumps({"segments": manifest}, indent=2), encoding="utf-8"
    )

    with tempfile.TemporaryDirectory() as tmp:
        tp = Path(tmp)
        for idx, fr in enumerate(frames):
            fr.save(tp / f"f_{idx:04d}.png")
        mp4, gif, pal = VIDEO_DIR / "demo.mp4", VIDEO_DIR / "demo.gif", tp / "pal.png"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "4", "-i", str(tp / "f_%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4),
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp4),
                "-vf", "fps=4,scale=840:-1:flags=lanczos,palettegen", str(pal),
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp4), "-i", str(pal),
                "-lavfi", "fps=4,scale=840:-1:flags=lanczos[x];[x][1:v]paletteuse", str(gif),
            ],
            check=True,
            capture_output=True,
        )

    print(f"[record_demo] Wrote demo.gif ({gif.stat().st_size // 1024} KB) and demo.mp4")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
