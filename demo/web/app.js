/* TAC-Graph 概念演示前端
 *
 * 导航按"幕"组织（方便照 script.md 讲解）：
 *   第一幕 问题  -> 任务对比（只放 Baseline）
 *   第二幕 表征  -> 全景演化（图随时间生长）
 *   第三幕 查询  -> 任务对比（双屏 + 查询面板）
 *   第四幕 展望  -> 静态页
 *
 * 深链/截图参数（无交互即可到达任意状态）：
 *   ?act=1..4          进入某一幕
 *   ?t=0..1            第二幕：时间轴快进到该比例
 *   ?ct=<秒>           第一/三幕：任务回放快进到该相对秒
 *
 * 色板经 dataviz 验证（详见 style.css 头注）：
 *   X=#d95926  Y=#199e70  Z=#3987e5  查询=#9085e9（点亮时其余压暗）
 */
"use strict";

const $ = (id) => document.getElementById(id);
const AX = { x: "#d95926", y: "#199e70", z: "#3987e5", q: "#9085e9" };

const NARRATION = {
  1: "Baseline agent 修「fp16 下 loss 变 NaN」：反复读文件与 grep、把 NaN 归因为 lr（重演了历史上 c07 的弯路）、预算逼近上限，最终改错分支失败。",
  2: "同一仓库从第 1 个 commit 生长：蓝色结构边 (Z) 随代码出现，橙色 commit 里程碑落下演进边 (X)，青绿闪烁是 agent 轨迹扫过 (Y)。时间线上天级里程碑与秒级动作共存，正是 RP §4.2 跨粒度时序建模要调和的时间尺度错配。",
  3: "同一任务：右侧 agent 不读快照，先发一条 Query 拿到 loss.py 的 bug-fix 链、既往失败尝试与结构邻域（紫色通路点亮），只读一个函数片段就改对了分支。这示意了 RP 命题一的直觉；严格翻转实验（其余条件不变＋无关历史对照）在 WP1 中进行。",
  4: "demo 到此为止是沟通工具：查询返回是预置的，真实的查询引擎、消融与翻转实验是 WP1–WP3 的工作。下面是论证链与诚实边界。",
};

async function loadJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`加载失败: ${path}`);
  return r.json();
}

let GRAPH, REPLAY, QUERIES, LAYOUT = null;
let cyMain, cyMini;
let evoPlayer, cmpPlayer;
const fileMods = new Map(); // file id -> 修改时间戳序列（热度着色用）

init().catch((e) => {
  document.body.insertAdjacentHTML(
    "afterbegin",
    `<div style="padding:20px;color:#d03b3b">初始化失败：${e.message}<br>
     请先运行 corpus/build_corpus.py 与 pipeline/build_graph.py，
     并用 python3 -m http.server 启动本页。</div>`);
  throw e;
});

async function init() {
  [GRAPH, REPLAY, QUERIES] = await Promise.all([
    loadJSON("data/graph.json"),
    loadJSON("data/replay.json"),
    loadJSON("data/queries.json"),
  ]);
  try { LAYOUT = await loadJSON("data/layout.json"); } catch { /* 可选：无则现场布局 */ }
  for (const e of GRAPH.edges) {
    if (e.type === "evolution") {
      if (!fileMods.has(e.target)) fileMods.set(e.target, []);
      fileMods.get(e.target).push(e.ts);
    }
  }
  for (const arr of fileMods.values()) arr.sort((a, b) => a - b);

  setupMainGraph();
  evoPlayer = setupEvolutionPlayer();
  cmpPlayer = setupComparePlayer();
  setupActs();
  applyURLParams();
}

// ------------------------------------------------------------ 幕导航
const ACT_TAB = { 1: "compare", 2: "evolution", 3: "compare", 4: "outlook" };

function gotoAct(n) {
  document.querySelectorAll("#acts button").forEach((b) =>
    b.classList.toggle("active", Number(b.dataset.act) === n));
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.id === "tab-" + ACT_TAB[n]));
  $("narration-text").textContent = NARRATION[n];

  if (n === 1 || n === 3) {
    cmpPlayer.reset();
    cmpPlayer.setSolo(n === 1);
    cyMini.resize();
    cyMini.fit(cyMini.elements(), 15);
  }
  if (n === 2) {
    cyMain.resize();
    cyMain.fit(undefined, 40);
    evoPlayer.stop();
  }
}

