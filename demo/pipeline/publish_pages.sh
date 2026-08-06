#!/usr/bin/env bash
# 把 demo/web/ 发布到 gh-pages 分支（GitHub Pages 传统分支模式）。
# 在仓库根目录运行：bash demo/pipeline/publish_pages.sh
# 说明：本仓库的 Pages 配置为 legacy + gh-pages 分支（不走 Actions，
# 因为该账号的 Actions runner 一直排队拿不到）。master 上改动 demo/web/
# 后运行本脚本即可更新线上版本 https://jwj1342.github.io/3DCodeEvolution/
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
SHA=$(git subtree split --prefix demo/web HEAD | tail -1)
git push -f origin "$SHA:refs/heads/gh-pages"
echo "已推送 gh-pages（$SHA）。GitHub 构建约 1 分钟后生效。"
