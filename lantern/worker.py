from __future__ import annotations
import contextlib
import json
import os
from pathlib import Path
import shlex
import sys
import threading
import zipfile
import requests
import minecraft_launcher_lib as mc
from .core import (safe_child, version_dir, resolve_version, java_candidates,
                   java_version, validate_archive, read_json, write_json)

OUT = None
NETWORK = None
OUTPUT_LOCK = threading.Lock()


def emit(kind, data):
    with OUTPUT_LOCK:
        OUT.write(json.dumps({'event': kind, 'data': data}, ensure_ascii=False) + '\n')
        OUT.flush()


def callbacks():
    return {'setStatus': lambda s: emit('status', str(s)),
            'setMax': lambda n: emit('maximum', n),
            'setProgress': lambda n: emit('progress', n)}


def request(url, params=None):
    response = requests.get(url, params=params, timeout=(15, 60),
                            headers={'User-Agent': 'CraftDock/0.1.0 (Python Minecraft launcher)'})
    response.raise_for_status()
    return response.json()


def download(url, target, hashes):
    if not url.startswith('https://'):
        raise ValueError('资源下载必须使用 HTTPS')
    if not (hashes.get('sha512') or hashes.get('sha1')):
        raise ValueError('资源没有提供校验值')
    from .network import Network
    (NETWORK or Network(report=emit)).file(url, target, hashes, progress=emit)


def resource_versions(project, game, loader, kind):
    params = {'game_versions': json.dumps([game])} if game else {}
    if kind == 'mod' and loader:
        params['loaders'] = json.dumps([loader])
    return request(f'https://api.modrinth.com/v2/project/{project}/version', params)


def install_resource(payload):
    game, loader, kind = payload['game'], payload['loader'], payload['kind']
    folder = {'mod': 'mods', 'resourcepack': 'resourcepacks', 'shader': 'shaderpacks'}[kind]
    destination = Path(payload['game_dir']) / folder


    visited = set()
    files = []
    def visit(project=None, version_id=None):
        key = version_id or project
        if key in visited:
            return
        visited.add(key)
        if len(visited) > 100:
            raise ValueError('依赖数量超过 100，请检查项目')
        if version_id:
            version = request('https://api.modrinth.com/v2/version/' + version_id)
            if game and game not in version['game_versions']:
                raise ValueError('依赖不支持所选 Minecraft 版本')
            if kind == 'mod' and loader and loader not in version['loaders']:
                raise ValueError('依赖不支持所选加载器')
        else:
            versions = resource_versions(project, game, loader, kind)
            if not versions:
                raise ValueError('没有兼容版本，请检查 Minecraft 版本和加载器')
            version = versions[0]
        for dep in version.get('dependencies', []):
            if dep['dependency_type'] == 'required':
                if dep.get('version_id') or dep.get('project_id'):
                    visit(dep.get('project_id'), dep.get('version_id'))
        choices = version.get('files', [])
        if not choices:
            raise ValueError('此资源没有可下载文件')
        file = next((f for f in choices if f.get('primary')), choices[0])
        target = safe_child(destination, file['filename'])
        emit('status', '下载 ' + file['filename'])
        download(file['url'], target, file['hashes'])
        files.append(str(target))
    visit(payload['project'])
    return {'files': files}


def choose_java(root, version, configured, *, install_missing=True):
    info = resolve_version(root, version)
    runtime = info.get('javaVersion', {})
    required = runtime.get('majorVersion', 8)
    if configured:
        details = java_version(configured)
        if details['major'] is not None and details['major'] < required:
            raise ValueError(f'此版本需要 Java {required} 或更新版本，当前为 {details["major"]}')
        return configured
    component = runtime.get('component') or ('jre-legacy' if required<=8 else None)
    if component:
        executable = mc.runtime.get_executable_path(component, root)
        if executable and any((Path(root)/'runtime'/component).glob('*/.version')):
            return executable
    for candidate in java_candidates():
        try:
            if java_version(candidate)['major'] == required:
                return candidate
        except (OSError, ValueError):
            continue
    if component and install_missing:
        emit('status', f'安装游戏要求的 Java {required}')
        mc.runtime.install_jvm_runtime(component, root, callback=callbacks())
        executable = mc.runtime.get_executable_path(component, root)
        if executable:
            return executable
    raise ValueError(f'找不到 Java {required}；请在设置中选择 Java 可执行文件')


