from pathlib import Path
import hashlib,json
import requests
from .core import safe_child,write_json,read_json


def get(url,params=None,key=''):
    headers={'User-Agent':'CraftDock/0.2.0'}
    if key: headers['x-api-key']=key
    response=requests.get(url,params=params,headers=headers,timeout=(10,45))
    response.raise_for_status()
    return response.json()


def search(p,report=None):
    def progress(done,total,status):
        if report:
            report('maximum',total);report('status',status);report('progress',done)
    progress(0,1,'正在读取资源检索条件')
    if not (p.get('_mcmod') and p['kind']=='mod' and p['query'].strip()):
        progress(0,1,'正在读取资源列表')
        result=search_provider(p);progress(1,1,'资源列表已就绪');return result
    from .mcmod import McmodClient,match_entry,annotate,normalized
    from concurrent.futures import ThreadPoolExecutor,as_completed
    from itertools import zip_longest
    import time
    entries=[];warnings=[];query=p['query'].strip()
    cache=Path(p['_search_cache']).parent if p.get('_search_cache') else None
    progress(0,1,'正在读取 MC百科关联条目')
    try:entries=McmodClient(cache,p.get('_network',{}).get('proxy','')).lookup(query,limit=12,related=True)
    except (requests.RequestException,ValueError):warnings.append('MC百科暂不可用，已保留下载源搜索')
    keywords=list(dict.fromkeys(e.get('en') or e.get('zh') for e in entries if e.get('en') or e.get('zh')))
    if not keywords:keywords=[query]
    steps=len(keywords)+2;progress(1,steps,'正在合并百科关联模组')
    offset=max(0,int(p.get('offset',0)));needed=offset+30
    def prefix(keyword):
        path=None;cached={}
        if p.get('_search_cache'):
            identity={k:p.get(k,'') for k in ['kind','game','loader','platform','sort','_api_key']};identity['query']=keyword
            name='integrated-'+hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()+'.json'
            path=Path(p['_search_cache'])/name;cached=read_json(path,{})
            if not isinstance(cached,dict) or cached.get('expires',0)<time.time():cached={}
        hits=list(cached.get('hits',[]));total=cached.get('total',0);more=cached.get('more',True);issues=[]
        while len(hits)<needed and more:
            result=search_provider({**p,'_mcmod':False,'query':keyword,'offset':len(hits)})
            batch=result['hits'];total=result['total_hits'];issues.extend(result.get('warnings',[]))
            hits.extend(batch);more=bool(batch) and len(hits)<total
        if path:
            try:write_json(path,dict(hits=hits,total=total,more=more,expires=time.time()+300))
            except OSError:pass
        return hits,total,issues
    sources={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(prefix,key):i for i,key in enumerate(keywords)}
        for count,future in enumerate(as_completed(jobs),1):
            try:sources[jobs[future]]=future.result()
            except Exception as exc:warnings.append('部分关联检索不可用：'+type(exc).__name__)
            progress(1+count,steps,'正在检索关联模组 '+str(count)+' / '+str(len(keywords)))
    if not sources:raise ValueError('资源来源暂不可用，请稍后重试')
    merged=[];seen=set()
    streams=[sources[i][0] for i in sorted(sources)]
    for row in zip_longest(*streams):
        for hit in row:
            if hit is None:continue
            identity=(hit['platform'],str(hit['project_id']))
            if identity in seen:continue
            seen.add(identity);entry=match_entry(hit,entries)
            if entry:annotate(hit,entry)
            merged.append(hit)
    if p.get('sort')=='downloads':merged.sort(key=lambda h:h.get('downloads',0),reverse=True)
    elif p.get('sort') in {'updated','newest'}:
        from datetime import datetime
        field='modified' if p['sort']=='updated' else 'created'
        def stamp(hit):
            try:return datetime.fromisoformat(hit.get(field,'').replace('Z','+00:00')).timestamp()
            except (ValueError,TypeError,AttributeError):return 0
        merged.sort(key=stamp,reverse=True)
    hits=merged[offset:offset+30]
    if p.get('sort','relevance')=='relevance':
        hits.sort(key=lambda h:bool(h.get('mcmod_url')),reverse=True)
    more=len(merged)>offset+30 or any(len(value[0])<value[1] for value in sources.values())
    for value in sources.values():warnings.extend(value[2])
    progress(steps,steps,'资源列表已就绪')
    return dict(hits=hits,total_hits=max(len(merged),offset+len(hits)+(1 if more else 0)),has_more=more,warnings=list(dict.fromkeys(warnings)))


