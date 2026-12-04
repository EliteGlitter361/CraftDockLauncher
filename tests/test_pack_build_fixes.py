import unittest,tempfile,json,hashlib,zipfile,io,os,subprocess,sys
from pathlib import Path
from unittest.mock import Mock,MagicMock,patch
import requests
from lantern.core import write_json,read_json
from lantern import packs,loaders,network
from lantern.network import Network,BMCL,mirror_url


def response(data,status=200):
    result=requests.Response();result.status_code=status;result._content=json.dumps(data).encode();result.url='https://example.com';return result


class PackImportFixTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.game=self.root/'mc/game';self.archive=self.root/'pack.zip';self.body=b'downloaded content';self.digest=hashlib.sha1(self.body).hexdigest();self.net=Mock()
    def tearDown(self):self.temp.cleanup()
    def pack(self,kind='cf',files=None):
        with zipfile.ZipFile(self.archive,'w') as z:
            if kind=='cf':z.writestr('manifest.json',json.dumps(dict(name='Test',minecraft=dict(version='1.20.1',modLoaders=[]),files=files or [dict(projectID=1,fileID=2)],overrides='overrides')))
            else:z.writestr('modrinth.index.json',json.dumps(dict(formatVersion=1,game='minecraft',name='Test',dependencies={'minecraft':'1.20.1'},files=files)))
            z.writestr('overrides/config/demo.txt','OK')
    def get(self,url,**kwargs):
        if '/files/' in url:return {'data':dict(id=2,modId=1,fileName='spell_enchants_for_all_armor_edition_1.20.1-1.4.0.zip',downloadUrl=None,hashes=[dict(algo=1,value=self.digest)])}
        return {'data':dict(links=dict(websiteUrl='https://www.curseforge.com/minecraft/data-packs/example'))}
    def run_import(self,**kwargs):
        with patch.object(packs,'get',side_effect=self.get),patch('lantern.pack_files.resolve_missing',side_effect=lambda plan,missing,*a:missing),patch.object(packs,'install_dependencies',return_value='1.20.1'):
            return packs.import_pack(dict(path=str(self.archive),root=str(self.root/'mc'),game_dir=str(self.game),**kwargs),self.net,lambda *_:None,{})
    def test_restricted_file_returns_checkpoint_without_download_or_install(self):
        self.pack();result=self.run_import(_api_key='SECRET',_network={'proxy':'private'})
        self.assertEqual(result['status'],'needs_manual_files');self.assertEqual(result['missing_files'][0]['file_id'],2);self.assertNotIn('_api_key',result['retry']);self.assertNotIn('_network',result['retry']);self.net.file.assert_not_called();self.assertFalse((self.root/'mc/instance.json').exists())
    def test_renamed_manual_file_is_verified_and_import_completes(self):
        self.pack();file=self.root/'download (1).zip';file.write_bytes(self.body);result=self.run_import(manual_files=[str(file)])
        self.assertEqual(result['version'],'1.20.1');self.assertEqual((self.game/'mods/spell_enchants_for_all_armor_edition_1.20.1-1.4.0.zip').read_bytes(),self.body);self.assertTrue((self.game/'config/demo.txt').is_file());self.net.file.assert_not_called()
    def test_exact_file_bundled_in_overrides_does_not_require_browser(self):
        self.pack()
        with zipfile.ZipFile(self.archive,'a') as archive:archive.writestr('overrides/mods/spell_enchants_for_all_armor_edition_1.20.1-1.4.0.zip',self.body)
        self.assertEqual(self.run_import()['version'],'1.20.1');self.net.file.assert_not_called()
    def test_wrong_hash_stays_pending(self):
        self.pack();file=self.root/'wrong.zip';file.write_bytes(b'wrong');self.assertEqual(self.run_import(manual_files=[str(file)])['status'],'needs_manual_files')
    def test_existing_verified_file_allows_resume(self):
        self.pack();target=self.game/'mods/spell_enchants_for_all_armor_edition_1.20.1-1.4.0.zip';target.parent.mkdir(parents=True);target.write_bytes(self.body);self.assertEqual(self.run_import()['version'],'1.20.1');self.net.file.assert_not_called()
    def test_mrpack_preflights_all_paths_before_downloading(self):
        self.pack('mr',files=[dict(path='mods/a.jar',hashes={'sha1':self.digest},downloads=['https://example.com/a']),dict(path='../escape',hashes={'sha1':self.digest},downloads=['https://example.com/b'])])
        with self.assertRaises(ValueError):self.run_import()
        self.net.file.assert_not_called()
    def test_mrpack_records_successful_backup_url(self):
        self.pack('mr',files=[dict(path='mods/a.jar',hashes={'sha1':self.digest},downloads=['https://example.com/bad','https://example.com/good'])])
        self.net.file.side_effect=[ValueError('failed'),True];self.run_import();self.assertEqual(read_json(self.game/'.voyager-resources.json')[0]['url'],'https://example.com/good')
    def test_missing_hash_is_rejected(self):
        self.pack('mr',files=[dict(path='mods/a.jar',hashes={},downloads=['https://example.com/a'])])
        with self.assertRaisesRegex(ValueError,'校验'):self.run_import()
        self.net.file.assert_not_called()


