#!/usr/bin/env python3
"""把主图的力导向布局坐标导出为 web/data/layout.json。

前端检测到该文件后改用 preset 布局：演示当天零随机、跨机器一致
（DEMO.md 风险表"预计算布局并固定坐标"的落实）。
对个别不满意的节点，可直接手工编辑 layout.json 里的坐标。

用法：先在 web/ 起 http 服务，再
    PLAYWRIGHT_BROWSERS_PATH=/tmp/pwbrowsers /tmp/pwenv/bin/python dump_layout.py [port]
注意：导出前请先删除旧的 layout.json，否则导出的只是旧坐标本身。
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "web", "data", "layout.json")
PORT = sys.argv[1] if len(sys.argv) > 1 else "8973"


def main() -> None:
    if os.path.exists(OUT):
        print(f"警告：{OUT} 已存在，先删除它再运行本脚本，"
              "否则导出的只是旧坐标。")
        sys.exit(1)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        page.goto(f"http://localhost:{PORT}/?act=2", wait_until="networkidle")
        page.wait_for_timeout(1500)
        pos = page.evaluate(
            "Object.fromEntries(window.__cy.nodes().map("
            "n => [n.id(), {x: Math.round(n.position('x')),"
            "     y: Math.round(n.position('y'))}]))")
        browser.close()
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(pos, fh, ensure_ascii=False, indent=1)
    print(f"{len(pos)} node positions -> {OUT}")


if __name__ == "__main__":
    main()
