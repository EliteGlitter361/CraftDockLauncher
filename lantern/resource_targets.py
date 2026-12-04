"""Choose a compatible installed game before falling back to a root download."""
from pathlib import Path
from .core import resolve_version,installed_versions,game_directory

KNOWN={'fabric','quilt','neoforge','forge','liteloader'}

def installed_loaders(root,version):
    info=resolve_version(root,version)
    libraries=' '.join(lib.get('name','') for lib in info.get('libraries',[])).lower()
    identity=version.lower();found=set()
    for key,markers in {'fabric':['net.fabricmc:fabric-loader','fabric-loader'], 'quilt':['org.quiltmc:quilt-loader','quilt-loader'], 'neoforge':['net.neoforged:','neoforge'], 'forge':['net.minecraftforge:forge', '-forge-', 'forge-'], 'liteloader':['com.mumfrey:liteloader','liteloader']}.items():
        if any(marker in libraries or marker in identity for marker in markers):found.add(key)
    if 'neoforge' in found and 'net.minecraftforge:forge' not in libraries:found.discard('forge')
    return found

def compatible(root,version,file,kind):
    try:
        info=resolve_version(root,version)
        if info['base_version'] not in file.get('games',[]):return False
        if kind=='mod' and not (installed_loaders(root,version)&set(file.get('loaders',[]))):return False
        return True
    except (ValueError,OSError,TypeError):return False

def locate(cfg,file,kind='mod'):
    preferred=Path(cfg.data.get('resource_target_root') or cfg.root)
    target=cfg.data.get('resource_target_version','')
    candidates=[]
    if target:candidates.append((preferred,target))
    if preferred==cfg.root and cfg.data.get('selected'):candidates.append((preferred,cfg.data['selected']))
    if not target:candidates.extend((preferred,item['id']) for item in installed_versions(preferred))
    if cfg.data.get('selected'):candidates.append((cfg.root,cfg.data['selected']))
    seen=set()
    for root,version in candidates:
        identity=(str(root.resolve()),version)
        if identity in seen:continue
        seen.add(identity)
        if not compatible(root,version,file,kind):continue
        options=cfg.options(version,root=root)
        folder=Path(options['game_dir']) if options.get('game_dir') else game_directory(root,version,options.get('isolated',True))
        return dict(root=str(root),version=version,game_dir=str(folder),destination=str(folder/({'mod':'mods','resourcepack':'resourcepacks','shader':'shaderpacks'}.get(kind,kind))),fallback=False)
    return dict(root=str(preferred),version='',game_dir=str(preferred),destination=str(preferred),fallback=True)
