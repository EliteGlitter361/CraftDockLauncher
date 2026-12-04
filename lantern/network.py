"""Download routing, resumable verified files, and launcher-library integration.
This implementation is independent of PCL; routes follow mirror service docs.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import lzma
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit, urlunsplit
import requests
import urllib3

ORIGINAL_REQUEST = requests.Session.request
BMCL = 'https://bmclapi2.bangbang93.com'
MCIM = 'https://mod.mcimirror.top'


def mirror_url(url, bmcl=BMCL, mcim=MCIM):
    parsed = urlsplit(url)
    host, path = parsed.hostname, parsed.path
    if parsed.scheme != 'https':
        return None
    if host in {'launchermeta.mojang.com', 'launcher.mojang.com', 'piston-meta.mojang.com', 'piston-data.mojang.com'}:
        return bmcl.rstrip('/') + path + ('?' + parsed.query if parsed.query else '')
    if host == 'resources.download.minecraft.net':
        return bmcl.rstrip('/') + '/assets' + path
    if host=='maven.neoforged.net' and path.startswith('/api/maven/versions/'):
        return bmcl.rstrip('/')+'/neoforge/meta'+path.replace('/api/maven/versions/','/api/maven/details/',1)+('?' + parsed.query if parsed.query else '')
    if host in {'libraries.minecraft.net', 'maven.fabricmc.net', 'maven.minecraftforge.net', 'maven.neoforged.net'}:
        prefix = '/maven'
        if host == 'maven.neoforged.net' and path.startswith('/releases/'):
            path = path[len('/releases'):]
        return bmcl.rstrip('/') + prefix + path
    if host == 'files.minecraftforge.net' and path.startswith('/maven/'):
        return bmcl.rstrip('/') + path
    if host == 'meta.fabricmc.net':
        return bmcl.rstrip('/') + '/fabric-meta' + path
    if host == 'authlib-injector.yushi.moe':
        return bmcl.rstrip('/') + '/mirrors/authlib-injector' + path
    if host == 'api.modrinth.com':
        return mcim.rstrip('/') + '/modrinth' + path + ('?' + parsed.query if parsed.query else '')
    if host == 'api.curseforge.com':
        return mcim.rstrip('/') + '/curseforge' + path + ('?' + parsed.query if parsed.query else '')
    if host in {'cdn.modrinth.com','edge.forgecdn.net','mediafilez.forgecdn.net'}:
        return mcim.rstrip('/') + path + ('?' + parsed.query if parsed.query else '')
    return None


class _SplitDownload(Exception):
    pass


class Network:
    def __init__(self, options=None, report=None, *, file_events=False):
        self.options = options or {}
        self.report = report or (lambda *_: None)
        self.attempts = []
        self.local = threading.local()
        self.lock = threading.Lock()
        self.rate_lock = threading.Lock()
        self.rate_next = 0.0
        self.downloads = 0
        self.file_events = file_events
        self.transfer_sequence = 0
        self.download_threads = max(1, min(32, int(self.options.get('download_threads', 8))))
        self.transfer_slots = threading.BoundedSemaphore(self.download_threads)
        self.active_connections = 0
        self.transferred_bytes = 0
        self.transfer_started_at = None
        for key, default in [('bmcl_url',BMCL),('mcim_url',MCIM)]:
            value = self.options.get(key,default)
            parsed = urlsplit(value)
            if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError('镜像 API 根地址必须是 HTTPS 且不含用户名密码')

    def session(self,key='download'):
        session=getattr(self.local,key,None)
        if session is None:
            session=requests.Session()
            setattr(self.local,key,session)
        return session

    def routes(self, url):
        mirrored = mirror_url(url,self.options.get('bmcl_url',BMCL),self.options.get('mcim_url',MCIM))
        if not mirrored:
            return [url]
        resource = urlsplit(url).hostname in {'api.modrinth.com','api.curseforge.com','cdn.modrinth.com','edge.forgecdn.net','mediafilez.forgecdn.net'}
        mode = self.options.get('resource_source' if resource else 'download_source','auto')
        if mode == 'official':
            return [url]
        if mode == 'mirror':
            return [mirrored,url]
        return [url,mirrored]

    def request(self, session, method, url, **kwargs):
        if urlsplit(url).scheme=='http' and method.upper() in {'GET','HEAD'}:
            url='https:'+url[5:]
        route_offset = int(kwargs.pop('_route_offset',0))
        kwargs.setdefault('timeout',(10,45))
        # Never mirror password, token, or account requests. Only known read endpoints.
        routes = self.routes(url) if method.upper() in {'GET','HEAD'} else [url]
        if route_offset and len(routes)>1:
            routes = routes[route_offset % len(routes):] + routes[:route_offset % len(routes)]
        last = None
        for candidate in routes:
            options = dict(kwargs)
            if candidate != url:
                headers = {k:v for k,v in (options.get('headers') or {}).items()
                           if k.lower() not in {'authorization','x-api-key','cookie'}}
                options['headers'] = headers
                options['auth'] = ()
                self.report('source',{'from':urlsplit(url).hostname,'to':urlsplit(candidate).hostname})
            proxy = self.options.get('proxy','').strip()
            if proxy:
                options['proxies'] = {'http':proxy,'https':proxy}
            request_session=session
            if candidate!=url:
                request_session=self.session('mirror')
                request_session.trust_env=session.trust_env
            try:
                response = ORIGINAL_REQUEST(request_session,method,candidate,**options)
                with self.lock:
                    self.attempts.append({'host':urlsplit(candidate).hostname,'status':response.status_code})
                if response.status_code >= 400 and candidate != routes[-1]:
                    response.close()
                    continue
                if candidate!=url and urlsplit(url).hostname=='maven.neoforged.net' and urlsplit(url).path.startswith('/api/maven/versions/') and response.status_code==200:
                    try:
                        payload=response.json()
                        versions=payload.get('versions')
                        if versions is None:versions=[item['name'] for item in payload.get('files',[]) if item.get('type')=='DIRECTORY' and re.match(r'^\d+\.\d+',item.get('name',''))]
                        if not versions:raise ValueError('NeoForge 镜像返回空版本列表')
                        import json
                        response._content=json.dumps({'versions':versions}).encode('utf-8');response.encoding='utf-8';response.headers['Content-Length']=str(len(response._content))
                    except (ValueError,TypeError,KeyError):
                        response.close();continue
                return response
            except requests.RequestException as exc:
                last = exc
        raise last or requests.ConnectionError('所有下载源均不可用')

    @contextmanager
    def transfer_connection(self):
        with self.transfer_slots:
            with self.lock:
                self.active_connections += 1
                if self.transfer_started_at is None:
                    self.transfer_started_at = time.monotonic()
            try:
                yield
            finally:
                with self.lock:
                    self.active_connections -= 1

    def throttle(self, count):
        with self.lock:
            self.transferred_bytes += count
        limit = int(self.options.get('speed_limit',0)) * 1024
        if not limit:
            return
        with self.rate_lock:
            now = time.monotonic()
            delay = max(0,self.rate_next-now)
            self.rate_next = max(now,self.rate_next) + count/limit
        if delay:
            time.sleep(delay)

    def download_ranges(self, url, part, size, progress):
        workers = min(self.download_threads, 4, size // (2 * 1024 * 1024))
        step = (size + workers - 1) // workers
        ranges = [(start, min(start + step, size) - 1) for start in range(0, size, step)]
        progress('maximum', size)
        count = 0
        progress_lock = threading.Lock()
        cancelled = threading.Event()
        with tempfile.TemporaryDirectory(prefix='.craftdock-', dir=part.parent) as scratch:
            pieces = [Path(scratch) / str(index) for index in range(len(ranges))]

            def fetch(bounds, path):
                nonlocal count
                start, end = bounds
                headers = {'Accept-Encoding': 'identity', 'Range': f'bytes={start}-{end}'}
                try:
                    with self.transfer_connection():
                        if cancelled.is_set():
                            return
                        with self.request(self.session(), 'GET', url, headers=headers,
                                          stream=True, timeout=(10, 20)) as response:
                            if (response.status_code != 206
                                or response.headers.get('Content-Range') != f'bytes {start}-{end}/{size}'
                                or response.headers.get('Content-Encoding', 'identity') != 'identity'):
                                raise ValueError('下载源返回了无效的分段范围')
                            remaining = end - start + 1
                            limit = max(1024, min(128 * 1024, int(self.options.get('speed_limit') or 128) * 1024))
                            deadline = time.monotonic() + max(90, remaining / limit * self.download_threads * 3)
                            with path.open('wb') as stream:
                                for chunk in response.iter_content(64 * 1024):
                                    if cancelled.is_set():
                                        return
                                    if time.monotonic() > deadline:
                                        raise requests.Timeout('分段下载持续过慢')
                                    remaining -= len(chunk)
                                    if remaining < 0:
                                        raise ValueError('分段数据超出范围')
                                    self.throttle(len(chunk))
                                    stream.write(chunk)
                                    with progress_lock:
                                        count += len(chunk)
                                        progress('progress', count)
                            if remaining:
                                raise ValueError('分段数据不完整')
                except (requests.RequestException, ValueError, urllib3.exceptions.HTTPError, OSError):
                    cancelled.set()
                    raise

            with ThreadPoolExecutor(max_workers=workers) as executor:
                jobs = [executor.submit(fetch, bounds, path) for bounds, path in zip(ranges, pieces)]
                for job in jobs:
                    job.result()
            import shutil
            with part.open('wb') as output:
                for piece in pieces:
                    with piece.open('rb') as stream:
                        shutil.copyfileobj(stream, output)

    def file(self, url, target, hashes=None, *, progress=None, overwrite=False):
        if not self.file_events:
            return self._file(url, target, hashes, progress=progress, overwrite=overwrite)

        with self.lock:
            self.transfer_sequence += 1
            identity = self.transfer_sequence
        name = Path(target).name
        size = count = 0
        last_update = 0.0
        def report(state):
            with self.lock:
                elapsed = time.monotonic() - self.transfer_started_at if self.transfer_started_at else 0
                speed = int(self.transferred_bytes / elapsed) if elapsed > 0 else 0
                connections = self.active_connections
            self.report('download_file', dict(id=identity, name=name, size=size,
                                              received=count, state=state, speed=speed,
                                              connections=connections, thread_limit=self.download_threads))
        def track(event, value):
            nonlocal size, count, last_update
            (progress or self.report)(event, value)
            if event == 'maximum':
                size = value
                count = 0
            if event == 'progress':
                count = value
            now = time.monotonic()
            if event == 'maximum' or now - last_update >= 0.2:
                report('active')
                last_update = now

        try:
            changed = self._file(url, target, hashes, progress=track, overwrite=overwrite)
        except Exception:
            report('failed')
            raise
        if changed:
            report('complete')
        return changed

    def _file(self, url, target, hashes=None, *, progress=None, overwrite=False):
        if urlsplit(url).scheme=='http':url='https:'+url[5:]
        if urlsplit(url).username or urlsplit(url).password:raise ValueError('下载链接不能内嵌账户密码')
        if urlsplit(url).scheme != 'https':
            raise ValueError('下载地址必须为 HTTPS')
        progress = progress or self.report
        target = Path(target)
        hashes = hashes or {}
        algorithm = next((a for a in ['sha512','sha256','sha1','md5'] if hashes.get(a)),None)
        def valid(path):
            if not path.is_file():
                return False
            if not algorithm:
                return True
            with path.open('rb') as stream:
                return hashlib.file_digest(stream,algorithm).hexdigest().lower()==hashes[algorithm].lower()
        if not overwrite and valid(target):
            return False
        target.parent.mkdir(parents=True,exist_ok=True)
        part = target.with_name(target.name+'.part')
        meta = part.with_name(part.name+'.json')
        import json
        fingerprint = json.dumps({'url':url,'hashes':hashes},sort_keys=True)
        if not meta.exists() or meta.read_text(encoding='utf-8') != fingerprint:
            part.unlink(missing_ok=True)
            meta.write_text(fingerprint,encoding='utf-8')
        error = None
        try_ranges = bool(algorithm and self.download_threads > 1)
        for attempt in range(3):
            offset = part.stat().st_size if part.exists() else 0
            headers = {'User-Agent':'CraftDock/0.2.0','Accept-Encoding':'identity'}
            if offset:
                headers['Range'] = f'bytes={offset}-'
            try:
                session=self.session()
                with self.transfer_connection():
                    response = self.request(session,'GET',url,headers=headers,stream=True,_route_offset=attempt,timeout=(10,20))
                    with response:
                        if response.status_code == 416:
                            if algorithm and valid(part):
                                part.replace(target)
                                meta.unlink(missing_ok=True)
                                return True
                            part.unlink(missing_ok=True)
                            continue
                        response.raise_for_status()
                        if response.status_code == 206:
                            match = re.match(r'bytes (\d+)-(\d+)/(\d+|\*)',response.headers.get('Content-Range',''))
                            if not match or int(match[1]) != offset:
                                part.unlink(missing_ok=True)
                                raise ValueError('断点范围不一致')
                        else:
                            offset = 0
                        size = int(response.headers.get('Content-Length',0)) + offset
                        if response.headers.get('Content-Encoding','identity')!='identity':size=0
                        if (try_ranges and attempt == 0 and not offset and response.status_code == 200
                            and size >= 4 * 1024 * 1024
                            and response.headers.get('Accept-Ranges', '').lower() == 'bytes'):
                            raise _SplitDownload(size)
                        progress('maximum',size)
                        count = offset
                        started=time.monotonic()
                        allowed_rate=min(128*1024,max(1024,int(self.options.get('speed_limit',0))*1024)) if self.options.get('speed_limit') else 128*1024
                        deadline=max(90,size/allowed_rate*3)
                        def chunks():
                            if isinstance(response,requests.Response) and hasattr(response.raw,'read1'):
                                while True:
                                    chunk=response.raw.read1(64*1024,decode_content=True)
                                    if not chunk:break
                                    yield chunk
                            else:
                                yield from response.iter_content(8192)
                        last_progress=0.0
                        with part.open('ab' if offset else 'wb') as stream:
                            for chunk in chunks():
                                if time.monotonic()-started>deadline:raise requests.Timeout('文件传输持续过慢，切换备用源')
                                if not chunk:
                                    continue
                                self.throttle(len(chunk))
                                stream.write(chunk)
                                count += len(chunk)
                                now=time.monotonic()
                                if now-last_progress>=.05 or (size and count>=size):
                                    progress('progress',count)
                                    last_progress=now
                        if size and count != size:
                            raise ValueError('文件下载不完整')
                if not valid(part):
                    part.unlink(missing_ok=True)
                    raise ValueError('文件校验失败：'+target.name)
                part.replace(target)
                meta.unlink(missing_ok=True)
                with self.lock:
                    self.downloads += 1
                return True
            except _SplitDownload as split:
                try_ranges = False
                try:
                    self.download_ranges(url, part, split.args[0], progress)
                    if not valid(part):
                        raise ValueError('分段合并后校验失败：' + target.name)
                    part.replace(target)
                    meta.unlink(missing_ok=True)
                    with self.lock:
                        self.downloads += 1
                    return True
                except (requests.RequestException, ValueError, urllib3.exceptions.HTTPError) as exc:
                    error = exc
                    part.unlink(missing_ok=True)
                    progress('progress', 0)
            except (requests.RequestException,ValueError,urllib3.exceptions.HTTPError) as exc:
                error = exc
                if attempt < 2:
                    time.sleep(.3*(attempt+1))
        raise error or RuntimeError('下载失败')

    def install_hooks(self):
        network = self
        def routed(session,method,url,**kwargs):
            return network.request(session,method,url,**kwargs)
        requests.Session.request = routed
        import minecraft_launcher_lib._helper as helper
        original = helper.download_file
        def library_file(url,path,callback=None,sha1=None,lzma_compressed=False,session=None,minecraft_directory=None,overwrite=False):
            if minecraft_directory is not None:
                root=Path(minecraft_directory).resolve()
                if not Path(path).resolve().is_relative_to(root):
                    raise ValueError('依赖文件超出游戏目录')
            callbacks=callback or {}
            callbacks.get('setStatus',lambda *_:None)('校验 / 下载 '+Path(path).name)
            if lzma_compressed:
                if Path(path).is_file() and sha1:
                    with Path(path).open('rb') as f:
                        if hashlib.file_digest(f,'sha1').hexdigest()==sha1:
                            return False
                packed=Path(path).with_name(Path(path).name+'.lzma-download')
                network.file(url,packed,overwrite=True)
                temp=Path(path).with_name(Path(path).name+'.unpack')
                try:
                    with lzma.open(packed,'rb') as source,temp.open('wb') as dest:
                        import shutil
                        shutil.copyfileobj(source,dest)
                    if sha1:
                        with temp.open('rb') as f:
                            if hashlib.file_digest(f,'sha1').hexdigest()!=sha1:
                                raise ValueError('Java 解压文件校验失败')
                    temp.replace(path)
                finally:
                    packed.unlink(missing_ok=True)
                    temp.unlink(missing_ok=True)
                return True
            return network.file(url,path,{'sha1':sha1} if sha1 else {},overwrite=bool(overwrite),progress=lambda *_:None)
        for name,module in list(sys.modules.items()):
            if name.startswith('minecraft_launcher_lib') and module:
                for key,value in list(vars(module).items()):
                    if value is original:
                        setattr(module,key,library_file)
        self._executor_aliases = []
        limit = self.download_threads
        def bounded_executor(max_workers=None, *args, **kwargs):
            return ThreadPoolExecutor(max_workers=min(max_workers or limit, limit),*args,**kwargs)
        for name,module in list(sys.modules.items()):
            if name.startswith('minecraft_launcher_lib') and module:
                for key,value in list(vars(module).items()):
                    if value is ThreadPoolExecutor:
                        self._executor_aliases.append((module,key,value))
                        setattr(module,key,bounded_executor)
        self._original_file = original
        self._library_file = library_file

    def restore_hooks(self):
        requests.Session.request = ORIGINAL_REQUEST
        for module,key,value in getattr(self,'_executor_aliases',[]):
            setattr(module,key,value)
        if hasattr(self,'_library_file'):
            for name,module in list(sys.modules.items()):
                if name.startswith('minecraft_launcher_lib') and module:
                    for key,value in list(vars(module).items()):
                        if value is self._library_file:
                            setattr(module,key,self._original_file)
