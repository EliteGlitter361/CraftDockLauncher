"""Portable pack import/export. ZIP members are never executed as launcher scripts."""
import hashlib,json
from pathlib import Path
import shutil
import time
import zipfile
import minecraft_launcher_lib as mc
from .core import safe_child,validate_archive,resolve_version,read_json,write_json
from .resources import get

GAME_FOLDERS={'saves','mods','config','resourcepacks','shaderpacks','screenshots','datapacks','scripts','kubejs','defaultconfigs','options.txt','servers.dat','optionsof.txt','optionsshaders.txt'}


def dependencies(root,version):
    info=resolve_version(root,version)
    result={'minecraft':info['base_version']}
    current=version
    while current:
        data=read_json(Path(root)/'versions'/current/(current+'.json'),{})
        for lib in data.get('libraries',[]):
            parts=lib.get('name','').split(':')
            if len(parts)<3:continue
            group,name,ver=parts[:3]
            if group=='net.fabricmc' and name=='fabric-loader':result['fabric-loader']=ver
            elif group=='org.quiltmc' and name=='quilt-loader':result['quilt-loader']=ver
            elif group=='net.minecraftforge' and name=='forge':result['forge']=ver.removeprefix(result['minecraft']+'-')
            elif group=='net.neoforged' and name=='neoforge':result['neoforge']=ver
        current=data.get('inheritsFrom')
    return result


def install_dependencies(deps,root,java,callback,network=None):
    version=deps['minecraft']
    mc.install.install_minecraft_version(version,root,callback)
    for key,loader in [('forge','forge'),('neoforge','neoforge'),('fabric-loader','fabric'),('quilt-loader','quilt')]:
        if key in deps:
            from .loaders import install_loader
            from .worker import choose_java
            executable=java or choose_java(root,deps['minecraft'],'')
            version=install_loader(loader,deps['minecraft'],root,deps[key],executable,callback,network)
    return version


