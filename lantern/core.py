from __future__ import annotations
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
import zipfile

APP_NAME = 'CraftDock'
_data_override = os.environ.get('CRAFTDOCK_DATA') or os.environ.get('BLOCKVOYAGER_DATA')
_data_parent = Path(os.environ.get('APPDATA', str(Path.home() / '.config')))
_default_data = _data_parent / 'CraftDock'
_legacy_data = _data_parent / 'BlockVoyager'
DATA = Path(_data_override) if _data_override else (
    _legacy_data if not _default_data.exists() and _legacy_data.is_dir() else _default_data
)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


class Settings:
    def __init__(self, directory=DATA):
        self.directory = Path(directory)
        self.path = self.directory / 'settings.json'
        self.data = dict(root=str(self.directory / '.minecraft'), memory=4096,
                         java='', jvm='', width=1280, height=720, isolated=True,
                         selected='',resource_target_root='',resource_target_version='', client_id='', redirect='http://localhost',
                         accounts=[], active='', overrides={}, version_profiles={}, version_metadata={}, custom_info='', login_mode='follow', optimize_memory=False,
                         download_source='mirror',resource_source='mirror',download_threads=8,speed_limit=0,
                         bmcl_url='https://bmclapi2.bangbang93.com',mcim_url='https://mod.mcimirror.top',proxy='',
                         cf_key='',verify_before_launch=True,install_java=True,gc='default',fullscreen=False,
                         game_args='',server='',server_port=25565,pre_command='',wait_pre_command=True,
                         visibility='keep',priority='normal',background='',music='',home_text='',
                         page_animation='drillin',theme='blue',home_definition={},update_url='',auto_memory=False,window_title='',maximize=False,gpu_preference=False,game_roots=[],favorites=[],queue=[],history=[])
        self.data.update(read_json(self.path, {}) or {})

    def save(self):
        write_json(self.path, self.data)

    @property
    def root(self):
        return Path(self.data['root'])

    def profile_key(self, version, root=None):
        return os.path.normcase(str(Path(root or self.root).resolve())) + '|' + version

    def version_override(self, version, root=None):
        key = self.profile_key(version, root)
        profiles = self.data.setdefault('version_profiles', {})
        if key not in profiles:
            profiles[key] = dict(self.data.get('overrides', {}).get(version, {}))
        return profiles[key]

    def metadata(self, version, root=None, create=False):
        key = self.profile_key(version, root)
        values = self.data.setdefault('version_metadata', {})
        return values.setdefault(key, {}) if create else values.get(key, {})

    def options(self, version, root=None):
        profiles = self.data.get('version_profiles', {})
        key = self.profile_key(version, root)
        override = profiles[key] if key in profiles else self.data.get('overrides', {}).get(version, {})
        return {**self.data, **override}

    def game_dir(self, version, root=None):
        options = self.options(version, root)
        return Path(options['game_dir']) if options.get('game_dir') else game_directory(root or self.root, version, options['isolated'])


def safe_child(root, name):
    root = Path(root).resolve()
    raw = str(name)
    if '\\' in raw or ':' in raw or raw.startswith('/') or '..' in raw.split('/'):
        raise ValueError('文件路径不安全：' + raw)
    candidate = (root / raw).resolve()
    if candidate == root or not candidate.is_relative_to(root):
        raise ValueError('文件路径超出目录：' + raw)
    return candidate


def version_dir(root, version):
    if not version or '/' in version or '\\' in version:
        raise ValueError('无效的版本 ID')
    return safe_child(Path(root) / 'versions', version)


def game_directory(root, version, isolated=True):
    if not isolated:return Path(root)
    folder=version_dir(root,version)
    if not (folder/'game').exists() and any((folder/name).exists() for name in ['mods','saves','options.txt']):return folder
    return folder/'game'


def installed_versions(root, *, include_dependencies=False):
    root = Path(root)
    folder = root / 'versions'
    versions = {}
    if folder.is_dir():
        for entry in folder.iterdir():
            if not entry.is_dir():
                continue
            info = read_json(entry / (entry.name + '.json'), {})
            if isinstance(info, dict) and info.get('id') == entry.name:
                versions[entry.name] = info

    hidden = set()
    if not include_dependencies:
        pack_entries = set()
        metadata = read_json(root / 'instance.json', {})
        if isinstance(metadata, dict) and isinstance(metadata.get('version'), str) and metadata['version'] in versions:
            pack_entries.add(metadata['version'])
        for version, info in versions.items():
            if info.get('craftdockPackVersion') and info['craftdockPackVersion'] == info.get('inheritsFrom'):
                pack_entries.add(version)
        for version in pack_entries:
            parent = versions[version].get('inheritsFrom')
            visited = {version}
            while isinstance(parent, str) and parent in versions and parent not in visited:
                visited.add(parent)
                hidden.add(parent)
                parent = versions[parent].get('inheritsFrom')
        hidden.difference_update(pack_entries)
        hidden = {version for version in hidden if
                  not versions[version].get('craftdockStandaloneVersion') and
                  not any((folder / version / name).exists() for name in ('game', 'mods', 'saves', 'options.txt'))}

    return [dict(id=version, type=versions[version].get('type', 'custom'),
                 base=versions[version].get('inheritsFrom', version))
            for version in sorted(versions.keys() - hidden, reverse=True)]


