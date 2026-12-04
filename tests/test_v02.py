import hashlib,io,json
from pathlib import Path
import tempfile,threading,unittest,zipfile
from unittest.mock import patch,MagicMock
import requests
import minecraft_launcher_lib as mc
from lantern.network import Network,mirror_url,BMCL,MCIM
from lantern import network,packs,auth,tools,worker
from lantern.core import write_json


def response(body=b'',status=200,headers=None):
    r=MagicMock()
    r.status_code=status;r.headers=headers or {'Content-Length':str(len(body))}
    r.__enter__.return_value=r
    r.iter_content.return_value=[body]
    r.raise_for_status.side_effect=requests.HTTPError(response=r) if status>=400 else None
    return r


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_routing_coverage(self):
        pairs={
          'https://piston-data.mojang.com/v1/objects/hash/client.jar':BMCL+'/v1/objects/hash/client.jar',
          'https://piston-meta.mojang.com/v1/packages/hash/1.20.json':BMCL+'/v1/packages/hash/1.20.json',
          'https://resources.download.minecraft.net/ab/abcdef':BMCL+'/assets/ab/abcdef',
          'https://libraries.minecraft.net/a/b.jar':BMCL+'/maven/a/b.jar',
          'https://maven.minecraftforge.net/a/b.jar':BMCL+'/maven/a/b.jar',
          'https://maven.fabricmc.net/a/b.jar':BMCL+'/maven/a/b.jar',
          'https://maven.neoforged.net/releases/a/b.jar':BMCL+'/maven/a/b.jar',
          'https://meta.fabricmc.net/v2/versions':BMCL+'/fabric-meta/v2/versions',
          'https://api.modrinth.com/v2/search?q=x':MCIM+'/modrinth/v2/search?q=x',
          'https://api.curseforge.com/v1/mods/search':MCIM+'/curseforge/v1/mods/search',
          'https://cdn.modrinth.com/data/abc.jar':MCIM+'/data/abc.jar'}
        for url,expected in pairs.items():
            with self.subTest(url=url):self.assertEqual(mirror_url(url),expected)
    def test_authentication_never_mirrored(self):
        for url in ['https://login.live.com/oauth20_token.srf','https://api.minecraftservices.com/minecraft/profile','https://user.auth.xboxlive.com/user/authenticate']:
            self.assertIsNone(mirror_url(url))
    def test_source_policy(self):
        u='https://libraries.minecraft.net/test.jar'
        self.assertEqual(Network({'download_source':'official'}).routes(u),[u])
        self.assertEqual(Network({'download_source':'mirror'}).routes(u),[BMCL+'/maven/test.jar',u])
    def test_reject_insecure_api_root(self):
        for url in ['http://mirror.test','https://user:pass@mirror.test','not-url']:
            with self.assertRaises(ValueError):Network({'bmcl_url':url})
    def test_http_failure_falls_back(self):
        net=Network({'download_source':'mirror'})
        with patch.object(network,'ORIGINAL_REQUEST',side_effect=[response(status=503),response(b'OK')]) as send:
            result=net.request(requests.Session(),'GET','https://libraries.minecraft.net/a')
        self.assertEqual(result.status_code,200)
        self.assertEqual(send.call_count,2)
        self.assertEqual(send.call_args_list[1].args[2],'https://libraries.minecraft.net/a')
    def test_credentials_stripped_on_mirror(self):
        session=requests.Session();session.headers['Authorization']='session-secret';session.auth=('user','password');session.cookies.set('secret','cookie')
        with patch.object(network,'ORIGINAL_REQUEST',return_value=response()) as send:
            Network({'resource_source':'mirror'}).request(session,'GET','https://api.curseforge.com/v1/mods',headers={'x-api-key':'key','Authorization':'Bearer secret'})
        used=send.call_args.args[0]
        self.assertIsNot(used,session)
        self.assertNotIn('Authorization',used.headers)
        self.assertFalse(used.auth);self.assertFalse(used.cookies)
        self.assertNotIn('x-api-key',send.call_args.kwargs['headers'])
    def test_existing_hash_skips_network(self):
        target=self.root/'test';target.write_bytes(b'abc')
        with patch.object(network,'ORIGINAL_REQUEST') as send:
            self.assertFalse(Network().file('https://example.test/a',target,{'sha1':hashlib.sha1(b'abc').hexdigest()}))
        send.assert_not_called()
    def test_resume_matching_range(self):
        url='https://example.test/file';target=self.root/'test'
        part=target.with_name('test.part');part.write_bytes(b'abc')
        hashes={'sha1':hashlib.sha1(b'abcdef').hexdigest()}
        part.with_name('test.part.json').write_text(json.dumps({'url':url,'hashes':hashes},sort_keys=True))
        with patch.object(network,'ORIGINAL_REQUEST',return_value=response(b'def',206,{'Content-Length':'3','Content-Range':'bytes 3-5/6'})) as send:
            Network().file(url,target,hashes)
        self.assertEqual(send.call_args.kwargs['headers']['Range'],'bytes=3-')
        self.assertEqual(target.read_bytes(),b'abcdef')
        self.assertFalse(part.exists())
    def test_ignored_range_restarts(self):
        url='https://example.test/file';target=self.root/'test'
        part=target.with_name('test.part');part.write_bytes(b'abc')
        hashes={'sha1':hashlib.sha1(b'abcdef').hexdigest()}
        part.with_name('test.part.json').write_text(json.dumps({'url':url,'hashes':hashes},sort_keys=True))
        with patch.object(network,'ORIGINAL_REQUEST',return_value=response(b'abcdef')):
            Network().file(url,target,hashes)
        self.assertEqual(target.read_bytes(),b'abcdef')
    def test_large_download_ranges_and_fallback(self):
        body = b'a' * (2 * 1024 * 1024) + b'b' * (2 * 1024 * 1024)
        size = len(body)
        headers = {'Content-Length': str(size), 'Accept-Ranges': 'bytes'}
        hashes = {'sha1': hashlib.sha1(body).hexdigest()}
        for supports_ranges in (True, False):
            barrier = threading.Barrier(2)
            ranges = []
            events = []
            def send(_session, _method, _url, **options):
                requested = options['headers'].get('Range')
                if not requested:
                    return response(body, headers=headers)
                ranges.append(requested)
                if not supports_ranges:
                    return response(body, headers=headers)
                barrier.wait(timeout=3)
                start, end = map(int, requested.removeprefix('bytes=').split('-'))
                return response(body[start:end+1], 206, {
                    'Content-Range': f'bytes {start}-{end}/{size}',
                })
            target = self.root / str(supports_ranges)
            with patch.object(network, 'ORIGINAL_REQUEST', side_effect=send):
                self.assertTrue(Network({'download_threads': 2}).file(
                    'https://example.test/file', target, hashes, progress=lambda *event: events.append(event)))
            self.assertTrue(ranges)
            if supports_ranges:
                self.assertEqual(len(ranges), 2)
            self.assertEqual(target.read_bytes(), body)
            self.assertEqual(events[-1], ('progress', size))
            self.assertEqual(list(self.root.glob('.craftdock-*')), [])

    def test_worker_file_events_identify_each_transfer(self):
        events = []
        net = Network(report=lambda *event: events.append(event), file_events=True)
        for name in ('client.jar', 'asset.bin'):
            with patch.object(network, 'ORIGINAL_REQUEST', return_value=response(b'abc')):
                net.file('https://example.test/file', self.root / name,
                         {'sha1': hashlib.sha1(b'abc').hexdigest()})
        finished = [data for kind, data in events if kind == 'download_file'
                    and data['state'] == 'complete']
        self.assertEqual([(item['name'], item['received']) for item in finished],
                         [('client.jar', 3), ('asset.bin', 3)])
        self.assertEqual(len({item['id'] for item in finished}), 2)

    def test_hash_error_uses_alternate_source(self):
        target=self.root/'test';target.write_bytes(b'old')
        hashes={'sha1':hashlib.sha1(b'good').hexdigest()}
        with patch.object(network,'ORIGINAL_REQUEST',side_effect=[response(b'bad'),response(b'good')]) as send,patch.object(network.time,'sleep'):
            Network({'download_source':'mirror'}).file('https://libraries.minecraft.net/a',target,hashes)
        self.assertEqual(target.read_bytes(),b'good')
        self.assertNotEqual(send.call_args_list[0].args[2],send.call_args_list[1].args[2])
    def test_stream_disconnect_preserves_resume(self):
        target=self.root/'test';hashes={'sha1':hashlib.sha1(b'abcdef').hexdigest()}
        first=response()
        def chunks(*args):
            yield b'abc'
            raise requests.ConnectionError('disconnected')
        first.iter_content.side_effect=chunks
        with patch.object(network,'ORIGINAL_REQUEST',side_effect=[first,response(b'def',206,{'Content-Length':'3','Content-Range':'bytes 3-5/6'})]) as send,patch.object(network.time,'sleep'):
            Network().file('https://example.test/a',target,hashes)
        self.assertEqual(send.call_args_list[1].kwargs['headers']['Range'],'bytes=3-')
        self.assertEqual(target.read_bytes(),b'abcdef')
    def test_install_hooks_cover_library_and_runtime(self):
        import minecraft_launcher_lib._helper as helper
        original=helper.download_file
        net=Network({'download_threads':3})
        net.install_hooks()
        try:
            self.assertIs(mc.install.download_file,mc.runtime.download_file)
            self.assertIsNot(mc.install.download_file,original)
            executor=mc.install.ThreadPoolExecutor()
            self.assertEqual(executor._max_workers,3);executor.shutdown()
            with patch.object(net,'file',return_value=True) as file:
                mc.install.download_file('https://libraries.minecraft.net/a',str(self.root/'a.jar'),sha1='hash')
            self.assertEqual(file.call_args.args[2],{'sha1':'hash'})
        finally:net.restore_hooks()
        self.assertIs(helper.download_file,original)


class PackTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root=Path(self.tmp.name)
        worker.OUT=io.StringIO()
    def tearDown(self):self.tmp.cleanup()
    def test_mrpack_export_records_and_overrides(self):
        root=self.root/'mc';game=root/'game';(game/'config').mkdir(parents=True)
        (game/'mods').mkdir();(game/'saves').mkdir()
        (game/'config/test.txt').write_text('config')
        (game/'mods/mod.jar').write_bytes(b'MOD')
        (game/'saves/secret').write_bytes(b'WORLD')
        write_json(root/'versions/1.20.1/1.20.1.json',{'id':'1.20.1','libraries':[]})
        write_json(game/'.voyager-resources.json',[{'path':'mods/mod.jar','url':'https://cdn.modrinth.com/a'}])
        target=self.root/'out.mrpack'
        packs.export_pack(dict(root=str(root),game_dir=str(game),version='1.20.1',target=str(target),name='Test'),lambda *_:None)
        with zipfile.ZipFile(target) as z:
            info=json.loads(z.read('modrinth.index.json'))
            self.assertEqual(info['dependencies'],{'minecraft':'1.20.1'})
            self.assertEqual(info['files'][0]['hashes']['sha1'],hashlib.sha1(b'MOD').hexdigest())
            self.assertIn('overrides/config/test.txt',z.namelist())
            self.assertNotIn('overrides/saves/secret',z.namelist())
            self.assertNotIn('overrides/mods/mod.jar',z.namelist())
    def test_mrpack_optional_client_files(self):
        archive=self.root/'test.mrpack'
        index={'formatVersion':1,'game':'minecraft','name':'Test','dependencies':{'minecraft':'1.20.1'},'files':[{'path':'mods/server.jar','env':{'client':'unsupported'}},{'path':'mods/optional.jar','env':{'client':'optional'}}]}
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('modrinth.index.json',json.dumps(index));z.writestr('overrides/config/example.cfg','OK')
        net=MagicMock()
        with patch.object(packs,'install_dependencies',return_value='1.20.1'):
            result=packs.import_pack(dict(path=str(archive),root=str(self.root/'dest'),game_dir=str(self.root/'dest/game')),net,lambda *_:None,{})
        net.file.assert_not_called()
        self.assertEqual((self.root/'dest/game/config/example.cfg').read_text(),'OK')
    def test_online_pack_download_installs_named_version_in_one_task(self):
        from lantern import operations, resources
        game_root = self.root / 'minecraft'
        worker_api = MagicMock()
        def download(payload, _network, _report):
            archive = Path(payload['destination']) / payload['pack_archive']
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('modrinth.index.json', json.dumps({
                    'formatVersion': 1, 'game': 'minecraft', 'name': 'Example',
                    'dependencies': {'minecraft': '1.20.1'}, 'files': [],
                }))
        payload = dict(task='download_pack', root=str(game_root), instance_name='Example',
                       kind='modpack', platform='modrinth', project='test', resource_version='1')
        with patch.object(resources, 'install', side_effect=download), patch.object(packs, 'install_dependencies', return_value='1.20.1'):
            result = operations.perform(payload, worker_api)
            with self.assertRaisesRegex(ValueError, '已存在'):
                operations.perform(payload, worker_api)
        instance = game_root / 'versions' / 'Example'
        self.assertEqual(Path(result['game_dir']), instance)
        self.assertEqual(result['version'], 'Example')
        self.assertTrue((instance / '原始整合包.mrpack').is_file())
        self.assertEqual(json.loads((instance / 'Example.json').read_text(encoding='utf8'))['inheritsFrom'], '1.20.1')

    def test_online_pack_installs_in_selected_empty_folder(self):
        from lantern import operations, resources
        destination = self.root / 'selected'
        destination.mkdir()
        worker_api = MagicMock()

        def download(payload, _network, _report):
            archive = Path(payload['destination']) / payload['pack_archive']
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('modrinth.index.json', json.dumps({
                    'formatVersion': 1, 'game': 'minecraft', 'name': 'Example',
                    'dependencies': {'minecraft': '1.20.1'}, 'files': [],
                }))

        payload = dict(task='download_pack', root=str(destination), kind='modpack',
                       platform='modrinth', project='test', resource_version='1')
        with patch.object(resources, 'install', side_effect=download), patch.object(packs, 'install_dependencies', return_value='1.20.1'):
            result = operations.perform(payload, worker_api)
            with self.assertRaisesRegex(ValueError, '空文件夹'):
                operations.perform(payload, worker_api)
        self.assertEqual(Path(result['game_dir']), destination / 'game')
        self.assertTrue((destination / '原始整合包.mrpack').is_file())

    def test_multimc_import_ignores_launcher_script(self):
        archive=self.root/'mmc.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('instance/mmc-pack.json',json.dumps({'components':[{'uid':'net.minecraft','version':'1.20.1'},{'uid':'net.fabricmc.fabric-loader','version':'0.16.14'}]}))
            z.writestr('instance/.minecraft/config/test.cfg','OK')
            z.writestr('instance/start.bat','DANGEROUS')
        with patch.object(packs,'install_dependencies',return_value='fabric') as install:
            packs.import_pack(dict(path=str(archive),root=str(self.root/'dest'),game_dir=str(self.root/'dest/game')),MagicMock(),lambda *_:None,{})
        self.assertEqual(install.call_args.args[0]['fabric-loader'],'0.16.14')
        self.assertTrue((self.root/'dest/game/config/test.cfg').exists())
        self.assertFalse((self.root/'dest/start.bat').exists())
    def test_zip_slip_before_any_extraction(self):
        archive=self.root/'bad.zip'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('../escaped','BAD')
        with self.assertRaises(ValueError):packs.import_pack(dict(path=str(archive),root=str(self.root/'dest'),game_dir=str(self.root/'dest/game')),MagicMock(),lambda *_:None,{})
        self.assertFalse((self.root/'dest').exists())
    def test_ygg_server_validation(self):
        for url in ['http://example.test','https://user:pass@example.test','https://example.test/?token=secret']:
            with self.assertRaises(ValueError):auth.api_root(url)
        self.assertEqual(auth.api_root('https://example.test/api'),'https://example.test/api/')
    def test_mod_metadata(self):
        path=self.root/'mod.jar'
        with zipfile.ZipFile(path,'w') as z:z.writestr('fabric.mod.json',json.dumps({'id':'example','name':'Example','version':'1.0','depends':{'fabricloader':'>=0.16'}}))
        result=tools.inspect_mod(path)
        self.assertEqual(result['id'],'example');self.assertEqual(result['loader'],'fabric')
        self.assertIn('fabricloader',result['dependencies'])

if __name__=='__main__':unittest.main(verbosity=2)