class NeoForgeRouteFixTests(unittest.TestCase):
    def test_meta_route_differs_from_maven_artifact(self):
        self.assertEqual(mirror_url('https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge'),BMCL+'/neoforge/meta/api/maven/details/releases/net/neoforged/neoforge')
        self.assertEqual(mirror_url('https://maven.neoforged.net/releases/net/neoforged/neoforge/21.1.1/a.jar'),BMCL+'/maven/net/neoforged/neoforge/21.1.1/a.jar')
    def test_tls_failure_falls_back_and_adapts_mirror_shape(self):
        mirror=response(dict(files=[dict(type='DIRECTORY',name='21.1.1'),dict(type='FILE',name='maven-metadata.xml')]))
        with patch.object(network,'ORIGINAL_REQUEST',side_effect=[requests.exceptions.SSLError('443 TLS'),mirror]) as request:
            result=Network({'download_source':'auto'}).request(requests.Session(),'GET','https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge')
        self.assertEqual(result.json(),{'versions':['21.1.1']});self.assertEqual(request.call_count,2);self.assertNotIn('verify',request.call_args.kwargs)
    def test_neoforge_versions_sort_numerically_and_support_new_numbering(self):
        with patch('minecraft_launcher_lib._helper.get_requests_response_cache',return_value=response({'versions':['21.1.9','21.1.100','21.1.20','26.1.1','26.1.2-beta']})):
            self.assertEqual(loaders.loader_versions('neoforge','1.21.1'),['21.1.100','21.1.20','21.1.9'])
            self.assertEqual(loaders.loader_versions('neoforge','26.1'),['26.1.2-beta','26.1.1'])
    def test_none_sdk_result_resolves_installed_id(self):
        implementation=Mock();implementation.install.return_value=None;implementation.get_installed_version.return_value='fabric-loader-1-game'
        with patch.object(loaders.mc.mod_loader,'get_mod_loader',return_value=implementation):result=loaders.install_loader('fabric','game','root','1','java',{})
        self.assertEqual(result,'fabric-loader-1-game')
    def test_neoforge_maps_download_in_python_and_checks_processor_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);jar=root/'source.jar';game='1.21.1';identity='neoforge-21.1.test'
            profile=dict(minecraft=game,version=identity,json='/version.json',libraries=[],data={'MOJMAPS':{'client':'[net.minecraft:client:1:mappings@txt]'}},processors=[dict(jar='example:processor:1',classpath=[],args=['--task','DOWNLOAD_MOJMAPS']),dict(jar='example:processor:1',classpath=[],args=['--input','{MOJMAPS}'])])
            with zipfile.ZipFile(jar,'w') as z:z.writestr('install_profile.json',json.dumps(profile));z.writestr('version.json',json.dumps(dict(id=identity,inheritsFrom=game)))
            data=jar.read_bytes();net=Mock();result=response({});result._content=hashlib.sha1(data).hexdigest().encode();net.request.return_value=result
            def download(url,target,hashes,**kwargs):
                target=Path(target);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data if url.endswith('installer.jar') else b'mappings')
            net.file.side_effect=download
            write_json(root/f'versions/{game}/{game}.json',dict(id=game,downloads=dict(client_mappings=dict(url='https://piston-data.mojang.com/maps',sha1='hash'))))
            def libraries(*_):
                path=root/'libraries/example/processor/1/processor-1.jar';path.parent.mkdir(parents=True,exist_ok=True)
                with zipfile.ZipFile(path,'w') as z:z.writestr('META-INF/MANIFEST.MF','Manifest-Version: 1.0\r\nMain-Class: example.Main\r\n\r\n')
            with patch.object(loaders.mc.install,'install_minecraft_version'),patch.object(loaders.mc.install,'install_libraries',side_effect=libraries),patch.object(loaders.subprocess,'run',return_value=Mock(returncode=0,stdout='')) as run:
                self.assertEqual(loaders.install_neoforge(game,root,'21.1.test','java',{},net),identity);self.assertEqual(run.call_count,1);self.assertNotIn('DOWNLOAD_MOJMAPS',run.call_args.args[0]);self.assertTrue(any(c.args[0].endswith('/maps') for c in net.file.call_args_list))
            with patch.object(loaders.mc.install,'install_minecraft_version'),patch.object(loaders.mc.install,'install_libraries',side_effect=libraries),patch.object(loaders.subprocess,'run',return_value=Mock(returncode=1,stdout='processor failed')):
                with self.assertRaisesRegex(RuntimeError,'处理器失败'):loaders.install_neoforge(game,root,'21.1.test','java',{},net)


