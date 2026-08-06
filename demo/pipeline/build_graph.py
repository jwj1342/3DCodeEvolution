#!/usr/bin/env python3
"""从 toy-repo 的 git 历史 + AST 解析 + 轨迹 JSON 构建 TAC-Graph 数据。

输出（供 web/ 前端直接加载）：
  web/data/graph.json    节点（文件/commit）、边（结构/演进）、统一时间线
  web/data/replay.json   第三幕 baseline vs TAC-Graph 任务轨迹

三类边与 RP §4.1 对应：
  structure  文件间 import 关系（Z 轴，准静态，带 born/died 时间戳）
  evolution  commit -> 文件 的修改关系（X 轴，天级）
  trajectory 事件不建持久节点，进入 timeline 由播放器点亮（Y 轴，秒级）

仅用标准库 + git 命令，登录节点可安全运行。
用法：python3 build_graph.py
"""
from __future__ import annotations

import ast
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.join(ROOT, "corpus", "toy-repo")
TRAJ = os.path.join(ROOT, "corpus", "trajectories")
OUT = os.path.join(ROOT, "web", "data")


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=REPO,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{out.stderr}")
    return out.stdout


def list_commits() -> list[dict]:
    """按时间正序返回 [{sha, ts, msg, changes: [(status, path)]}]。"""
    raw = git("log", "--reverse", "--format=@@%h|%at|%s", "--name-status")
    commits: list[dict] = []
    for line in raw.splitlines():
        if line.startswith("@@"):
            sha, at, msg = line[2:].split("|", 2)
            commits.append({"sha": sha, "ts": int(at), "msg": msg,
                            "changes": []})
        elif line.strip() and commits:
            status, path = line.split("\t", 1)
            commits[-1]["changes"].append((status[0], path))
    return commits


def local_imports(source: str, local_modules: set[str]) -> set[str]:
    """解析一份 Python 源码，返回其引用的本仓库模块名集合。"""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found & local_modules


def build() -> None:
    commits = list_commits()
    files: dict[str, dict] = {}      # path -> node data
    struct: dict[tuple, dict] = {}   # (src,dst) -> edge data
    evo_edges: list[dict] = []
    timeline: list[dict] = []

    live: set[str] = set()
    for c in commits:
        for status, path in c["changes"]:
            if status == "D":
                live.discard(path)
                if path in files:
                    files[path]["died"] = c["ts"]
            else:
                live.add(path)
                node = files.setdefault(path, {
                    "born": c["ts"], "died": None, "mods": 0, "loc": 0})
                node["mods"] += 1
                node["last_mod"] = c["ts"]
            evo_edges.append({
                "id": f"evo:{c['sha']}:{path}",
                "source": f"commit:{c['sha']}", "target": f"file:{path}",
                "type": "evolution", "change": status, "ts": c["ts"]})

        # 该 commit 时刻的结构边（只解析 .py，import 指向仓库内模块）
        local_mods = {os.path.splitext(p)[0] for p in live
                      if p.endswith(".py")}
        current: set[tuple] = set()
        for path in sorted(live):
            if not path.endswith(".py"):
                continue
            src = git("show", f"{c['sha']}:{path}")
            for mod in local_imports(src, local_mods - {os.path.splitext(path)[0]}):
                current.add((path, f"{mod}.py"))
        for key in current:
            if key not in struct:
                struct[key] = {"born": c["ts"], "died": None}
            elif struct[key]["died"] is not None:
                struct[key] = {"born": c["ts"], "died": None}  # 复活
        for key, e in struct.items():
            if e["died"] is None and key not in current:
                e["died"] = c["ts"]

        timeline.append({"ts": c["ts"], "kind": "commit",
                         "sha": c["sha"], "msg": c["msg"]})

    # 文件最终 LOC（用于节点大小）
    for path, node in files.items():
        if node["died"] is None:
            try:
                node["loc"] = len(git("show", f"HEAD:{path}").splitlines())
            except RuntimeError:
                pass

    # 轨迹事件进入统一时间线
    with open(os.path.join(TRAJ, "index.json"), encoding="utf-8") as fh:
        sessions = json.load(fh)
    for s in sessions:
        with open(os.path.join(TRAJ, f"{s['session']}.json"),
                  encoding="utf-8") as fh:
            data = json.load(fh)
        for ev in data["events"]:
            timeline.append({"ts": ev["ts"], "kind": "traj",
                             "session": s["session"], "commit": s["sha"],
                             "action": ev["action"], "target": ev["target"],
                             "detail": ev["detail"]})
    timeline.sort(key=lambda e: e["ts"])

    nodes = [{"id": f"file:{p}", "type": "file", "label": p, **d}
             for p, d in sorted(files.items())]
    nodes += [{"id": f"commit:{c['sha']}", "type": "commit",
               "label": c["sha"], "msg": c["msg"], "ts": c["ts"]}
              for c in commits]
    edges = evo_edges + [
        {"id": f"str:{s}->{t}", "source": f"file:{s}", "target": f"file:{t}",
         "type": "structure", **e}
        for (s, t), e in sorted(struct.items())]

    graph = {
        "meta": {"repo": "toy-repo (CatDog Classifier)",
                 "commits": len(commits), "files": len(files),
                 "t_min": timeline[0]["ts"], "t_max": timeline[-1]["ts"]},
        "nodes": nodes, "edges": edges,
        "commits": [{"sha": c["sha"], "ts": c["ts"], "msg": c["msg"]}
                    for c in commits],
        "timeline": timeline,
    }
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "graph.json"), "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=1)

    # 任务轨迹直接转为 replay.json
    with open(os.path.join(TRAJ, "tasks.json"), encoding="utf-8") as fh:
        tasks = json.load(fh)
    with open(os.path.join(OUT, "replay.json"), "w", encoding="utf-8") as fh:
        json.dump(tasks, fh, ensure_ascii=False, indent=1)

    ne = sum(1 for e in edges if e["type"] == "evolution")
    ns = len(edges) - ne
    print(f"graph.json: {len(nodes)} nodes "
          f"({len(files)} files + {len(commits)} commits), "
          f"{ne} evolution + {ns} structure edges, "
          f"{len(timeline)} timeline events")
    print(f"replay.json: baseline {len(tasks['baseline'])} events, "
          f"tacgraph {len(tasks['tacgraph'])} events")


if __name__ == "__main__":
    build()
