import unittest,requests
from unittest.mock import patch
from lantern.mcmod import parse_search,parse_entry,match_entry
from lantern.resources import search

ENTRY=dict(zh='机械动力',en='Create',url='https://www.mcmod.cn/class/2021.html',image='https://i.mcmod.cn/create.jpg',links=['https://modrinth.com/mod/create'])

class McmodSearchTests(unittest.TestCase):
    def test_exact_chinese_title_precedes_addon(self):
        text='<div class="result-item"><div class="head"><a href="https://www.mcmod.cn/class/2.html">机械动力：附属 (Create Addon)</a></div></div><div class="result-item"><div class="head"><a href="https://www.mcmod.cn/class/2021.html"><em>机械</em><em>动力</em> (Create)</a></div></div>'
        rows=parse_search(text,'机械动力');self.assertTrue(rows[0]['url'].endswith('/2021.html'))
    def test_entry_reads_title_cover_and_encoded_project_link(self):
        import base64
        encoded=base64.b64encode(b'https://modrinth.com/mod/create').decode()
        text=f'<div class="class-title"><h3>机械动力</h3><h4>Create</h4></div><div class="class-cover-image"><img src="//i.mcmod.cn/create.jpg"></div><ul class="common-link-icon-frame"><li><a href="//link.mcmod.cn/target/{encoded}">Modrinth</a></li></ul>'
        entry=parse_entry(text,ENTRY['url']);self.assertEqual(entry,ENTRY)
    def test_does_not_assign_ambiguous_or_unrelated_cover(self):
        self.assertIsNone(match_entry({'platform':'modrinth','slug':'unrelated','title':'Another'},[ENTRY]))
        self.assertIsNone(match_entry({'platform':'modrinth','slug':'fork','title':'Create'},[ENTRY,{**ENTRY,'url':'https://www.mcmod.cn/class/99.html'}]))
    def test_same_title_different_project_does_not_inherit_cover(self):
        self.assertIsNone(match_entry({'platform':'modrinth','slug':'unrelated-fork','title':'Create'},[ENTRY]))

    def test_chinese_query_preserves_install_filters_and_identity(self):
        hit=dict(title='Create',slug='create',project_id='abc',platform='modrinth')
        with patch('lantern.mcmod.McmodClient.lookup',return_value=[ENTRY]),patch('lantern.resources.search_provider',return_value={'hits':[hit],'total_hits':1}) as provider:
            result=search(dict(kind='mod',_mcmod=True,query='机械动力',game='1.20.1',loader='forge',offset=0,platform='all'))
        passed=provider.call_args.args[0];self.assertEqual(passed['query'],'Create');self.assertEqual(passed['offset'],0);self.assertEqual(passed['game'],'1.20.1');self.assertEqual(passed['loader'],'forge')
        self.assertEqual(hit['project_id'],'abc');self.assertEqual(hit['zh_title'],'机械动力');self.assertIn(ENTRY['image'],hit['icon_urls'])
    def test_unavailable_mcmod_does_not_break_provider_search(self):
        with patch('lantern.mcmod.McmodClient.lookup',side_effect=requests.ConnectionError()),patch('lantern.resources.search_provider',return_value={'hits':[],'total_hits':0}):
            result=search(dict(kind='mod',_mcmod=True,query='未知模组',platform='all'))
        self.assertTrue(any('暂不可用' in warning for warning in result['warnings']))
    def test_related_chinese_entries_are_merged_automatically(self):
        entry={**ENTRY,'zh':'候选一','en':'Candidate One'}
        def provider(p):
            name=p['query'];return {'hits':[dict(title=name,project_id=name,slug=name.lower().replace(' ','-'),platform='modrinth')],'total_hits':1}
        with patch('lantern.mcmod.McmodClient.lookup',return_value=[entry,{**entry,'zh':'候选二','en':'Candidate Two'}]),patch('lantern.resources.search_provider',side_effect=provider) as provider_mock:
            result=search(dict(kind='mod',_mcmod=True,query='候选',platform='all'))
        self.assertEqual({h['title'] for h in result['hits']},{'Candidate One','Candidate Two'})
        self.assertEqual({call.args[0]['query'] for call in provider_mock.call_args_list},{'Candidate One','Candidate Two'})
        self.assertNotIn('mcmod_entries',result)

    def test_related_paging_is_stable_and_deduplicates_projects(self):
        entries=[{**ENTRY,'zh':str(i),'en':'Alias'+str(i)} for i in range(3)]
        streams={name:[dict(title=str(i),project_id=str(i),slug='item-'+str(i),platform='modrinth') for i in range(start,start+65)] for name,start in [('Alias0',0),('Alias1',5),('Alias2',10)]}
        def provider(p):
            rows=streams[p['query']];offset=p.get('offset',0);return {'hits':rows[offset:offset+30],'total_hits':len(rows)}
        events=[];ids=[]
        with patch('lantern.mcmod.McmodClient.lookup',return_value=entries),patch('lantern.resources.search_provider',side_effect=provider):
            for page in range(3):
                result=search(dict(kind='mod',_mcmod=True,query='关联',platform='all',offset=page*30),lambda event,value:events.append((event,value)))
                ids.extend(h['project_id'] for h in result['hits'])
                self.assertEqual(result['has_more'],page<2)
        self.assertEqual(len(ids),75);self.assertEqual(len(set(ids)),75)
        self.assertEqual(events[-1],('progress',5))

    def test_progress_reports_completed_operations(self):
        events=[]
        with patch('lantern.mcmod.McmodClient.lookup',return_value=[ENTRY]),patch('lantern.resources.search_provider',return_value={'hits':[],'total_hits':0}):
            search(dict(kind='mod',_mcmod=True,query='机械动力',platform='all'),lambda event,value:events.append((event,value)))
        self.assertIn(('maximum',3),events);self.assertEqual(events[-1],('progress',3))

    def test_related_download_sort_merges_provider_streams(self):
        entries=[{**ENTRY,'en':'One'},{**ENTRY,'en':'Two'}]
        def provider(p):
            values=[100,20] if p['query']=='One' else [80,40]
            return {'hits':[dict(title=str(n),project_id=str(n),platform='modrinth',downloads=n) for n in values],'total_hits':2}
        with patch('lantern.mcmod.McmodClient.lookup',return_value=entries),patch('lantern.resources.search_provider',side_effect=provider):
            result=search(dict(kind='mod',_mcmod=True,query='关联',platform='all',sort='downloads'))
        self.assertEqual([h['downloads'] for h in result['hits']],[100,80,40,20])
