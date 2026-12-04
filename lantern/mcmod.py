"""Read public MC百科 metadata; downloads remain on verified project providers."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from concurrent.futures import ThreadPoolExecutor
import base64,hashlib,json,re,time
import requests
from .core import read_json,write_json


class Node:
    def __init__(self,tag='',attrs=()):self.tag=tag;self.attrs=dict(attrs);self.children=[]
    def text(self):return ''.join(c.text() if isinstance(c,Node) else c for c in self.children).strip()
    def find(self,tag=None,css=None):
        for c in self.children:
            if isinstance(c,Node):
                if (tag is None or c.tag==tag) and (css is None or css in c.attrs.get('class','').split()):yield c
                yield from c.find(tag,css)


class Document(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True);self.root=Node();self.stack=[self.root];self.feed(text)
    def handle_starttag(self,tag,attrs):
        node=Node(tag,attrs);self.stack[-1].children.append(node)
        if tag not in {'img','input','br','hr','meta','link','source','wbr','area','base','embed'}:self.stack.append(node)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:self.stack=self.stack[:i];break
    def handle_data(self,data):self.stack[-1].children.append(data)


def normalized(text):return re.sub(r'[^\w\u4e00-\u9fff]','',text.casefold())


def project_key(url):
    parsed=urlsplit(url);parts=parsed.path.strip('/').split('/');host=parsed.hostname or ''
    if host in {'modrinth.com','www.modrinth.com'} and len(parts)>=2 and parts[0] in {'mod','project','resourcepack','shader','modpack'}:return ('modrinth',parts[1].lower())
    if host in {'curseforge.com','www.curseforge.com'} and len(parts)>=3 and parts[0]=='minecraft' and parts[1] in {'mc-mods','modpacks','texture-packs','shaders'}:return ('curseforge',parts[2].lower())
    return None


def decode_link(url):
    if 'link.mcmod.cn/target/' in url:
        try:return base64.b64decode(url.split('/target/',1)[1].split('?')[0]+'===').decode('utf-8')
        except (ValueError,UnicodeError):return ''
    return url


def parse_search(text,query):
    root=Document(text).root;records=[];seen=set()
    for row in root.find(css='result-item'):
        head=next(row.find(css='head'),row)
        for link in head.find('a'):
            url=urljoin('https://www.mcmod.cn/',link.attrs.get('href',''))
            if not re.fullmatch(r'https://www\.mcmod\.cn/class/\d+\.html',url) or url in seen:continue
            title=link.text();zh=re.sub(r'^\[[^]]+\]','',title).split(' (',1)[0].strip()
            score=100 if normalized(zh)==normalized(query) else 70 if normalized(query) in normalized(title) else 0
            records.append(dict(url=url,title=title,score=score));seen.add(url)
    return sorted(records,key=lambda r:r['score'],reverse=True)


def parse_entry(text,url):
    root=Document(text).root;heading=next(root.find(css='class-title'),None)
    if heading is None:raise ValueError('百科页面没有模组标题')
    zh=next(heading.find('h3'),Node()).text();en=next(heading.find('h4'),Node()).text()
    cover=next(root.find(css='class-cover-image'),Node());image=next(cover.find('img'),Node()).attrs.get('src','')
    # Only the class information's external-link group identifies this project;
    # links in description/dependency text may point to unrelated projects.
    links=[]
    for group in list(root.find(css='common-link-icon-frame'))[:1]:
        for link in group.find('a'):
            external=decode_link(link.attrs.get('href',''))
            if project_key(external):links.append(external)
    return dict(url=url,zh=zh,en=en,image=urljoin(url,image) if image else '',links=list(dict.fromkeys(links)))


SEEDS=[('2785',['钠','sodium']),('2021',['机械动力','create']),('459',['物品管理器','jei','jei物品管理器','just enough items']),('3124',['fabric api','fabricapi','fabric前置','fabric接口']),('61',['暮色森林','the twilight forest','twilight forest']),('260',['应用能源2','应用能源 2','ae2','applied energistics 2'])]


class McmodClient:
    def __init__(self,cache=None,proxy=''):
        self.cache=Path(cache)/'mcmod' if cache else None;self.proxy=proxy
    def _cached(self,key,ttl,read):
        path=self.cache/(hashlib.sha256(key.encode()).hexdigest()+'.json') if self.cache else None
        data=read_json(path,{}) if path else {}
        if isinstance(data,dict) and data.get('expires',0)>time.time():return data['value']
        try:value=read()
        except (requests.RequestException,ValueError):
            if isinstance(data,dict) and 'value' in data:return data['value']
            raise
        if path:
            try:write_json(path,dict(expires=time.time()+ttl,value=value))
            except OSError:pass
        return value
    def _html(self,url,params=None):
        started=time.monotonic();chunks=[];size=0
        with requests.get(url,params=params,headers={'User-Agent':'CraftDock/0.5.3 (Chinese mod metadata)','Referer':'https://www.mcmod.cn/'},timeout=(5,8),stream=True,proxies={'http':self.proxy,'https':self.proxy} if self.proxy else None) as response:
            response.raise_for_status()
            for chunk in response.iter_content(16384):
                size+=len(chunk)
                if size>2*1024*1024 or time.monotonic()-started>15:raise ValueError('百科响应超限或超时')
                chunks.append(chunk)
        return b''.join(chunks).decode('utf-8',errors='replace')
    def entry(self,url):
        if not re.fullmatch(r'https://www\.mcmod\.cn/class/\d+\.html',url):raise ValueError('百科地址无效')
        return self._cached('entry-v2:'+url,7*86400,lambda:parse_entry(self._html(url),url))
    def lookup(self,query,limit=4,related=False):
        def read():
            seed=next((id for id,names in SEEDS if normalized(query) in map(normalized,names)),None)
            if seed and not related:return [self.entry('https://www.mcmod.cn/class/'+seed+'.html')]
            candidates=parse_search(self._html('https://search.mcmod.cn/s',{'key':query,'filter':1}),query)
            if re.search(r'[\u4e00-\u9fff]',query) and not any(c['score']==100 for c in candidates):
                for page in [2,3]:
                    more=parse_search(self._html('https://search.mcmod.cn/s',{'key':query,'filter':1,'page':page}),query)
                    candidates.extend(more)
                    if not more or any(c['score']==100 for c in more):break
            candidates=sorted({c['url']:c for c in candidates}.values(),key=lambda c:c['score'],reverse=True)
            exact=[c for c in candidates if c['score']==100]
            if seed:
                candidates=[{'url':'https://www.mcmod.cn/class/'+seed+'.html','title':query,'score':101}]+[c for c in candidates if not c['url'].endswith('/'+seed+'.html')]
            candidates=(candidates if related else (exact or candidates))[:limit]
            entries=[]
            for candidate in candidates:
                try:entries.append(self.entry(candidate['url']))
                except (requests.RequestException,ValueError):pass
            return entries
        return self._cached('search-v4:'+query+':'+str(limit)+':'+str(related),86400,read)


def match_entry(hit,entries):
    key=(hit.get('platform'),str(hit.get('slug') or hit.get('project_id') or '').lower())
    linked=[e for e in entries if key in {project_key(url) for url in e.get('links',[])}]
    if len(linked)==1:return linked[0]
    exact=[e for e in entries if normalized(e.get('en',''))==normalized(hit.get('title','')) and e.get('en') and not e.get('links')]
    return exact[0] if len(exact)==1 else None


def annotate(hit,entry):
    hit.update(zh_title=entry.get('zh',''),en_title=entry.get('en',''),mcmod_url=entry['url'],mcmod_icon=entry.get('image',''))
    urls=[hit.get('icon_url',''),*hit.get('icon_urls',[]),entry.get('image','')]
    hit['icon_urls']=list(dict.fromkeys(url for url in urls if url))
    if not hit.get('icon_url') and hit['icon_urls']:hit['icon_url']=hit['icon_urls'][0]
    return hit
