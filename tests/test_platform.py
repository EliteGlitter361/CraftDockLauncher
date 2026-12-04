import tempfile
import unittest
from pathlib import Path
from lantern.platform_features import automatic_memory, launch_memory
class MemoryTests(unittest.TestCase):
    def test_auto_memory_reserves_system_memory(self):
        self.assertLessEqual(automatic_memory(100,4096),4096-1536)
        self.assertEqual(automatic_memory(0,16384),2048)
        self.assertGreater(automatic_memory(100,16384),automatic_memory(0,16384))
    def test_auto_memory_rejects_critically_low_memory(self):
        with self.assertRaises(ValueError):automatic_memory(0,512)


    def test_pack_minimum_adjusts_launch_memory(self):
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp)
            config = game / 'config'
            config.mkdir()
            (config / 'memorysettings.json').write_text(
                '{ "minimumClient": {\n // Pack minimum\n "minimumClient": 6000\n } }', encoding='utf-8'
            )
            self.assertEqual(launch_memory(game, 4096, available=22000), 8192)
            self.assertEqual(launch_memory(game, 8192, available=22000), 8192)
            with self.assertRaisesRegex(ValueError, '6000 MB'):
                launch_memory(game, 4096, available=6000)
