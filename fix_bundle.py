"""Remove an unrelated version-suffixed ICU accidentally collected from host PATH.
Qt's Windows build uses the OS-provided unversioned ICU API. PyInstaller may
instead collect an ICU from another installed program with _78 symbol suffixes.
Only the incompatible bundle-local file is removed; system files are untouched.
"""
from pathlib import Path
import sys
import pefile
bundle = Path(sys.argv[1]).resolve()
internal = bundle / '_internal'
icu = internal / 'icuuc.dll'
if icu.is_file():
    pe = pefile.PE(str(icu))
    names = {x.name for x in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    pe.close()
    if b'ucnv_open' not in names:
        icu.unlink()
        # This data file belongs to the incompatible ICU 78, not the OS ICU.
        (internal / 'icudt78.dll').unlink(missing_ok=True)
        print('Removed incompatible bundled ICU; Qt will use Windows system ICU.')

# Some managed Python runtimes ship an additional public certificate distrust list.
# Preserve that runtime dependency when freezing ssl.py.
import ssl, shutil
extra_ca=Path(ssl.__file__).parent / "codex-rejected-cas.pem"
if extra_ca.is_file():
    shutil.copy2(extra_ca, Path(sys.argv[1]) / "_internal" / extra_ca.name)
    print("Preserved the Python runtime certificate distrust list.")


# This application uses QWidget rendering and the Windows IME. The virtual
# keyboard plugin pulls in QML/Quick; the PDF image plugin pulls in QtPdf.
# Neither feature is used by the launcher. Keep audio/SVG/network plugins.
optional=[
    'PySide6/opengl32sw.dll','PySide6/plugins/imageformats/qpdf.dll',
    'PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
    'PySide6/Qt6VirtualKeyboard.dll','PySide6/Qt6Quick.dll','PySide6/Qt6Qml.dll',
    'PySide6/Qt6QmlMeta.dll','PySide6/Qt6QmlModels.dll','PySide6/Qt6QmlWorkerScript.dll',
    'PySide6/Qt6Pdf.dll',
]
removed=0
for relative in optional:
    file=(internal/relative).resolve()
    if not file.is_relative_to(internal.resolve()):raise ValueError('Invalid bundle trim path')
    if file.is_file():removed+=file.stat().st_size;file.unlink()
print('Removed unused Qt optional files:',removed,'bytes')
