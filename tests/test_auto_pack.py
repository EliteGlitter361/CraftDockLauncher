import unittest,tempfile,hashlib
from pathlib import Path
from unittest.mock import Mock
from lantern.pack_files import resolve_missing

class AutoPackTests(unittest.TestCase):
 def run_case(self,provider,body=b'exact',encyclopedia=None):
  with tempfile.TemporaryDirectory() as tmp:
   expected=b'exact';hashes={'sha1':hashlib.sha1(expected).hexdigest(),'md5':hashlib.md5(expected).hexdigest()}
   meta={'id':2,'fileName':'demo-1.0.jar'};target=Path(tmp)/'demo.jar';entry=dict(meta=meta,hashes=hashes,target=target,local=None)
   missing=[dict(project=1,file_id=2,name=meta['fileName'],hashes=hashes)]
   net=Mock()
   net.file.side_effect=lambda url,path,*a,**kw:Path(path).write_bytes(body)
   result=resolve_missing([entry],missing,provider,net,encyclopedia=encyclopedia)
   return result,entry,net
 def file(self):return dict(files=[dict(url='https://cdn.modrinth.com/demo.jar',hashes={'sha1':hashlib.sha1(b'exact').hexdigest()})])
 def test_hash_lookup_downloads_exact_file(self):
  get=Mock(return_value=self.file());result,entry,net=self.run_case(get)
  self.assertEqual(result,[]);self.assertTrue(entry['local']);self.assertEqual(get.call_count,1);net.file.assert_called_once()
 def test_wrong_bytes_never_complete(self):
  result,entry,net=self.run_case(Mock(return_value=self.file()),b'wrong')
  self.assertEqual(len(result),1);self.assertIsNone(entry['local'])
 def test_cf_authorized_download_endpoint(self):
  def get(url,**kw):
   if url.endswith('/download-url'):return {'data':'https://edge.forgecdn.net/demo.jar'}
   raise ValueError('not found')
  result,entry,net=self.run_case(get);self.assertEqual(result,[])
 def test_encyclopedia_links_to_exact_modrinth_version(self):
  def get(url,**kw):
   if url.endswith('/search'):return {'hits':[]}
   if url.endswith('/project/demo/version'):return [self.file()]
   raise ValueError('missing')
  encyclopedia=Mock();encyclopedia.lookup.return_value=[{'links':['https://modrinth.com/mod/demo']}]
  result,entry,net=self.run_case(get,encyclopedia=encyclopedia);self.assertEqual(result,[])
 def test_similar_filename_wrong_hash_rejected(self):
  def get(url,**kw):
   if url.endswith('/search'):return {'hits':[{'project_id':'demo'}]}
   if url.endswith('/version'):return [{'files':[{'filename':'demo-1.0.jar','hashes':{'sha1':'different'},'url':'https://example.com/wrong'}]}]
   raise ValueError('missing')
  result,entry,net=self.run_case(get);self.assertEqual(len(result),1);net.file.assert_not_called()
 def test_insecure_candidate_not_downloaded(self):
  data=self.file();data['files'][0]['url']='http://example.com/file'
  result,entry,net=self.run_case(Mock(return_value=data));net.file.assert_not_called();self.assertEqual(len(result),1)

 def test_failed_modrinth_candidate_tries_curseforge_next(self):
  data=self.file();data['files'][0]['url']='https://example.com/blocked'
  def get(url,**kw):
   if url.endswith('/download-url'):return {'data':'https://edge.forgecdn.net/good'}
   return data
  with tempfile.TemporaryDirectory() as tmp:
   hashes={'sha1':hashlib.sha1(b'exact').hexdigest()};target=Path(tmp)/'a.jar'
   entry=dict(meta={'id':2,'fileName':'a.jar'},hashes=hashes,target=target,local=None)
   def download(url,path,*a,**kw):
    if 'blocked' in url:raise OSError('unavailable')
    Path(path).write_bytes(b'exact')
   net=Mock();net.file.side_effect=download
   self.assertEqual(resolve_missing([entry],[dict(project=1,file_id=2,name='a.jar')],get,net),[])
   self.assertEqual(net.file.call_count,2)

 def test_import_pack_completes_and_records_cross_provider_url(self):
  import zipfile,json
  from unittest.mock import patch
  from lantern import packs
  from lantern.core import read_json
  digest=hashlib.sha1(b'exact').hexdigest()
  def get(url,**kwargs):
   if '/version_file/' in url:return self.file()
   if '/files/' in url:return {'data':{'id':2,'modId':1,'fileName':'demo.jar','downloadUrl':None,'hashes':[{'algo':1,'value':digest}]}}
   return {'data':{'name':'Demo','links':{}}}
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);archive=root/'pack.zip';game=root/'game'
   with zipfile.ZipFile(archive,'w') as z:
    z.writestr('manifest.json',json.dumps({'minecraft':{'version':'1.20.1'},'files':[{'projectID':1,'fileID':2}]}))
   net=Mock()
   def download(url,target,*args,**kwargs):
    Path(target).parent.mkdir(parents=True,exist_ok=True);Path(target).write_bytes(b'exact')
   net.file.side_effect=download
   with patch.object(packs,'get',side_effect=get),patch.object(packs,'install_dependencies',return_value='1.20.1'):
    result=packs.import_pack({'path':str(archive),'root':str(root),'game_dir':str(game)},net,lambda *_:None,{})
   self.assertEqual(result['version'],'1.20.1');self.assertEqual((game/'mods/demo.jar').read_bytes(),b'exact')
   self.assertEqual(read_json(game/'.voyager-resources.json')[0]['url'],'https://cdn.modrinth.com/demo.jar')
 def test_parallel_lookup_is_bounded_and_preserves_missing_order(self):
  import threading,time
  active=0;peak=0;lock=threading.Lock()
  def get(url,**kwargs):
   nonlocal active,peak
   with lock:active+=1;peak=max(peak,active)
   time.sleep(.005)
   with lock:active-=1
   raise ValueError('offline')
  with tempfile.TemporaryDirectory() as tmp:
   plan=[];missing=[]
   for i in range(8):
    plan.append(dict(meta={'id':i,'fileName':str(i)+'.jar'},target=Path(tmp)/str(i),hashes={'sha1':'a'*40},local=None))
    missing.append(dict(project=1,file_id=i,name=str(i)+'.jar'))
   result=resolve_missing(plan,missing,get,Mock())
   self.assertEqual(result,missing);self.assertGreater(peak,1);self.assertLessEqual(peak,4)
