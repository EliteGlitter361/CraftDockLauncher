import unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from lantern.customization import validate_home,fetch_update
from lantern.auth import nide_agent

class CompletionTests(unittest.TestCase):
    def test_homepage_rejects_executable_and_credential_links(self):
        for url in ['javascript:alert(1)','file:///C:/secret','https://user:password@example.test']:
            with self.assertRaises(ValueError):validate_home({'links':[{'text':'test','url':url}]})
        self.assertEqual(validate_home({'title':'Example','links':[{'text':'Website','url':'https://example.test'}]})['title'],'Example')
    def test_update_requires_sha256_and_https(self):
        response=MagicMock();response.json.return_value={'version':'1.0.0','url':'https://example.test/app.zip','sha256':'0'*64}
        with patch('lantern.customization.requests.get',return_value=response):self.assertTrue(fetch_update('https://example.test/update.json')['available'])
        response.json.return_value['sha256']='bad'
        with patch('lantern.customization.requests.get',return_value=response):
            with self.assertRaises(ValueError):fetch_update('https://example.test/update.json')
    def test_nide_agent_uses_published_hash(self):
        net=MagicMock();response=MagicMock();response.json.return_value={'jarHash':'a'*32}
        with patch('lantern.auth.requests.get',return_value=response):args=nide_agent(net,Path.cwd(),'0'*32,lambda *_:None)
        self.assertEqual(net.file.call_args.args[2],{'md5':'a'*32})
        self.assertIn('0'*32,args[0])
    def test_nide_server_id_validated(self):
        with self.assertRaises(ValueError):nide_agent(MagicMock(),'.','../bad',lambda *_:None)
