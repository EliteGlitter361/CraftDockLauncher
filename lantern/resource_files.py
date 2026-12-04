"""Provider file metadata normalized for resource detail pages."""
import hashlib,json,re,time
from pathlib import Path
from . import resources
from .core import read_json,write_json

LOADERS={'forge','neoforge','fabric','quilt','liteloader'}
CF_LOADERS={'forge':1,'liteloader':3,'fabric':4,'quilt':5,'neoforge':6}

def is_game(value):
    return bool(re.fullmatch(r'(?:[ab]?\d+\.\d+(?:\.\d+)?(?:[-_].*)?|\d{2}w\d{2}[a-z]|rd-\d+)',str(value)))

def details(p,report=None):
    def progress(value):
        if report:report('maximum',2);report('progress',value)
    progress(0)
    identity={k:p.get(k,'') for k in ['platform','project','game','loader','offset']}
    path=Path(p['_cache'])/(hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()+'.json') if p.get('_cache') else None
    cached=read_json(path,{}) if path else {}
    if cached.get('expires',0)>time.time():
        progress(2);return cached['value']
    project=str(p['project']);game=p.get('game','');loader=p.get('loader','');offset=max(0,int(p.get('offset',0)))
    if p.get('platform','modrinth')=='modrinth':
        meta=resources.get('https://api.modrinth.com/v2/project/'+project);progress(1)
        params={}
        if game:params['game_versions']=json.dumps([game])
        if loader:params['loaders']=json.dumps([loader])
        data=resources.get('https://api.modrinth.com/v2/project/'+project+'/version',params)
        data=sorted(data,key=lambda item:item.get('date_published') or '',reverse=True)
        files=[]
        for item in data[offset:offset+50]:
            primary=next((f for f in item.get('files',[]) if f.get('primary')),next(iter(item.get('files',[])),{}))
            files.append(dict(id=str(item['id']),name=item.get('name') or item.get('version_number') or primary.get('filename',''),filename=primary.get('filename',''),games=item.get('game_versions',[]),loaders=[l for l in item.get('loaders',[]) if l in LOADERS],phase=item.get('version_type','release'),date=item.get('date_published',''),downloads=item.get('downloads',0),size=primary.get('size',0),available=bool(primary.get('url'))))
        result=dict(files=files,games=[v for v in meta.get('game_versions',[]) if is_game(v)],loaders=[l for l in meta.get('loaders',[]) if l in LOADERS],next_offset=offset+50 if offset+50<len(data) else None)
    else:
        key=p.get('_api_key','');meta=resources.get('https://api.curseforge.com/v1/mods/'+project,key=key)['data'];progress(1)
        params=dict(index=offset,pageSize=50)
        if game:params['gameVersion']=game
        if loader in CF_LOADERS:params['modLoaderType']=CF_LOADERS[loader]
        response=resources.get('https://api.curseforge.com/v1/mods/'+project+'/files',params,key)
        data=response['data'];files=[]
        for item in data:
            tags=item.get('gameVersions',[])
            files.append(dict(id=str(item['id']),name=item.get('displayName') or item.get('fileName',''),filename=item.get('fileName',''),games=[v for v in tags if is_game(v)],loaders=[l.lower() for l in tags if l.lower() in LOADERS],phase={1:'release',2:'beta',3:'alpha'}.get(item.get('releaseType'),'release'),date=item.get('fileDate',''),downloads=item.get('downloadCount',0),size=item.get('fileLength',0),available=bool(item.get('downloadUrl')) and item.get('isAvailable',True)))
        games={v for file in files for v in file['games']}
        games.update(item.get('gameVersion','') for item in meta.get('latestFilesIndexes',[]) if is_game(item.get('gameVersion','')))
        loaders={v for file in files for v in file['loaders']}
        loaders.update(next((name for name,number in CF_LOADERS.items() if number==item.get('modLoader')),'') for item in meta.get('latestFilesIndexes',[]))
        total=response.get('pagination',{}).get('totalCount',offset+len(data))
        result=dict(files=files,games=sorted(games),loaders=sorted(loaders-{''}),next_offset=offset+len(data) if data and offset+len(data)<min(10000,total) else None)
    if path:
        try:write_json(path,dict(expires=time.time()+300,value=result))
        except OSError:pass
    progress(2);return result