function setupActs() {
  document.querySelectorAll("#acts button").forEach((btn) => {
    btn.onclick = () => gotoAct(Number(btn.dataset.act));
  });
}

function applyURLParams() {
  const p = new URLSearchParams(location.search);
  const act = Number(p.get("act")) || 1;
  gotoAct(Math.min(4, Math.max(1, act)));
  if (p.has("t")) evoPlayer.setFrac(Math.min(1, Math.max(0, Number(p.get("t")))));
  if (p.has("ct")) cmpPlayer.fastForward(Number(p.get("ct")));
}

// ------------------------------------------------------------ 图元素与样式
function cyElements() {
  const els = [];
  for (const n of GRAPH.nodes) {
    const el = { data: { ...n } };
    if (LAYOUT && LAYOUT[n.id]) el.position = { ...LAYOUT[n.id] };
    els.push(el);
  }
  for (const e of GRAPH.edges) els.push({ data: { ...e } });
  return els;
}

const CY_STYLE = [
  { selector: "node[type='file']",
    style: {
      shape: "ellipse",
      width: "mapData(loc, 0, 90, 24, 62)",
      height: "mapData(loc, 0, 90, 24, 62)",
      label: "data(label)",
      "font-size": 11, "font-family": "system-ui, sans-serif",
      color: "#c3c2b7",
      "text-valign": "bottom", "text-margin-y": 5,
      "background-color": "#3f4450",
      "border-width": 1, "border-color": "rgba(255,255,255,0.10)",
    } },
  { selector: "node[type='commit']",
    style: {
      shape: "diamond", width: 13, height: 13,
      "background-color": "#52514e", label: "",
    } },
  { selector: "edge[type='structure']",
    style: { width: 1.5, "line-color": AX.z, opacity: 0.55,
             "target-arrow-shape": "triangle", "target-arrow-color": AX.z,
             "curve-style": "bezier", "arrow-scale": 0.75 } },
  { selector: "edge[type='evolution']",
    style: { width: 1, "line-color": AX.x, "line-style": "dashed",
             opacity: 0.30, "curve-style": "bezier" } },
  { selector: ".off", style: { display: "none" } },
  // 文件热度：橙色单色阶（越近被改越亮），底色即"冷"
  { selector: "node.hot0", style: { "background-color": "#d95926" } },
  { selector: "node.hot1", style: { "background-color": "#964321" } },
  { selector: "node.hot2", style: { "background-color": "#62311e" } },
  { selector: "node.recent-commit",
    style: { "background-color": AX.x, width: 19, height: 19,
             label: "data(label)", "font-size": 9, color: AX.x,
             "text-valign": "top", "text-margin-y": -4 } },
  { selector: "node.traj-flash",
    style: { "border-width": 5, "border-color": AX.y } },
  // 查询通路：紫色 + 其余整体压暗（次级编码，不依赖色相区分）
  { selector: ".qdim", style: { opacity: 0.22 } },
  { selector: "node.qpath",
    style: { "background-color": AX.q, opacity: 1,
             "border-width": 3, "border-color": AX.q } },
  { selector: "edge.qpath",
    style: { "line-color": AX.q, "target-arrow-color": AX.q,
             opacity: 1, width: 3, "line-style": "solid" } },
];

function setupMainGraph() {
  cyMain = cytoscape({
    container: $("cy-main"),
    elements: cyElements(),
    style: CY_STYLE,
    // 有预计算坐标（data/layout.json）则直接使用，演示当天零随机；
    // 否则现场跑一次 cose 并锁定
    layout: LAYOUT
      ? { name: "preset" }
      : { name: "cose", animate: false, padding: 50,
          nodeRepulsion: 14000, idealEdgeLength: 95, randomize: false },
    wheelSensitivity: 0.2,
  });
  cyMain.fit(undefined, 40);
  cyMain.nodes().lock(); // 布局一次成型后固定，演示中不抖动
  window.__cy = cyMain;  // 供 pipeline/dump_layout.py 导出坐标

  cyMain.on("tap", "node", (ev) => {
    const d = ev.target.data();
    const box = $("node-info");
    box.classList.remove("hidden");
    box.textContent = d.type === "file"
      ? `文件 ${d.label}\n首次出现: ${fmtDate(d.born)}\n被修改 ${d.mods} 次\n当前 ${d.loc} 行`
      : `commit ${d.label}\n${fmtDate(d.ts)}\n${d.msg}`;
  });
  cyMain.on("tap", (ev) => {
    if (ev.target === cyMain) $("node-info").classList.add("hidden");
  });
}