def search_provider(p):
    kind=p['kind']
    if p.get('platform')=='all':return search_all(p)
    if p.get('platform','modrinth')=='modrinth':
        facets=[[f'project_type:{kind}']]
        if p.get('game'): facets.append([f'versions:{p["game"]}'])
        if kind=='mod' and p.get('loader'): facets.append([f'categories:{p["loader"]}'])
        if p.get('category'): facets.append([f'categories:{p["category"]}'])
        data=get('https://api.modrinth.com/v2/search',dict(query=p['query'],facets=json.dumps(facets),limit=p.get('_limit',30),offset=p.get('offset',0),index=p.get('sort','relevance')))
        for hit in data['hits']:
            hit['platform']='modrinth';hit['modified']=hit.get('date_modified','');hit['created']=hit.get('date_created','')
        return data
    classes={'mod':6,'modpack':4471,'resourcepack':12,'shader':6552,'datapack':6945}
    params=dict(gameId=432,classId=classes[kind],searchFilter=p['query'],pageSize=p.get('_limit',30),index=p.get('offset',0),sortField={'downloads':6,'updated':3,'newest':11}.get(p.get('sort'),2),sortOrder='desc')
    if p.get('game'): params['gameVersion']=p['game']
    if kind=='mod' and p.get('loader'):
        params['modLoaderType']={'forge':1,'liteloader':3,'fabric':4,'quilt':5,'neoforge':6}[p['loader']]
    data=get('https://api.curseforge.com/v1/mods/search',params,p.get('_api_key',''))
    hits=[]
    for item in data['data']:
        hits.append(dict(project_id=str(item['id']),title=item['name'],slug=item['slug'],description=item['summary'],downloads=int(item['downloadCount']),project_type=kind,platform='curseforge',website=item['links']['websiteUrl'],modified=item.get('dateModified',''),created=item.get('dateCreated',''),icon_url=(item.get('logo') or {}).get('thumbnailUrl') or (item.get('logo') or {}).get('url',''),icon_urls=[url for url in [(item.get('logo') or {}).get('thumbnailUrl'),(item.get('logo') or {}).get('url')] if url],categories=[c['name'] for c in (item.get('categories') or [])],versions=sorted({v for f in (item.get('latestFilesIndexes') or []) for v in [f.get('gameVersion','')] if v}),loaders=sorted({{1:'forge',4:'fabric',5:'quilt',6:'neoforge'}.get(f.get('modLoader'), '') for f in (item.get('latestFilesIndexes') or [])}- {''})))
    return {'hits':hits,'total_hits':data['pagination'].get('totalCount',len(hits))}


def search_all(p):
    from concurrent.futures import ThreadPoolExecutor
    from itertools import zip_longest
    offset=max(0,int(p.get('offset',0)));needed=offset+30
    def prefix(platform):
        import time
        cache_path=None;cached={}
        if p.get('_search_cache'):
            identity={key:p.get(key,'') for key in ['kind','game','loader','query','sort','_api_key']};identity['platform']=platform;identity['schema']=3
            name=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()+'.json'
            cache_path=Path(p['_search_cache'])/name
            cached=read_json(cache_path,{})
            if not isinstance(cached,dict) or cached.get('expires',0)<time.time():cached={}
            if not isinstance(cached.get('hits',[]),list) or any(not isinstance(hit,dict) for hit in cached.get('hits',[])):cached={}
        hits=list(cached.get('hits',[]));total=cached.get('total',0);known='total' in cached
        while len(hits)<needed and (not known or len(hits)<total):
            result=search({**p,'platform':platform,'offset':len(hits),'_limit':min(50,needed-len(hits))})
            total=result['total_hits'];known=True;batch=result['hits'];hits.extend(batch)
            if not batch or len(hits)>=total:break
        if cache_path:
            try:write_json(cache_path,{'hits':hits,'total':total,'expires':time.time()+300})
            except OSError:pass
        return hits,total
    sources={};warnings=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks={name:pool.submit(prefix,name) for name in ['modrinth','curseforge']}
        for name,future in tasks.items():
            try:sources[name]=future.result()
            except Exception as exc:warnings.append(name+': '+type(exc).__name__)
    if not sources:raise ValueError('两个资源来源均不可用，请检查网络或选择单独来源')
    left=sources.get('modrinth',([],0))[0];right=sources.get('curseforge',([],0))[0]
    merged=[hit for pair in zip_longest(left,right) for hit in pair if hit is not None]
    if p.get('sort')=='downloads':merged.sort(key=lambda hit:hit.get('downloads',0),reverse=True)
    if p.get('sort') in {'updated','newest'}:
        from datetime import datetime
        key='modified' if p['sort']=='updated' else 'created'
        def timestamp(hit):
            try:return datetime.fromisoformat(hit.get(key,'').replace('Z','+00:00')).timestamp()
            except (ValueError,AttributeError,TypeError):return 0
        merged.sort(key=timestamp,reverse=True)
    return {'hits':merged[offset:offset+30],'total_hits':sum(value[1] for value in sources.values()),'warnings':warnings}


