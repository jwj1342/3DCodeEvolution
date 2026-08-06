# TAC-Graph 概念演示

设计文档见仓库根目录 `DEMO.md`；演示时的叙事与操作备忘见 `script.md`。

## 快速开始

生成好的数据（`web/data/*.json`）已随仓库提交，**直接起服务即可查看**：

```bash
cd web && python3 -m http.server 8080
# 浏览器打开 http://localhost:8080
# （在集群上演示：ssh -L 8080:localhost:8080 <node> 做端口转发）
```

如需从头重建数据（改了剧本之后），只需 Python 3 与 git，无第三方依赖，
无需 API key（登录节点可安全运行）：

```bash
python3 corpus/build_corpus.py   # 重放剧本 -> toy-repo/（22 个 commit）+ 轨迹
python3 pipeline/build_graph.py  # 构建 web/data/{graph,replay}.json
```

## 目录结构

```
corpus/
  story.py            演化剧本：22 个 commit 的完整文件内容 + 第三幕任务轨迹
  build_corpus.py     重放剧本 -> toy-repo/（真实 git 历史）+ trajectories/*.json
  toy-repo/           [生成物，不入库] 猫狗分类玩具项目，代码全部可编译
  trajectories/       [生成物，已入库] 每 commit 的开发轨迹 + 任务轨迹
pipeline/
  build_graph.py      git log + AST import 解析 + 轨迹 -> web/data/{graph,replay}.json
web/
  index.html          三个 tab：全景演化 / 任务对比 / 展望与边界
  app.js              时间轴播放器、双屏回放、查询面板（纯前端，无后端）
  data/queries.json   [手工编写] Wizard-of-Oz 预置查询与结构化返回
  data/graph.json     [生成物，已入库] 节点/边/统一时间线
  data/replay.json    [生成物，已入库] baseline vs TAC-Graph 任务轨迹
  vendor/             本地化的 Cytoscape.js（离线可用）
script.md             四幕演示脚本与操作备忘
```

## 修改演示内容

- 改演化故事 / 任务轨迹：编辑 `corpus/story.py`，重跑上面两步。
- 改查询返回内容：直接编辑 `web/data/queries.json`（commit 用 1-based 序号引用，前端自动解析为 sha）。
- 换成真实 agent 录制的轨迹：把事件流按 `trajectories/session_XX.json` 的
  schema（`ts / action / target / detail`）落盘即可，管线无需改动。

## 边界声明

git 历史、结构边、演进边是管线真实构建的；每 commit 的开发轨迹按固定规则
合成；查询 DSL 的解析与返回是预置的（Wizard-of-Oz）。真实查询引擎是 RP 中
WP3 的工作，本 demo 只负责沟通构想（DEMO.md §2.2）。