def _legacy_dispatch(p):
    task = p['task']
    if task == 'manifest':
        return request('https://piston-meta.mojang.com/mc/game/version_manifest_v2.json')['versions']
    if task == 'install':
        root, version = p['root'], p['version']
        version_dir(root, version)
        loader = p.get('loader', 'vanilla')
        if loader == 'vanilla':
            mc.install.install_minecraft_version(version, root, callbacks())
            installed = version
        else:
            mc.install.install_minecraft_version(version,root,callbacks())
            java = choose_java(root,version,p.get('java',''))
            from .loaders import install_loader
            installed=install_loader(loader,version,root,p.get('loader_version'),java,callbacks(),NETWORK)
        if p.get('install_java',True):
            choose_java(root,installed,p.get('java',''))
        manifest = version_dir(root, installed) / (installed + '.json')
        info = read_json(manifest)
        if isinstance(info, dict) and info.get('id') == installed:
            info['craftdockStandaloneVersion'] = True
            write_json(manifest, info)
        return {'version': installed}
    if task == 'loaders':
        from .loaders import loader_versions
        return loader_versions(p['loader'],p['version'])
    if task == 'search':
        facets = [[f'project_type:{p["kind"]}']]
        if p.get('game'):
            facets.append([f'versions:{p["game"]}'])
        if p['kind'] == 'mod' and p.get('loader'):
            facets.append([f'categories:{p["loader"]}'])
        return request('https://api.modrinth.com/v2/search', dict(
            query=p['query'], facets=json.dumps(facets), limit=30,
            offset=p.get('offset', 0), index='relevance'))
    if task == 'resource':
        return install_resource(p)
    if task == 'login':
        code = mc.microsoft_account.parse_auth_code_url(p['url'], p['state'])
        return mc.microsoft_account.complete_login(p['client_id'], None, p['redirect'], code, p['verifier'])
    if task == 'launch':
        config_path = version_dir(p['root'], p['version']) / (p['version'] + '.json')
        config = read_json(config_path, {})
        launch_version = p['version']
        if config.get('craftdockPackVersion') and config['craftdockPackVersion'] == config.get('inheritsFrom'):
            launch_version = config['craftdockPackVersion']
            version_dir(p['root'], launch_version)
        from .platform_features import launch_memory
        memory = launch_memory(p['game_dir'], p['memory'], p.get('auto_memory', False))
        if p.get('auto_memory') or memory != p['memory']:
            emit('status', f'自动分配游戏内存：{memory} MB')
        p['memory'] = memory
        if p.get('verify_before_launch'):
            emit('status','启动前校验并补全游戏依赖')
            mc.install.install_minecraft_version(launch_version,p['root'],callbacks())
        account = p['account']
        if account['kind'] == 'microsoft':
            emit('status', '刷新微软账户会话')
            profile = mc.microsoft_account.complete_refresh(p['client_id'], None, p['redirect'], p['refresh_token'])
            emit('account', profile)
            options = dict(username=profile['name'], uuid=profile['id'], token=profile['access_token'])
        elif account['kind'] in {'yggdrasil','nide'}:
            from .auth import ygg_refresh,injector
            profile=ygg_refresh(account,p['access_token'],p['client_token'])
            emit('ygg_account',profile)
            options=dict(username=profile['name'],uuid=profile['id'],token=profile['access_token'])
        else:
            options = dict(username=account['name'], uuid=account['id'], token='0')
        java = choose_java(p['root'], p['version'], p.get('java', ''), install_missing=p.get('install_java', True))
        custom = shlex.split(p.get('jvm', ''), posix=True)
        if account['kind'] in {'yggdrasil','nide'}:
            from .auth import injector,nide_agent
            from .network import Network
            if account['kind']=='nide':custom += nide_agent(NETWORK or Network(),p['root'],account['server_id'],emit)
            else:custom += injector(NETWORK or Network(),p['root'],account['server'],emit)
        gc=p.get('gc','default')
        if gc!='default' and not any('Use' in a and 'GC' in a for a in custom):
            major=java_version(java)['major']
            custom += ['-XX:+UseZGC'] if gc=='zgc' and major and major>=17 else ['-XX:+UseG1GC']
        if any(x.startswith(('-Xmx', '-Xms')) for x in custom):
            raise ValueError('内存参数请使用内存设置，不要在额外 JVM 参数中重复指定')
        options.update(executablePath=java, gameDirectory=p['game_dir'],
                       jvmArguments=[f'-Xmx{p["memory"]}M', '-Xms256M', *custom],
                       customResolution=True, resolutionWidth=str(p['width']),
                       resolutionHeight=str(p['height']), launcherName=p.get('custom_info') or 'CraftDock',
                       launcherVersion=__import__('lantern',fromlist=['__version__']).__version__, enableLoggingConfig=True)
        if p.get('server'):
            options.update(server=p['server'],port=str(p.get('server_port',25565)))
        if p.get('demo'):options['demo']=True
        Path(p['game_dir']).mkdir(parents=True, exist_ok=True)
        pre=p.get('pre_command','').strip()
        if pre:
            import subprocess
            emit('status','执行用户配置的启动前命令')
            if p.get('wait_pre_command',True):
                result=subprocess.run(pre,shell=True,cwd=p['game_dir'],capture_output=True,creationflags=0x08000000 if os.name=='nt' else 0)
                if result.returncode:raise ValueError('启动前命令执行失败')
            else:subprocess.Popen(pre,shell=True,cwd=p['game_dir'],creationflags=0x08000000 if os.name=='nt' else 0)
        if p.get('optimize_memory'):
            from .platform_features import optimize_own_memory
            optimize_own_memory()
        command = mc.command.get_minecraft_command(launch_version, p['root'], options)
        if p.get('custom_info') and '--versionType' in command:command[command.index('--versionType')+1]=p['custom_info']
        command += shlex.split(p.get('game_args',''),posix=True)
        if p.get('fullscreen'):command.append('--fullscreen')
        return dict(command=command, cwd=p['game_dir'], token=options['token'])
    if task == 'java':
        results = []
        for path in java_candidates():
            try:
                results.append(java_version(path))
            except Exception:
                continue
        return results
    if task == 'mrpack':
        validate_archive(p['path'])
        with zipfile.ZipFile(p['path']) as archive:
            index = json.loads(archive.read('modrinth.index.json'))
        if index.get('formatVersion') != 1 or index.get('game') != 'minecraft':
            raise ValueError('不支持此整合包格式')
        for file in index['files']:
            safe_child(p['game_dir'], file['path'])
            if not all(url.startswith('https://') for url in file['downloads']):
                raise ValueError('整合包下载地址必须是 HTTPS')
        # Install content and dependencies separately so the chosen Java is respected.
        mc.mrpack.install_mrpack(p['path'], p['root'], p['game_dir'], callback=callbacks(),
                                mrpack_install_options={'skipDependenciesInstall': True})
        deps = index['dependencies']
        version = deps['minecraft']
        mc.install.install_minecraft_version(version, p['root'], callbacks())
        for key, loader in [('fabric-loader', 'fabric'), ('quilt-loader', 'quilt'), ('forge', 'forge'), ('neoforge', 'neoforge')]:
            if key in deps:
                version = mc.mod_loader.get_mod_loader(loader).install(
                    deps['minecraft'], p['root'], loader_version=deps[key],
                    callback=callbacks(), java=p.get('java') or mc.utils.get_java_executable())
        return {'version': version, 'game_dir': p['game_dir'], 'pack_name': index['name']}
    if task == 'backup':
        source = Path(p['game_dir']).resolve()
        if not source.is_dir():
            raise ValueError('游戏目录不存在，尚无可备份内容')
        target = Path(p['target']).resolve()
        if target.is_relative_to(source):
            raise ValueError('备份文件不能保存在被备份的目录内')
        folders = ['saves', 'mods', 'config', 'resourcepacks', 'shaderpacks', 'screenshots']
        files = []
        for folder in folders:
            if (source / folder).is_dir():
                files.extend(f for f in (source / folder).rglob('*') if f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(source))
        files.extend(f for f in [source / 'options.txt', source / 'servers.dat'] if f.is_file())
        emit('maximum', len(files))
        tmp = target.with_suffix('.zip.part')
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as archive:
            for i, file in enumerate(files):
                archive.write(file, file.relative_to(source).as_posix())
                emit('progress', i + 1)
        tmp.replace(target)
        return {'files': len(files), 'path': str(target)}
    if task == 'restore':
        validate_archive(p['path'])
        with zipfile.ZipFile(p['path']) as archive:
            allowed = {'saves', 'mods', 'config', 'resourcepacks', 'shaderpacks', 'screenshots', 'options.txt', 'servers.dat'}
            for entry in archive.infolist():
                if entry.filename.split('/')[0] not in allowed:
                    raise ValueError('备份包含未支持的文件：' + entry.filename)
            for entry in archive.infolist():
                target = safe_child(p['game_dir'], entry.filename.rstrip('/'))
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as src, target.open('wb') as dst:
                        import shutil
                        shutil.copyfileobj(src, dst)
        return {'restored': True}
    raise ValueError('未知任务：' + task)


