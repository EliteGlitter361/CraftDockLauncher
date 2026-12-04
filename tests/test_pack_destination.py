import unittest,subprocess,sys,os,tempfile,json,zipfile
from pathlib import Path
from unittest.mock import Mock,patch
from lantern.pack_destination import empty_pack_destination
from lantern import packs

class PackDestinationTests(unittest.TestCase):
 def test_destination_must_be_existing_empty_directory(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   self.assertEqual(empty_pack_destination(root),root.resolve())
   (root/'existing.txt').write_text('preserve')
   with self.assertRaisesRegex(ValueError,'空文件夹'):empty_pack_destination(root)
   self.assertEqual((root/'existing.txt').read_text(),'preserve')
   with self.assertRaises(ValueError):empty_pack_destination(root/'missing')
 def test_worker_rechecks_queued_destination_before_writing(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);target=root/'chosen';target.mkdir();(target/'changed.txt').write_text('keep');archive=root/'pack.zip'
   with zipfile.ZipFile(archive,'w') as z:z.writestr('modrinth.index.json','{}')
   with self.assertRaisesRegex(ValueError,'空文件夹'):
    packs.import_pack(dict(path=str(archive),root=str(target),game_dir=str(target/'game'),require_empty=True),Mock(),lambda *_:None,{})
   self.assertEqual([p.name for p in target.iterdir()],['changed.txt'])
 def test_launch_command_uses_installed_pack_game_directory(self):
  from lantern.core import write_json,offline_account
  from lantern import worker
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);game=root/'game'
   write_json(root/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release',mainClass='net.minecraft.client.main.Main',libraries=[],arguments={'game':['--username','${auth_player_name}','--gameDir','${game_directory}'],'jvm':['-cp','${classpath}']}))
   version='fabric-test'
   write_json(root/f'versions/{version}/{version}.json',dict(id=version,inheritsFrom='1.20.1',mainClass='net.fabricmc.loader.impl.launch.knot.KnotClient',libraries=[]))
   payload=dict(task='launch',version=version,root=str(root),game_dir=str(game),account=offline_account('Voyager'),memory=2048,width=1280,height=720,java='java')
   with patch.object(worker,'choose_java',return_value='java'):
    result=worker._legacy_dispatch(payload)
   command=result['command']
   self.assertEqual(result['cwd'],str(game));self.assertEqual(command[command.index('--gameDir')+1],str(game))
   self.assertIn('net.fabricmc.loader.impl.launch.knot.KnotClient',command)
 def run_gui(self,script):
  with tempfile.TemporaryDirectory() as tmp:
   result=subprocess.run([sys.executable,'-X','faulthandler','-c',script],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':tmp},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45)
  self.assertEqual(result.returncode,0,result.stdout+result.stderr)
 def test_deleted_card_callbacks_and_rapid_version_refresh(self):
  self.run_gui(r'''
import sys,os
from shiboken6 import delete,isValid
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
from PySide6.QtCore import QEvent,QCoreApplication
from PySide6.QtTest import QTest
from lantern.fluent_components import StableExpandGroupCard
from lantern.core import Settings,write_json
from lantern.fluent import FluentLauncher
from qfluentwidgets import FluentIcon
app=QApplication([]);errors=[];sys.excepthook=lambda *e:errors.append(str(e[1]))
card=StableExpandGroupCard(FluentIcon.GAME,'test');card.show();card.resize(600,70);delete(card.spaceWidget)
card._adjustViewSize();card.setExpand(True);QTest.qWait(120);card.close();card.deleteLater()
cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);write_json(cfg.root/'versions/demo/demo.json',{'id':'demo','type':'release'})
w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;w.showMaximized();w.navigate(1);QTest.qWait(400)
for i in range(25):
 w.version_selection.refresh_versions();app.processEvents()
QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);QTest.qWait(400)
assert not errors,errors
w.close();app.processEvents()
''')
 def test_picker_cancel_nonempty_and_success_register_launch_paths(self):
  self.run_gui(r'''
import os
from pathlib import Path
from unittest.mock import patch,Mock
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from lantern.fluent import FluentLauncher
from lantern.core import Settings,write_json,offline_account
app=QApplication([]);cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;w.show();app.processEvents()
c=w.controller;calls=[];c.run_task=lambda payload,*args:calls.append(payload);c.show_error=Mock();c.guard_idle=lambda:True
with patch('lantern.pack_destination.pick_pack_destination',return_value=''):c.import_pack_path('pack.zip')
assert not calls
occupied=Path(cfg.directory)/'occupied';occupied.mkdir();(occupied/'keep.txt').write_text('keep')
with patch('lantern.pack_destination.pick_pack_destination',return_value=str(occupied)):c.import_pack_path('pack.zip')
assert not calls;c.show_error.assert_called_once()
chosen=Path(cfg.directory)/'my-pack';chosen.mkdir();chosen=chosen.resolve()
with patch('lantern.pack_destination.pick_pack_destination',return_value=str(chosen)):c.import_pack_path('pack.zip')
payload=calls[-1];assert Path(payload['root'])==chosen.resolve() and Path(payload['game_dir'])==chosen.resolve()/'game' and payload['require_empty']
version='fabric-loader-0.16-1.20.1'
write_json(chosen/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release'))
write_json(chosen/f'versions/{version}/{version}.json',dict(id=version,inheritsFrom='1.20.1',libraries=[{'name':'net.fabricmc:fabric-loader:0.16'}]))
(chosen/'game').mkdir();c.active_payload=payload
c.pack_installed(dict(root=str(chosen),game_dir=str(chosen/'game'),version=version,pack_name='Demo pack'))
app.processEvents()
assert cfg.root==chosen and cfg.data['selected']==version
assert cfg.data['resource_target_root']==str(chosen) and cfg.data['resource_target_version']==version
assert str(chosen) in cfg.data['game_roots'] and w.version_selection.folder==chosen
assert c.version_combo.currentText()==version and c.game_dir(version)==chosen/'game'
assert 'mods' in w.version_selection.groups
listing=w.version_selection.groups['mods'].viewLayout.itemAt(0).widget()
assert any(listing.item(i).data(Qt.UserRole)==version for i in range(listing.count()))
account=offline_account('Voyager');cfg.data['accounts']=[account];cfg.data['active']=account['id'];calls.clear();c.launch()
assert calls[-1]['task']=='launch' and calls[-1]['version']==version and Path(calls[-1]['root'])==chosen and Path(calls[-1]['game_dir'])==chosen/'game'
from lantern.pack_destination import pick_pack_destination,pick_pack_archive
from lantern.fluent_dialogs import FluentFileDialog
def reject(dialog):
 assert dialog.directory == chosen
 assert dialog.mode in {'folder', 'open'}
 return 0
with patch.object(FluentFileDialog,'exec',reject):
 assert pick_pack_destination(w,chosen)==''
 assert pick_pack_archive(w,chosen)==''
w.close();app.processEvents()
''')
