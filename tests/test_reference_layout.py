import unittest
import tempfile
from unittest.mock import patch
from lantern.resources import search_all
from lantern.reference_pages import version_group


class ReferenceLayoutTests(unittest.TestCase):
    def provider(self,p):
        platform=p['platform'];count=5 if platform=='modrinth' else 70
        return {'hits':[{'project_id':platform+'-'+str(i),'platform':platform,'downloads':count-i} for i in range(p['offset'],min(count,p['offset']+p['_limit']))],'total_hits':count}

    def test_combined_paging_does_not_skip_when_one_source_is_short(self):
        with patch('lantern.resources.search',side_effect=self.provider):
            pages=[search_all({'kind':'mod','query':'','offset':offset}) for offset in [0,30,60]]
        ids=[hit['project_id'] for page in pages for hit in page['hits']]
        self.assertEqual(len(ids),75);self.assertEqual(len(set(ids)),75)
        self.assertEqual([len(page['hits']) for page in pages],[30,30,15])
        self.assertTrue(all(page['total_hits']==75 for page in pages))

    def test_source_failure_is_explicit_and_uses_available_count(self):
        def provider(p):
            if p['platform']=='curseforge':raise RuntimeError('secret response content')
            return self.provider(p)
        with patch('lantern.resources.search',side_effect=provider):result=search_all({'kind':'mod','query':'','offset':0})
        self.assertEqual(result['total_hits'],5)
        self.assertEqual(result['warnings'],['curseforge: RuntimeError'])
        self.assertNotIn('secret',str(result))

    def test_download_sort_combines_actual_download_counts(self):
        with patch('lantern.resources.search',side_effect=self.provider):result=search_all({'kind':'mod','query':'','offset':0,'sort':'downloads'})
        counts=[hit['downloads'] for hit in result['hits']]
        self.assertEqual(counts,sorted(counts,reverse=True))
        self.assertEqual(counts[0],70)

    def test_combined_search_reuses_prefix_cache_for_next_page(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('lantern.resources.search',side_effect=self.provider) as fetch:
                search_all({'kind':'mod','query':'cache','offset':0,'_search_cache':directory})
                first=fetch.call_count
                result=search_all({'kind':'mod','query':'cache','offset':30,'_search_cache':directory})
                self.assertEqual(fetch.call_count-first,1)
                self.assertEqual(len(result['hits']),30)

    def test_version_groups_use_metadata_and_known_special_ids(self):
        for entry,expected in [({'id':'1.20.1','type':'release'},'release'),({'id':'test-snapshot','type':'snapshot'},'snapshot'),({'id':'a1.2.0','type':'old_alpha'},'old'),({'id':'24w14potato','type':'snapshot'},'april')]:self.assertEqual(version_group(entry),expected)
