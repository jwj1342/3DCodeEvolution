/* TAC-Graph 概念演示前端
 *
 * Tab1 全景演化：整张图随时间生长（X 演进边 / Z 结构边 / Y 轨迹点亮）
 * Tab2 任务对比：Baseline vs TAC-Graph 双屏回放 + 窗口占用条 + 查询面板
 * Tab3 展望：静态页（index.html 内联）
 *
 * 数据：data/graph.json（管线生成）、data/replay.json（管线生成）、
 *       data/queries.json（Wizard-of-Oz 预置）
 */
"use strict";

const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------ 数据加载
async function loadJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`加载失败: ${path}`);
  return r.json();
}

let GRAPH, REPLAY, QUERIES;
let cyMain, cyMini;

// 每个文件的修改时间戳序列（用于热度着色）
const fileMods = new Map();

init().catch((e) => {
  document.body.insertAdjacentHTML(
    "afterbegin",
    `<div style="padding:20px;color:#ff5d5d">初始化失败：${e.message}<br>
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
  for (const e of GRAPH.edges) {
    if (e.type === "evolution") {
      const f = e.target;
      if (!fileMods.has(f)) fileMods.set(f, []);
      fileMods.get(f).push(e.ts);
    }
  }
  for (const arr of fileMods.values()) arr.sort((a, b) => a - b);

  setupTabs();
  setupMainGraph();
  setupEvolutionPlayer();
  setupComparePlayer();
}

// ------------------------------------------------------------ Tab 切换
function setupTabs() {
  document.querySelectorAll("#tabs button").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll("#tabs button").forEach((b) =>
        b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab").forEach((t) =>
        t.classList.toggle("active", t.id === "tab-" + btn.dataset.tab));
      if (btn.dataset.tab === "evolution" && cyMain) cyMain.resize();
      if (btn.dataset.tab === "compare" && cyMini) {
        cyMini.resize();
        cyMini.fit(cyMini.elements(), 15);
      }
    };
  });
}

// ------------------------------------------------------------ 图元素
function cyElements() {
  const els = [];
  for (const n of GRAPH.nodes) {
    els.push({ data: { ...n } });
  }
  for (const e of GRAPH.edges) {
    els.push({ data: { ...e, id: e.id } });
  }
  return els;
}

const CY_STYLE = [
  { selector: "node[type='file']",
    style: {
      shape: "ellipse",
      width: "mapData(loc, 0, 90, 22, 60)",
      height: "mapData(loc, 0, 90, 22, 60)",
      label: "data(label)",
      "font-size": 11, color: "#dce3ec",
      "text-valign": "bottom", "text-margin-y": 4,
      "background-color": "#55647a",
      "border-width": 0,
    } },
  { selector: "node[type='commit']",
    style: {
      shape: "diamond", width: 14, height: 14,
      "background-color": "#3d4c63", label: "",
    } },
  { selector: "edge[type='structure']",
    style: { width: 2, "line-color": "#55647a",
             "target-arrow-shape": "triangle",
             "target-arrow-color": "#55647a",
             "curve-style": "bezier", "arrow-scale": 0.8 } },
  { selector: "edge[type='evolution']",
    style: { width: 1, "line-color": "#ff9b45", "line-style": "dashed",
             opacity: 0.35, "curve-style": "bezier" } },
  { selector: ".off", style: { display: "none" } },
  { selector: "node.hot0", style: { "background-color": "#ff5d3d" } },
  { selector: "node.hot1", style: { "background-color": "#ff9b45" } },
  { selector: "node.hot2", style: { "background-color": "#b98a5a" } },
  { selector: "node.recent-commit",
    style: { "background-color": "#ff9b45", width: 20, height: 20,
             label: "data(label)", "font-size": 9, color: "#ff9b45",
             "text-valign": "top", "text-margin-y": -4 } },
  { selector: "node.traj-flash",
    style: { "border-width": 5, "border-color": "#43d17e" } },
  { selector: ".qpath",
    style: { "background-color": "#b07cff", "line-color": "#b07cff",
             "target-arrow-color": "#b07cff", opacity: 1,
             "border-width": 4, "border-color": "#b07cff" } },
];

function setupMainGraph() {
  cyMain = cytoscape({
    container: $("cy-main"),
    elements: cyElements(),
    style: CY_STYLE,
    layout: { name: "cose", animate: false, padding: 40,
              nodeRepulsion: 12000, idealEdgeLength: 90, randomize: false },
    wheelSensitivity: 0.2,
  });
  cyMain.nodes().lock(); // 布局一次成型后固定坐标（DEMO.md 风险表）

  cyMain.on("tap", "node", (ev) => {
    const d = ev.target.data();
    const box = $("node-info");
    box.classList.remove("hidden");
    if (d.type === "file") {
      box.textContent =
        `文件 ${d.label}\n首次出现: ${fmtDate(d.born)}\n` +
        `被修改 ${d.mods} 次\n当前 ${d.loc} 行`;
    } else {
      box.textContent = `commit ${d.label}\n${fmtDate(d.ts)}\n${d.msg}`;
    }
  });
  cyMain.on("tap", (ev) => {
    if (ev.target === cyMain) $("node-info").classList.add("hidden");
  });
}

function fmtDate(ts) {
  return new Date(ts * 1000).toISOString().slice(0, 16).replace("T", " ");
}

// 依据当前时刻 t 刷新主图：出现/隐藏、热度、最近 commit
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
        const age = (t - last) / 86400; // 天
        node.toggleClass("hot0", age <= 1.5);
        node.toggleClass("hot1", age > 1.5 && age <= 5);
        node.toggleClass("hot2", age > 5 && age <= 12);
      }
    }
    // 最近一个 commit 高亮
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

// ------------------------------------------------------------ Tab1 播放器
function setupEvolutionPlayer() {
  const { t_min, t_max } = GRAPH.meta;
  const slider = $("ev-slider");
  const feed = $("ev-feed");
  let playing = false, lastFrame = null, cursor = 0; // cursor: 已喂入 feed 的事件数
  let t = t_min;

  // commit 刻度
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
    // 向前推进：追加新事件；向后拖动：重建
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
      const wallSecs = Number($("ev-speed").value); // 整段播放秒数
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
  $("ev-step").onclick = () => { // 跳到下一个事件
    const next = GRAPH.timeline.find((ev) => ev.ts > t);
    if (next) setTime(next.ts);
  };
  slider.oninput = () =>
    setTime(t_min + slider.value / 1000 * (t_max - t_min), true);

  setTime(t_min);
}

function escapeHTML(s) {
  return s.replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// ------------------------------------------------------------ Tab2 对比回放
function setupComparePlayer() {
  $("task-title").textContent = REPLAY.task.title;
  $("task-issue").textContent = REPLAY.task.issue;
  const WINDOW = REPLAY.task.window;
  document.querySelectorAll(".ctx-cap").forEach((el) => {
    el.textContent =
      `上下文预算 ${WINDOW / 1000}k（演示用预算，真实窗口更大但同理）`;
  });

  // mini 图创建于隐藏 tab（容器无尺寸），故不跑布局，
  // 直接复用主图的坐标；切换到本 tab 时再 resize + fit。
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

  const maxT = Math.max(
    REPLAY.baseline[REPLAY.baseline.length - 1].t,
    REPLAY.tacgraph[REPLAY.tacgraph.length - 1].t) + 5;

  let t = 0, playing = false, lastFrame = null;
  const state = {
    bl: { events: REPLAY.baseline, cursor: 0, tokens: 0,
          feed: $("bl-feed"), bar: $("bl-bar"), pct: $("bl-pct"),
          status: $("bl-status") },
    tg: { events: REPLAY.tacgraph, cursor: 0, tokens: 0,
          feed: $("tg-feed"), bar: $("tg-bar"), pct: $("tg-pct"),
          status: $("tg-status") },
  };

  function soloMode() { return $("cmp-solo").checked; }
  $("cmp-solo").onchange = () =>
    $("tac-pane").classList.toggle("dimmed", soloMode());
  $("tac-pane").classList.toggle("dimmed", soloMode());

  function feedItem(side, ev) {
    const div = document.createElement("div");
    div.className = "item";
    const label = `<span class="act">${ev.action}</span>`;
    if (ev.action === "query") {
      div.className += " query-item";
      div.textContent = "⚡ " + ev.detail;
      fireQuery(ev.query_id);
    } else if (ev.action === "done") {
      div.className += side === "bl" ? " fail" : " win";
      div.textContent = ev.detail;
      state[side].status.textContent = ev.detail;
      state[side].status.className =
        "status " + (side === "bl" ? "fail" : "win");
    } else {
      div.innerHTML = label + escapeHTML(ev.detail || "");
    }
    state[side].feed.appendChild(div);
    state[side].feed.scrollTop = state[side].feed.scrollHeight;
  }

  function advance(side) {
    const s = state[side];
    if (side === "tg" && soloMode()) return;
    while (s.cursor < s.events.length && s.events[s.cursor].t <= t) {
      const ev = s.events[s.cursor++];
      s.tokens += ev.tokens || 0;
      feedItem(side, ev);
    }
    const pct = Math.min(100, 100 * s.tokens / WINDOW);
    s.bar.style.width = pct + "%";
    s.pct.textContent = `${(s.tokens / 1000).toFixed(1)}k / ${WINDOW / 1000}k`;
  }

  function fireQuery(qid) {
    const q = QUERIES[qid];
    if (!q) return;
    const dsl = $("q-dsl");
    dsl.textContent = q.dsl;
    dsl.classList.add("fired");
    dsl.classList.remove("dim");

    const shaOf = (idx) => GRAPH.commits[idx - 1];
    let html = "";
    html += `<div class="sec"><b>History（X 轴 · bug-fix 链）</b>`;
    for (const h of q.history) {
      const c = shaOf(h.idx);
      html += `<div class="row"><span class="role">[${h.role}]</span>` +
        `<code>${c.sha}</code> ${escapeHTML(h.summary)}</div>`;
    }
    html += `</div><div class="sec"><b>Agent_Trace（Y 轴 · 既往轨迹）</b>`;
    for (const a of q.agent_trace)
      html += `<div class="row">${escapeHTML(a.summary)}</div>`;
    html += `</div><div class="sec"><b>Structure（Z 轴 · 邻域）</b>`;
    for (const st of q.structure)
      html += `<div class="row">${escapeHTML(st.summary)}</div>`;
    html += `</div><div class="concl">${escapeHTML(q.conclusion)}</div>`;
    $("q-result").innerHTML = html;

    // 通路点亮（mini 图与主图同时）
    for (const cy of [cyMini, cyMain]) {
      cy.elements().removeClass("qpath");
      for (const f of q.highlight_files)
        cy.getElementById(f).addClass("qpath");
      for (const idx of q.highlight_commits) {
        const c = shaOf(idx);
        cy.getElementById("commit:" + c.sha).addClass("qpath");
        cy.getElementById(`evo:${c.sha}:loss.py`).addClass("qpath");
      }
      cy.getElementById("str:train.py->loss.py").addClass("qpath");
      cy.getElementById("str:loss.py->config.py").addClass("qpath");
    }
    // mini 图此刻应显示全量（任务发生在历史末端）
    cyMini.elements().removeClass("off");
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
      s.bar.style.width = "0%"; s.pct.textContent = "0%";
      s.status.textContent = ""; s.status.className = "status";
    }
    const dsl = $("q-dsl");
    dsl.textContent = "等待 Agent 发出查询 …";
    dsl.className = "dsl dim";
    $("q-result").innerHTML = "";
    cyMini.elements().removeClass("qpath");
    cyMain.elements().removeClass("qpath");
  }

  $("cmp-play").onclick = () => toggle();
  $("cmp-reset").onclick = reset;

  // 初始：mini 图显示任务时刻（历史末端）的全量图
  cyMini.elements().removeClass("off");
}
