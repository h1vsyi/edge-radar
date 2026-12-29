import os,subprocess,json,datetime as dt,email.utils,sys,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
cats=['嵌入式 AI','固件开发','AI 编程工具','开源周刊','GitHub 高星']
groups=['Hackaday CNX Embedded ESP-DL','Espressif ESP-IDF Zephyr Arduino','Claude-Code Codex OpenCode Simon GitHub-AI','GitHub-Weekly HelloGitHub']
doc=ET.fromstring('<opml version="2.0"><head><title>Edge Radar</title></head><body/></opml>')
urls=dict(line.split() for line in open('sources.txt') if line.strip())
for cat,keys in zip(cats,groups):
 node=ET.SubElement(doc.find('body'),'outline',text=cat)
 for key in keys.split():
  ET.SubElement(node,'outline',type='rss',text=key,xmlUrl=urls[key])
node=ET.SubElement(doc.find('body'),'outline',text='项目雷达')
ET.SubElement(node,'outline',type='rss',text='GitHub 高星与 AI 固件开发',xmlUrl='https://h1vsyi.github.io/edge-radar/projects.xml')
ET.ElementTree(doc).write('docs/edge.opml',encoding='utf-8',xml_declaration=True)
if '--opml' in sys.argv:sys.exit()
now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
old=Path('docs/news.json')
cache=json.loads(old.read_text())['items'] if old.exists() else []
def get(key):
 try:
  data=Path('../rss',key).read_bytes() if '--local' in sys.argv else subprocess.check_output(['curl','--proto','=https','--proto-redir','=https','-fsSL','--max-time','35','--max-filesize','6000000',urls[key]])
  root=ET.fromstring(data)
  out=[]
  for item in root.findall('.//item') or root.findall('.//{*}entry'):
   t=' '.join((item.findtext('{*}title') or '').split())
   link=item.find('{*}link')
   u=link.get('href') or link.text or ''
   if not t or urlsplit(u).scheme!='https' or not urlsplit(u).hostname:continue
   d=item.findtext('pubDate') or item.findtext('{*}updated') or ''
   try:date=email.utils.parsedate_to_datetime(d).date().isoformat()
   except Exception:date=d[:10]
   if key=='Codex' and 'alpha' in t and out: continue
   out.append(dict(c=next(i for i,g in enumerate(groups) if key in g.split()),s=key,t=t,u=u,d=date))
  if out:return out[:(10 if key=='GitHub-Weekly' else 5)]
 except Exception as e:print(key,e)
 return [a for a in cache if a['s']==key]
with ThreadPoolExecutor(6) as pool:items=sum(pool.map(get,urls),[])
for topic in ['embedded','edge-ai','ai-coding','coding-agent','firmware-ai']:
 try:
  url='search/repositories?q=topic:'+topic+'+stars:%3E%3D1000+archived:false&sort=updated&per_page=6'
  if topic=='firmware-ai':url='search/repositories?q=esp32+MCP+in:name,description+stars:%3E%3D10+archived:false&sort=stars&per_page=6'
  repos=json.loads(subprocess.check_output(['gh','api',url]))['items']
  for r in repos:
   if not any(a['u']==r['html_url'] for a in items):
    items.append(dict(c=5 if topic=='firmware-ai' else 4,s=topic,t=r['full_name'],u=r['html_url'],d=r['pushed_at'][:10],stars=r['stargazers_count'],desc=(r['description'] or '')[:150]))
 except Exception as e:print(e)
if not any(a['c']==4 for a in items):items.extend(a for a in cache if a['c']==4)
assert len(items)>20
old.write_text(json.dumps(dict(time=now.strftime('%Y-%m-%d %H:%M'),items=sorted(items,key=lambda a:a['d'],reverse=True)),ensure_ascii=False))
print(len(items))
feed=ET.Element('rss',version='2.0')
channel=ET.SubElement(feed,'channel')
for k,v in [('title','Edge Radar · GitHub 高星与 AI 固件开发'),('link','https://h1vsyi.github.io/edge-radar/'),('description','活跃项目与 AI 辅助嵌入式开发工具')]:
 ET.SubElement(channel,k).text=v
for a in items:
 if a['c'] not in (4,5):continue
 node=ET.SubElement(channel,'item')
 for k,v in [('title',a['t']+" · ★ "+str(a['stars'])),('link',a['u']),('guid',a['u']),('description',a['desc'])]:
  ET.SubElement(node,k).text=v
ET.ElementTree(feed).write('docs/projects.xml',encoding='utf-8',xml_declaration=True)