def import_pack(p,network,report,callback):
    path=Path(p['path'])
    validate_archive(path)
    root=Path(p['root'])
    game=Path(p['game_dir'])
    instance_name = p.get('instance_name')
    if instance_name:
        from .core import version_dir
        if game.resolve() != version_dir(root, instance_name):
            raise ValueError('整合包实例目录与版本名称不匹配')
    if p.get('require_empty'):
        from .pack_destination import empty_pack_destination
        empty_pack_destination(root)
    root.mkdir(parents=True,exist_ok=True)
    game.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        def find(filename):
            candidates=[n for n in names if n==filename or n.endswith('/'+filename)]
            return min(candidates,key=lambda n:n.count('/')) if candidates else None
        index_name=find('modrinth.index.json')
        cf_name=find('manifest.json')
        mmc_name=find('mmc-pack.json')
        hmcl_name=find('modpack.json') or find('pack.json')
        dep={}
        name=path.stem
        prefix=''
        records=[]
        if index_name:
            index=json.loads(z.read(index_name))
            if index.get('formatVersion')!=1 or index.get('game')!='minecraft':raise ValueError('不支持的 mrpack 格式')
            dep=index['dependencies']
            name=index['name']
            prefix=index_name.removesuffix('modrinth.index.json')
            for file in index.get('files',[]):
                if file.get('env',{}).get('client','required')=='unsupported' or (file.get('env',{}).get('client')=='optional' and not p.get('optional_files',False)):continue
                safe_child(game,file['path'])
                if not any(file.get('hashes',{}).get(key) for key in ['sha512','sha256','sha1','md5']):raise ValueError('整合包文件缺少校验值：'+file['path'])
                if not file.get('downloads') or any(not isinstance(url,str) or not url.startswith('https://') for url in file['downloads']):raise ValueError('整合包文件下载地址必须是 HTTPS')
            for file in index.get('files',[]):
                side=file.get('env',{}).get('client','required')
                if side=='unsupported' or (side=='optional' and not p.get('optional_files',False)):continue
                target=safe_child(game,file['path'])
                urls=file.get('downloads',[])
                if not urls:raise ValueError('整合包文件缺少下载链接')
                error=None
                for url in urls:
                    try:
                        network.file(url,target,file['hashes'],progress=report)
                        error=None
                        break
                    except (ValueError,Exception) as exc:
                        error=exc
                if error:raise error
                records.append(dict(path=file['path'],url=url,hashes=file['hashes'],kind='mod' if file['path'].startswith('mods/') else 'resourcepack'))
            for folder in ['overrides/','client-overrides/']:
                for entry in z.infolist():
                    if entry.filename.startswith(prefix+folder) and not entry.is_dir():
                        relative=entry.filename[len(prefix+folder):]
                        target=safe_child(game,relative)
                        target.parent.mkdir(parents=True,exist_ok=True)
                        with z.open(entry) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst)
        elif cf_name and json.loads(z.read(cf_name)).get('minecraft'):
            info=json.loads(z.read(cf_name))
            dep['minecraft']=info['minecraft']['version']
            name=info.get('name',name)
            prefix=cf_name.removesuffix('manifest.json')
            for loader in info['minecraft'].get('modLoaders',[]):
                identity=loader['id']
                for start,key in [('forge-','forge'),('neoforge-','neoforge'),('fabric-','fabric-loader'),('quilt-','quilt-loader')]:
                    if identity.startswith(start):dep[key]=identity[len(start):]
            from .pack_files import plan_curseforge
            plan,missing=plan_curseforge(info,game,get,p.get('_api_key',''),p.get('manual_files',[]),report,p.get('optional_files',False))
            if missing:
                # A publisher may already include the exact restricted file in
                # overrides. Reuse it only after verifying the API checksum.
                override_prefix=prefix+info.get('overrides','overrides').rstrip('/')+'/'
                for entry in plan:
                    if entry['local'] or entry['meta'].get('downloadUrl'):continue
                    for member in z.infolist():
                        if member.is_dir() or not member.filename.startswith(override_prefix) or member.filename.rsplit('/',1)[-1]!=entry['meta']['fileName']:continue
                        verified=True
                        for algorithm,expected in entry['hashes'].items():
                            with z.open(member) as stream:digest=hashlib.file_digest(stream,algorithm).hexdigest()
                            if digest.lower()!=expected.lower():verified=False;break
                        if not verified:continue
                        entry['target'].parent.mkdir(parents=True,exist_ok=True)
                        with z.open(member) as source,entry['target'].open('wb') as target:shutil.copyfileobj(source,target)
                        entry['local']=entry['target'];break
                found={entry['meta']['fileName'] for entry in plan if entry['local']}
                missing=[entry for entry in missing if entry['name'] not in found]
            if missing:
                from .pack_files import resolve_missing
                from .mcmod import McmodClient
                missing=resolve_missing(plan,missing,lambda url,**kw:get(url,key=p.get('_api_key','') if 'api.curseforge.com/' in url else '',**kw),network,report,McmodClient(root/'.cache',p.get('_network',{}).get('proxy','')))
            if missing:
                retry={key:value for key,value in p.items() if key not in {'_api_key','_network','require_empty'}}
                return dict(status='needs_manual_files',missing_files=missing,retry=retry,root=str(root),game_dir=str(game),pack_name=name)
            for entry in plan:
                meta=entry['meta'];target=entry['target'];local=entry['local']
                if local:
                    if local.resolve()!=target.resolve():target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(local,target)
                else:network.file(meta['downloadUrl'],target,entry['hashes'],progress=report)
                if meta.get('downloadUrl'):records.append(dict(path=target.relative_to(game).as_posix(),url=meta['downloadUrl'],hashes=entry['hashes'],kind='mod'))
            overrides=prefix+info.get('overrides','overrides').rstrip('/')+'/'
            for entry in z.infolist():
                if entry.filename.startswith(overrides) and not entry.is_dir():
                    target=safe_child(game,entry.filename[len(overrides):])
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(entry) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst)
        else:
            if mmc_name:
                info=json.loads(z.read(mmc_name))
                prefix=mmc_name.removesuffix('mmc-pack.json')
                for component in info.get('components',[]):
                    key={'net.minecraft':'minecraft','net.fabricmc.fabric-loader':'fabric-loader','org.quiltmc.quilt-loader':'quilt-loader','net.minecraftforge':'forge','net.neoforged':'neoforge'}.get(component['uid'])
                    if key:dep[key]=component['version']
            elif hmcl_name:
                info=json.loads(z.read(hmcl_name))
                prefix=hmcl_name.rsplit('/',1)[0]+'/' if '/' in hmcl_name else ''
                name=info.get('name',name)
                for addon in info.get('addons',[]):
                    key={'game':'minecraft','minecraft':'minecraft','fabric':'fabric-loader','quilt':'quilt-loader','forge':'forge','neoforge':'neoforge'}.get(addon.get('id'))
                    if key:dep[key]=addon['version']
            extracted=0
            for entry in z.infolist():
                if entry.is_dir() or not entry.filename.startswith(prefix):continue
                relative=entry.filename[len(prefix):]
                for start in ['.minecraft/','minecraft/','overrides/']:
                    if relative.startswith(start):relative=relative[len(start):];break
                first=relative.split('/')[0]
                if first in {'versions','libraries','assets','runtime'}:
                    target=safe_child(root,relative)
                elif first in GAME_FOLDERS:
                    target=safe_child(game,relative)
                else:continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(entry) as src,target.open('wb') as dst:shutil.copyfileobj(src,dst)
                extracted+=1
            if not extracted and not dep:raise ValueError('未识别到受支持的整合包内容')
        if not dep.get('minecraft'):
            from .core import installed_versions
            candidates=installed_versions(root)
            if not candidates:raise ValueError('整合包没有 Minecraft 版本信息')
            version=candidates[0]['id']
            mc.install.install_minecraft_version(version,root,callback)
        else:
            version=install_dependencies(dep,str(root),p.get('java',''),callback,network)
        write_json(game/'.voyager-resources.json',records)
        if instance_name and version != instance_name:
            write_json(game / (instance_name + '.json'), {'id': instance_name, 'inheritsFrom': version, 'craftdockPackVersion': version})
            version = instance_name
        metadata_dir = game if instance_name else root
        write_json(metadata_dir/'instance.json',dict(name=name,version=version,game_dir=str(game),imported_from=path.name))
        return dict(version=version,game_dir=str(game),pack_name=name,root=str(root))


