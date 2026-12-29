const $=s=>document.querySelector(s),grid=$('#grid'),panel=$('#panel'),modal=$('dialog'),q=$('#q'),hw=$('#hw'),sort=$('#sort')
const paths={
 search:'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0M16 16l6 6',
 rss:'M4 4a16 16 0 0 1 16 16M4 10a10 10 0 0 1 10 10M6 19a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
 chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 sort:'M3 6h12M3 12h9M3 18h6M18 9v11m-4-4 4 4 4-4',
 bookmark:'M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1Z',
 star:'m12 2 3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z',
 compare:'M3 4h7v16H3zM14 4h7v16h-7z',arrow:'M4 12h16m-6-6 6 6-6 6',
 wave:'M2 10v4m4-8v12M10 3v18m4-15v12m4-10v8m4-6v4',
 eye:'M3 8V4h5m8 0h5v4M3 16v4h5m8 0h5v-4M1 12Q12-1 23 12 12 25 1 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 cube:'m12 2 10 5.5v10L12 23 2 17.5v-10ZM2 7.5 12 13l10-5.5M12 13v10M7 5l10 5.5',
 code:'m7 6-6 6 6 6M17 6l6 6-6 6M14 3l-4 18',
 bot:'M4 7h16v13H4zM12 3v4M9 12v2m6-2v2M1 12v4m22-4v4',
 all:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z'}
const icon=(name,size=17)=>'<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[name]+'"/></svg>'
const colors={'全部':['all'],'语音交互':['wave','#007b5b','#dcf8ec'],'视觉感知':['eye','#3c5cc4','#e7edff'],'端侧大模型':['cube','#8752c9','#f0e7ff'],'模型部署':['chip','#ad5d09','#fff0dc'],'AI 开发工具':['code','#136891','#dcf3ff'],'机器人':['bot','#ba456b','#ffebef']}
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const url=p=>'https://github.com/'+p.id
const stars=n=>n>=1000?Number((n/1000).toFixed(1))+'k':n
const clean=s=>s.toLowerCase().replace(/[^a-z0-9\u3400-\u9fff]/g,'')
const aliases={语音:'语音交互 音频 声音 speech voice',视觉:'图像 识别 摄像头 vision',大模型:'llm 本地模型 大语言模型',树莓派:'raspberrypi rpi',ESP32:'esp32s3 esp32p4 esp32c3',模型部署:'模型转换 量化 部署 推理',机器人:'robot 具身',调试:'debug debugger 单片机调试'}
function near(a,b){
 if(a.length<4||Math.abs(a.length-b.length)>1)return false
 let i=0,j=0,e=0
 while(i<a.length&&j<b.length){
  if(a[i]===b[j]){i++;j++;continue}
  if(++e>1)return false
  if(a.length===b.length&&a[i]===b[j+1]&&a[i+1]===b[j]){i+=2;j+=2;continue}
  if(a.length>=b.length)i++
  if(b.length>=a.length)j++
 }
 return e+a.length-i+b.length-j<=1
}
function matches(p,query){
 let src=[p.title,p.id,p.cat,...p.hw,p.summary,p.keywords,p.language,p.tag||''].join(' ')
 const full=clean(src),words=src.toLowerCase().split(/[^a-z0-9]+/)
 return query.toLowerCase().replace(/离线语音/g,'离线 语音').replace(/离线识别/g,'离线 识别').replace(/esp32语音/g,'esp32 语音').split(/\s+/).every(part=>{
  let term=clean(part)
  return full.includes(term)||Object.entries(aliases).some(([k,v])=>v.split(' ').includes(term)&&full.includes(clean(k)))||(/^[a-z0-9]+$/.test(term)&&words.some(w=>near(term,w)))
 })
}
let tab=0,cat='全部',projects=[],releases=[],favorites=new Set(),selection=new Set()
try{favorites=new Set(JSON.parse(localStorage.getItem('edge-saved')||'[]'))}catch{}
function button(action,text,cls='',attr=''){return '<button data-action="'+action+'" class="'+cls+'" '+attr+'>'+text+'</button>'}
function save(p){let on=favorites.has(p.id);return button('save',icon('bookmark',20),'save '+(on?'active':''),'aria-label="'+(on?'取消收藏':'收藏')+esc(p.title)+'" aria-pressed="'+on+'"')}
function compare(p){let on=selection.has(p.id);return button('compare',icon('compare',15)+(on?'已选':'对比'),'compare '+(on?'active':''),'aria-pressed="'+on+'"')}
function tags(p){return '<div class="chips">'+[p.cat,...p.hw].map(x=>'<span>'+esc(x)+'</span>').join('')+'</div>'}
function card(p){
 const [shape,fg,bg]=colors[p.cat]
 return '<article data-id="'+esc(p.id)+'"><div class="top"><div class="symbol" style="background:'+bg+';color:'+fg+'">'+icon(shape,26)+'</div>'+
 button('detail','<strong>'+esc(p.title)+'</strong><span>'+esc(p.id)+'</span>','name')+save(p)+'</div><p>'+esc(p.summary)+'</p>'+tags(p)+
 '<div class="bottom">'+(p.tag?'<a target="_blank" rel="noopener" href="'+esc(p.url)+'">'+esc(p.tag.slice(0,15))+' ↗</a>':'<a href="'+url(p)+'" target="_blank" rel="noopener" title="GitHub 星标 '+p.stars+'">'+icon('star',16)+stars(p.stars)+'</a>')+
 '<span>'+esc(p.tag?p.date:p.language)+'</span>'+compare(p)+button('detail','详情'+icon('arrow',15),'detail')+'</div></article>'
}
function render(){
 document.querySelectorAll('[data-tab]').forEach((b,i)=>{b.classList.toggle('active',tab===i);b.setAttribute('aria-pressed',i===tab)})
 $('#n').textContent=favorites.size||''
 $('#heading').textContent=['项目库','近期版本','我的收藏'][tab]
 $('#order').hidden=tab===1
 document.querySelectorAll('[data-cat]').forEach(b=>{const on=b.dataset.cat===cat;b.classList.toggle('active',on);b.setAttribute('aria-pressed',on)})
 let list=(tab===1?releases:projects).filter(p=>(tab!==2||favorites.has(p.id))&&(cat==='全部'||cat===p.cat)&&(!hw.value||p.hw.includes(hw.value))&&matches(p,q.value))
 if(tab!==1){
  if(sort.selectedIndex===3)list=list.filter(p=>p.stars>=1000)
  if([1,3].includes(sort.selectedIndex))list.sort((a,b)=>b.stars-a.stars)
  if(sort.selectedIndex===2)list.sort((a,b)=>b.date.localeCompare(a.date))
 }
 $('#total').textContent=list.length+(tab===1?' 条 · 每个项目最近一版':' 个项目')+(tab===2?' · 本机保存':'')
 grid.innerHTML=list.map(card).join('')||'<div class="empty">'+(tab===2&&!favorites.size?'点击项目右上角的书签，把想试的项目留在这里。':'没有匹配结果，试试更短的关键词或其他硬件。')+button('reset',tab===2?'发现项目':'清除筛选','primary')+'</div>'
 $('#tray').hidden=!selection.size
 $('#tray').innerHTML='已选 '+selection.size+' / 3'+button('clear','清空')+button('table','查看对比','primary')
}
function show(html,wide=false){
 panel.innerHTML=html;modal.classList.toggle('wide',wide);if(!modal.open)modal.showModal();modal.scrollTop=0
}
function detail(p){
 let r=releases.find(x=>x.id===p.id)
 show('<section data-id="'+p.id+'"><h2>'+esc(p.title)+'</h2><p class="sub">'+esc(p.id)+' · ★ '+p.stars.toLocaleString()+' · '+esc(p.language)+'</p>'+tags(p)+'<h3>能做什么</h3><p>'+esc(p.summary)+'</p><h3>上手建议</h3><p>'+esc(p.tip)+'</p><p class="sub">'+(p.edited?'编辑整理':'按仓库简介自动归类，请核对硬件支持')+' · 最近推送 '+esc(p.date)+'</p><div class="actions"><a target="_blank" rel="noopener" class="primary" href="'+url(p)+'">查看 GitHub ↗</a>'+(r?'<a class="outline" href="'+esc(r.url)+'" target="_blank" rel="noopener">版本 '+esc(r.tag)+' ↗</a>':'')+save(p)+compare(p)+'</div></section>')
}
function table(){
 let rows=projects.filter(p=>selection.has(p.id))
 show('<h2>项目对比</h2><p>硬件标签用于初筛，具体板型请查看仓库说明。</p><div class="scroll"><table>'+Object.entries({'项目':p=>'<a href="'+url(p)+'" target="_blank" rel="noopener">'+esc(p.title)+' ↗</a>','适用硬件':p=>esc(p.hw.join(' · ')),'功能':p=>esc(p.summary),'上手建议':p=>esc(p.tip),'主要语言':p=>esc(p.language),'星标':p=>p.stars.toLocaleString(),'最近推送':p=>esc(p.date)}).map(([k,fn])=>'<tr><th>'+k+'</th>'+rows.map(x=>'<td>'+fn(x)+'</td>').join('')+'</tr>').join('')+'</table></div>',true)
}
function reset(t=0){tab=t;cat='全部';hw.value=q.value='';sort.selectedIndex=0;render()}
document.addEventListener('click',e=>{
 let b=e.target.closest('button')
 if(e.target===modal){modal.close();return}
 if(!b)return
 if(b.dataset.tab!=null)return reset(+b.dataset.tab)
 if(b.dataset.cat){cat=b.dataset.cat;render();return}
 if(b.closest('#hot')){reset();q.value=b.textContent;render();return}
 let id=b.closest('[data-id]')?.dataset.id,p=projects.find(x=>x.id===id)
 switch(b.dataset.action){
 case 'detail':return detail(p)
 case 'reset':return reset()
 case 'save':
  if(favorites.has(id))favorites.delete(id);else favorites.add(id)
  try{localStorage.setItem('edge-saved',JSON.stringify([...favorites]))}catch{alert('浏览器禁止存储，收藏仅本次有效。')}break
 case 'compare':
  if(selection.has(id))selection.delete(id)
  else if(selection.size<3)selection.add(id)
  else return alert('最多同时对比三个项目，请先取消一个。')
  break
 case 'table':return table()
 case 'clear':selection.clear();break
 default:return
 }
 render()
 if(modal.open&&p)detail(p)
})
$('.close').onclick=()=>modal.close()
$('#subscribe').onclick=()=>show('<h2>订阅 Edge Radar</h2><p>复制精选项目的 RSS 地址到 FreshRSS，也可以导入 OPML，分别跟踪各项目的版本。</p><p><a href="projects.xml">https://rss.chenpinyi.tech/projects.xml</a></p><div class="actions"><button class="primary" id="copy">复制 RSS 地址</button><a class="outline" download href="edge.opml">下载 OPML</a></div>')
panel.onclick=async e=>{if(e.target.id==='copy'){try{await navigator.clipboard.writeText('https://rss.chenpinyi.tech/projects.xml');e.target.textContent='已复制'}catch{e.target.textContent='请手动复制上方地址'}}}
$('#about').onclick=()=>show('<h2>筛选规则</h2><p>每天北京时间 06:27 计划抓取 GitHub。手选项目按技术方向收录，兼顾低星、细分的硬件工具。</p><p>自动发现只保留明确提到目标硬件和应用任务、至少 50 星、近 180 天活跃的项目。排除分叉、归档与资源合集，按仓库去重，最多保留 18 个自动候选。</p><p>自动条目的中文说明按关键词生成，未做真机测试。版本动态选取各项目发布源中最近的数字版本，跳过常见预览版和模型文件。收藏仅保存在此浏览器。</p>')
document.addEventListener('keydown',e=>{if(e.key==='/'&&!modal.open&&document.activeElement!==q&&!e.ctrlKey&&!e.metaKey){e.preventDefault();q.focus()}})
q.oninput=hw.onchange=sort.onchange=render
$('#glass').innerHTML=icon('search',22);$('#cpu').innerHTML=icon('chip');$('#sortIcon').innerHTML=icon('sort')
$('#subscribe').insertAdjacentHTML('afterbegin',icon('rss'))
$('#cats').innerHTML=Object.entries(colors).map(([k,v])=>button('category',icon(v[0])+k,'','data-cat="'+k+'"')).join('')
fetch('news.json').then(r=>r.json()).then(data=>{
 projects=data.items
 releases=data.releases.map(r=>({...projects.find(x=>x.id===r.id),...r}))
 for(let name of new Set(projects.flatMap(p=>p.hw)))hw.add(new Option(name,name))
 $('#updated').textContent='每日更新 · '+data.time+' 北京时间'
 render()
}).catch(()=>grid.textContent='暂时无法读取项目，请刷新页面。')
