import sys


def ensure_source_environment():
    """IDLE uses its own interpreter; redirect before importing any Qt/NumPy code."""
    import os
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent
    environment_python = root / '.venv-py313' / 'Scripts' / 'python.exe'
    if not environment_python.is_file():
        # Direct IDLE/global runs are supported by the Qt-only backend.
        return
    if Path(sys.executable).resolve() == environment_python.resolve():
        return
    print('当前解释器：' + sys.executable, flush=True)
    print('正在使用项目环境启动：' + str(environment_python), flush=True)
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None)
    environment.pop('PYTHONHOME', None)
    environment['PYTHONNOUSERSITE'] = '1'
    environment['PYTHONIOENCODING'] = 'utf-8'
    # IDLE streams have no OS file descriptors. Capture instead of inheriting them.
    result = subprocess.run(
        [str(environment_python), '-E', '-s', str(root / 'main.py'), *sys.argv[1:]],
        cwd=str(root), env=environment, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
        creationflags=0x08000000 if os.name == 'nt' else 0)
    if result.stdout:
        print(result.stdout, end='')
    raise SystemExit(result.returncode)

def attach_worker_streams():
    # PyInstaller --windowed sets sys.std* to None. QProcess still supplies pipes.
    if sys.stdin is not None and sys.stdout is not None:
        return
    import ctypes
    import io
    import msvcrt
    import os
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetStdHandle.argtypes = [ctypes.c_ulong]
    kernel.GetStdHandle.restype = ctypes.c_void_p
    for name, number, mode in [('stdin', -10, 'r'), ('stdout', -11, 'w'), ('stderr', -12, 'w')]:
        handle = kernel.GetStdHandle(number & 0xffffffff)
        if not handle or handle == ctypes.c_void_p(-1).value:
            raise OSError('Worker pipe not available: ' + name)
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY if mode == 'r' else os.O_WRONLY)
        setattr(sys, name, io.open(fd, mode, encoding='utf-8', errors='replace', buffering=1))

if __name__ == '__main__':
    if getattr(sys,'frozen',False):
        import os
        from pathlib import Path
        ca=Path(sys._MEIPASS)/'certifi/cacert.pem'
        if ca.is_file():
            os.environ.setdefault('REQUESTS_CA_BUNDLE',str(ca))
            os.environ.setdefault('SSL_CERT_FILE',str(ca))
    if '--bundle-smoke-test' in sys.argv:
        from lantern.bundle_check import main
    elif '--worker' in sys.argv:
        attach_worker_streams()
        from lantern.worker import main
    else:
        if not getattr(sys, 'frozen', False):
            ensure_source_environment()
        from lantern.fluent import main
    main()
