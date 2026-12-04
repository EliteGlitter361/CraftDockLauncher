"""Instance operations bound to an explicit root and version, never account tokens."""
import os,sys,shutil,json
from pathlib import Path
from .core import version_dir,resolve_version,installed_versions,read_json


def validate_login_mode(mode,kind):
    allowed={'standard':{'microsoft','offline'},'microsoft':{'microsoft'},'offline':{'offline'},'yggdrasil':{'yggdrasil'},'nide':{'nide'}}
    if mode in allowed and kind not in allowed[mode]:raise ValueError('当前账户不符合此版本的登录方式，请在账户管理中切换账户。')


def delete_instance(root, version):
    root = Path(root).resolve()
    source = version_dir(root, version)
    expected = root / 'versions' / version
    if source != expected or not source.is_dir():
        raise ValueError('版本目录不存在或指向其他目录')
    for item in installed_versions(root, include_dependencies=True):
        other = item['id']
        if other != version and read_json(version_dir(root, other) / (other + '.json'), {}).get('inheritsFrom') == version:
            raise ValueError('其他版本依赖此版本：' + other)
    shutil.rmtree(source)


def export_launch_script(target,root,version,profile_dir):
    resolve_version(root,version)
    # A Python wrapper uses argv directly, without shell expansion, and reads fresh
    # credentials from the launcher when run. Nothing from accounts is serialized.
    entry=Path(__file__).resolve().parents[1]/'main.py'
    python=Path(sys.executable);pythonw=python.with_name('pythonw.exe')
    command=[sys.executable] if getattr(sys,'frozen',False) else [str(pythonw if os.name=='nt' and pythonw.is_file() else python),str(entry)]
    command+=['--profile-dir',str(Path(profile_dir).resolve()),'--game-root',str(Path(root).resolve()),'--launch-version',version]
    source='# -*- coding: utf-8 -*-\n"""Launch this instance with the configured account in CraftDock."""\nimport subprocess,os\nsubprocess.Popen('+repr(command)+',creationflags=0x08000000 if os.name=="nt" else 0)\n'
    Path(target).write_text(source,encoding='utf-8');return str(target)


def export_candidates(game):
    """Known portable content only. No logs, account files, symlinks or sessions."""
    game=Path(game).resolve();result=[]
    allowed={'mods','config','resourcepacks','shaderpacks','scripts','kubejs','defaultconfigs','options.txt','optionsof.txt','optionsshaders.txt','saves','screenshots','journeymap','XaeroWorldMap','XaeroWaypoints'}
    for first in sorted(allowed):
        path=game/first
        if path.is_symlink() or not path.exists():continue
        values=[path] if path.is_file() else path.rglob('*')
        for file in values:
            if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(game):result.append(file.relative_to(game).as_posix())
    return sorted(result)


def export_group(relative):
    path=Path(relative);first=path.parts[0]
    if first=='mods':return 'mods'
    if first in {'resourcepacks','shaderpacks','saves','screenshots','journeymap','XaeroWorldMap','XaeroWaypoints'}:return 'maps' if first in {'journeymap','XaeroWorldMap','XaeroWaypoints'} else first
    if first=='config' and any(part.lower() in {'jei','rei','emi','roughlyenoughitems'} for part in path.parts[1:]) and any(word in path.name.lower() for word in ['bookmark','favorite']):return 'personal'
    return 'options' if first.startswith('options') else 'config'
