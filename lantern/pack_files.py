"""Resolve identical pack files across verified providers, with resumable checkpoints."""
import hashlib
from pathlib import Path
from urllib.parse import urlsplit
from .core import safe_child


def matches(path,hashes):
    try:
        path=Path(path)
        if not path.is_file() or path.is_symlink():return False
        for algorithm,digest in hashes.items():
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,algorithm).hexdigest().lower()!=digest.lower():return False
        return bool(hashes)
    except (OSError,ValueError):return False


def plan_curseforge(info,game,get,key='',manual_files=(),report=lambda *_:None,optional=False):
    game=Path(game);plan=[];missing=[]
    entries=[item for item in info.get('files',[]) if item.get('required',True) or optional]
    report('maximum',max(1,len(entries)))
    for i,item in enumerate(entries):
        project=int(item['projectID']);identity=int(item['fileID'])
        meta=get(f'https://api.curseforge.com/v1/mods/{project}/files/{identity}',key=key)['data']
        if meta.get('id',identity)!=identity or meta.get('modId',project)!=project:raise ValueError('整合包资源文件 ID 与清单不符')
        filename=meta['fileName'];target=safe_child(game/'mods',filename)
        hashes={('sha1' if h['algo']==1 else 'md5'):h['value'] for h in meta.get('hashes',[]) if h['algo'] in {1,2}}
        if not hashes:raise ValueError('整合包文件没有校验值：'+filename)
        local=next((Path(path) for path in [target,*manual_files] if matches(path,hashes)),None)
        record=dict(meta=meta,target=target,hashes=hashes,local=local)
        plan.append(record)
        if not local and not meta.get('downloadUrl'):
            details={};website=f'https://www.curseforge.com/projects/{project}'
            try:
                details=get(f'https://api.curseforge.com/v1/mods/{project}',key=key)['data'];link=details.get('links',{}).get('websiteUrl','')
                if urlsplit(link).scheme=='https' and urlsplit(link).hostname in {'www.curseforge.com','curseforge.com'}:website=link.rstrip('/')
            except (ValueError,KeyError,OSError):pass
            missing.append(dict(project=project,file_id=identity,name=filename,title=details.get('name',''),hashes=hashes,url=website+'/files/'+str(identity)))
        report('progress',i+1)
    return plan,missing


def _resolve_missing(plan, missing, get, network, report=lambda *_:None, encyclopedia=None):
    """Find identical published files, never substitute a similarly named build."""
    from urllib.parse import quote
    import re
    import requests
    errors=(requests.RequestException,ValueError,KeyError,TypeError,AttributeError,OSError)
    unresolved=[]
    for number,item in enumerate(missing,1):
        entry=next(e for e in plan if e['meta'].get('id',item['file_id'])==item['file_id'] and e['meta']['fileName']==item['name'])
        hashes=entry['hashes'];candidates=[];projects=[];attempted=set()
        report('status','正在自动补全 '+item['name'])
        def version_files(version):
            for file in version.get('files',[]):
                if hashes.get('sha1') and file.get('hashes',{}).get('sha1','').lower()==hashes['sha1'].lower():
                    url=file.get('url','')
                    if isinstance(url,str):candidates.append(url)
        def download_candidates():
            for url in dict.fromkeys(candidates):
                if url in attempted:continue
                attempted.add(url);parsed=urlsplit(url)
                if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:continue
                try:
                    network.file(url,entry['target'],hashes,progress=report)
                    if not matches(entry['target'],hashes):
                        entry['target'].unlink(missing_ok=True);continue
                    entry['local']=entry['target'];entry['meta']['downloadUrl']=url;return True
                except errors:continue
            return False
        if hashes.get('sha1'):
            try:version_files(get('https://api.modrinth.com/v2/version_file/'+quote(hashes['sha1'])+'?algorithm=sha1'))
            except errors:pass
        resolved=download_candidates()
        if not resolved:
            try:
                data=get(f"https://api.curseforge.com/v1/mods/{item['project']}/files/{item['file_id']}/download-url")
                if isinstance(data.get('data'),str):candidates.append(data['data'])
            except errors:pass
            resolved=download_candidates()
        if not resolved:
            query=item.get('title') or re.split(r'[-_]v?\d',Path(item['name']).stem,maxsplit=1)[0].replace('_',' ').replace('-',' ')
            try:
                hits=get('https://api.modrinth.com/v2/search',params={'query':query,'limit':4}).get('hits',[])
                projects.extend(h['project_id'] for h in hits if h.get('project_id'))
            except errors:pass
            if encyclopedia is not None:
                try:
                    from .mcmod import project_key
                    for result in encyclopedia.lookup(query,limit=2):
                        for link in result.get('links',[]):
                            key=project_key(link)
                            if key and key[0]=='modrinth':projects.append(key[1])
                except errors:pass
            for project in list(dict.fromkeys(projects))[:6]:
                try:
                    for version in get('https://api.modrinth.com/v2/project/'+quote(project,safe='')+'/version'):version_files(version)
                except errors:continue
                if download_candidates():resolved=True;break
        if not resolved:unresolved.append(item)
        report('maximum',len(missing));report('progress',number)
    return unresolved


def resolve_missing(plan,missing,get,network,report=lambda *_:None,encyclopedia=None):
    from concurrent.futures import ThreadPoolExecutor,as_completed
    if len(missing)<2:return _resolve_missing(plan,missing,get,network,report,encyclopedia)
    unresolved=[]
    def status(kind,value):
        if kind=='status':report(kind,value)
    report('maximum',len(missing))
    with ThreadPoolExecutor(max_workers=min(4,len(missing))) as pool:
        jobs=[pool.submit(_resolve_missing,plan,[item],get,network,status,encyclopedia) for item in missing]
        for count,future in enumerate(as_completed(jobs),1):
            unresolved.extend(future.result());report('maximum',len(missing));report('progress',count)
    order={(item['project'],item['file_id']):i for i,item in enumerate(missing)}
    return sorted(unresolved,key=lambda item:order[(item['project'],item['file_id'])])