class BuildConfigurationTests(unittest.TestCase):
    def test_lean_build_keeps_audio_svg_and_excludes_unused_frameworks(self):
        import build_bundle
        self.assertIn('PySide6.QtQuick',build_bundle.EXCLUDES);self.assertIn('numpy',build_bundle.EXCLUDES);self.assertNotIn('PySide6.QtMultimedia',build_bundle.EXCLUDES);self.assertNotIn('PySide6.QtSvg',build_bundle.EXCLUDES)
        args=build_bundle.arguments(Path(__file__).resolve().parents[1]);self.assertIn('--onedir',args);self.assertIn('--optimize',args)


class ManualPackGuiTests(unittest.TestCase):
    def test_hash_selection_pending_resume_and_instance_sibling_directory(self):
        script=r"""
import os,hashlib
from pathlib import Path
from unittest.mock import patch,Mock
from PySide6.QtWidgets import QApplication
from lantern.core import Settings,write_json
from lantern.fluent import FluentLauncher
from lantern.pack_dialog import ManualPackFilesDialog
app=QApplication([]);cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;w.show();app.processEvents()
body=b'verified original';file=Path(cfg.directory)/'file (1).zip';file.write_bytes(body)
missing=[dict(name='file.zip',hashes={'sha1':hashlib.sha1(body).hexdigest()},url='https://www.curseforge.com/projects/1/files/2')]
dialog=ManualPackFilesDialog(missing,w);assert not dialog.yesButton.isEnabled();dialog.add_paths([file]);assert dialog.yesButton.isEnabled() and dialog.selected_paths()==[str(file.resolve())]
base=Path(cfg.directory)/'game';instance=base/'instances/old';write_json(instance/'instance.json',dict(name='old'));cfg.data['root']=str(instance);calls=[];w.controller.run_task=lambda payload,*args:calls.append(payload)
target=base/'chosen-empty';target.mkdir(parents=True)
with patch('lantern.pack_destination.pick_pack_destination',return_value=str(target)):
 w.controller.import_pack_path(str(Path(cfg.directory)/'pack.zip'))
assert Path(calls[-1]['root'])==target and calls[-1]['require_empty']
result=dict(status='needs_manual_files',root=str(target),game_dir=str(target/'game'),missing_files=missing,retry=calls[-1])
fake=Mock();fake.exec.return_value=0;fake.selected_paths.return_value=[str(file)]
with patch('lantern.pack_dialog.ManualPackFilesDialog',return_value=fake):
 w.controller.pack_installed(result);fake.exec.assert_not_called()
assert cfg.root==instance and cfg.data['pending_pack_imports'][0]['root']==str(target)
w.controller.import_pack_path(str(Path(cfg.directory)/'pack.zip'));assert calls[-1]['root']==str(target) and not calls[-1].get('manual_files')
a=base/'instances/a';b=base/'instances/b'
w.controller.installed=Mock();w.controller.refresh_roots=Mock()
for root in [a,b]:w.controller.pack_installed(dict(root=str(root),version='same-version',game_dir=str(root/'game')))
assert cfg.game_dir('same-version',a)==a/'game' and cfg.game_dir('same-version',b)==b/'game'
dialog.close();w.close();app.processEvents();print('MANUAL_PACK_GUI_PASS')
"""
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'-X','faulthandler','-c',script],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':directory},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=35)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