function fmtDate(ts) {
  return new Date(ts * 1000).toISOString().slice(0, 16).replace("T", " ");
}

function renderMainAt(t) {
  cyMain.batch(() => {
    for (const node of cyMain.nodes()) {
      const d = node.data();
      const born = d.type === "commit" ? d.ts : d.born;
      const dead = d.died != null && d.died <= t;
      node.toggleClass("off", born > t || dead);
      if (d.type === "file") {
        const mods = fileMods.get(d.id) || [];
        let last = -Infinity;
        for (const m of mods) { if (m <= t) last = m; else break; }
        const age = (t - last) / 86400;
        node.toggleClass("hot0", age <= 1.5);
        node.toggleClass("hot1", age > 1.5 && age <= 5);
        node.toggleClass("hot2", age > 5 && age <= 12);
      }
    }
    let recent = null;
    for (const c of GRAPH.commits) if (c.ts <= t) recent = c;
    for (const node of cyMain.nodes("[type='commit']"))
      node.toggleClass("recent-commit",
        recent !== null && node.data("label") === recent.sha);
    for (const edge of cyMain.edges()) {
      const d = edge.data();
      const born = d.type === "evolution" ? d.ts : d.born;
      const dead = d.died != null && d.died <= t;
      edge.toggleClass("off", born > t || dead);
    }
  });
}

// ------------------------------------------------------------ 第二幕播放器
function setupEvolutionPlayer() {
  const { t_min, t_max } = GRAPH.meta;
  const slider = $("ev-slider");
  const feed = $("ev-feed");
  let playing = false, lastFrame = null, cursor = 0;
  let t = t_min;

  const ticks = $("ev-ticks");
  for (const c of GRAPH.commits) {
    const i = document.createElement("i");
    i.style.left = (100 * (c.ts - t_min) / (t_max - t_min)) + "%";
    i.title = `${c.sha} ${c.msg}`;
    i.dataset.ts = c.ts;
    i.onclick = () => setTime(c.ts + 1);
    ticks.appendChild(i);
  }

  function setTime(nt, fromSlider = false) {
    t = Math.max(t_min, Math.min(t_max, nt));
    if (!fromSlider)
      slider.value = Math.round(1000 * (t - t_min) / (t_max - t_min));
    $("ev-date").textContent = fmtDate(t) + " UTC";
    renderMainAt(t);
    for (const i of ticks.children)
      i.classList.toggle("passed", Number(i.dataset.ts) <= t);
    syncFeed();
  }

  function syncFeed() {
    const tl = GRAPH.timeline;
    let n = 0;
    while (n < tl.length && tl[n].ts <= t) n++;
    if (n < cursor) { feed.innerHTML = ""; cursor = 0; }
    for (; cursor < n; cursor++) {
      const ev = tl[cursor];
      const div = document.createElement("div");
      if (ev.kind === "commit") {
        div.className = "item commit";
        div.textContent = `⬥ ${ev.sha}  ${ev.msg}`;
      } else {
        div.className = "item";
        div.innerHTML = `<span class="act">${ev.action}</span>` +
          escapeHTML(ev.detail || "");
        if (ev.target && playing) flashNode("file:" + ev.target);
      }
      feed.appendChild(div);
    }
    feed.scrollTop = feed.scrollHeight;
  }

  function flashNode(id) {
    const node = cyMain.getElementById(id);
    if (!node.length) return;
    node.addClass("traj-flash");
    setTimeout(() => node.removeClass("traj-flash"), 700);
  }

  function frame(now) {
    if (!playing) return;
    if (lastFrame !== null) {
      const wallSecs = Number($("ev-speed").value);
      t += (now - lastFrame) / 1000 * (t_max - t_min) / wallSecs;
      setTime(t);
      if (t >= t_max) toggle(false);
    }
    lastFrame = now;
    requestAnimationFrame(frame);
  }

  function toggle(on) {
    playing = on === undefined ? !playing : on;
    $("ev-play").textContent = playing ? "❚❚ 暂停" : "▶ 播放";
    lastFrame = null;
    if (playing) {
      if (t >= t_max - 1) setTime(t_min);
      requestAnimationFrame(frame);
    }
  }

  $("ev-play").onclick = () => toggle();
  $("ev-step").onclick = () => {
    const next = GRAPH.timeline.find((ev) => ev.ts > t);
    if (next) setTime(next.ts);
  };
  slider.oninput = () =>
    setTime(t_min + slider.value / 1000 * (t_max - t_min), true);

  setTime(t_min);
  return {
    setFrac: (f) => setTime(t_min + f * (t_max - t_min)),
    stop: () => toggle(false),
  };
}

