import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from lantern.core import Settings,write_json
from lantern.resource_targets import locate,installed_loaders
from lantern.resource_files import details

class ResourceTargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.cfg=Settings(Path(self.tmp.name)/'profile');self.a=self.cfg.root;self.b=Path(self.tmp.name)/'second/.minecraft'
        for root in [self.a,self.b]:write_json(root/'versions/1.20.1/1.20.1.json',dict(id='1.20.1',type='release'))
        write_json(self.a/'versions/fabric/fabric.json',dict(id='fabric',inheritsFrom='1.20.1',libraries=[{'name':'net.fabricmc:fabric-loader:0.16.14'}]))
        write_json(self.b/'versions/renamed/renamed.json',dict(id='renamed',inheritsFrom='1.20.1',libraries=[{'name':'net.fabricmc:fabric-loader:0.16.14'}]))
        self.cfg.data.update(selected='fabric',resource_target_root=str(self.b),resource_target_version='renamed')
        self.file=dict(id='file',games=['1.20.1'],loaders=['fabric'])
    def tearDown(self):self.tmp.cleanup()
    def test_explicit_selected_folder_wins_and_respects_game_directory(self):
        result=locate(self.cfg,self.file);self.assertEqual(result['version'],'renamed');self.assertEqual(Path(result['destination']),self.b/'versions/renamed/game/mods');self.assertFalse(result['fallback'])
        self.cfg.data['overrides']['renamed']={'game_dir':str(self.b/'custom-game')}
        self.assertEqual(Path(locate(self.cfg,self.file)['destination']),self.b/'custom-game/mods')
    def test_current_launch_version_is_used_after_selected_folder_mismatch(self):
        self.file['loaders']=['forge'];self.assertTrue(locate(self.cfg,self.file)['fallback'])
        self.file['loaders']=['fabric'];(self.b/'versions/renamed/renamed.json').unlink()
        self.assertEqual(locate(self.cfg,self.file)['version'],'fabric')
    def test_either_mismatch_falls_back_to_root_without_mods(self):
        for games,loaders in [(['1.21.1'],['fabric']),(['1.20.1'],['forge']),([],[])]:
            result=locate(self.cfg,dict(games=games,loaders=loaders));self.assertTrue(result['fallback']);self.assertEqual(Path(result['destination']),self.b)
    def test_neoforge_is_not_forge_and_shared_directories_are_honored(self):
        write_json(self.b/'versions/neoforge/neoforge.json',dict(id='neoforge',inheritsFrom='1.20.1',libraries=[{'name':'net.neoforged:neoforge:20.1.1'}]))
        self.assertEqual(installed_loaders(self.b,'neoforge'),{'neoforge'})
        self.cfg.data['isolated']=False
        self.assertEqual(Path(locate(self.cfg,self.file)['destination']),self.b/'mods')


    def test_existing_external_version_mods_folder_is_preserved(self):
        (self.b/'versions/renamed/mods').mkdir()
        self.assertEqual(Path(locate(self.cfg,self.file)['destination']),self.b/'versions/renamed/mods')
    def test_explicit_incompatible_version_does_not_pick_an_unselected_instance(self):
        write_json(self.b/'versions/other/other.json',dict(id='other',inheritsFrom='1.20.1',libraries=[{'name':'net.fabricmc:fabric-loader:0.16.14'}]))
        write_json(self.b/'versions/renamed/renamed.json',dict(id='renamed',inheritsFrom='1.20.1',libraries=[{'name':'net.minecraftforge:forge:47.4.0'}]))
        self.assertEqual(locate(self.cfg,self.file)['version'],'fabric')

