"""Curated catalog + narrowly matched GitHub projects. No external Python deps."""
import json,datetime as dt,subprocess,sys,re,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
from email.utils import format_datetime

base='https://rss.chenpinyi.tech/'
now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
local='--local' in sys.argv
out=Path('docs')
cache=Path('snapshot.json')
previous=json.loads(cache.read_text()) if cache.exists() else {'items':[]}
old={x['id'].lower():x for x in previous['items']}
def api(path):
 return json.loads(subprocess.check_output(['gh','api',path],timeout=28))
def read(spec):
 name,title,cat,hw,summary,tip,keywords=spec.strip().split('|')
 if local and name.lower() in old:
  row=old[name.lower()].copy()
  row.update(title=title,cat=cat,hw=hw.split(),summary=summary,tip=tip,keywords=keywords,edited=True)
  return row
 try:
  if local:r=json.loads(Path('../meta/'+name.split('/')[1]+'.json').read_text())
  else:r=api('repos/'+name)
  if r['archived'] or r.get('disabled'):return
  return record(r,title,cat,hw,summary,tip,keywords,True)
 except Exception as e:
  print('Using saved profile',name,e)
  return old.get(name.lower())
def record(r,title,cat,hw,summary,tip,keywords,edited):
 name=r['full_name']
 assert re.fullmatch(r'[\w.-]+/[\w.-]+',name)
 return dict(id=name,title=title,cat=cat,hw=hw.split(),summary=summary,tip=tip,keywords=keywords,
  stars=int(r['stargazers_count']),date=r['pushed_at'][:10],language=r['language'] or '—',edited=edited)
# Only match explicit hardware + an identifiable application. Avoid inferring benchmark results.
targets=[('ESP32',r'esp[- ]?32'),('Jetson','jetson'),('RK3588','rk3588'),('树莓派',r'raspberry[ -]?pi'),('STM32','stm32')]
tasks=[
 ('AI 开发工具',r'\bmcp\b.{0,35}(debug|firmware|flash|serial)|(debug|firmware|flash|serial).{0,35}\bmcp\b','通过 MCP 让 AI 编程助手参与{h}固件开发或调试。','确认调试接口和工具权限，先在测试板验证。'),
 ('视觉感知',r'object detection|目标检测','围绕{h}实现目标检测，从图像或视频中定位物体。','查看支持的权重、输入尺寸和摄像头接口。'),
 ('语音交互',r'voice assistant|语音助手','用{h}构建语音助手，让用户通过说话与设备交互。','核对收音硬件，以及识别和对话是否依赖云服务。'),
 ('语音交互',r'speech recognition|speech.to.text|语音识别','为{h}提供语音识别方案，将声音转为文字或控制指令。','先查看语言支持和联网要求。'),
 ('端侧大模型',r'local llm|llm inference|local large language model|本地大模型','探索在{h}上进行本地大语言模型推理，适合评估离线应用。','核对所需内存、模型格式和加速后端。')]
def extra(text):
 features={'offline':'离线模式','wake word':'唤醒词','tts':'语音合成','vad':'人声检测','segmentation':'分割','tensorrt':'TensorRT','onnx':'ONNX','camera':'摄像头','servo':'舵机','esp32-s3':'ESP32-S3','openai':'OpenAI','gemini':'Gemini','arduino':'Arduino','bluetooth':'蓝牙'}
 hits=[v for k,v in features.items() if k in text]
 return ('简介还提到'+'、'.join(hits[:3])+'。') if hits else ''
def classify(r):
 if r.get('fork') or r.get('archived') or r.get('disabled') or r['stargazers_count']<50:return
 if r['pushed_at'][:10]<(now.date()-dt.timedelta(days=180)).isoformat():return
 text=(r.get('description') or '').lower()
 if re.search(r'awesome|curated|collection|bookmark|newsletter|资源汇总|tutorials|cheatsheet',text):return
 for h,rx in targets:
  if re.search(rx,text):
   for cat,pat,desc,tip in tasks:
    if re.search(pat,text):
     return record(r,r['name'],cat,h,desc.format(h=' '+h+' ') + extra(text),tip,' '.join(r.get('topics',[])[:12]),False)