def install(p,network,report):
    kind=p['kind']
    game,loader=p.get('game',''),p.get('loader','')
    destination=Path(p['destination']) if p.get('destination') else Path(p['game_dir'])/dict(mod='mods',resourcepack='resourcepacks',shader='shaderpacks',datapack='datapacks',modpack='.pack-downloads')[kind]
    visited=set()
    files=[]
    manifest=[]
    platform=p.get('platform','modrinth')
    key=p.get('_api_key','')
    def versions(project):
        if platform=='modrinth':
            params={'game_versions':json.dumps([game])} if game else {}
            if kind=='mod' and loader: params['loaders']=json.dumps([loader])
            return get(f'https://api.modrinth.com/v2/project/{project}/version',params)
        params={'gameVersion':game} if game else {}
        if kind=='mod' and loader: params['modLoaderType']={'forge':1,'liteloader':3,'fabric':4,'quilt':5,'neoforge':6}[loader]
        return get(f'https://api.curseforge.com/v1/mods/{project}/files',params,key)['data']
    def visit(project,version_id=None):
        identity=(platform,str(project),str(version_id or 'latest'))
        if identity in visited:return
        visited.add(identity)
        if len(visited)>120:raise ValueError('模组依赖过多或存在异常依赖')
        if platform=='modrinth':
            candidates=versions(project) if not version_id else [get('https://api.modrinth.com/v2/version/'+str(version_id))]
            if not candidates:raise ValueError('没有兼容资源版本：'+str(project))
            v=candidates[0]
            if project and v.get('project_id') and str(v['project_id'])!=str(project):raise ValueError('资源文件不属于当前项目')
            if game and game not in v['game_versions']:raise ValueError('依赖 Minecraft 版本不兼容')
            if kind=='mod' and loader and loader not in v['loaders']:raise ValueError('依赖加载器不兼容')
            for dep in v.get('dependencies',[]):
                if kind != 'modpack' and dep['dependency_type']=='required' and (dep.get('project_id') or dep.get('version_id')):
                    visit(dep.get('project_id'),dep.get('version_id'))
            file=next((f for f in v['files'] if f.get('primary')),v['files'][0])
            filename,url,hashes=file['filename'],file['url'],file['hashes']
            version=v['id']
        else:
            candidates=versions(project) if not version_id else [get(f'https://api.curseforge.com/v1/mods/{project}/files/{version_id}',key=key)['data']]
            if not candidates:raise ValueError('没有兼容的 CurseForge 文件：'+str(project))
            v=candidates[0]
            url=v.get('downloadUrl')
            if not url:raise ValueError('作者限制第三方下载，请在 CurseForge 项目网页手动下载：'+str(project))
            if game and game not in v.get('gameVersions',[]):raise ValueError('CurseForge 文件的游戏版本不匹配')
            if kind=='mod' and loader and loader not in {str(value).lower() for value in v.get('gameVersions',[])}:raise ValueError('CurseForge 文件的加载器不匹配')
            for dep in v.get('dependencies',[]):
                if kind != 'modpack' and dep.get('relationType')==3:visit(dep['modId'])
            hashes={('sha1' if x['algo']==1 else 'md5'):x['value'] for x in v.get('hashes',[]) if x['algo'] in {1,2}}
            filename=v['fileName']
            version=str(v['id'])
        if not hashes:raise ValueError('资源缺少可验证的校验值')
        target=safe_child(destination,p.get('pack_archive') or filename)
        report('status','下载资源和依赖：'+filename)
        network.file(url,target,hashes,progress=report)
        files.append(str(target))
        manifest.append(dict(platform=platform,project=str(project),version=str(version),path=target.relative_to(Path(p['game_dir'])).as_posix(),hashes=hashes,url=url,kind=kind))
    visit(p['project'],p.get('resource_version'))
    if p.get('pack_archive'):
        return {'files': files, 'pack_path': files[-1]}
    lock=Path(p['game_dir'])/'.voyager-resources.json'
    records=read_json(lock,[])
    for record in manifest:
        # Keep older versions tracked until the user explicitly chooses update.
        records=[r for r in records if r.get('path')!=record['path']]
        records.append(record)
    write_json(lock,records)
    return {'files':files,'records':manifest,'pack_path':files[-1] if kind=='modpack' else None}


def update_check(p):
    root=Path(p['game_dir'])
    results=[]
    for file in sorted((root/'mods').glob('*.jar')):
        with file.open('rb') as stream: sha=hashlib.file_digest(stream,'sha1').hexdigest()
        try:
            current=get(f'https://api.modrinth.com/v2/version_file/{sha}',{'algorithm':'sha1'})
            latest=get(f'https://api.modrinth.com/v2/project/{current["project_id"]}/version',{'game_versions':json.dumps([p['game']]),'loaders':json.dumps([p['loader']])})
            if latest and latest[0]['id']!=current['id']:
                results.append(dict(file=file.name,project=current['project_id'],old=current['version_number'],new=latest[0]['version_number'],version=latest[0]['id']))
        except requests.HTTPError as exc:
            if exc.response.status_code!=404:raise
    return results
