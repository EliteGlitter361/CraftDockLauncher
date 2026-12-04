import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('launcher_entry', Path(__file__).resolve().parents[1] / 'main.py')
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


class SourceEntryTests(unittest.TestCase):
    def test_missing_environment_allows_direct_idle_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(entry, '__file__', str(Path(tmp) / 'main.py')), contextlib.redirect_stderr(io.StringIO()) as out:
                self.assertIsNone(entry.ensure_source_environment())
                self.assertEqual(out.getvalue(), '')

    def test_correct_environment_does_not_relaunch(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '.venv-py313/Scripts/python.exe'
            target.parent.mkdir(parents=True)
            target.touch()
            with patch.object(entry, '__file__', str(Path(tmp) / 'main.py')), patch.object(entry.sys, 'executable', str(target)), patch('subprocess.run') as run:
                entry.ensure_source_environment()
                run.assert_not_called()

    def test_idle_redirect_uses_pipes_and_removes_global_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '.venv-py313/Scripts/python.exe'
            target.parent.mkdir(parents=True)
            target.touch()
            result = subprocess.CompletedProcess([], 0, stdout='GUI closed\n')
            with patch.object(entry, '__file__', str(Path(tmp) / 'main.py')), patch('subprocess.run', return_value=result) as run, patch.dict('os.environ', {'PYTHONPATH':'global-broken-packages','PYTHONHOME':'global-python'}), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    entry.ensure_source_environment()
                self.assertEqual(error.exception.code, 0)
                args, kwargs = run.call_args
                self.assertEqual(args[0][:3], [str(target.resolve()), '-E', '-s'])
                self.assertNotIn('PYTHONPATH', kwargs['env'])
                self.assertNotIn('PYTHONHOME', kwargs['env'])
                self.assertEqual(kwargs['stdout'], subprocess.PIPE)
                self.assertEqual(kwargs['stderr'], subprocess.STDOUT)
