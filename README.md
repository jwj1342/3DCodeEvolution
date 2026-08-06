# TAC-Graph: 3D Code Evolution

**融合演进历史（X）、Agent 轨迹（Y）与代码结构（Z）的统一代码表征**，让
Coding Agent 理解大型、长生命周期的代码库。

核心假设：Agent 在大仓库上失效的主因，不是上下文窗口装不下快照，而是
快照本质上是扁平的，它系统性丢弃了"代码为何演变至此、曾经如何被修改与
修复"这一时序维度。TAC-Graph 把三轴信息组织为一个可查询的异质时序图，
Agent 用一条图查询语句按需拉取跨三轴的精准上下文。

## 仓库导览

| 入口 | 内容 |
|---|---|
| [`RP.md`](RP.md) | 研究提案全文：核心假设、三个可检验命题、WP1–WP3 研究计划、评测与效度控制、论文路线 |
| [`DEMO.md`](DEMO.md) | 概念演示的设计文档：要传达什么、为何这样设计（含对 3D/图数据库方案的取舍论证） |
| [`demo/`](demo/) | 可交互演示的完整实现：玩具演化仓库生成器、图构建管线、可视化前端（见 `demo/README.md`，开箱即用） |
| [`paper/`](paper/) | 126 篇文献的批判性综述（`summary.md`）、索引（`index.csv`）与 PDF 下载脚本（`getPDF.py`） |

## 快速体验 demo

```bash
cd demo/web && python3 -m http.server 8080   # 浏览器打开 localhost:8080
```

三个 tab 对应演示叙事：① 代码库随 commit 与 agent 动作在同一时间轴上
生长（粒度错配可视化）；② 同一修 bug 任务下，快照式 Baseline 与
TAC-Graph 查询式 Agent 的双屏对比；③ demo 与研究计划的对应关系及
真实/构造边界声明。
