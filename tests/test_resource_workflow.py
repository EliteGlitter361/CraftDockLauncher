import unittest,subprocess,sys,os,tempfile
from pathlib import Path

class ResourceWorkflowTests(unittest.TestCase):
    def test_detail_selection_routing_and_folder_selection_in_full_window(self):
        script=r'''
from pathlib import Path
from PySide6.QtWidgets import QApplication,QListWidgetItem
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from lantern.fluent import FluentLauncher
from qfluentwidgets import ListWidget
from lantern.core import Settings,write_json
import os
app=QApplication([]);cfg=Settings(os.environ['BLOCKVOYAGER_DATA']);root=cfg.root
write_json(root/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release'))
write_json(root/'versions/fabric/fabric.json',dict(id='fabric',inheritsFrom='1.20.1',libraries=[{'name':'net.fabricmc:fabric-loader:0.16.14'}]))
write_json(root/'versions/quilt/quilt.json',dict(id='quilt',inheritsFrom='1.20.1',libraries=[{'name':'org.quiltmc:quilt-loader:0.28.1'}]))
other=cfg.directory/'selected/.minecraft';other.mkdir(parents=True);cfg.data.update(selected='fabric',game_roots=[str(other)])
w=FluentLauncher(cfg);w.version_catalog.auto_fetch=False;w.controller.info=lambda text:None
calls=[];callbacks=[];titles=[]
files=[dict(id='exact-1',name='Fabric release',filename='fabric.jar',games=['1.20.1'],loaders=['fabric','quilt'],phase='release',available=True),dict(id='exact-2',name='Forge release',filename='forge.jar',games=['1.21.1'],loaders=['forge'],phase='release',available=True)]
def run(payload,callback,title):
    calls.append(payload);callbacks.append(callback);titles.append(title)
    if payload['task']=='resource_details':callback(dict(files=files,games=['1.20.1','1.21.1'],next_offset=None))
w.controller.run_task=run;from lantern.page_transitions import apply_animation_mode
apply_animation_mode('none')
w.show();w.navigate(3);QTest.qWait(120)
browser=w.resource_browsers['mod']
assert browser.resource_game.text()=='1.20.1'
assert browser.resource_loader.currentData()=='fabric' and browser.resource_loader.isVisible()
browser.resource_game.setText('');assert not browser.resource_loader.isVisible()
browser.resource_game.setText('1.20.1');browser.resource_loader.setCurrentIndex(browser.resource_loader.findData('fabric'))
hit=dict(project_id='project',title='Sodium',zh_title='钠',platform='modrinth',slug='sodium',project_type='mod',_filters=dict(game='1.20.1',loader='fabric',platform='modrinth',kind='mod'))
item=QListWidgetItem('Sodium');item.setData(Qt.UserRole,hit);browser.resource_list.addItem(item);browser.show_resource_details(item);QTest.qWait(100)
detail=browser.detail_page
assert detail.game=='1.20.1' and detail.loader=='fabric'
assert detail.pivot.currentRouteKey()=='1.20.1'
assert ('1.20.1','fabric','release') in detail.groups
assert not w.section_rail.isVisible() and w.titleBar.context_row.isVisible()
assert not browser.search_body.isVisible()
listing=detail.groups['1.20.1','fabric','release'].findChild(ListWidget)
listing.itemClicked.emit(listing.item(0))
install=[p for p in calls if p['task']=='resource'][-1]
assert install['resource_version']=='exact-1' and titles[-1]=='Mod 下载：fabric'
assert Path(install['destination'])==root/'versions/fabric/game/mods',install
cfg.data.update(resource_target_root=str(root),resource_target_version='quilt')
listing.itemClicked.emit(listing.item(0))
install=[p for p in calls if p['task']=='resource'][-1]
assert install['loader']=='quilt' and Path(install['destination'])==root/'versions/quilt/game/mods',install
cfg.data.update(resource_target_root=str(other),resource_target_version='missing')
detail.loader_filter.setCurrentIndex(0);detail.change_game('1.21.1');QTest.qWait(100)
listing=detail.groups['1.21.1','forge','release'].findChild(ListWidget);listing.itemClicked.emit(listing.item(0))
install=[p for p in calls if p['task']=='resource'][-1]
assert Path(install['destination'])==other and Path(install['game_dir'])==other
assert install['resource_version']=='exact-2'
cfg.data.update(resource_target_root=str(root),resource_target_version='fabric')
w.navigate(0);w.navigate(3);QTest.qWait(100)
assert detail.game=='1.20.1' and detail.loader=='fabric'
w.titleBar.context_back.click();QTest.qWait(30)
assert browser.search_body.isVisible() and not detail.isVisible() and w.section_rail.isVisible()
w.navigate(1);QTest.qWait(100)
assert w.version_selection.folder_list.isVisible() and w.titleBar.context_title.text()=='版本选择'
assert not w.section_rail.isVisible()
manager=w.version_selection
for row in range(manager.folder_list.count()):
    candidate=manager.folder_list.item(row)
    if Path(candidate.data(Qt.UserRole))==root:manager.choose_folder(candidate);break
assert 'mods' in manager.groups
manager.choose_version('fabric');QTest.qWait(100)
assert cfg.data['resource_target_version']=='fabric' and w.stackedWidget.currentIndex()==0
assert w.titleBar.pivot.isVisible()
from unittest.mock import patch
cfg.data['resource_target_root']=str(other)
pack=w.resource_browsers['modpack'];pack_hit=dict(hit);pack_hit['project_type']='modpack'
pack_item=QListWidgetItem('Pack');pack_item.setData(Qt.UserRole,pack_hit);pack.resource_list.addItem(pack_item);pack.resource_list.setCurrentItem(pack_item)
chosen=cfg.directory/'Example Pack';chosen.mkdir()
with patch('lantern.pack_destination.pick_pack_destination', return_value=str(chosen)):
    pack.download_version(dict(id='pack-file',games=['1.21.1'],loaders=['fabric']), '1.21.1','fabric')
assert titles[-1].startswith('Modrinth 整合包下载：')
assert calls[-1]['task']=='download_pack' and 'instance_name' not in calls[-1]
assert Path(calls[-1]['root'])==chosen and callbacks[-1]==w.controller.pack_installed
w.close();app.processEvents()
print('RESOURCE_WORKFLOW_PASS')
'''
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'-X','faulthandler','-c',script],cwd=Path(__file__).resolve().parents[1],env={**os.environ,'BLOCKVOYAGER_DATA':directory},capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=35)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('RESOURCE_WORKFLOW_PASS',result.stdout)
