import hashlib,json,os
from pathlib import Path
import re,zipfile
from concurrent.futures import ThreadPoolExecutor
import minecraft_launcher_lib as mc
from .core import safe_child,version_dir,resolve_version,read_json


def inspect_mod(path):
    file=Path(path)
    result=dict(file=file.name,id='',name=file.name,version='',description='',dependencies=[],loader='unknown')
    try:
        with zipfile.ZipFile(file) as z:
            names=z.namelist();icon=''
            if 'fabric.mod.json' in names:
                info=json.loads(z.read('fabric.mod.json'));icon=info.get('icon','')
                result.update(id=info.get('id',''),name=info.get('name',file.name),version=str(info.get('version','')),description=info.get('description',''),dependencies=info.get('depends',{}),loader='fabric')
            elif 'quilt.mod.json' in names:
                info=json.loads(z.read('quilt.mod.json'))['quilt_loader'];icon=info.get('metadata',{}).get('icon','')
                result.update(id=info.get('id',''),name=info.get('metadata',{}).get('name',file.name),version=str(info.get('version','')),dependencies=info.get('depends',[]),loader='quilt')
            else:
                name=next((n for n in ['META-INF/neoforge.mods.toml','META-INF/mods.toml'] if n in names),None)
                if name:
                    import tomllib
                    info=tomllib.loads(z.read(name).decode('utf-8'))
                    mod=info.get('mods',[{}])[0];icon=mod.get('logoFile',info.get('logoFile',''))
                    result.update(id=mod.get('modId',''),name=mod.get('displayName',file.name),version=str(mod.get('version','')),description=mod.get('description',''),dependencies=info.get('dependencies',{}),loader='neoforge' if 'neoforge' in name else 'forge')
                elif 'mcmod.info' in names:
                    info=json.loads(z.read('mcmod.info'))
                    mod=(info if isinstance(info,list) else info.get('modList',[{}]))[0];icon=mod.get('logoFile','')
                    result.update(id=mod.get('modid',''),name=mod.get('name',file.name),version=str(mod.get('version','')),description=mod.get('description',''),dependencies=mod.get('dependencies',[]),loader='forge')
            try:
                if isinstance(icon,dict):icon=next(iter(icon.values()),'')
                if isinstance(icon,str) and icon in names and z.getinfo(icon).file_size<=8*1024*1024:
                    from PySide6.QtCore import QBuffer,QByteArray,QIODevice,Qt
                    from PySide6.QtGui import QImageReader
                    import base64
                    data=QByteArray(z.read(icon));buffer=QBuffer(data);buffer.open(QIODevice.ReadOnly)
                    reader=QImageReader(buffer);size=reader.size()
                    if size.isValid() and size.width()*size.height()<=16_000_000:
                        image=reader.read().scaled(64,64,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                        output=QByteArray();destination=QBuffer(output);destination.open(QIODevice.WriteOnly)
                        if not image.isNull() and image.save(destination,'PNG'):result['icon_png']=base64.b64encode(bytes(output)).decode('ascii')
            except (ValueError,OSError,KeyError,RuntimeError):pass
    except (OSError,ValueError,KeyError,zipfile.BadZipFile,IndexError) as exc:
        result['error']=type(exc).__name__
    return result


def dependency_audit(root,version,report):
    root=Path(root)
    checks={}
    seen=set()
    def add(path,sha=None):
        path=Path(path).resolve()
        if not path.is_relative_to(root.resolve()):raise ValueError('依赖清单包含目录外路径')
        checks[str(path)]=sha or checks.get(str(path))
    def metadata(identity):
        if identity in seen:raise ValueError('循环继承')
        seen.add(identity)
        data=read_json(version_dir(root,identity)/(identity+'.json'))
        if not data:raise ValueError('缺少版本 JSON：'+identity)
        if data.get('inheritsFrom'):metadata(data['inheritsFrom'])
        client=data.get('downloads',{}).get('client')
        if client or not data.get('inheritsFrom'):add(version_dir(root,identity)/(identity+'.jar'),(client or {}).get('sha1'))
        for lib in data.get('libraries',[]):
            if lib.get('rules'):
                from minecraft_launcher_lib._helper import parse_rule_list
                if not parse_rule_list(lib['rules'],{}):continue
            for info in [lib.get('downloads',{}).get('artifact')]:
                if info and info.get('path'):add(safe_child(root/'libraries',info['path']),info.get('sha1'))
        for path in mc.command.get_libraries(data,str(root)).split(os.pathsep):
            if path:add(path)
        import platform
        os_name={'Windows':'windows','Linux':'linux','Darwin':'osx'}.get(platform.system(),'windows')
        for lib in data.get('libraries',[]):
            if lib.get('rules'):
                from minecraft_launcher_lib._helper import parse_rule_list
                if not parse_rule_list(lib['rules'],{}):continue
            classifier=lib.get('natives',{}).get(os_name,'').replace('${arch}','64' if platform.architecture()[0]=='64bit' else '32')
            native=lib.get('downloads',{}).get('classifiers',{}).get(classifier)
            if native and native.get('path'):add(safe_child(root/'libraries',native['path']),native.get('sha1'))
        if data.get('assetIndex'):
            index=root/'assets/indexes'/(data.get('assets',data['assetIndex']['id'])+'.json')
            add(index,data['assetIndex'].get('sha1'))
            content=read_json(index,{})
            for obj in content.get('objects',{}).values():
                add(root/'assets/objects'/obj['hash'][:2]/obj['hash'],obj['hash'])
        logging=data.get('logging',{}).get('client',{}).get('file')
        if logging:add(root/'assets/log_configs'/logging['id'],logging.get('sha1'))
    metadata(version)
    info=resolve_version(root,version)
    executable=mc.runtime.get_executable_path(info.get('javaVersion',{}).get('component','jre-legacy'),root)
    if not executable:
        checks[str(root/'runtime'/'[版本要求的 Java 未安装]')]=None
    report('maximum',len(checks))
    def inspect(item):
        path,sha=item
        file=Path(path)
        if not file.is_file():return {'path':path,'state':'missing'}
        if sha:
            with file.open('rb') as stream:
                if hashlib.file_digest(stream,'sha1').hexdigest()!=sha:return {'path':path,'state':'corrupt'}
        return None
    problems=[]
    with ThreadPoolExecutor(max_workers=8) as executor:
        for i,result in enumerate(executor.map(inspect,checks.items())):
            if result:problems.append(result)
            report('progress',i+1)
    return dict(checked=len(checks),problems=problems)


def install_offline_skin(game,path,slim=False):
    from PySide6.QtGui import QImage
    image=QImage(str(path))
    if image.isNull() or image.width()!=64 or image.height() not in {32,64}:raise ValueError('皮肤须为 64×64 或 64×32 的 PNG')
    target=Path(game)/'resourcepacks/CraftDock-OfflineSkin.zip'
    target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('pack.mcmeta',json.dumps({'pack':{'pack_format':9,'description':'CraftDock local offline skin'}}))
        for name in ['steve','alex']:
            z.write(path,f'assets/minecraft/textures/entity/{name}.png')
            for model in ['wide','slim']:
                for modern in ['alex','ari','efe','kai','makena','noor','steve','sunny','zuri']:
                    z.write(path,f'assets/minecraft/textures/entity/player/{model}/{modern}.png')
    return str(target)
