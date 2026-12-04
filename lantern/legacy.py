"""Legacy loaders through public metadata and the vendor's own installer."""
import hashlib,os,subprocess,zipfile
from pathlib import Path
import minecraft_launcher_lib as mc
from .core import safe_child,write_json,read_json,installed_versions


def install_liteloader(p,net,callback,report):
    item=p['item'];base=item['mcversion'];build=item['build'];root=Path(p['root'])
    mc.install.install_minecraft_version(base,root,callback)
    version=item['version'];relative=f'com/mumfrey/liteloader/{version}/liteloader-{version}.jar'
    from urllib.parse import urlencode
    url=net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')+'/liteloader/download?'+urlencode({'mcversion':base,'version':version,'type':item['type']})
    target=safe_child(root/'libraries',relative)
    net.file(url,target,{'md5':build.get('md5',item['hash'])},progress=report)
    sha=hashlib.sha1(target.read_bytes()).hexdigest()
    identity=base+'-LiteLoader-'+str(build.get('lastSuccessfulBuild',version))
    parent=read_json(root/'versions'/base/(base+'.json'))
    info=dict(id=identity,inheritsFrom=base,type='release',mainClass='net.minecraft.launchwrapper.Launch',libraries=[*build.get('libraries',[]),{'name':'com.mumfrey:liteloader:'+version,'downloads':{'artifact':{'path':relative,'url':url,'sha1':sha,'size':target.stat().st_size}}}])
    if 'minecraftArguments' in parent:info['minecraftArguments']=parent['minecraftArguments']+' --tweakClass '+build['tweakClass']
    else:info['arguments']={'game':['--tweakClass',build['tweakClass']]}
    write_json(root/'versions'/identity/(identity+'.json'),info)
    mc.install.install_minecraft_version(identity,root,callback)
    return {'version':identity}


def install_optifine(p,net,callback,report,java):
    root=Path(p['root']);item=p['item'];base=item['mcversion']
    mc.install.install_minecraft_version(base,root,callback)
    filename=item.get('filename',f'OptiFine_{base}_{item["type"]}_{item["patch"]}.jar')
    jar=safe_child(root/'installers',filename)
    url=net.options.get('bmcl_url','https://bmclapi2.bangbang93.com')+f'/optifine/{base}/{item["type"]}/{item["patch"]}'
    net.file(url,jar,{k:item[k] for k in ['sha1','sha256','md5'] if item.get(k)},progress=report)
    with zipfile.ZipFile(jar) as z:
        if 'optifine/Installer.class' not in z.namelist() or z.testzip() is not None:raise ValueError('OptiFine 安装器结构无效')
    profiles=root/'launcher_profiles.json'
    if not profiles.exists():write_json(profiles,{'profiles':{}})
    before={v['id'] for v in installed_versions(root)}
    bridge=Path(__file__).parent/'data'
    report('status','运行 OptiFine 原版安装逻辑')
    proc=subprocess.run([java,'-Djava.awt.headless=true','-cp',str(jar)+os.pathsep+str(bridge),'OptiFineBridge',str(root.resolve())],capture_output=True,text=True,errors='replace',timeout=240,creationflags=0x08000000 if os.name=='nt' else 0)
    if proc.returncode:raise ValueError('OptiFine 安装失败：'+(proc.stderr or proc.stdout)[-1200:])
    candidates=[v['id'] for v in installed_versions(root) if 'optifine' in v['id'].lower() and base in v['id']]
    if not candidates:raise ValueError('安装器未生成可识别的 OptiFine 版本')
    identity=next((v for v in candidates if v not in before),candidates[0])
    mc.install.install_minecraft_version(identity,root,callback)
    return {'version':identity}