class ResourceFileTests(unittest.TestCase):
    def test_modrinth_returns_exact_ids_and_filters_current_game_and_loader(self):
        project=dict(game_versions=['1.20.1','1.21.1'],loaders=['fabric','forge'])
        files=[dict(id='exact-file',name='Release',version_type='release',game_versions=['1.20.1'],loaders=['fabric'],files=[dict(filename='example.jar',url='https://example.com/file',size=100)],date_published='2026-01-01')]
        with patch('lantern.resources.get',side_effect=[project,files]) as get:
            value=details(dict(project='project',platform='modrinth',game='1.20.1',loader='fabric'))
        self.assertEqual(value['files'][0]['id'],'exact-file');self.assertEqual(value['files'][0]['games'],['1.20.1']);self.assertIn('1.21.1',value['games'])
        self.assertIn('fabric',get.call_args_list[1].args[1]['loaders'])
    def test_curseforge_pagination_loader_tags_and_restricted_files(self):
        project=dict(latestFilesIndexes=[dict(gameVersion='1.21.1',modLoader=6)])
        files=dict(data=[dict(id=42,displayName='File',fileName='file.jar',gameVersions=['1.20.1','Fabric','Java 17'],releaseType=2,downloadUrl=None)],pagination=dict(totalCount=55))
        with patch('lantern.resources.get',side_effect=[{'data':project},files]) as get:
            value=details(dict(project='123',platform='curseforge',game='1.20.1',loader='fabric'))
        self.assertEqual(value['next_offset'],1);self.assertEqual(value['files'][0]['loaders'],['fabric']);self.assertEqual(value['files'][0]['games'],['1.20.1']);self.assertFalse(value['files'][0]['available']);self.assertEqual(value['files'][0]['phase'],'beta')
        self.assertEqual(get.call_args_list[1].args[1]['modLoaderType'],4)

    def test_exact_selected_file_and_dependencies_can_save_to_root(self):
        from lantern import resources
        from unittest.mock import Mock
        import hashlib
        payload=b'jar';sha=hashlib.sha1(payload).hexdigest()
        selected=dict(id='chosen-file',project_id='project',game_versions=['1.20.1'],loaders=['fabric'],dependencies=[dict(dependency_type='required',project_id='dependency',version_id='dependency-file')],files=[dict(filename='chosen.jar',url='https://example.com/chosen.jar',hashes={'sha1':sha},primary=True)])
        dependency=dict(id='dependency-file',project_id='dependency',game_versions=['1.20.1'],loaders=['fabric'],dependencies=[],files=[dict(filename='dependency.jar',url='https://example.com/dep.jar',hashes={'sha1':sha},primary=True)])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def save(url,target,hashes,progress):target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(payload)
            network=Mock();network.file.side_effect=save
            with patch('lantern.resources.get',side_effect=[selected,dependency]) as get:
                result=resources.install(dict(project='project',resource_version='chosen-file',platform='modrinth',kind='mod',game='1.20.1',loader='fabric',game_dir=str(root),destination=str(root)),network,lambda *_:None)
            self.assertTrue((root/'chosen.jar').is_file());self.assertTrue((root/'dependency.jar').is_file());self.assertFalse((root/'mods').exists());self.assertEqual(len(result['files']),2)
            self.assertTrue(get.call_args_list[0].args[0].endswith('/version/chosen-file'))

    def test_modrinth_paginates_latest_files_before_older_releases(self):
        from datetime import datetime,timedelta
        data=[dict(id=str(i),game_versions=['1.20.1'],loaders=['fabric'],date_published=(datetime(2026,1,1)+timedelta(days=i)).isoformat()+'Z',files=[dict(filename=str(i)+'.jar',url='https://example.com/'+str(i))]) for i in range(55)]
        project=dict(game_versions=['1.20.1'],loaders=['fabric'])
        with patch('lantern.resources.get',side_effect=[project,data,project,data]):
            first=details(dict(project='project',platform='modrinth',offset=0))
            second=details(dict(project='project',platform='modrinth',offset=50))
        self.assertEqual(first['files'][0]['id'],'54');self.assertEqual(first['next_offset'],50)
        self.assertEqual(second['files'][0]['id'],'4');self.assertIsNone(second['next_offset'])
        self.assertEqual(len({file['id'] for file in first['files']+second['files']}),55)