def export_pack(p,report):
    root=Path(p['root'])
    game=Path(p['game_dir']).resolve()
    target=Path(p['target']).resolve()
    if target.is_relative_to(game):raise ValueError('导出文件不能放在游戏内容目录内')
    deps=dependencies(root,p['version'])
    from .version_actions import export_candidates
    from urllib.parse import urlparse
    candidates=export_candidates(game)
    if 'selected_files' in p:
        requested=p['selected_files']
        if not isinstance(requested,list) or any(not isinstance(v,str) for v in requested):raise ValueError('导出文件列表格式错误')
        for relative in requested:safe_child(game,relative)
        unknown=set(requested)-set(candidates)
        if unknown:raise ValueError('导出文件不存在或不在允许的内容目录中：'+sorted(unknown)[0])
        selected=set(requested)
    else:
        selected={f for f in candidates if f.split('/')[0] not in {'saves','screenshots','journeymap','XaeroWorldMap','XaeroWaypoints'} or (p.get('include_saves') and f.startswith('saves/'))}
    records=read_json(game/'.voyager-resources.json',[])
    index=dict(formatVersion=1,game='minecraft',versionId=p.get('pack_version','1.0.0'),name=p.get('name',p['version']),summary=p.get('summary',''),files=[],dependencies=deps)
    tracked=set()
    for r in records:
        relative=r.get('path','')
        if relative not in selected or relative in tracked or p.get('embed_resources'):continue
        file=safe_child(game,relative);url=r.get('url','');parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.username or parsed.password or not parsed.hostname:continue
        if p.get('modrinth_only') and parsed.hostname.lower()!='cdn.modrinth.com':continue
        hashes={}
        for algo in ['sha1','sha512']:
            with file.open('rb') as stream:hashes[algo]=hashlib.file_digest(stream,algo).hexdigest()
        index['files'].append(dict(path=relative,hashes=hashes,env={'client':'required','server':'optional'},downloads=[url],fileSize=file.stat().st_size))
        tracked.add(relative)
    files=[safe_child(game,f) for f in sorted(selected)]
    temp=target.with_name(target.name+'.part')
    report('maximum',len(files))
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('modrinth.index.json',json.dumps(index,ensure_ascii=False,indent=2))
        for i,file in enumerate(files):
            relative=file.relative_to(game).as_posix()
            if relative not in tracked:z.write(file,'overrides/'+relative)
            report('progress',i+1)
        if p.get('include_launcher'):
            app=Path(__file__).resolve().parents[1]
            for prefix in ['main.py','requirements.txt','README.md','LICENSE','LICENSE-MIT-ORIGINAL','THIRD_PARTY_NOTICES.md','third_party_licenses','lantern']:
                source=app/prefix
                for file in ([source] if source.is_file() else source.rglob('*')):
                    if not file.is_file() or file.is_symlink() or '__pycache__' in file.parts:continue
                    rel=file.relative_to(app).as_posix()
                    if rel.startswith('lantern/') and not (file.parent==app/'lantern' and file.suffix=='.py') and rel not in {'lantern/data/wiki/SOURCES.json','lantern/data/wiki/grass-block.png','lantern/data/wiki/crafting-table.png','lantern/data/app.ico','lantern/data/app.png','lantern/data/wordmark.png','lantern/data/OptiFineBridge.java','lantern/data/OptiFineBridge.class'}:continue
                    z.write(file,'craftdock/'+file.relative_to(app).as_posix())
        if p.get('personalization'):
            safe={k:v for k,v in p['personalization'].items() if k in {'theme','home_text'} and isinstance(v,str)}
            z.writestr('craftdock-personalization.json',json.dumps(safe,ensure_ascii=False,indent=2))
    temp.replace(target)
    return dict(path=str(target),files=len(files),indexed=len(tracked))