def resolve_version(root, version, seen=None):
    seen = set() if seen is None else seen
    if version in seen:
        raise ValueError('版本继承存在循环')
    seen.add(version)
    info = read_json(version_dir(root, version) / (version + '.json'))
    if not isinstance(info, dict):
        raise ValueError('缺少版本配置：' + version)
    if 'inheritsFrom' in info:
        parent = resolve_version(root, info['inheritsFrom'], seen)
        return {**parent, **info, 'base_version': parent.get('base_version', parent['id'])}
    return {**info, 'base_version': version}


def offline_account(name):
    if not re.fullmatch(r'[A-Za-z0-9_]{3,16}', name):
        raise ValueError('离线名称须为 3–16 位英文字母、数字或下划线')
    digest = bytearray(hashlib.md5(('OfflinePlayer:' + name).encode()).digest())
    digest[6] = (digest[6] & 0x0f) | 0x30
    digest[8] = (digest[8] & 0x3f) | 0x80
    return dict(id=uuid.UUID(bytes=bytes(digest)).hex, name=name, kind='offline')


def protect(secret, decrypt=False):
    """Windows DPAPI; never store plaintext refresh tokens."""
    if os.name != 'nt':
        raise RuntimeError('当前平台未配置系统凭据库')
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_byte))]
    raw = base64.b64decode(secret) if decrypt else secret.encode('utf-8')
    buf = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    output = Blob()
    fn = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError()
    try:
        result = ctypes.string_at(output.pbData, output.cbData)
        return result.decode('utf-8') if decrypt else base64.b64encode(result).decode('ascii')
    finally:
        ctypes.windll.kernel32.LocalFree(output.pbData)


def java_candidates():
    found = set()
    for p in [shutil.which('java'), str(Path(os.environ.get('JAVA_HOME', '')) / 'bin/java.exe')]:
        if p and Path(p).is_file():
            found.add(str(Path(p).resolve()))
    for base in [os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', '')]:
        if base:
            for vendor in ['Java', 'Eclipse Adoptium', 'Microsoft', 'Zulu', 'BellSoft']:
                folder = Path(base) / vendor
                if folder.exists():
                    found.update(str(p) for p in folder.glob('*/bin/java.exe'))
    return sorted(found)


def java_version(path):
    proc = subprocess.run([path, '-version'], capture_output=True, text=True,
                          timeout=12, creationflags=0x08000000 if os.name == 'nt' else 0)
    message = (proc.stderr + proc.stdout).strip()
    match = re.search(r'version\s+"(?:1\.)?(\d+)', message)
    return dict(path=path, major=int(match[1]) if match else None, info=message)


def validate_archive(path):
    with zipfile.ZipFile(path) as archive:
        total = 0
        for entry in archive.infolist():
            safe_child(Path.cwd() / '_archive_validation', entry.filename.rstrip('/'))
            total += entry.file_size
            if total > 16 * 1024**3:
                raise ValueError('归档解压后超过 16 GiB，请手动处理')
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('不支持归档内的符号链接')


def diagnose(text):
    rules = [
        ('UnsupportedClassVersionError', 'Java 版本过低；在设置中选择合适的 Java 或使用自动 Java。'),
        ('OutOfMemoryError', 'Java 内存不足；增加内存上限，同时为 Windows 保留足够内存。'),
        ('Could not reserve enough space', '无法分配内存；改用 64 位 Java 或降低内存上限。'),
        ('GLFW error 65542', 'OpenGL 不兼容；更新显卡厂商驱动，检查显卡支持情况。'),
        ('Incompatible mods found', '模组版本或依赖不兼容；按日志补齐依赖，确认加载器一致。'),
        ('ModResolutionException', '模组依赖解析失败；检查依赖或禁用最近加入的模组。'),
        ('Mixin apply failed', 'Mixin 注入冲突；检查冲突模组及其版本。'),
        ('Invalid session', '账户会话失效；重新登录微软账户。'),
        ('Unable to access jarfile', '游戏文件缺失；在版本页执行补全文件。'),
        ('Could not find or load main class', '主类或依赖缺失；补全文件并检查第三方版本配置。'),
    ]
    hits = [hint for needle, hint in rules if needle.lower() in text.lower()]
    return '\n\n'.join(hits) or '未匹配已知错误。请查看异常附近的日志和 crash-reports；不能自动诊断所有崩溃。'
