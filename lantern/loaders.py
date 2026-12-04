"""Loader installs with explicit result IDs and mirrored NeoForge client inputs."""
from pathlib import Path
import copy,json,os,re,subprocess,zipfile
import requests
import minecraft_launcher_lib as mc
from .core import safe_child,read_json,write_json,version_dir,validate_archive


def loader_versions(loader,game):
    if loader=='neoforge':
        from minecraft_launcher_lib._helper import get_requests_response_cache
        artifact='forge' if game=='1.20.1' else 'neoforge'
        data=get_requests_response_cache('https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/'+artifact).json()
        if game=='1.20.1':versions=[v for v in data['versions'] if v.startswith('1.20.1-') and v!='1.20.1-47.1.82']
        else:
            target=game.removeprefix('1.').removesuffix('.0');versions=[]
            for value in data['versions']:
                match=re.match(r'^(\d+\.\d+)',value)
                if match and match[1].removesuffix('.0')==target:versions.append(value)
        return sorted(versions,key=lambda value:tuple((0,int(part)) if part.isdigit() else (1,part) for part in re.split(r'(\d+)',value)),reverse=True)
    return mc.mod_loader.get_mod_loader(loader).get_loader_versions(game,False)


def install_loader(loader,game,root,loader_version,java,callback,network=None):
    if not loader_version:
        versions=loader_versions(loader,game)
        if not versions:raise ValueError('此 Minecraft 版本没有兼容加载器')
        loader_version=versions[0]
    if loader=='neoforge':return install_neoforge(game,root,loader_version,java,callback,network)
    implementation=mc.mod_loader.get_mod_loader(loader)
    result=implementation.install(game,root,loader_version=loader_version,callback=callback,java=java)
    return result if isinstance(result,str) and result else implementation.get_installed_version(game,loader_version)


def install_neoforge(game,root,version,java,callback,network=None):
    from .network import Network
    from minecraft_launcher_lib._helper import get_library_path,get_jar_mainclass,SUBPROCESS_STARTUP_INFO
    net=network or Network();root=Path(root).resolve();artifact='forge' if game=='1.20.1' else 'neoforge'
    if game=='1.20.1' and not version.startswith('1.20.1-'):version='1.20.1-'+version
    url=f'https://maven.neoforged.net/releases/net/neoforged/{artifact}/{version}/{artifact}-{version}-installer.jar'
    response=net.request(net.session(),'GET',url+'.sha1');response.raise_for_status()
    digest=response.text.strip().split()[0];response.close()
    if not re.fullmatch(r'[0-9a-fA-F]{40}',digest):raise ValueError('NeoForge 安装器没有有效 SHA-1')
    installer=safe_child(root/'.launcher-downloads',artifact+'-'+version+'-installer.jar')
    net.file(url,installer,{'sha1':digest},progress=lambda *_:None);validate_archive(installer)
    with zipfile.ZipFile(installer) as archive:
        profile=json.loads(archive.read('install_profile.json'))
        if profile['minecraft']!=game:raise ValueError('NeoForge 安装器与所选 Minecraft 版本不一致')
        metadata=json.loads(archive.read(profile.get('json','/version.json').lstrip('/')))
        identity=metadata['id'];folder=version_dir(root,identity)
        if metadata.get('inheritsFrom')!=game:raise ValueError('NeoForge 版本继承信息不符')
        mc.install.install_minecraft_version(game,root,callback)
        for entry in archive.infolist():
            if entry.filename.startswith('maven/') and not entry.is_dir():
                target=safe_child(root/'libraries',entry.filename[6:]);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(entry))
        libraries=profile.get('libraries',[])
        for lib in libraries:
            data=lib.get('downloads',{}).get('artifact',{})
            if data.get('path'):safe_child(root/'libraries',data['path'])
        mc.install.install_libraries(game,libraries,str(root),callback)
        variables={'MINECRAFT_JAR':str(version_dir(root,game)/(game+'.jar')),'INSTALLER':str(installer),'ROOT':str(root),'SIDE':'client','LIBRARY_DIR':str(root/'libraries')}
        def library(coordinate):
            file=Path(get_library_path(coordinate,str(root))).resolve()
            if not file.is_relative_to(root/'libraries'):raise ValueError('处理器库路径超出 libraries')
            return str(file)
        for name,values in profile.get('data',{}).items():
            value=values.get('client','')
            if value.startswith('[') and value.endswith(']'):value=library(value[1:-1])
            elif value.startswith('/') and value.lstrip('/') in archive.namelist():
                target=safe_child(root/'.launcher-downloads'/('neo-'+version),value.lstrip('/'));target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(value.lstrip('/')));value=str(target)
            elif value.startswith("'") and value.endswith("'"):value=value[1:-1]
            variables[name]=value
    base=read_json(version_dir(root,game)/(game+'.json'))
    processors=[p for p in profile.get('processors',[]) if 'client' in p.get('sides',['client'])]
    callback.get('setMax',lambda *_:None)(len(processors))
    for index,processor in enumerate(processors):
        args=processor.get('args',[])
        if 'DOWNLOAD_MOJMAPS' in args:
            mapping=base.get('downloads',{}).get('client_mappings')
            if not mapping or not variables.get('MOJMAPS'):raise ValueError('缺少 Minecraft 客户端映射文件信息')
            net.file(mapping['url'],variables['MOJMAPS'],{'sha1':mapping['sha1']},progress=lambda *_:None)
        else:
            def expand(value):
                for name,replacement in variables.items():value=value.replace('{'+name+'}',replacement)
                return library(value[1:-1]) if value.startswith('[') and value.endswith(']') else value
            paths=[library(value) for value in [*processor.get('classpath',[]),processor['jar']]]
            if any(not Path(path).is_file() for path in paths):raise ValueError('NeoForge 处理器依赖未下载完整')
            callback.get('setStatus',lambda *_:None)('处理 NeoForge 客户端：'+processor['jar'])
            command=[java,'-cp',os.pathsep.join(paths),get_jar_mainclass(paths[-1]),*[expand(value) for value in args]]
            result=subprocess.run(command,cwd=str(root),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',startupinfo=SUBPROCESS_STARTUP_INFO)
            if result.returncode:raise RuntimeError('NeoForge 处理器失败：'+processor['jar']+'\n'+result.stdout[-1600:])
        callback.get('setProgress',lambda *_:None)(index+1)
    write_json(folder/(identity+'.json'),metadata)
    mc.install.install_minecraft_version(identity,root,callback)
    return identity
