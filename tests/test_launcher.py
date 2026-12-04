import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import zipfile
from lantern.core import Settings, write_json, safe_child, offline_account, resolve_version, installed_versions, protect, validate_archive, diagnose
from lantern import worker

class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.root = Path(self.tmp.name)
        worker.OUT = io.StringIO()
    def tearDown(self):
        self.tmp.cleanup()
    def version(self, name, **data):
        write_json(self.root / 'versions' / name / (name+'.json'), dict(id=name, **data))
    def test_offline_uuid(self):
        self.assertEqual(offline_account('Notch')['id'], 'b50ad385829d3141a2167e7d7539ba7f')
        with self.assertRaises(ValueError): offline_account('../bad')
    def test_paths(self):
        for name in ['../escape', '/absolute', 'C:/Windows', 'a\\..\\escape', 'a:stream', '', 'a/../../escape']:
            with self.subTest(name=name), self.assertRaises(ValueError): safe_child(self.root, name)
        self.assertEqual(safe_child(self.root, 'mods/test.jar'), self.root/'mods/test.jar')
    def test_settings(self):
        cfg = Settings(self.root)
        cfg.data['overrides']['1.20.1'] = {'memory': 6144}
        cfg.save()
        loaded = Settings(self.root)
        self.assertEqual(loaded.options('1.20.1')['memory'], 6144)
        self.assertEqual(loaded.options('1.21')['memory'], 4096)
        self.assertEqual(loaded.game_dir('1.20.1'), loaded.root/'versions/1.20.1/game')
    def test_inheritance_cycle(self):
        self.version('1.20.1', javaVersion={'majorVersion':17})
        self.version('fabric-test', inheritsFrom='1.20.1')
        self.assertEqual(resolve_version(self.root,'fabric-test')['javaVersion']['majorVersion'],17)
        self.assertEqual(resolve_version(self.root,'fabric-test')['base_version'],'1.20.1')
        self.version('a', inheritsFrom='b')
        self.version('b', inheritsFrom='a')
        with self.assertRaises(ValueError): resolve_version(self.root,'a')
    def test_corrupt_version(self):
        self.version('good')
        bad=self.root/'versions/bad/bad.json'
        bad.parent.mkdir()
        bad.write_text('{')
        self.assertEqual([v['id'] for v in installed_versions(self.root)],['good'])
    @unittest.skipUnless(os.name=='nt','DPAPI only')
    def test_dpapi(self):
        try:encrypted=protect('secret-refresh-测试')
        except OSError as exc:
            if exc.winerror in {2,5,1312}:self.skipTest('Windows DPAPI unavailable in current sandbox profile')
            raise
        self.assertNotIn('secret-refresh',encrypted)
        self.assertEqual(protect(encrypted,True),'secret-refresh-测试')
    def test_archive_traversal(self):
        archive=self.root/'bad.zip'
        with zipfile.ZipFile(archive,'w') as z: z.writestr('overrides/../../escaped.txt','bad')
        with self.assertRaises(ValueError): validate_archive(archive)
    def test_backup_restore(self):
        source=self.root/'game'
        (source/'saves/world').mkdir(parents=True)
        (source/'saves/world/level.dat').write_bytes(b'WORLD')
        (source/'options.txt').write_text('music:0.5')
        archive=self.root/'backup.zip'
        r=worker.dispatch(dict(task='backup',game_dir=str(source),target=str(archive)))
        self.assertEqual(r['files'],2)
        restored=self.root/'restore'
        worker.dispatch(dict(task='restore',path=str(archive),game_dir=str(restored)))
        self.assertEqual((restored/'saves/world/level.dat').read_bytes(),b'WORLD')
        with self.assertRaises(ValueError): worker.dispatch(dict(task='backup',game_dir=str(source),target=str(source/'backup.zip')))
    def test_restore_unknown(self):
        archive=self.root/'bad.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('saves/world/level.dat','good')
            z.writestr('main.py','bad')
        with self.assertRaises(ValueError): worker.dispatch(dict(task='restore',path=str(archive),game_dir=str(self.root/'dest')))
        self.assertFalse((self.root/'dest').exists())
    def test_real_launch_builder(self):
        self.version('test',type='release',mainClass='net.minecraft.client.main.Main',assets='test',libraries=[],arguments={'game':['--username','${auth_player_name}','--uuid','${auth_uuid}','--accessToken','${auth_access_token}','--gameDir','${game_directory}'],'jvm':['-cp','${classpath}']})
        (self.root/'versions/test/test.jar').write_bytes(b'test')
        p=dict(task='launch',account=offline_account('Voyager'),version='test',root=str(self.root),game_dir=str(self.root/'game'),memory=4096,width=1280,height=720,java='',jvm='-Dhello="two words"')
        with patch.object(worker,'choose_java',return_value='java.exe'): result=worker.dispatch(p)
        for arg in ['java.exe','-Xmx4096M','-Dhello=two words','Voyager',str(self.root/'game')]: self.assertIn(arg,result['command'])
    def test_dependencies(self):
        def versions(project,*args):
            return [dict(dependencies=([dict(dependency_type='required',project_id='dependency')] if project=='main' else []),files=[dict(filename=project+'.jar',primary=True,url='https://cdn.modrinth.com/'+project,hashes={'sha1':'hash'})])]
        with patch.object(worker,'resource_versions',side_effect=versions),patch.object(worker,'download') as download:
            result=worker.install_resource(dict(project='main',kind='mod',game='1.20.1',loader='fabric',game_dir=str(self.root)))
        self.assertEqual(download.call_count,2)
        self.assertEqual(len(result['files']),2)
        self.assertTrue(str(download.call_args_list[0].args[1]).endswith('dependency.jar'))
    def test_hash_failure(self):
        target=self.root/'test.jar'
        target.write_bytes(b'original')
        response=MagicMock()
        response.__enter__.return_value=response
        response.status_code=200
        response.headers={'Content-Length':'3'}
        response.iter_content.return_value=[b'bad']
        from lantern import network
        with patch.object(network,'ORIGINAL_REQUEST',return_value=response), patch.object(network.time,'sleep'), patch.object(worker,'emit'):
            with self.assertRaises(ValueError): worker.download('https://example.com/a',target,{'sha1':'0'*40})
        self.assertEqual(target.read_bytes(),b'original')
        self.assertFalse(target.with_name('test.jar.part').exists())
    def test_diagnosis(self):
        self.assertIn('Java 版本过低',diagnose('UnsupportedClassVersionError'))
    def test_subprocess_protocol(self):
        r=subprocess.run([sys.executable,'main.py','--worker'],input=json.dumps({'task':'invalid'}),text=True,encoding='utf-8',capture_output=True,timeout=20)
        self.assertEqual(r.returncode,1)
        self.assertEqual(json.loads(r.stdout)['event'],'error')

if __name__=='__main__': unittest.main(verbosity=2)

