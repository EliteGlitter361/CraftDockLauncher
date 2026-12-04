"""Optional platform features activated only by the user's launch settings."""
import os


def available_memory_mb():
    if os.name=='nt':
        import ctypes
        class Status(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),('total',ctypes.c_ulonglong),('available',ctypes.c_ulonglong),('page_total',ctypes.c_ulonglong),('page_available',ctypes.c_ulonglong),('virtual_total',ctypes.c_ulonglong),('virtual_available',ctypes.c_ulonglong),('extended',ctypes.c_ulonglong)]
        status=Status();status.length=ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):return status.available//(1024**2)
    try:return os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')//(1024**2)
    except (AttributeError,ValueError):return 4096


def automatic_memory(mod_count,available=None):
    available=available_memory_mb() if available is None else available
    if available<1024:raise ValueError('可用内存不足 1 GB，请先关闭其他程序')
    desired=2048+min(8192,mod_count*24)
    return max(512,int(min(desired,max(512,available-1536),available*.65))//256*256)


def launch_memory(game_dir, configured, automatic=False, *, available=None):
    """Honor pack memory thresholds and reserve memory for the rest of the system."""
    import re
    from pathlib import Path

    game = Path(game_dir)
    settings = game / 'config' / 'memorysettings.json'
    minimum = 0
    try:
        with settings.open(encoding='utf-8-sig') as stream:
            content = stream.read(65536)
        match = re.search(r'^\s*"minimumClient"\s*:\s*(\d+)\b', content, re.MULTILINE)
        if match:
            minimum = min(25000, int(match[1]))
    except (OSError, UnicodeError):
        pass
    if not automatic and configured >= minimum:
        return configured

    available = available_memory_mb() if available is None else available
    mod_count = sum(1 for _ in (game / 'mods').glob('*.jar'))
    allocation = automatic_memory(mod_count, available) if automatic else configured
    if allocation >= minimum:
        return allocation
    suggested = max(minimum, ((minimum + 256 + 2047) // 2048) * 2048)
    capacity = max(0, min(available - 1536, int(available * 0.65)))
    if capacity < minimum:
        raise ValueError(f'此整合包至少需要 {minimum} MB 游戏内存。请先关闭其他程序，再启动游戏。')
    return max(allocation, min(suggested, capacity))


def set_gpu_preference(java_path):
    if os.name!='nt':return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\DirectX\UserGpuPreferences') as key:
        winreg.SetValueEx(key,str(java_path),0,winreg.REG_SZ,'GpuPreference=2;')


def set_game_window(pid,title='',maximize=False):
    if os.name!='nt':return False
    import ctypes
    from ctypes import wintypes
    user=ctypes.WinDLL('user32',use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    user.SetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPCWSTR]
    user.ShowWindow.argtypes=[wintypes.HWND,ctypes.c_int]
    found=[]
    @callback_type
    def visit(hwnd,_):
        process=wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd,ctypes.byref(process))
        if process.value==pid and user.IsWindowVisible(hwnd):
            if title:user.SetWindowTextW(hwnd,title)
            if maximize:user.ShowWindow(hwnd,3)
            found.append(hwnd)
            return False
        return True
    user.EnumWindows(visit,0)
    return bool(found)


def memory_status():
    if os.name=='nt':
        import ctypes
        class Status(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),('total',ctypes.c_ulonglong),('available',ctypes.c_ulonglong),('page_total',ctypes.c_ulonglong),('page_available',ctypes.c_ulonglong),('virtual_total',ctypes.c_ulonglong),('virtual_available',ctypes.c_ulonglong),('extended',ctypes.c_ulonglong)]
        status=Status();status.length=ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):return status.total//1048576,status.available//1048576
    try:return os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')//1048576,os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')//1048576
    except (AttributeError,ValueError):return 0,0


def optimize_own_memory():
    import gc
    gc.collect()
    if os.name=='nt':
        import ctypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True);psapi=ctypes.WinDLL('psapi',use_last_error=True)
        kernel.GetCurrentProcess.restype=ctypes.c_void_p
        psapi.EmptyWorkingSet.argtypes=[ctypes.c_void_p]
        psapi.EmptyWorkingSet(kernel.GetCurrentProcess())