def discover():
 found={}
 for query in ['esp32+voice+assistant','esp32+mcp','jetson+object+detection','rk3588+llm','raspberry+pi+speech+recognition','esp32+object+detection','stm32+speech+recognition','raspberry+pi+local+llm']:
  try:
   for r in api('search/repositories?q='+query+'+in:description+stars:%3E=50+archived:false+fork:false&sort=updated&per_page=25')['items']:
    x=classify(r)
    if x and x['id'].lower() not in items:found[x['id'].lower()]=x
  except Exception as e:print('Search failed',query,e)
 return sorted(found.values(),key=lambda x:x['date'],reverse=True)[:18]
with ThreadPoolExecutor(5) as pool: curated=list(filter(None,pool.map(read,Path('catalog.txt').read_text().splitlines())))
assert len(curated)>=20
items={p['id'].lower():p for p in curated}
auto=[] if local else discover()
if not auto:auto=[x for x in old.values() if not x['edited']]
for x in auto:items.setdefault(x['id'].lower(),x)
projects=list(items.values())
assert all(re.search('[一-龥]',p['summary']) and p['tip'] and p['hw'] for p in projects)
# Fetch official stable release notices independently from project discovery.
def valid_tag(tag):
 return bool(re.fullmatch(r'[vb]?\d+(?:[._-]\d+)*(?:[a-z])?',tag,re.I))
def release(p):
 saved=next((r for r in previous.get('releases',[]) if r['id']==p['id'] and valid_tag(r['tag'])),None)
 if local:return saved
 try:
  xml=subprocess.check_output(['curl','-fsSL','--max-time','14','https://github.com/'+p['id']+'/releases.atom'])
  for e in ET.fromstring(xml).findall('{*}entry'):
   url=e.find('{*}link').get('href')
   if not url.startswith('https://github.com/'+p['id']+'/releases/tag/'): continue
   tag=url.split('/tag/')[-1]
   if not valid_tag(tag):continue
   return dict(id=p['id'],tag=tag[:60],date=e.findtext('{*}updated')[:10],url=url)
 except Exception:pass
 return saved
with ThreadPoolExecutor(5) as pool: releases=sorted(filter(None,pool.map(release,curated)),key=lambda r:r['date'],reverse=True)
data=dict(time=now.strftime('%Y-%m-%d %H:%M'),items=projects,releases=releases)
(out/'news.json').write_text(json.dumps(data,ensure_ascii=False))
feed=ET.Element('rss',version='2.0')
channel=ET.SubElement(feed,'channel')
def fields(parent,**kwargs):
 for k,v in kwargs.items():ET.SubElement(parent,k).text=v
fields(channel,title='Edge Radar · 端侧 AI 开源项目',link=base,description='嵌入式智能与硬件开发精选',lastBuildDate=format_datetime(now))
for p in sorted(projects,key=lambda p:p['date'],reverse=True):
 url='https://github.com/'+p['id']
 fields(ET.SubElement(channel,'item'),title=p['title']+' · '+p['cat'],link=url,guid=url,description=p['summary']+' '+p['tip'])
ET.ElementTree(feed).write(out/'projects.xml',encoding='utf-8',xml_declaration=True)
opml=ET.fromstring('<opml version="2.0"><head><title>Edge Radar</title></head><body/></opml>')
for label,url in [('端侧 AI 项目精选',base+'projects.xml')]+[(p['title'],'https://github.com/'+p['id']+'/releases.atom') for p in curated if any(r['id']==p['id'] for r in releases)]:
 ET.SubElement(opml.find('body'),'outline',text=label,type='rss',xmlUrl=url)
ET.ElementTree(opml).write(out/'edge.opml',encoding='utf-8',xml_declaration=True)
print(len(projects),'projects',len(releases),'release feeds')
