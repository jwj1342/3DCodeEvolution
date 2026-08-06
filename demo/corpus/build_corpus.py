#!/usr/bin/env python3
"""重放 story.py 的演化剧本，产出：

  toy-repo/                     真实的 git 仓库（22 个 commit）
  trajectories/session_XX.json  每个 commit 对应的开发轨迹（秒级事件流）
  trajectories/tasks.json       第三幕的 baseline / TAC-Graph 任务轨迹

轨迹自动合成规则：think(规划) -> read(改动文件) -> write -> exec(验证)，
外加剧本 step 里 extra 指定的事件；时间戳落在对应 commit 之前的几分钟内。
全部确定性生成，无需网络与第三方依赖（登录节点可安全运行）。

用法：python3 build_corpus.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import story  # noqa: E402

REPO = os.path.join(HERE, "toy-repo")
TRAJ = os.path.join(HERE, "trajectories")
BASE = datetime(2025, 11, 3, 9, 30, tzinfo=timezone.utc)  # 项目起点

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "dev-agent",
    "GIT_AUTHOR_EMAIL": "agent@tacgraph.demo",
    "GIT_COMMITTER_NAME": "dev-agent",
    "GIT_COMMITTER_EMAIL": "agent@tacgraph.demo",
}


def git(*args: str, ts: datetime | None = None) -> str:
    env = dict(GIT_ENV)
    if ts is not None:
        stamp = ts.strftime("%Y-%m-%dT%H:%M:%S+00:00")
        env["GIT_AUTHOR_DATE"] = stamp
        env["GIT_COMMITTER_DATE"] = stamp
    out = subprocess.run(["git", *args], cwd=REPO, env=env,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{out.stderr}")
    return out.stdout.strip()


def synth_trajectory(step: dict, commit_ts: datetime) -> list[dict]:
    """为一个 commit 合成开发轨迹：规划 -> 读 -> 写 -> 验证 -> extra。"""
    files = list(step.get("files", {}))
    events: list[tuple[str, str | None, str]] = [
        ("think", None, f"规划: {step['msg']}")]
    for f in files:
        events.append(("read", f, f"读取 {f}"))
    for f in files:
        events.append(("write", f, f"编辑 {f}"))
    events.append(("exec", files[0] if files else None,
                   "python -m pytest -q  # passed"))
    for action, target, detail in step.get("extra", []):
        events.append((action, target, detail))

    # 事件均匀落在 commit 前 ~len*45s 到 commit 前 60s 之间
    start = commit_ts - timedelta(seconds=45 * len(events) + 60)
    return [
        {"ts": (start + timedelta(seconds=45 * i)).timestamp(),
         "action": a, "target": t, "detail": d}
        for i, (a, t, d) in enumerate(events)
    ]


def build_repo() -> list[dict]:
    if os.path.exists(REPO):
        shutil.rmtree(REPO)
    os.makedirs(REPO)
    os.makedirs(TRAJ, exist_ok=True)
    git("init", "-q", "-b", "main")

    commits = []
    for i, step in enumerate(story.STEPS, start=1):
        for path, content in step.get("files", {}).items():
            full = os.path.join(REPO, path)
            os.makedirs(os.path.dirname(full) or REPO, exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(content)
        for path in step.get("remove", []):
            os.remove(os.path.join(REPO, path))

        ts = BASE + timedelta(days=step["day"], hours=(i % 5) * 1.7)
        git("add", "-A")
        git("commit", "-q", "-m", step["msg"], ts=ts)
        sha = git("rev-parse", "--short", "HEAD")

        traj = synth_trajectory(step, ts)
        sid = f"session_{i:02d}"
        with open(os.path.join(TRAJ, f"{sid}.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"session": sid, "commit": sha,
                       "msg": step["msg"], "events": traj},
                      fh, ensure_ascii=False, indent=1)
        commits.append({"idx": i, "sha": sha, "msg": step["msg"],
                        "ts": ts.timestamp(), "note": step.get("note", ""),
                        "session": sid})
        print(f"  c{i:02d} {sha} {step['msg']}")
    return commits


def build_tasks(commits: list[dict]) -> None:
    """第三幕的两条任务轨迹：发生在最后一个 commit 之后一天。"""
    t0 = max(c["ts"] for c in commits) + 86_400

    def pack(raw):
        out = []
        for ev in raw:
            t, action, target, detail, tokens = ev[:5]
            item = {"ts": t0 + t, "t": t, "action": action,
                    "target": target, "detail": detail, "tokens": tokens}
            if len(ev) > 5:
                item["query_id"] = ev[5]
            out.append(item)
        return out

    tasks = {
        "task": story.TASK,
        "baseline": pack(story.BASELINE_EVENTS),
        "tacgraph": pack(story.TACGRAPH_EVENTS),
    }
    with open(os.path.join(TRAJ, "tasks.json"), "w", encoding="utf-8") as fh:
        json.dump(tasks, fh, ensure_ascii=False, indent=1)


def main() -> None:
    print("building toy-repo ...")
    commits = build_repo()
    build_tasks(commits)
    with open(os.path.join(TRAJ, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(commits, fh, ensure_ascii=False, indent=1)
    print(f"done: {len(commits)} commits, "
          f"trajectories in {os.path.relpath(TRAJ, HERE)}/")


if __name__ == "__main__":
    main()