function escapeHTML(s) {
  return s.replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// ------------------------------------------------------------ 第一/三幕对比回放
function setupComparePlayer() {
  $("task-title").textContent = REPLAY.task.title;
  $("task-issue").textContent = REPLAY.task.issue;
  const WINDOW = REPLAY.task.window;

  // mini 图创建于隐藏容器：不跑布局，复用主图坐标，显示时 fit
  cyMini = cytoscape({
    container: $("cy-mini"),
    elements: cyElements(),
    style: CY_STYLE,
    layout: { name: "preset" },
    userZoomingEnabled: false, userPanningEnabled: true,
  });
  cyMini.nodes().forEach((n) => {
    const m = cyMain.getElementById(n.id());
    if (m.length) n.position({ ...m.position() });
  });
  cyMini.nodes().lock();
  cyMini.elements().removeClass("off"); // 任务发生在历史末端，显示全量

  const maxT = Math.max(
    REPLAY.baseline[REPLAY.baseline.length - 1].t,
    REPLAY.tacgraph[REPLAY.tacgraph.length - 1].t) + 5;

  let t = 0, playing = false, lastFrame = null, solo = true;
  const state = {
    bl: { events: REPLAY.baseline, cursor: 0, tokens: 0,
          feed: $("bl-feed"), bar: $("bl-bar"), pct: $("bl-pct"),
          warn: $("bl-warn"), status: $("bl-status") },
    tg: { events: REPLAY.tacgraph, cursor: 0, tokens: 0,
          feed: $("tg-feed"), bar: $("tg-bar"), pct: $("tg-pct"),
          warn: $("tg-warn"), status: $("tg-status") },
  };
  document.querySelectorAll(".ctx-meta > span:first-child").forEach((el) => {
    el.textContent = `上下文预算占用（演示预算 ${WINDOW / 1000}k）`;
  });

  function feedItem(side, ev) {
    const div = document.createElement("div");
    div.className = "item";
    if (ev.action === "query") {
      div.className += " query-item";
      div.textContent = "⚡ " + ev.detail;
      fireQuery(ev.query_id);
    } else if (ev.action === "done") {
      const win = side !== "bl";
      div.className += win ? " win" : " fail";
      div.textContent = (win ? "✔ " : "✘ ") + ev.detail;
      state[side].status.textContent = (win ? "✔ " : "✘ ") + ev.detail;
      state[side].status.className = "status " + (win ? "win" : "fail");
    } else {
      div.innerHTML = `<span class="act">${ev.action}</span>` +
        escapeHTML(ev.detail || "");
    }
    state[side].feed.appendChild(div);
    state[side].feed.scrollTop = state[side].feed.scrollHeight;
  }

  function advance(side) {
    const s = state[side];
    if (side === "tg" && solo) return;
    while (s.cursor < s.events.length && s.events[s.cursor].t <= t) {
      const ev = s.events[s.cursor++];
      s.tokens += ev.tokens || 0;
      feedItem(side, ev);
    }
    const pct = Math.min(100, 100 * s.tokens / WINDOW);
    s.bar.style.width = pct + "%";
    s.bar.classList.toggle("warn", pct >= 70);
    s.warn.classList.toggle("hidden", pct < 70);
    s.pct.textContent = `${(s.tokens / 1000).toFixed(1)}k / ${WINDOW / 1000}k`;
  }

  function fireQuery(qid) {
    const q = QUERIES[qid];
    if (!q) return;
    const dsl = $("q-dsl");
    dsl.textContent = q.dsl;
    dsl.classList.add("fired");

    const shaOf = (idx) => GRAPH.commits[idx - 1];
    let html = `<div class="sec ax-x"><b>History</b> <span class="dim">X 轴 · bug-fix 链</span>`;
    for (const h of q.history) {
      const c = shaOf(h.idx);
      html += `<div class="row"><span class="role">[${h.role}]</span>` +
        `<code>${c.sha}</code> ${escapeHTML(h.summary)}</div>`;
    }
    html += `</div><div class="sec ax-y"><b>Agent_Trace</b> <span class="dim">Y 轴 · 既往轨迹</span>`;
    for (const a of q.agent_trace)
      html += `<div class="row">${escapeHTML(a.summary)}</div>`;
    html += `</div><div class="sec ax-z"><b>Structure</b> <span class="dim">Z 轴 · 邻域</span>`;
    for (const st of q.structure)
      html += `<div class="row">${escapeHTML(st.summary)}</div>`;
    html += `</div><div class="concl">${escapeHTML(q.conclusion)}</div>`;
    $("q-result").innerHTML = html;

    // 通路点亮：紫色路径 + 其余压暗（两张图同步）
    for (const cy of [cyMini, cyMain]) {
      cy.elements().removeClass("qpath qdim");
      cy.elements().addClass("qdim");
      const mark = (id) => {
        const el = cy.getElementById(id);
        el.removeClass("qdim").addClass("qpath");
      };
      for (const f of q.highlight_files) mark(f);
      for (const idx of q.highlight_commits) {
        const c = shaOf(idx);
        mark("commit:" + c.sha);
        mark(`evo:${c.sha}:loss.py`);
        mark(`evo:${c.sha}:train.py`);
      }
      mark("str:train.py->loss.py");
      mark("str:loss.py->config.py");
    }
  }

  function frame(now) {
    if (!playing) return;
    if (lastFrame !== null) {
      t += (now - lastFrame) / 1000 * Number($("cmp-speed").value);
      advance("bl"); advance("tg");
      if (t >= maxT) toggle(false);
    }
    lastFrame = now;
    requestAnimationFrame(frame);
  }

  function toggle(on) {
    playing = on === undefined ? !playing : on;
    $("cmp-play").textContent = playing ? "❚❚ 暂停" : "▶ 播放";
    lastFrame = null;
    if (playing) requestAnimationFrame(frame);
  }

  function reset() {
    toggle(false);
    t = 0;
    for (const side of ["bl", "tg"]) {
      const s = state[side];
      s.cursor = 0; s.tokens = 0; s.feed.innerHTML = "";
      s.bar.style.width = "0%"; s.bar.classList.remove("warn");
      s.warn.classList.add("hidden");
      s.pct.textContent = `0k / ${WINDOW / 1000}k`;
      s.status.textContent = ""; s.status.className = "status";
    }
    const dsl = $("q-dsl");
    dsl.textContent = "等待 Agent 发出查询 …";
    dsl.className = "dsl";
    $("q-result").innerHTML = "";
    cyMini.elements().removeClass("qpath qdim");
    cyMain.elements().removeClass("qpath qdim");
  }

  function setSolo(v) {
    solo = v;
    $("tac-pane").classList.toggle("dimmed", solo);
    $("query-pane").classList.toggle("dimmed", solo);
  }

  function fastForward(sec) { t = sec; advance("bl"); advance("tg"); }

  $("cmp-play").onclick = () => toggle();
  $("cmp-reset").onclick = reset;
  $("cmp-jump").onclick = () => { reset(); fastForward(35); };

  reset();
  setSolo(true);
  return { reset, setSolo, fastForward };
}
