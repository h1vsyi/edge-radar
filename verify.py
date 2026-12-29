import json, re, xml.etree.ElementTree as ET
from pathlib import Path
root=Path('docs')
data=json.loads((root/'news.json').read_text())
items=data['items']
ids={p['id'] for p in items}
assert len(ids)==len(items)>=28
for p in items:
 assert p['hw'] and p['stars']>=0 and re.search('[一-龥]',p['summary']) and p['tip']
 assert re.fullmatch(r'[\w.-]+/[\w.-]+',p['id'])
 assert p['edited'] or p['stars']>=50
assert all(r['id'] in ids and r['url'].startswith('https://github.com/'+r['id']+'/releases/tag/') for r in data['releases'])
assert len(data['releases'])>=10
assert len(ET.parse(root/'projects.xml').findall('.//item'))==len(ids)
assert ET.parse(root/'edge.opml').find('.//outline').attrib['xmlUrl']=='https://rss.chenpinyi.tech/projects.xml'
ET.parse(root/'board.svg')
print('Checked',len(ids),'projects and',len(data['releases']),'release links')
