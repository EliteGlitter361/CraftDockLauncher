import unittest,tempfile,json,zipfile,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from lantern.core import Settings,write_json
from lantern.version_actions import export_candidates,export_launch_script,delete_instance,validate_login_mode
from lantern.packs import export_pack


class InstanceSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.cfg=Settings(self.base/'profile');self.a=self.base/'a';self.b=self.base/'b'
        for root in [self.a,self.b]:write_json(root/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release',libraries=[]))
        self.cfg.data['root']=str(self.a)
    def tearDown(self):self.tmp.cleanup()
    def test_pack_backing_versions_are_not_listed_as_instances(self):
        from lantern.core import installed_versions
        loader = self.a / 'versions/fabric/fabric.json'
        write_json(loader, {'id': 'fabric', 'inheritsFrom': '1.20.1'})
        alias = self.a / 'versions/Pack/Pack.json'
        write_json(alias, {'id': 'Pack', 'inheritsFrom': 'fabric', 'craftdockPackVersion': 'fabric'})
        self.assertEqual([item['id'] for item in installed_versions(self.a)], ['Pack'])
        self.assertEqual(len(installed_versions(self.a, include_dependencies=True)), 3)
        write_json(loader, {'id': 'fabric', 'inheritsFrom': '1.20.1', 'craftdockStandaloneVersion': True})
        self.assertEqual({item['id'] for item in installed_versions(self.a)}, {'Pack', 'fabric'})
        with self.assertRaisesRegex(ValueError, '依赖'):
            delete_instance(self.a, '1.20.1')

    def test_profiles_are_isolated_by_root_and_persist(self):
        self.cfg.version_override('1.20.1',self.a)['memory']=8192;self.cfg.version_override('1.20.1',self.b)['memory']=2048;self.cfg.save();cfg=Settings(self.cfg.directory)
        self.assertEqual(cfg.options('1.20.1',self.a)['memory'],8192);self.assertEqual(cfg.options('1.20.1',self.b)['memory'],2048)
    def test_legacy_migration_follow_global(self):
        self.cfg.data['overrides']['1.20.1']={'memory':6144,'isolated':False};profile=self.cfg.version_override('1.20.1',self.a);self.assertEqual(profile['memory'],6144);profile.pop('memory');self.assertEqual(self.cfg.options('1.20.1',self.a)['memory'],4096);self.assertEqual(self.cfg.options('1.20.1',self.b)['memory'],6144)
    def test_metadata_does_not_change_launch_identity(self):
        self.cfg.metadata('1.20.1',self.a,True).update(name='我的世界',favorite=True);self.cfg.save();self.assertEqual(self.cfg.metadata('1.20.1',self.b),{});self.assertTrue((self.a/'versions/1.20.1/1.20.1.json').exists())
    def test_script_uses_argv_and_never_embeds_credentials(self):
        self.cfg.data['accounts']=[dict(access_token='SECRET_TOKEN',password='PASSWORD')];self.cfg.save();target=self.base/'launch.py';export_launch_script(target,self.a,'1.20.1',self.cfg.directory);source=target.read_text(encoding='utf-8');self.assertNotIn('SECRET_TOKEN',source);self.assertNotIn('PASSWORD',source)
        scope={'__name__':'__main__'}
        with patch('subprocess.Popen') as start:exec(compile(source,str(target),'exec'),scope)
        self.assertIn('--launch-version',start.call_args.args[0]);self.assertIn(str(self.a.resolve()),start.call_args.args[0])
    def test_trash_checks_dependents_before_moving(self):
        write_json(self.a/'versions/fabric/fabric.json',dict(id='fabric',inheritsFrom='1.20.1'))
        with self.assertRaisesRegex(ValueError,'依赖'):delete_instance(self.a,'1.20.1')
        delete_instance(self.a,'fabric');self.assertFalse((self.a/'versions/fabric').exists());self.assertTrue((self.a/'versions/1.20.1').exists())
    def test_worker_reads_local_jar_icon_without_gui(self):
        game=self.base/'game';(game/'mods').mkdir(parents=True)
        with zipfile.ZipFile(game/'mods/example.jar','w') as jar:
            jar.writestr('fabric.mod.json',json.dumps(dict(id='example',name='Example',icon='icon.png')))
            jar.write(Path(__file__).resolve().parents[1]/'lantern/data/wiki/grass-block.png','icon.png')
        process=subprocess.run([sys.executable,'main.py','--worker'],cwd=Path(__file__).resolve().parents[1],input=json.dumps(dict(task='inspect_mods',game_dir=str(game)))+'\n',capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20)
        self.assertEqual(process.returncode,0,process.stdout+process.stderr)
        events=[json.loads(line) for line in process.stdout.splitlines() if line.startswith('{')]
        result=next(event for event in events if event.get('event')=='result')
        self.assertTrue(result['data'][0]['icon_png'])

    def test_login_restriction(self):
        validate_login_mode('standard','offline');validate_login_mode('follow','yggdrasil')
        with self.assertRaises(ValueError):validate_login_mode('microsoft','offline')


class SelectedExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.game=self.base/'mc/game';self.root=self.base/'mc';write_json(self.root/'versions/test/test.json',dict(id='test',libraries=[]))
        for name in ['mods/a.jar','mods/b.jar','config/demo.json','resourcepacks/a.zip','saves/world/level.dat','screenshots/a.png','accounts.json','logs/latest.log']:
            file=self.game/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(b'file')
        write_json(self.game/'.voyager-resources.json',[dict(path='mods/a.jar',url='https://cdn.modrinth.com/a.jar'),dict(path='mods/b.jar',url='https://edge.forgecdn.net/b.jar')])
    def tearDown(self):self.tmp.cleanup()
    def export(self,**kwargs):
        target=self.base/'export.mrpack';result=export_pack(dict(root=str(self.root),game_dir=str(self.game),version='test',target=str(target),**kwargs),lambda *_:None)
        with zipfile.ZipFile(target) as z:return json.loads(z.read('modrinth.index.json')),set(z.namelist()),result
    def test_selection_excludes_unchecked_tracked_files_and_private_data(self):
        index,names,_=self.export(selected_files=['mods/b.jar','config/demo.json']);self.assertEqual([f['path'] for f in index['files']],['mods/b.jar']);self.assertIn('overrides/config/demo.json',names);self.assertNotIn('overrides/mods/a.jar',names);self.assertNotIn('accounts.json',export_candidates(self.game));self.assertNotIn('logs/latest.log',export_candidates(self.game))
    def test_embed_and_modrinth_only(self):
        index,names,_=self.export(selected_files=['mods/a.jar','mods/b.jar'],modrinth_only=True);self.assertEqual(len(index['files']),1);self.assertIn('overrides/mods/b.jar',names)
        index,names,_=self.export(selected_files=['mods/a.jar'],embed_resources=True);self.assertEqual(index['files'],[]);self.assertIn('overrides/mods/a.jar',names)
    def test_selection_cannot_traverse_or_include_accounts(self):
        for relative in ['../secret','accounts.json','logs/latest.log']:
            with self.assertRaises(ValueError):self.export(selected_files=[relative])
    def test_launcher_bundle_contains_bridge_and_sanitizes_preferences(self):
        index,names,_=self.export(selected_files=[],include_launcher=True,personalization=dict(theme='blue',home_text='欢迎',accounts=['secret'],cf_key='private'))
        self.assertIn('craftdock/lantern/data/OptiFineBridge.class',names);self.assertIn('craftdock/THIRD_PARTY_NOTICES.md',names);self.assertIn('craftdock/LICENSE-MIT-ORIGINAL',names)
        with zipfile.ZipFile(self.base/'export.mrpack') as z:preferences=json.loads(z.read('craftdock-personalization.json'))
        self.assertEqual(preferences,dict(theme='blue',home_text='欢迎'))


class InstanceSettingsGuiTests(unittest.TestCase):
    def test_four_panels_save_restore_mods_and_export(self):
        script=r'''
from pathlib import Path
from unittest.mock import patch
import os,json,zipfile
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from qfluentwidgets import DropDownPushButton
from lantern.fluent import FluentLauncher
from lantern.core import Settings,write_json,offline_account
from lantern.version_settings import set_combo
from lantern.tools import inspect_mod
app=QApplication([]);cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);version='fabric';root=cfg.root
write_json(root/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release',javaVersion=dict(majorVersion=17)))
write_json(root/'versions/fabric/fabric.json',dict(id=version,inheritsFrom='1.20.1',libraries=[dict(name='net.fabricmc:fabric-loader:0.16.14')]))
cfg.data['selected']=version;account=offline_account('Voyager');cfg.data.update(accounts=[account],active=account['id']);game=cfg.game_dir(version);(game/'mods').mkdir(parents=True)
with zipfile.ZipFile(game/'mods/demo.jar','w') as jar:jar.writestr('fabric.mod.json',json.dumps(dict(id='demo',name='示例模组',version='1',icon='icon.png')));jar.write('lantern/data/wiki/grass-block.png','icon.png')
w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;from lantern.page_transitions import apply_animation_mode
apply_animation_mode('none')
w.show();QTest.qWait(70);w.open_version_settings();QTest.qWait(70);p=w.version_selection.settings_page
assert p.isVisible() and p.stack.count()==4 and '版本设置' in w.titleBar.context_title.text()
assert not any(x.text()=='管理启动版本' for x in w.version_selection.findChildren(DropDownPushButton))
set_combo(p.fields['isolated'],False);p.fields['window_title'].setText('只对此版本生效');p.memory_radios['custom'].setChecked(True);p.memory_slider.setValue(6144);p.save_settings()
assert cfg.options(version)['memory']==6144 and cfg.options(version)['isolated'] is False
assert cfg.options('1.20.1')['memory']==4096
p.memory_radios['follow'].setChecked(True);set_combo(p.fields['isolated'],None);p.save_settings();assert cfg.options(version)['memory']==4096
p.save_meta(name='我的游戏',favorite=True);assert '我的游戏' in w.titleBar.context_title.text()
calls=[]
def run(payload,callback,title=''):
 calls.append(payload)
 if payload['task']=='inspect_mods':callback([inspect_mod(f) for f in (game/'mods').glob('*.jar*')])
 if payload['task']=='export_pack':callback(dict(path=payload['target']))
w.controller.run_task=run;w.controller.info=lambda *_:None;p.select_panel(2);QTest.qWait(20)
assert len(p.mod_data)==1 and p.mod_data[0].get('icon_png') and p.mod_list.count()==1
p.mod_search.setText('不存在');assert p.mod_list.count()==0;p.mod_search.clear();p.mod_list.selectAll();p.toggle_mods();assert (game/'mods/demo.jar.disabled').exists()
p.mod_list.selectAll();p.toggle_mods();assert (game/'mods/demo.jar').exists()
p.select_panel(3);assert 'mods/demo.jar' in p.export_checks
p.export_checks['mods/demo.jar'].setChecked(False);assert p.export_config()['selected_files']==[]
p.export_checks['mods/demo.jar'].setChecked(True);config_path=str(Path(cfg.directory)/'export-config.json')
with patch('lantern.version_settings.QFileDialog.getSaveFileName',return_value=(config_path,'')):p.save_export_config()
p.export_checks['mods/demo.jar'].setChecked(False)
with patch('lantern.version_settings.QFileDialog.getOpenFileName',return_value=(config_path,'')):p.read_export_config()
assert p.export_checks['mods/demo.jar'].isChecked()
output=str(Path(cfg.directory)/'pack.mrpack')
with patch('lantern.version_settings.QFileDialog.getSaveFileName',return_value=(output,'')):p.start_export()
assert calls[-1]['root']==str(root.resolve()) and calls[-1]['version']==version and calls[-1]['selected_files']==['mods/demo.jar']
from lantern.fluent_components import StableExpandGroupCard
p.select_panel(1)
for maximized in [False,True]:
 if maximized:w.showMaximized()
 else:w.showNormal();w.resize(760,500)
 QTest.qWait(100)
 for widget in p.stack.widget(1).findChildren(StableExpandGroupCard):
  for state in [True,False]:
   anchor=widget.mapTo(widget.parentWidget(),widget.rect().topLeft()).y();widget.setExpand(state)
   for _ in range(25):
    QTest.qWait(9);assert widget.mapTo(widget.parentWidget(),widget.rect().topLeft()).y()==anchor
w.titleBar.context_back.click();QTest.qWait(20);assert w.stackedWidget.currentIndex()==0 and w.titleBar.pivot.isVisible()
w.navigate(0);w.open_version_settings();QTest.qWait(20);assert p.summary.text()=='我的游戏';w.close();app.processEvents();print('INSTANCE_SETTINGS_PASS')
'''
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'-X','faulthandler','-c',script],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':directory},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr);self.assertIn('INSTANCE_SETTINGS_PASS',result.stdout)

