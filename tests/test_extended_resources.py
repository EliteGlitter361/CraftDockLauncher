import tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from lantern import resources,legacy
from lantern.core import write_json,read_json

class ExtendedResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent);self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_modrinth_dependencies_and_lock(self):
        def get(url,params=None,key=''):
            project=url.split('/project/')[1].split('/')[0]
            return [dict(id=project+'-v',game_versions=['1.20.1'],loaders=['fabric'],dependencies=([dict(dependency_type='required',project_id='dep')] if project=='main' else []),files=[dict(filename=project+'.jar',url='https://cdn.modrinth.com/'+project,hashes={'sha1':'hash'},primary=True)])]
        net=MagicMock()
        with patch.object(resources,'get',side_effect=get):r=resources.install(dict(project='main',platform='modrinth',kind='mod',game='1.20.1',loader='fabric',game_dir=str(self.root)),net,lambda *_:None)
        self.assertEqual(net.file.call_count,2);self.assertTrue(r['files'][0].endswith('dep.jar'))
        self.assertEqual(len(read_json(self.root/'.voyager-resources.json')),2)
    def test_curseforge_dependency_md5(self):
        def get(url,params=None,key=''):
            project=url.split('/mods/')[1].split('/')[0]
            return {'data':[dict(id=int(project),fileName=project+'.jar',downloadUrl='https://edge.forgecdn.net/'+project,gameVersions=['1.20.1','Fabric'],hashes=[dict(algo=2,value='md5')],dependencies=([dict(relationType=3,modId=2)] if project=='1' else []))]}
        net=MagicMock()
        with patch.object(resources,'get',side_effect=get):resources.install(dict(project='1',platform='curseforge',kind='mod',game='1.20.1',loader='fabric',game_dir=str(self.root)),net,lambda *_:None)
        self.assertEqual(net.file.call_count,2);self.assertEqual(net.file.call_args_list[0].args[2],{'md5':'md5'})
    def test_curseforge_download_restriction(self):
        file=dict(id=1,fileName='restricted.jar',downloadUrl=None,gameVersions=['1.20.1'],dependencies=[])
        with patch.object(resources,'get',return_value={'data':[file]}):
            with self.assertRaisesRegex(ValueError,'限制第三方下载'):resources.install(dict(project='1',platform='curseforge',kind='mod',game='1.20.1',loader='fabric',game_dir=str(self.root)),MagicMock(),lambda *_:None)
    def test_liteloader_metadata(self):
        write_json(self.root/'versions/1.12.2/1.12.2.json',{'id':'1.12.2','minecraftArguments':'--username ${auth_player_name}'})
        net=MagicMock();net.options={}
        def file(url,target,hashes,**kwargs):target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b'JAR')
        net.file.side_effect=file
        item=dict(mcversion='1.12.2',version='1.12.2-SNAPSHOT',type='SNAPSHOT',hash='md5',build=dict(md5='md5',tweakClass='LiteLoaderTweaker',lastSuccessfulBuild=4,libraries=[]))
        with patch.object(legacy.mc.install,'install_minecraft_version'):r=legacy.install_liteloader(dict(root=str(self.root),item=item),net,{},lambda *_:None)
        self.assertIn('liteloader/download?',net.file.call_args.args[0])
        info=read_json(self.root/'versions'/r['version']/(r['version']+'.json'))
        self.assertEqual(info['inheritsFrom'],'1.12.2');self.assertIn('--tweakClass LiteLoaderTweaker',info['minecraftArguments'])
        self.assertIn('sha1',info['libraries'][-1]['downloads']['artifact'])
