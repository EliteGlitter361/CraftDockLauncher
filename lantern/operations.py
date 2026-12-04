"""Extended worker operations; no PCL implementation is imported."""
from pathlib import Path
import json,time
import requests
import minecraft_launcher_lib as mc
from . import auth,packs,resources,tools
from .network import Network
from .core import write_json

NOT_HANDLED=object()


def perform(p,w):
    task=p['task']
    net=getattr(w,'NETWORK',None) or Network(p.get('_network'),w.emit)
    if task=='check_update':
        from .customization import fetch_update
        return fetch_update(p['url'])
    if task=='download_update':
        net.file(p['url'],p['target'],{'sha256':p['sha256']},progress=w.emit)
        return {'path':p['target']}
    if task=='search':return resources.search(p,w.emit)
    if task=='resource_details':
        from .resource_files import details
        return details(p,w.emit)
    if task == 'download_pack':
        from .pack_destination import empty_pack_destination, named_pack_destination

        if p.get('instance_name'):
            # Preserve queued jobs created by versions that install into a named instance.
            destination = named_pack_destination(p['root'], p['instance_name'])
            destination.mkdir(parents=True, exist_ok=False)
            game_dir = destination
        else:
            destination = empty_pack_destination(p['root'])
            game_dir = destination / 'game'
        suffix = '.zip' if p['platform'] == 'curseforge' else '.mrpack'
        archive = destination / ('原始整合包' + suffix)
        w.emit('status', '下载整合包文件')
        resources.install({**p, 'game_dir': str(destination), 'destination': str(destination),
                           'pack_archive': archive.name}, net, w.emit)
        w.emit('status', '准备安装整合包')
        return packs.import_pack({**p, 'task': 'import_pack', 'path': str(archive),
                                  'game_dir': str(game_dir)}, net, w.emit, w.callbacks())
    if task=='resource':return resources.install(p,net,w.emit)
    if task=='mrpack' or task=='import_pack':return packs.import_pack(p,net,w.emit,w.callbacks())
    if task=='export_pack':return packs.export_pack(p,w.emit)
    if task=='mod_updates':return resources.update_check(p)
    if task=='inspect_mods':
        files=[f for f in sorted((Path(p['game_dir'])/'mods').glob('*.jar*')) if f.is_file() and not f.is_symlink() and f.name.endswith(('.jar','.jar.disabled'))]
        w.emit('maximum',max(1,len(files)));result=[]
        for i,file in enumerate(files):result.append(tools.inspect_mod(file));w.emit('progress',i+1)
        return result
    if task=='dependency_audit':return tools.dependency_audit(p['root'],p['version'],w.emit)
    if task=='java_runtime':
        mc.runtime.install_jvm_runtime(p['component'],p['root'],w.callbacks(),max_workers=int(p.get('_network',{}).get('download_threads',8)))
        return {'path':mc.runtime.get_executable_path(p['component'],p['root'])}
    if task=='runtime_list':return mc.runtime.get_jvm_runtimes()
    if task=='source_test':
        urls=[('Mojang','https://piston-meta.mojang.com/mc/game/version_manifest_v2.json'),('BMCLAPI',net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')+'/mc/game/version_manifest_v2.json'),('Modrinth','https://api.modrinth.com/v2/tag/game_version'),('MCIM',net.options.get('mcim_url','https://mod.mcimirror.top')+'/modrinth/v2/tag/game_version')]
        results=[]
        from .network import ORIGINAL_REQUEST
        for name,url in urls:
            started=time.monotonic()
            try:
                with requests.Session() as session:
                    r=ORIGINAL_REQUEST(session,'GET',url,timeout=(6,10),headers={'User-Agent':'CraftDock/0.2.0'})
                    r.raise_for_status()
                    r.json()
                results.append({'name':name,'ms':int((time.monotonic()-started)*1000),'ok':True})
            except Exception as e:results.append({'name':name,'ok':False,'error':type(e).__name__})
        return results
    if task=='ygg_login':return auth.ygg_login(p['server'],p['username'],p['password'])
    if task=='profile':
        profile=auth.microsoft_profile(p['client_id'],p['redirect'],p['refresh_token'])
        w.emit('account',profile)
        return auth.skin_operation(p,profile)
    if task=='offline_skin':return {'path':tools.install_offline_skin(p['game_dir'],p['path'],p.get('slim',False))}
    if task=='optifine_list':
        items=resources.get(net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')+'/optifine/versionList')
        return [i for i in items if not p.get('game') or i.get('mcversion')==p['game']]
    if task=='optifine_download':
        item=p['item']
        base=net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')
        url=base+'/optifine/'+item['mcversion']+'/'+item['type']+'/'+item['patch']
        filename=item.get('filename',f'OptiFine_{item["mcversion"]}_{item["type"]}_{item["patch"]}.jar')
        from .core import safe_child
        target=safe_child(Path(p['root'])/'installers',filename)
        hashes={k:item[k] for k in ['sha1','sha256','md5'] if item.get(k)}
        net.file(url,target,hashes,progress=w.emit)
        # Hash is not provided by every OptiFine metadata entry. Report verification status.
        return {'path':str(target),'verified':bool(hashes)}
    if task=='liteloader_list':
        items=resources.get(net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')+'/liteloader/list')
        return [i for i in items if not p.get('game') or i['mcversion']==p['game']]
    if task=='liteloader_install':
        from .legacy import install_liteloader
        return install_liteloader(p,net,w.callbacks(),w.emit)
    if task=='optifine_install':
        from .legacy import install_optifine
        mc.install.install_minecraft_version(p['item']['mcversion'],p['root'],w.callbacks())
        java=w.choose_java(p['root'],p['item']['mcversion'],p.get('java',''))
        return install_optifine(p,net,w.callbacks(),w.emit,java)
    return NOT_HANDLED