def dispatch(p):
    from .operations import perform,NOT_HANDLED
    result=perform(p,sys.modules[__name__])
    return _legacy_dispatch(p) if result is NOT_HANDLED else result


def main():
    global OUT,NETWORK
    # Packaged windowed workers attach protocol streams explicitly in main.py.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stdin.reconfigure(encoding='utf-8')
    OUT = sys.stdout
    payload = json.loads(sys.stdin.readline())
    try:
        from .network import Network
        NETWORK=Network(payload.get('_network',{}),emit,file_events=True)
        NETWORK.install_hooks()
        # Third-party installer print output must not corrupt the JSON protocol.
        with contextlib.redirect_stdout(sys.stderr):
            result = dispatch(payload)
        emit('network_summary',{'downloads':NETWORK.downloads,'requests':len(NETWORK.attempts),'hosts':sorted(set(a['host'] for a in NETWORK.attempts))})
        emit('result', result)
    except Exception as exc:
        if os.environ.get('BLOCKVOYAGER_DIAGNOSTICS')=='1' and payload['task'] not in {'login','launch','ygg_login','profile'}:
            import traceback
            traceback.print_exc(file=sys.stderr)
        # Do not serialize request objects or auth response bodies (credentials).
        message = str(exc) if payload['task'] not in ('login', 'launch','ygg_login','profile') or (payload['task']=='launch' and isinstance(exc,ValueError)) else ''
        emit('error', type(exc).__name__ + (': ' + message if message else '：请检查账户授权、Java 与启动配置'))
        sys.exit(1)
