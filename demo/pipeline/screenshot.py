#!/usr/bin/env python3
"""对 demo 的关键状态截图（用于 DEMO.md 与自检）。

依赖 playwright + chromium（一次性安装，见注释），通过 URL 深链参数
（?act= &t= &ct=）到达确定状态，无需模拟交互。

    python3 -m venv /tmp/pwenv
    env -u PIP_PREFIX /tmp/pwenv/bin/pip install playwright
    PLAYWRIGHT_BROWSERS_PATH=/tmp/pwbrowsers /tmp/pwenv/bin/python -m playwright install chromium

用法：先在 web/ 目录起 http 服务，再
    PLAYWRIGHT_BROWSERS_PATH=/tmp/pwbrowsers /tmp/pwenv/bin/python screenshot.py [port]
"""
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets")
PORT = sys.argv[1] if len(sys.argv) > 1 else "8973"
BASE = f"http://localhost:{PORT}"

SHOTS = [
    ("act1-baseline.png", "?act=1&ct=999", "第一幕：Baseline 失败 + 预算告警"),
    ("act2-graph-mid.png", "?act=2&t=0.55", "第二幕：ViT 里程碑附近的图"),
    ("act2-graph-full.png", "?act=2&t=1", "第二幕：完整历史"),
    ("act3-query.png", "?act=3&ct=999", "第三幕：查询通路点亮 + 双屏对比"),
    ("act4-outlook.png", "?act=4", "第四幕：论证链与边界"),
]


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900},
                                device_scale_factor=1.5)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error"
                and errors.append(m.text))
        for name, params, desc in SHOTS:
            page.goto(f"{BASE}/{params}", wait_until="networkidle")
            page.wait_for_timeout(1800)  # 等布局与过渡动画稳定
            page.screenshot(path=os.path.join(OUT, name))
            print(f"  {name}  {desc}")
        browser.close()
        if errors:
            print("\nJS ERRORS:")
            for e in errors:
                print(" ", e)
            sys.exit(1)
    print(f"done -> {OUT}/")


if __name__ == "__main__":
    main()
