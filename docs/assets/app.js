/* Edge Radar v2 · Silicon Spec Frontend Application */
(() => {
  const { ph } = window.ER_ICONS;

  /* Official GitHub Linguist Language Colors */
  const LANG_COLOR = {
    C: '#555555',
    'C++': '#F34B7D',
    Rust: '#DEA584',
    Python: '#3572A5',
    Swift: '#F05138',
    TypeScript: '#3178C6',
    JavaScript: '#F1E05A',
    Go: '#00ADD8',
    HTML: '#E34C26',
    OpenSCAD: '#E5CD45',
    Shell: '#89E051',
    'Jupyter Notebook': '#DA5B0B',
    Dart: '#00B4AB',
    Kotlin: '#A97BFF',
    Java: '#B07219',
    Zig: '#EC915C',
    'C#': '#178600'
  };

  const CATEGORIES = [
    { id: 'all', name: '全部赛道' },
    { id: 'voice', name: '离线语音' },
    { id: 'vision', name: '端侧视觉与感知' },
    { id: 'edge-llm', name: '端侧大模型' },
    { id: 'hardware-bot', name: '智能硬件与机器人' },
    { id: 'vibe-hw', name: 'Vibe Coding / MCP' },
    { id: 'runtime', name: '推理引擎' },
    { id: 'framework', name: '系统与框架' }
  ];

  const RUN_MODES = {
    offline: { label: '纯离线本地', short: '纯离线', isOffline: true, desc: '核心推理完全在设备本地执行，断网可用' },
    hybrid: { label: '端云混合', short: '混合模式', isOffline: false, desc: '本地负责传感/唤醒/控制，大模型对话可选连云端' },
    cloud: { label: '需云端 API', short: '需云端 API', isOffline: false, desc: '端侧负责采集交互，核心推理依赖云端接口' },
    host_tool: { label: '开发机工具', short: '开发机工具', isOffline: false, desc: '运行在开发机，用于固件调试、仿真或硬件生成' }
  };

  const HARDWARE_LIST = ['ESP32-S3', 'ESP32', 'RK3588', 'Jetson', '树莓派', 'STM32/MCU', 'Android', 'NPU/桌面'];

  const SEARCH_ALIASES = {
    '离线语音': ['offline', '语音', 'asr', 'tts', 'voice'],
    '语音': ['voice', 'asr', 'tts', '唤醒', 'stt'],
    '视觉': ['vision', 'yolo', '摄像头', '检测', '识别', 'ocr'],
    '大模型': ['llm', 'transformer', 'qwen', 'llama', 'moe', 'vlm'],
    '树莓派': ['raspberry', 'rpi'],
    'esp32': ['esp32-s3', 'esp32-c3', 'esp32-p4', 'esp32'],
    '瑞芯微': ['rk3588', 'rk356x', 'rknn'],
    '机器人': ['robot', '机器狗', '机械臂', '桌宠', 'hardware-bot', 'ros2'],
    'vibe': ['mcp', 'claude', 'agent', 'vibe-hw'],
    '键盘': ['zmk', 'rainy75'],
    '魔杖': ['muggleswand', '手势']
  };

  let META = null;
  let RADAR_DATA = [];
  let FOUNDATIONS_DATA = [];
  let WEEKLY_EDITIONS = [];

  const state = {
    view: 'radar',
    subTab: 'trending',
    cat: 'all',
    hw: '',
    offlineOnly: false,
    vibeOnly: false,
    sort: 'rising',
    query: '',
    theme: 'light',
    favorites: new Set(),
    drawerId: null,
    weeklyId: null
  };

  try {
    const t = localStorage.getItem('er-v2-theme');
    if (t === 'dark' || t === 'light') state.theme = t;
    else if (window.matchMedia?.('(prefers-color-scheme: dark)').matches) state.theme = 'dark';
    const f = localStorage.getItem('er-v2-favs');
    if (f) state.favorites = new Set(JSON.parse(f));
  } catch {}

  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
  const fmtStars = n => n >= 10000 ? (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k' : n >= 1000 ? (n / 1000).toFixed(1) + 'k' : String(n);
  const fmtVel = v => v >= 10 ? Math.round(v).toString() : v >= 1 ? v.toFixed(1) : v.toFixed(2);
  const allProjects = () => [...RADAR_DATA, ...FOUNDATIONS_DATA.flatMap(g => g.items)];
  const findProject = id => {
    const low = String(id || '').toLowerCase();
    return allProjects().find(p => p.id.toLowerCase() === low);
  };
  const persistFavs = () => {
    try { localStorage.setItem('er-v2-favs', JSON.stringify([...state.favorites])); } catch {}
  };

  let toastTimer;
  function toast(msg) {
    const el = $('#toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
  }

  /* Match canonical hardware tags against the 8 left-rail keycaps */
  function matchesHw(projectHw, selectedKey) {
    if (!selectedKey) return true;
    const list = projectHw || [];
    if (selectedKey === 'ESP32-S3') return list.includes('ESP32-S3');
    if (selectedKey === 'ESP32') return list.some(h => h === 'ESP32' || h.startsWith('ESP32-'));
    if (selectedKey === 'RK3588') return list.includes('RK3588') || list.includes('RK356x');
    if (selectedKey === 'STM32/MCU') return list.includes('STM32') || list.includes('MCU') || list.includes('STM32/MCU');
    if (selectedKey === 'Android') return list.includes('Android') || list.includes('iOS');
    if (selectedKey === 'NPU/桌面') return list.includes('NPU/桌面') || list.includes('PCB/机器人');
    return list.includes(selectedKey);
  }

  /* 1-edit Levenshtein tolerance for ASCII search tokens >= 4 chars */
  function editDistAtMost1(a, b) {
    if (Math.abs(a.length - b.length) > 1) return false;
    let i = 0, j = 0, edits = 0;
    while (i < a.length && j < b.length) {
      if (a[i] === b[j]) { i++; j++; }
      else {
        edits++;
        if (edits > 1) return false;
        if (a.length > b.length) i++;
        else if (b.length > a.length) j++;
        else { i++; j++; }
      }
    }
    return edits + (a.length - i) + (b.length - j) <= 1;
  }

  function matchQuery(p, q) {
    const cq = q.trim().toLowerCase();
    if (!cq) return true;
    const hay = [
      p.title, p.id, p.one_liner, p.summary,
      ...(p.hw || []), p.hw_req, p.language, p.cat, p.run_mode,
      ...(p.topics || []), p.original_desc
    ].join(' ').toLowerCase();
    const words = hay.split(/[^a-z0-9_-]+/).filter(w => w.length >= 4);
    return cq.split(/\s+/).every(t => {
      if (hay.includes(t)) return true;
      if (SEARCH_ALIASES[t]?.some(a => hay.includes(a))) return true;
      if (/^[a-z0-9_-]{4,}$/.test(t)) return words.some(w => editDistAtMost1(t, w));
      return false;
    });
  }

  /* 7-Bar Micro-Histogram SVG (shown only when real tracked snapshot history exists) */
  function microBarsSvg(bars, w = 62, h = 18, isBig = false) {
    if (!bars || !bars.length) return '';
    const max = Math.max(...bars, 1);
    const gap = isBig ? 6 : 2;
    const bw = (w - gap * (bars.length - 1)) / bars.length;
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true" style="display:block">${bars.map((v, i) => {
      const bh = v === 0 ? (isBig ? 3 : 2) : Math.max(isBig ? 6 : 3, Math.round((v / max) * (h - 2)));
      const x = (i * (bw + gap)).toFixed(1);
      const y = (h - bh).toFixed(1);
      const isLast = i === bars.length - 1 && v > 0;
      return `<rect x="${x}" y="${y}" width="${bw.toFixed(1)}" height="${bh}" rx="${isBig ? 2 : 1}" fill="${isLast ? 'var(--signal)' : 'var(--bar-base)'}"/>`;
    }).join('')}</svg>`;
  }

  function freshCutoffIso() {
    const refDate = META?.updated_at ? new Date(META.updated_at) : new Date();
    const d = new Date(refDate.getTime() - 90 * 86400000);
    return d.toISOString().slice(0, 10);
  }

  function filteredRadar() {
    const cutoff = freshCutoffIso();
    const list = RADAR_DATA.filter(p => {
      if (state.subTab === 'fresh' && (p.created || '') < cutoff) return false;
      if (state.subTab === 'featured' && !p.featured) return false;
      if (state.cat !== 'all' && p.cat !== state.cat) return false;
      if (state.hw && !matchesHw(p.hw, state.hw)) return false;
      if (state.offlineOnly && p.run_mode !== 'offline') return false;
      if (state.vibeOnly && !p.vibe_coding && p.cat !== 'vibe-hw') return false;
      return matchQuery(p, state.query);
    });

    if (state.sort === 'rising') list.sort((a, b) => (b.rising_score || 0) - (a.rising_score || 0) || b.stars - a.stars);
    else if (state.sort === 'created') list.sort((a, b) => (b.created || '').localeCompare(a.created || '') || b.stars - a.stars);
    else if (state.sort === 'stars') list.sort((a, b) => b.stars - a.stars);
    else if (state.sort === 'pushed') list.sort((a, b) => (b.pushed || '').localeCompare(a.pushed || '') || b.stars - a.stars);
    return list;
  }

  function renderLedgerRow(p, idx, isF = false) {
    const mode = RUN_MODES[p.run_mode] || RUN_MODES.offline;
    const saved = state.favorites.has(p.id);
    const langCol = LANG_COLOR[p.language] || '#8B949E';

    let stamp = '';
    if (!isF) {
      if (p.curation_badge === 'editor_pick') stamp = '<span class="stamp stamp-pick">精选</span>';
      else if (p.curation_badge === 'freshrss_pick') stamp = '<span class="stamp stamp-rss">RSS 标星</span>';
    } else if (p.release) {
      stamp = `<span class="stamp stamp-rel mono">${esc(p.release.tag)}</span>`;
    }

    const idxStr = String(idx + 1).padStart(2, '0');
    const isTracked = !isF && p.velocity_mode === 'tracked';
    const isHot = isTracked ? (p.delta_7d >= 45) : (!isF && ((p.daily_velocity || 0) >= 5 || (p.rising_score || 0) >= 70));

    let velTop = '';
    if (!isF) {
      if (isTracked && p.delta_7d > 0) {
        velTop = `<span class="vel-delta ${isHot ? 'surge' : ''}">+${p.delta_7d}</span>`;
      } else if (typeof p.daily_velocity === 'number' && p.daily_velocity > 0) {
        velTop = `<span class="vel-delta ${isHot ? 'surge' : ''}" title="冷启动估算：星标 ÷ 建仓天数">日均 +${fmtVel(p.daily_velocity)}</span>`;
      }
    } else if (p.release) {
      velTop = `<span class="meta-count">${esc(p.release.date.slice(5))}</span>`;
    }

    let velViz = '';
    if (isTracked && p.daily_bars?.length) {
      velViz = microBarsSvg(p.daily_bars);
    } else if (!isF && p.created) {
      velViz = `<span class="vel-sub mono">建仓 ${esc(p.created.slice(2, 7))}</span>`;
    }

    return `<article class="ledger-row" data-open="${esc(p.id)}" tabindex="0" role="button" aria-label="查看 ${esc(p.title)}">
      <div class="col-idx mono ${!isF && idx < 3 ? 'top3' : ''}">${idxStr}</div>
      <div class="col-main">
        <div class="title-line">
          <span class="repo-title">${esc(p.title)}</span>
          <span class="repo-slug mono">${esc(p.id)}</span>
          ${stamp}
        </div>
        <p class="repo-hook">${esc(p.one_liner)}</p>
        <div class="inline-meta mono">
          <span class="lang-item"><span class="lang-dot" style="background:${langCol}"></span>${esc(p.language || '—')}</span>
          <span>·</span>
          <span>活跃 ${esc((p.pushed || '').slice(5))}</span>
          ${p.vibe_coding ? '<span class="vibe-mark">MCP / VIBE</span>' : ''}
        </div>
      </div>
      <div class="col-spec">
        <div class="mode-line ${mode.isOffline ? 'offline' : ''}">${mode.isOffline ? ph('wifi_slash', 13) : ''}<span>${mode.short}</span></div>
        <div class="hw-line mono">${esc((p.hw || []).slice(0, 2).join(' / '))}</div>
        <div class="hw-req-line mono" title="${esc(p.hw_req || '未注明')}">${esc(p.hw_req || '未注明')}</div>
      </div>
      <div class="col-vel">
        <div class="vel-top mono">
          ${velTop}
          <span class="vel-stars">${ph('star', 13)} ${fmtStars(p.stars)}</span>
        </div>
        <div class="vel-bottom">
          ${velViz}
          <button class="bm-btn ${saved ? 'saved' : ''}" data-save="${esc(p.id)}" aria-label="${saved ? '取消收藏' : '收藏'}" aria-pressed="${saved}">${ph(saved ? 'bookmark_fill' : 'bookmark', 15)}</button>
        </div>
      </div>
    </article>`;
  }

  function renderNodeTelemetry() {
    if (!META) return;
    const node = META.node || {};
    const mode = META.sync_mode || 'local_build';
    const led = $('#node-led');
    led.classList.toggle('fallback', mode === 'cloud_fallback');

    $('#node-name').textContent = mode === 'hk1_box' ? 'HK1 BOX NODE' : mode === 'cloud_fallback' ? 'CLOUD FALLBACK' : 'EDGE NODE v2';
    $('#node-time').textContent = (META.updated_at || '').slice(11, 16) || '--:--';
    $('#node-tracked').textContent = `${node.tracked_repos ?? (RADAR_DATA.length + (META.counts?.foundations || 0))} REPOS`;
    $('#node-snap').textContent = (node.snapshot_days || 0) >= 5 ? `${node.snapshot_days} DAYS` : 'COLD START';
    $('#node-new').textContent = `${node.new_this_week ?? 0} REPOS`;
    $('#node-sync').textContent = mode === 'hk1_box' ? 'BOX -> GH' : mode === 'cloud_fallback' ? 'GH ACTIONS' : 'GH PAGES';
  }

  function renderRail() {
    const latestIssue = WEEKLY_EDITIONS[0];
    const foundationTotal = FOUNDATIONS_DATA.reduce((a, g) => a + g.items.length, 0);
    const navItems = [
      { id: 'radar', label: '雷达发现', ico: 'compass', cnt: RADAR_DATA.length },
      { id: 'weekly', label: '雷达周刊', ico: 'newspaper', cnt: latestIssue ? `#${String(latestIssue.issue_no).padStart(2, '0')}` : '0' },
      { id: 'foundations', label: '常青基建', ico: 'stack', cnt: foundationTotal },
      { id: 'favorites', label: '本地收藏', ico: 'bookmark', cnt: state.favorites.size }
    ];
    $('#rail-nav').innerHTML = navItems.map(n =>
      `<button class="rail-btn ${state.view === n.id ? 'active' : ''}" data-nav="${n.id}">${ph(n.ico, 16)}<span>${n.label}</span><span class="rail-count mono">${n.cnt}</span></button>`
    ).join('');

    const hwCounts = {};
    for (const h of HARDWARE_LIST) hwCounts[h] = RADAR_DATA.filter(p => matchesHw(p.hw, h)).length;
    $('#hw-matrix').innerHTML = HARDWARE_LIST.map(h =>
      `<button class="hw-key ${state.hw === h ? 'active' : ''}" data-hw="${esc(h)}"><span>${esc(h)}</span><span class="n mono">${hwCounts[h]}</span></button>`
    ).join('');
    $('#mob-hw-bar').innerHTML = HARDWARE_LIST.map(h =>
      `<button class="mob-hw-btn ${state.hw === h ? 'active' : ''}" data-hw="${esc(h)}">${esc(h)} <span class="mono" style="opacity:.7">${hwCounts[h]}</span></button>`
    ).join('');
    $('#rail-hw-reset').hidden = !state.hw;
    renderNodeTelemetry();
  }

  function renderRadarView() {
    const list = filteredRadar();
    const w = WEEKLY_EDITIONS[0];
    const fTags = [];
    if (state.hw) fTags.push(`<span class="f-tag mono">HW: ${esc(state.hw)} <button data-clear="hw" aria-label="清除硬件筛选">${ph('close', 11)}</button></span>`);
    if (state.offlineOnly) fTags.push(`<span class="f-tag">仅纯离线 <button data-clear="offline" aria-label="清除纯离线筛选">${ph('close', 11)}</button></span>`);
    if (state.vibeOnly) fTags.push(`<span class="f-tag">Vibe / MCP <button data-clear="vibe" aria-label="清除 Vibe 筛选">${ph('close', 11)}</button></span>`);
    if (state.query.trim()) fTags.push(`<span class="f-tag">搜索：${esc(state.query.trim())} <button data-clear="query" aria-label="清除搜索词">${ph('close', 11)}</button></span>`);

    const hasTracked = list.some(p => p.velocity_mode === 'tracked');
    const col4Head = hasTracked ? '7 日增速 · 星标' : '冷启动增速 · 星标';
    const footRight = hasTracked
      ? `HK1 BOX 真实时序快照 · 连续 ${META?.node?.snapshot_days || 0} 天`
      : '冷启动模式：按星标与建仓天数估算日均增速（接入 HK1 Box 快照 5 天后切换为真实 7 日增量柱形）';

    return `
      <div class="page-head">
        <div>
          <h1>雷达发现</h1>
          <p>面向端侧 AI 与智能硬件开发者的开源情报雷达：优先呈现近期冒头与好玩的新星，明确标注离线属性与板卡门槛。</p>
        </div>
      </div>

      <div class="controls-bar">
        <div class="seg-tabs" role="tablist">
          <button class="seg-tab ${state.subTab === 'trending' ? 'active' : ''}" data-sub="trending">${ph('trend_up', 14)} 本周飙升</button>
          <button class="seg-tab ${state.subTab === 'fresh' ? 'active' : ''}" data-sub="fresh">近期新开源</button>
          <button class="seg-tab ${state.subTab === 'featured' ? 'active' : ''}" data-sub="featured">编辑精选</button>
        </div>
        <div class="controls-right">
          <span class="meta-count mono">${list.length} / ${RADAR_DATA.length} REPOS</span>
          <span class="sel-box">
            <select id="sort-select" aria-label="排序方式">
              <option value="rising" ${state.sort === 'rising' ? 'selected' : ''}>按飙升指数</option>
              <option value="created" ${state.sort === 'created' ? 'selected' : ''}>按最新开源</option>
              <option value="stars" ${state.sort === 'stars' ? 'selected' : ''}>按星标总数</option>
              <option value="pushed" ${state.sort === 'pushed' ? 'selected' : ''}>按最近活跃</option>
            </select>
          </span>
        </div>
      </div>

      <div class="cat-tabs" role="tablist">${CATEGORIES.map(c => `<button class="cat-tab ${state.cat === c.id ? 'active' : ''}" data-cat="${c.id}">${c.name}</button>`).join('')}</div>

      ${w && !fTags.length && state.cat === 'all' && state.subTab === 'trending' ? `
        <a class="weekly-strip" href="#weekly/${esc(w.id)}" data-open-weekly="${esc(w.id)}">
          <div class="weekly-strip-left">
            <span class="issue-tag mono">WEEKLY #${String(w.issue_no).padStart(2, '0')} · ${esc(w.date)}</span>
            <span class="weekly-strip-title">${esc(w.title)}</span>
          </div>
          <span class="weekly-strip-cta">阅读本期 ${w.repo_ids.length} 项精选 ${ph('arrow_right', 13)}</span>
        </a>` : ''}

      ${fTags.length ? `<div class="filter-row">${fTags.join('')}<button class="btn btn-sm" data-clear="all">重置筛选</button></div>` : ''}

      ${list.length ? `
        <div class="ledger">
          <div class="ledger-head mono">
            <span>#</span>
            <span>项目与一句话定位</span>
            <span>运行模式 / 硬件门槛</span>
            <span class="right">${col4Head}</span>
          </div>
          ${list.map((p, i) => renderLedgerRow(p, i, false)).join('')}
          <div class="ledger-foot mono">
            <span>UPDATED: ${esc((META?.updated_at || '').slice(0, 16).replace('T', ' '))}</span>
            <span>${footRight}</span>
          </div>
        </div>` : `<div class="empty-sheet"><h3>没有符合当前组合条件的项目</h3><p>试试取消硬件或“仅纯离线”限制，或切换其他赛道。</p><button class="btn btn-primary" data-clear="all">重置全部筛选</button></div>`}`;
  }

  function renderWeeklyView() {
    if (!WEEKLY_EDITIONS.length) {
      return `<div class="empty-sheet"><h3>暂无雷达周刊</h3><p>创刊号整理中。</p></div>`;
    }
    const w = WEEKLY_EDITIONS.find(x => x.id === state.weeklyId) || WEEKLY_EDITIONS[0];
    const items = (w.repo_ids || []).map(findProject).filter(Boolean);
    return `
      <div class="page-head">
        <div>
          <h1>雷达周刊</h1>
          <p>每周一期精选微刊，从端侧开源仓库中提炼最值得动手复刻或研读源码的前沿新星。</p>
        </div>
        <div style="display:flex;gap:8px">
          <button class="btn" id="btn-share-weekly" data-wid="${esc(w.id)}">${ph('link', 14)} 复制链接</button>
          <button class="btn btn-primary" id="btn-rss-weekly">${ph('rss', 14)} 订阅周刊 RSS</button>
        </div>
      </div>
      ${WEEKLY_EDITIONS.length > 1 ? `
        <div class="cat-tabs">${WEEKLY_EDITIONS.map(ed =>
          `<button class="cat-tab ${ed.id === w.id ? 'active' : ''}" data-open-weekly="${esc(ed.id)}">#${String(ed.issue_no).padStart(2, '0')} · ${esc(ed.date)}</button>`
        ).join('')}</div>` : ''}
      <div class="weekly-doc">
        <div class="weekly-masthead">
          <div class="mono" style="font-size:12px;color:var(--signal);font-weight:700">ISSUE #${String(w.issue_no).padStart(2, '0')} · ${esc(w.date)} · 收录 ${items.length} 项</div>
          <h2>${esc(w.title)}</h2>
          <p>${esc(w.intro)}</p>
        </div>
        ${items.map((p, i) => {
          const mode = RUN_MODES[p.run_mode] || RUN_MODES.offline;
          return `<article class="weekly-row" data-open="${esc(p.id)}" tabindex="0" role="button">
            <div class="col-idx mono top3">${String(i + 1).padStart(2, '0')}</div>
            <div class="col-main">
              <div class="title-line"><span class="repo-title">${esc(p.title)}</span><span class="repo-slug mono">${esc(p.id)}</span></div>
              <p class="repo-hook" style="color:var(--ink);font-weight:500">${esc(p.one_liner)}</p>
              ${p.editor_note ? `<p style="margin:0 0 8px;font-size:13px;color:var(--ink-3)">编者按：${esc(p.editor_note)}</p>` : ''}
              <div class="inline-meta mono">
                <span class="mode-line ${mode.isOffline ? 'offline' : ''}">${mode.short}</span>
                <span>·</span><span>${esc((p.hw || []).join(' / '))}</span>
                <span>·</span><span>${esc(p.hw_req || '未注明')}</span>
              </div>
            </div>
            <div class="col-vel">
              <div class="vel-stars mono">${ph('star', 13)} ${fmtStars(p.stars)}</div>
              <span class="mono" style="font-size:12px;color:var(--signal);font-weight:600">查看规格 →</span>
            </div>
          </article>`;
        }).join('')}
      </div>`;
  }

  function renderFoundationsView() {
    const q = state.query.trim();
    const groups = FOUNDATIONS_DATA.map(g => ({
      ...g,
      items: g.items.filter(p =>
        (!state.hw || matchesHw(p.hw, state.hw)) &&
        (!state.offlineOnly || p.run_mode === 'offline') &&
        (!state.vibeOnly || p.vibe_coding || p.cat === 'vibe-hw') &&
        matchQuery(p, q)
      )
    })).filter(g => g.items.length);

    return `
      <div class="page-head">
        <div>
          <h1>常青基建与版本动态</h1>
          <p>与首页“前沿新星”彻底解耦：收纳端侧 AI 长期依赖的核心推理引擎、语音框架与硬件调试底座，持续跟踪稳定版 Release。</p>
        </div>
      </div>
      ${groups.length ? groups.map(g => `
        <section class="found-sec">
          <h2>${esc(g.group)} <span class="mono" style="font-size:12px;color:var(--ink-3)">(${g.items.length})</span></h2>
          <div class="ledger">
            <div class="ledger-head mono"><span>#</span><span>基建项目与定位</span><span>运行模式 / 硬件支持</span><span class="right">版本日期 · 星标</span></div>
            ${g.items.map((p, i) => renderLedgerRow(p, i, true)).join('')}
          </div>
        </section>`).join('') : `<div class="empty-sheet"><h3>没有匹配的常青基建</h3><p>试试清除搜索词或左侧硬件筛选。</p><button class="btn btn-primary" data-clear="all">重置筛选</button></div>`}`;
  }

  function renderFavoritesView() {
    const list = allProjects().filter(p => state.favorites.has(p.id) && matchQuery(p, state.query));
    return `
      <div class="page-head">
        <div>
          <h1>本地收藏</h1>
          <p>保存在浏览器 localStorage，无需登录账号；支持导出与导入 JSON 备份文件，跨设备随时恢复。</p>
        </div>
        <div style="display:flex;gap:8px">
          <button class="btn" id="btn-export-fav">${ph('download', 14)} 导出 JSON</button>
          <button class="btn" id="btn-import-fav">${ph('upload', 14)} 导入 JSON</button>
        </div>
      </div>
      ${list.length ? `<div class="ledger"><div class="ledger-head mono"><span>#</span><span>收藏项目</span><span>运行模式 / 硬件门槛</span><span class="right">脉冲 · 星标</span></div>${list.map((p, i) => renderLedgerRow(p, i, !RADAR_DATA.some(r => r.id === p.id))).join('')}</div>` : `<div class="empty-sheet"><h3>当前还没有收藏项目</h3><p>点击任意条目右侧的书签按钮，把打算在开发板上试跑的候选项目存进这里。</p><button class="btn btn-primary" data-nav="radar">返回雷达发现</button></div>`}`;
  }

  function openDrawer(id) {
    const p = findProject(id);
    if (!p) return;
    state.drawerId = p.id;
    try { if (location.hash !== '#p/' + p.id) history.replaceState(null, '', '#p/' + p.id); } catch {}

    const mode = RUN_MODES[p.run_mode] || RUN_MODES.offline;
    const saved = state.favorites.has(p.id);
    const isR = RADAR_DATA.some(r => r.id === p.id);
    const prov = p.curation_badge === 'editor_pick'
      ? (isR ? '站长编辑精选' : '常青基建底座')
      : p.curation_badge === 'freshrss_pick'
        ? 'FreshRSS 标星收录'
        : 'AI 精读 README 提取';

    $('#drawer-slug').textContent = `SPEC // ${p.id}`;
    $('#drawer-share').innerHTML = `${ph('link', 13)} 分享`;
    $('#drawer-save').innerHTML = `${ph(saved ? 'bookmark_fill' : 'bookmark', 13)} ${saved ? '已收藏' : '收藏'}`;
    $('#drawer-save').className = 'btn btn-sm' + (saved ? ' btn-primary' : '');

    const isTracked = isR && p.velocity_mode === 'tracked' && p.daily_bars?.length;
    let velBody = '';
    if (isTracked) {
      velBody = `
        <div style="margin:6px 0 8px">${microBarsSvg(p.daily_bars, 500, 46, true)}</div>
        <div class="mono" style="display:flex;justify-content:space-between;font-size:11px;color:var(--ink-3)">
          <span>D-${p.daily_bars.length}</span>
          <span>HK1 Box 真实每日星标净增分布</span>
          <span>TODAY</span>
        </div>`;
    } else if (isR) {
      velBody = `<div style="font-size:12px;color:var(--ink-3)">当前处于冷启动阶段（日均估算 +${fmtVel(p.daily_velocity || 0)} ★/天）；接入 HK1 Box 连续 5 天快照后将自动展示真实 7 日星标净增柱形。</div>`;
    } else {
      velBody = `<div style="font-size:12px;color:var(--ink-3)">常青基建按官方稳定版 Release 与活跃推送跟踪。</div>`;
    }

    const releaseUrl = p.release?.url || (p.release ? `https://github.com/${p.id}/releases/tag/${p.release.tag}` : '');

    $('#drawer-scroll').innerHTML = `
      <h2 class="drawer-title" id="drawer-title">${esc(p.title)}</h2>
      <div class="drawer-meta mono">
        <span>${esc(p.language || '—')}</span><span>·</span>
        <span>LICENSE: ${esc(p.license || '未注明')}</span><span>·</span>
        <span>CREATED ${esc(p.created || '—')}</span><span>·</span>
        <span>PUSHED ${esc(p.pushed || '—')}</span>
      </div>

      <div class="vel-box">
        <div class="vel-box-head mono">
          <div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap">
            <span class="big-stars">${ph('star', 17)} ${Number(p.stars || 0).toLocaleString()}</span>
            ${isTracked && p.delta_7d ? `<span style="font-size:13px;font-weight:700;color:var(--signal)">+${p.delta_7d} / 7D</span>` : (isR && p.daily_velocity ? `<span style="font-size:13px;font-weight:700;color:var(--signal)">日均 +${fmtVel(p.daily_velocity)}</span>` : '')}
            ${p.release ? `<span class="stamp stamp-rel">${esc(p.release.tag)} · ${esc(p.release.date)}</span>` : ''}
          </div>
          ${p.rising_score ? `<span style="font-size:11.5px;color:var(--ink-3)">RISING ${p.rising_score}</span>` : ''}
        </div>
        ${velBody}
      </div>

      ${p.editor_note ? `<div class="ed-box"><div class="ed-box-title mono">EDITOR NOTE</div><div>${esc(p.editor_note)}</div></div>` : ''}

      <div class="d-sec">
        <h3>核心定位</h3>
        <p style="color:var(--ink);font-weight:600;margin-bottom:7px">${esc(p.one_liner)}</p>
        <p>${esc(p.summary)}</p>
      </div>

      ${p.highlights?.length ? `<div class="d-sec"><h3>工程看点</h3><ul class="d-list">${p.highlights.map(h => `<li>${esc(h)}</li>`).join('')}</ul></div>` : ''}

      <div class="d-sec">
        <h3>硬件与部署参数表</h3>
        <table class="spec-table">
          <tr><th>支持芯片 / 平台</th><td class="mono">${esc((p.hw || []).join(' / '))}</td></tr>
          <tr><th>运行模式</th><td><span class="mode-line ${mode.isOffline ? 'offline' : ''}">${mode.isOffline ? ph('wifi_slash', 13) : ''}${mode.label}</span> <span style="color:var(--ink-3);font-size:12px">（${mode.desc}）</span></td></tr>
          <tr><th>硬件 / 内存门槛</th><td class="mono">${esc(p.hw_req || '未注明')}</td></tr>
          <tr><th>Vibe / MCP 协同</th><td>${p.vibe_coding ? '支持 MCP / AI 编程助手硬件工作流' : '常规嵌入式开发流程'}</td></tr>
          <tr><th>信息来源</th><td>${prov}（实机烧录前请核对仓库文档）</td></tr>
        </table>
      </div>

      <div class="d-sec">
        <h3>上手第一步与避坑</h3>
        <p>${esc(p.tip)}</p>
      </div>

      ${p.original_desc ? `<details class="orig"><summary>展开 GitHub 原始简介</summary><p class="mono">${esc(p.original_desc)}</p></details>` : ''}`;

    $('#drawer-foot').innerHTML = `
      <a class="btn btn-primary" href="https://github.com/${esc(p.id)}" target="_blank" rel="noopener" style="flex:1">打开 GitHub 仓库 ${ph('ext', 14)}</a>
      <button class="btn" id="drawer-clone">${ph('copy', 14)} 复制 git clone</button>
      ${p.release ? `<a class="btn mono" href="${esc(releaseUrl)}" target="_blank" rel="noopener">${ph('tag', 13)} ${esc(p.release.tag)}</a>` : ''}`;

    $('#drawer-mask').classList.add('open');
    $('#drawer').classList.add('open');
  }

  function closeDrawer() {
    state.drawerId = null;
    $('#drawer-mask').classList.remove('open');
    $('#drawer').classList.remove('open');
    try { if (location.hash.startsWith('#p/')) history.replaceState(null, '', '#' + state.view); } catch {}
  }

  function openModal(title, body) {
    $('#modal-box').innerHTML = `<div class="modal-head"><h2>${title}</h2><button class="btn btn-icon btn-sm" id="modal-close" aria-label="关闭">${ph('close', 14)}</button></div><div>${body}</div>`;
    $('#modal-mask').classList.add('open');
  }
  const closeModal = () => $('#modal-mask').classList.remove('open');

  function showRss() {
    openModal('订阅 Edge Radar（RSS / OPML）', `
      <p style="margin:0 0 10px;font-size:13.5px;color:var(--ink-2)">原有订阅地址永久兼容，同时新增每周一期的低噪「雷达周刊」独立订阅源。</p>
      <div class="mono" style="font-size:11.5px;color:var(--ink-3);margin-top:8px">RADAR FEED（兼容旧版）</div>
      <div class="code-row mono"><span>https://rss.chenpinyi.tech/projects.xml</span><button class="btn btn-sm" data-copy="https://rss.chenpinyi.tech/projects.xml">复制</button></div>
      <div class="mono" style="font-size:11.5px;color:var(--ink-3);margin-top:8px">WEEKLY DIGEST（每周精选）</div>
      <div class="code-row mono"><span>https://rss.chenpinyi.tech/weekly.xml</span><button class="btn btn-sm" data-copy="https://rss.chenpinyi.tech/weekly.xml">复制</button></div>
      <div class="mono" style="font-size:11.5px;color:var(--ink-3);margin-top:8px">OPML（含核心基建 Release 源）</div>
      <div class="code-row mono"><span>https://rss.chenpinyi.tech/edge.opml</span><button class="btn btn-sm" data-copy="https://rss.chenpinyi.tech/edge.opml">复制</button></div>`);
  }

  function showArch() {
    openModal('HK1 Box 后台数据工厂 · 架构说明', `
      <p style="margin:0 0 12px;font-size:13.5px;color:var(--ink-2)">动静分离架构：闲置 Android 9 机顶盒承担后台采集、时序追踪与内网审核，GitHub Pages 负责公网零运维静态分发。</p>
      <table class="spec-table">
        <tr><th>采集源</th><td>GitHub 分赛道端侧定向查询 + 本机 FreshRSS 标星只读桥接 + GitHub Issue 社区投稿</td></tr>
        <tr><th>时序趋势</th><td>本地 SQLite 每日记录星标快照，5 天后自动产出真实 7 日净增与飙升指数</td></tr>
        <tr><th>AI 清洗</th><td>两级省钱漏斗 + OpenAI-Compatible API 精读 README，严控噪声与机械模板腔</td></tr>
        <tr><th>断电容灾</th><td>若 HK1 Box 离线超 36 小时，GitHub Actions 哨兵自动接管元数据与版本刷新</td></tr>
      </table>`);
  }

  function showSubmit() {
    openModal('向 Edge Radar 推荐开源项目', `
      <p style="margin:0 0 12px;font-size:13.5px;color:var(--ink-2)">免登录注册。通过 GitHub Issue 模板提交仓库后，后台管线将自动拉取并生成硬件参数卡片。</p>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:14px">
        <button class="btn" id="modal-cancel">取消</button>
        <a class="btn btn-primary" href="https://github.com/h1vsyi/edge-radar/issues/new?template=submit-project.yml" target="_blank" rel="noopener">前往 GitHub 填写推荐单 ${ph('ext', 14)}</a>
      </div>`);
  }

  function closeRail() {
    $('#rail').classList.remove('open');
    $('#rail-backdrop').classList.remove('open');
  }

  function render() {
    $('#app').dataset.theme = state.theme;
    $('#btn-theme').innerHTML = ph(state.theme === 'dark' ? 'sun' : 'moon', 16);
    $('#sw-offline').classList.toggle('on-cobalt', state.offlineOnly);
    $('#sw-offline').setAttribute('aria-pressed', state.offlineOnly);
    $('#sw-vibe').classList.toggle('on-ink', state.vibeOnly);
    $('#sw-vibe').setAttribute('aria-pressed', state.vibeOnly);

    renderRail();
    const main = $('#main-content');
    if (state.view === 'radar') main.innerHTML = renderRadarView();
    else if (state.view === 'weekly') main.innerHTML = renderWeeklyView();
    else if (state.view === 'foundations') main.innerHTML = renderFoundationsView();
    else main.innerHTML = renderFavoritesView();

    const sel = $('#sort-select');
    if (sel) sel.onchange = e => { state.sort = e.target.value; render(); };
  }

  function handleHash() {
    const h = location.hash || '';
    if (h.startsWith('#p/')) {
      const id = decodeURIComponent(h.slice(3));
      if (findProject(id)) openDrawer(id);
    } else if (h.startsWith('#weekly/')) {
      state.view = 'weekly';
      state.weeklyId = decodeURIComponent(h.slice(8));
      render();
    } else if (h === '#weekly') {
      state.view = 'weekly';
      render();
    } else if (h === '#foundations') {
      state.view = 'foundations';
      render();
    } else if (h === '#favorites') {
      state.view = 'favorites';
      render();
    }
  }

  document.addEventListener('click', e => {
    const sv = e.target.closest('[data-save]');
    if (sv) {
      e.stopPropagation();
      const id = sv.dataset.save;
      if (state.favorites.has(id)) { state.favorites.delete(id); toast('已取消收藏'); }
      else { state.favorites.add(id); toast('已加入收藏'); }
      persistFavs();
      render();
      if (state.drawerId === id) openDrawer(id);
      return;
    }

    const ow = e.target.closest('[data-open-weekly]');
    if (ow) {
      e.preventDefault();
      state.view = 'weekly';
      state.weeklyId = ow.dataset.openWeekly;
      try { history.replaceState(null, '', '#weekly/' + state.weeklyId); } catch {}
      closeDrawer();
      closeRail();
      render();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const nv = e.target.closest('[data-nav]');
    if (nv) {
      e.preventDefault();
      state.view = nv.dataset.nav;
      try { history.replaceState(null, '', '#' + state.view); } catch {}
      closeDrawer();
      closeRail();
      render();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const sub = e.target.closest('[data-sub]');
    if (sub) { state.subTab = sub.dataset.sub; render(); return; }

    const cat = e.target.closest('[data-cat]');
    if (cat) { state.cat = cat.dataset.cat; render(); return; }

    const hw = e.target.closest('[data-hw]');
    if (hw) {
      state.hw = state.hw === hw.dataset.hw ? '' : hw.dataset.hw;
      if (state.view === 'weekly') state.view = 'radar';
      closeRail();
      render();
      return;
    }

    const clr = e.target.closest('[data-clear]');
    if (clr) {
      const k = clr.dataset.clear;
      if (k === 'hw') state.hw = '';
      else if (k === 'offline') state.offlineOnly = false;
      else if (k === 'vibe') state.vibeOnly = false;
      else if (k === 'query') { state.query = ''; $('#search-input').value = ''; }
      else { state.cat = 'all'; state.hw = ''; state.offlineOnly = false; state.vibeOnly = false; state.query = ''; $('#search-input').value = ''; }
      render();
      return;
    }

    const op = e.target.closest('[data-open]');
    if (op) { openDrawer(op.dataset.open); return; }

    const cp = e.target.closest('[data-copy]');
    if (cp) { navigator.clipboard?.writeText(cp.dataset.copy).then(() => toast('已复制到剪贴板')).catch(() => toast('请手动复制')); return; }

    if (e.target.closest('#rail-hw-reset')) { state.hw = ''; render(); return; }
    if (e.target.closest('#rail-rss-btn') || e.target.closest('#btn-rss-weekly')) return showRss();
    if (e.target.closest('#rail-arch-btn')) return showArch();
    if (e.target.closest('#btn-submit')) return showSubmit();
    if (e.target.closest('#modal-close') || e.target.closest('#modal-cancel') || e.target === $('#modal-mask')) return closeModal();
    if (e.target.closest('#drawer-close') || e.target === $('#drawer-mask')) return closeDrawer();
    if (e.target.closest('#btn-mob-menu')) { $('#rail').classList.add('open'); $('#rail-backdrop').classList.add('open'); return; }
    if (e.target === $('#rail-backdrop')) return closeRail();

    if (e.target.closest('#drawer-save') && state.drawerId) {
      const id = state.drawerId;
      if (state.favorites.has(id)) { state.favorites.delete(id); toast('已取消收藏'); }
      else { state.favorites.add(id); toast('已加入收藏'); }
      persistFavs();
      render();
      openDrawer(id);
      return;
    }
    if (e.target.closest('#drawer-share') && state.drawerId) {
      const base = /^https?:/.test(location.protocol) ? (location.origin + location.pathname) : 'https://rss.chenpinyi.tech/';
      const link = base + '#p/' + state.drawerId;
      navigator.clipboard?.writeText(link).then(() => toast('已复制直达链接')).catch(() => toast(link));
      return;
    }
    if (e.target.closest('#drawer-clone') && state.drawerId) {
      const cmd = `git clone https://github.com/${state.drawerId}.git`;
      navigator.clipboard?.writeText(cmd).then(() => toast('已复制 git clone 命令')).catch(() => toast(cmd));
      return;
    }
    const swk = e.target.closest('#btn-share-weekly');
    if (swk) {
      const base = /^https?:/.test(location.protocol) ? (location.origin + location.pathname) : 'https://rss.chenpinyi.tech/';
      const link = base + '#weekly/' + (swk.dataset.wid || '');
      navigator.clipboard?.writeText(link).then(() => toast('已复制周刊链接')).catch(() => toast(link));
      return;
    }
    if (e.target.closest('#btn-export-fav')) {
      const blob = new Blob([JSON.stringify({ exported_at: new Date().toISOString(), favorites: [...state.favorites] }, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'edge-radar-favorites.json';
      a.click();
      toast('已导出收藏 JSON');
      return;
    }
    if (e.target.closest('#btn-import-fav')) return $('#import-file').click();
  });

  $('#btn-theme').onclick = () => {
    state.theme = state.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('er-v2-theme', state.theme); } catch {}
    render();
  };
  $('#sw-offline').onclick = () => {
    state.offlineOnly = !state.offlineOnly;
    if (state.view === 'weekly') state.view = 'radar';
    render();
  };
  $('#sw-vibe').onclick = () => {
    state.vibeOnly = !state.vibeOnly;
    if (state.view === 'weekly') state.view = 'radar';
    render();
  };
  $('#search-input').oninput = e => {
    state.query = e.target.value;
    if (state.view === 'weekly') state.view = 'radar';
    render();
  };
  $('#import-file').onchange = async e => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const d = JSON.parse(await f.text());
      const ids = Array.isArray(d) ? d : d.favorites;
      if (Array.isArray(ids)) {
        ids.forEach(i => state.favorites.add(i));
        persistFavs();
        render();
        toast(`已导入 ${ids.length} 条收藏`);
      }
    } catch { toast('JSON 格式无效'); }
    e.target.value = '';
  };

  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      $('#search-input').focus();
      $('#search-input').select();
    } else if (e.key === '/' && document.activeElement !== $('#search-input') && document.activeElement?.tagName !== 'TEXTAREA') {
      e.preventDefault();
      $('#search-input').focus();
    } else if (e.key === 'Escape') {
      if ($('#modal-mask').classList.contains('open')) closeModal();
      else if (state.drawerId) closeDrawer();
      else closeRail();
    } else if (e.key === 'Enter' && e.target.closest?.('[data-open]')) {
      openDrawer(e.target.closest('[data-open]').dataset.open);
    }
  });

  window.addEventListener('hashchange', handleHash);

  /* Static Control Icons */
  $('#btn-mob-menu').innerHTML = ph('menu', 16);
  $('#ico-search').innerHTML = ph('search', 15);
  $('#sw-offline').innerHTML = `${ph('wifi_slash', 14)}<span class="switch-label">纯离线</span>`;
  $('#sw-vibe').innerHTML = `${ph('terminal', 14)}<span class="switch-label">Vibe / MCP</span>`;
  $('#btn-submit').innerHTML = `${ph('plus', 14)}<span class="submit-text">推荐项目</span>`;
  $('#rail-rss-btn').innerHTML = `${ph('rss', 13)} RSS / OPML`;
  $('#drawer-close').innerHTML = ph('close', 14);

  async function init() {
    try {
      const [meta, radar, foundations, weekly] = await Promise.all([
        fetch('data/meta.json').then(r => { if (!r.ok) throw new Error('meta.json'); return r.json(); }),
        fetch('data/radar.json').then(r => { if (!r.ok) throw new Error('radar.json'); return r.json(); }),
        fetch('data/foundations.json').then(r => { if (!r.ok) throw new Error('foundations.json'); return r.json(); }),
        fetch('data/weekly.json').then(r => { if (!r.ok) throw new Error('weekly.json'); return r.json(); })
      ]);
      META = meta;
      RADAR_DATA = radar;
      FOUNDATIONS_DATA = foundations;
      WEEKLY_EDITIONS = weekly;
      render();
      handleHash();
    } catch (err) {
      $('#main-content').innerHTML = `<div class="empty-sheet"><h3>数据加载失败</h3><p class="mono">${esc(err.message || err)}</p><p>请通过本地 HTTP 服务打开（例如 <span class="mono">python3 -m http.server 8097 --directory docs</span>）。</p></div>`;
    }
  }

  init();
})();
