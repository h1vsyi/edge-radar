'use strict';
const main = document.querySelector('main');
const search = document.querySelector('#search');
const esc = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const pad = n => String(n).padStart(2, '0');
const paths = {
  left:'M20 12H4m7-7-7 7 7 7', right:'M4 12h16m-7-7 7 7-7 7',
  out:'M5 19 19 5M6 5h13v13', plus:'M4 12h16M12 4v16',
  chip:'M5 5h14v14H5zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  play:'M5 3v18l15-9z', star:'m12 2 3 6.5 7 1-5 5 1 7-6-3.4-6 3.4 1-7-5-5 7-1z'
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
const colors = {'智能硬件':'pink','语音交互':'mint','端侧推理':'blue','机器视觉':'coral','开发工具':'yellow'};
const tags = p => `<span class="tag ${colors[p.category] || ''}">${esc(p.category)}</span>` +
  p.chips.map(c => `<span class="tag">${esc(c)}</span>`).join('');
const cache = new Map();
async function get(key) {
  if (!cache.has(key)) {
    const res = await fetch(`data/${key}.json`, {cache:'no-cache'});
    if (!res.ok) throw Error(res.status);
    cache.set(key, await res.json());
  }
  return cache.get(key);
}

function pager(dates, i) {
  const link = (date, text) => date
    ? `<a class="key" href="#issue/${esc(date)}">${text}</a>`
    : `<span class="key" aria-disabled="true">${text}</span>`;
  return `<div class="pager">${link(dates[i+1], icon('left')+'上一期')}${link(dates[i-1], '下一期'+icon('right'))}</div>`;
}
// A missing external illustration must never hide or block the article.
main.addEventListener('error', event => {
  if (event.target.matches?.('.illustration img')) event.target.closest('figure').remove();
}, true);

function illustration(p) {
  if (!p.image) return '';
  const {url, width, height, alt} = p.image;
  if (!url.startsWith('https://raw.githubusercontent.com/' + p.repo + '/')) return '';
  return `<figure class="illustration ${width < height ? 'portrait' : ''}">
    <a href="${esc(url)}" target="_blank" rel="noopener noreferrer" aria-label="查看${esc(p.title)}的原图">
      <img src="${esc(url)}" loading="lazy" decoding="async" referrerpolicy="no-referrer"
           width="${Number(width)}" height="${Number(height)}" alt="${esc(alt || p.title + ' 的项目配图')}">
    </a>
    <figcaption>${esc(alt || p.repo)} · <a href="https://github.com/${esc(p.repo)}#readme" target="_blank" rel="noopener noreferrer">原图出处</a></figcaption>
  </figure>`;
}
function card(p, i) {
  const link = `href="https://github.com/${esc(p.repo)}" target="_blank" rel="noopener noreferrer"`;
  return `<article class="paper pick" tabindex="-1" id="pick-${i+1}">
    <div class="meta"><b class="number">${pad(i+1)}</b>${tags(p)}
      <span class="stars" title="收录时的星标数">${icon('star')}${p.stars.toLocaleString('en-US')}</span>
    </div>
    <h2><a ${link}>${esc(p.title)}</a></h2>
    <div class="slug">${esc(p.repo)}</div>
    <p class="hook">${esc(p.hook)}</p>
    <div class="story">
      ${illustration(p)}
      <p>${esc(p.review)}</p>
      ${p.detail ? `<p>${esc(p.detail)}</p>` : ''}
    </div>
    <dl><dt>${icon('chip')}适用硬件</dt><dd>${esc(p.hardware)}</dd>
    <dt>${icon('play')}上手建议</dt><dd>${esc(p.start)}</dd></dl>
    <div class="actions">
      <details><summary>${icon('plus')}核心看点 <span>${pad(p.points.length)}</span></summary>
      <ul>${p.points.map(s=>`<li>${esc(s)}</li>`).join('')}</ul></details>
      <a class="key pink" ${link}>查看 GitHub ${icon('out')}</a>
    </div></article>`;
}
function edition(issue, dates, i) {
  const no = dates.length-i;
  const day = '日一二三四五六'[new Date(issue.date).getUTCDay()];
  const covers = {'2026-12-27':'voice','2026-12-28':'wand','2026-12-29':'bird'};
  const art = covers[issue.date] || (issue.items[0].category === '语音交互' ? 'voice' : 'radio');
  document.title = issue.title + ' · Edge Radar';
  return `<section class="paper cover">
    <div class="strip">
      <div><b>第 ${String(no).padStart(3,'0')} 期</b> <time>${esc(issue.date)}</time> 周${day}</div>
      ${pager(dates,i)}
    </div>
    <div class="intro">
      <img src="assets/${art}.svg" alt="" width="166" height="142">
      <h1>${esc(issue.title)}</h1><p>${esc(issue.lead)}</p>
    </div>
    </section>
    <div class="rule">本期精选 <b>${issue.items.length} 项</b></div>
    ${issue.items.map(card).join('')}
    <div class="bottom">${pager(dates,i)}<a class="key yellow" href="#archive">往期归档 ${icon('right')}</a></div>`;
}

function archive(issues) {
  document.title = '往期归档 · Edge Radar';
  const all = issues.flatMap(issue=>issue.items);
  function options(list) {
    return [...new Set(list)].map(v=>`<option>${esc(v)}</option>`).join('');
  }
  main.innerHTML = `<section class="paper library">
    <h1>往期归档</h1><p>共 ${issues.length} 期 · ${all.length} 个开源项目</p>
    <form role="search">
      <input type="search" name="q" aria-label="搜索项目" placeholder="搜索项目、芯片或日期…" maxlength="80">
      <select name="category" aria-label="方向"><option value="">全部方向</option>${options(all.map(p=>p.category))}</select>
      <select name="chip" aria-label="芯片"><option value="">全部芯片</option>${options(all.flatMap(p=>p.chips))}</select>
    </form></section>
    <div class="summary"><strong role="status"></strong><button class="reset">清空筛选</button></div>
    <div id="results"></div>`;
  const form = main.querySelector('form');
  const params = new URLSearchParams(location.hash.split('?')[1]);
  for (const input of form.elements) {
    input.value=(params.get(input.name)||'').slice(0,80);
    if (input.selectedIndex === -1) input.selectedIndex=0;
  }
  const reset = main.querySelector('.reset');
  const results = main.querySelector('#results');
  const aliases = {rpi:'树莓派', raspberry:'树莓派', esp:'esp32', asr:'语音', llm:'模型', mcu:'单片机'};
  function filter() {
    const data = new URLSearchParams(new FormData(form));
    const words = data.get('q').trim().toLowerCase().split(/\s+/);
    const category = data.get('category'), chip = data.get('chip');
    for (const key of ['q','category','chip']) if (!data.get(key)) data.delete(key);
    const query = data.toString();
    history.replaceState(null,'','#archive'+(query?'?'+query:''));
    reset.hidden = !query;
    let count = 0;
    const groups = issues.map((issue,i)=>{
      const hits = issue.items.filter(p=>{
        if ((category && category!==p.category) || (chip && !p.chips.includes(chip))) return false;
        const hay = [issue.date, issue.title, ...Object.values(p)].join(' ').toLowerCase();
        return words.every(w=>hay.includes(w) || (aliases[w] && hay.includes(aliases[w])));
      });
      count += hits.length;
      if (!hits.length) return '';
      const url = '#issue/'+esc(issue.date);
      return `<section class="group">
        <h2><time>${esc(issue.date)}</time> 第 ${String(issues.length-i).padStart(3,'0')} 期 <a href="${url}">阅读整期 ${icon('right')}</a></h2>
        <div class="paper">${hits.map(p=>`<a class="result" href="${url}?pick=${issue.items.indexOf(p)+1}">
          <div class="meta">${tags(p)}</div><h3>${esc(p.title)}</h3><p>${esc(p.hook)}</p>
          <div class="slug">${esc(p.repo)} ${icon('right')}</div></a>`).join('')}</div></section>`;
    });
    main.querySelector('[role=status]').textContent = `找到 ${count} 个项目`;
    results.innerHTML = groups.join('') || '<p class="paper empty">没找到匹配项，试试换个关键词或清空筛选。</p>';
  }
  form.oninput = filter;
  form.onsubmit = e=>e.preventDefault();
  reset.onclick = ()=>{form.reset();filter();form.elements.q.focus();};
  filter();
}

let revision = 0, wantSearch = false;
async function route() {
  const current = ++revision;
  const hash = location.hash.split('?')[0];
  const browsing = hash === '#archive';
  document.querySelectorAll('nav a').forEach(a=>{
    if ((a.hash==='#archive')===browsing) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  });
  main.setAttribute('aria-busy','true');
  try {
    if (browsing) {
      const issues = await get('archive');
      if (current!==revision) return;
      archive(issues);
    } else {
      const dates = await get('index');
      const i = hash.startsWith('#issue/') ? dates.indexOf(hash.slice(7)) : 0;
      if (i<0) throw Error('missing');
      const issue = await get('issues/'+dates[i]);
      if (current!==revision) return;
      main.innerHTML = edition(issue, dates, i);
    }
    const pick = new URLSearchParams(location.hash.split('?')[1]).get('pick');
    const target = document.getElementById('pick-'+pick);
    if (target) {
      target.scrollIntoView({block:'start'});
      target.focus({preventScroll:true});
    } else {
      window.scrollTo(0,0);
      (wantSearch && browsing ? main.querySelector('input') : main).focus({preventScroll:true});
    }
  } catch (err) {
    if (current!==revision) return;
    main.innerHTML = `<section class="paper empty" role="alert"><p>${err.message==='missing'?'没有找到这一期。':'日报加载失败，请检查网络后重试。'}</p>
      <a class="key yellow" href="#today">回到今日</a> <button class="key">重新加载</button></section>`;
    main.querySelector('button').onclick = ()=>location.reload();
  } finally {
    if (current===revision) {main.removeAttribute('aria-busy');wantSearch=false;}
  }
}
search.onclick = ()=>{
  const input = main.querySelector('input');
  if (input) {input.scrollIntoView({block:'center'});input.focus();}
  else {wantSearch = true; location.hash='archive';}
};
document.addEventListener('keydown', e=>{
  if (e.metaKey || e.ctrlKey || e.altKey || e.isComposing || e.target.matches('input,select,textarea')) return;
  if (e.key==='ArrowLeft' || e.key==='ArrowRight') {
    const pos = e.key==='ArrowLeft' ? 'first' : 'last';
    main.querySelector(`.strip .pager a:${pos}-child`)?.click();
  }
  if (e.key==='/') {
    e.preventDefault();search.click();
  }
});
// Refresh the latest date when returning to a tab left open overnight.
document.addEventListener('visibilitychange',()=>{
  if (!document.hidden && cache.has('index') && cache.get('index')[0] < new Date(Date.now()+28800000).toISOString().slice(0,10)) {
    cache.delete('index');
    cache.delete('archive');
  }
});
document.querySelectorAll('a[href="#today"],a[href="#archive"]').forEach(a=>{
  a.addEventListener('click', e=>{
    if (a.hash===location.hash && !e.metaKey && !e.ctrlKey) {e.preventDefault();route();}
  });
});
window.addEventListener('hashchange',route);
route();
