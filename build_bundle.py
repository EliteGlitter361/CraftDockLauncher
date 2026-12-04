"""Reproducible lean PyInstaller build; keep audio, SVG and network support."""
import argparse,json,shutil,subprocess,sys
from pathlib import Path

EXCLUDES=['numpy','scipy','PIL','colorthief','matplotlib','pandas','IPython','jupyter','tkinter','PyQt5','PyQt6','PySide2','pytest','unittest','PySide6.Qt3DAnimation','PySide6.Qt3DCore','PySide6.Qt3DExtras','PySide6.Qt3DInput','PySide6.Qt3DLogic','PySide6.Qt3DRender','PySide6.QtCharts','PySide6.QtGraphs','PySide6.QtDataVisualization','PySide6.QtDesigner','PySide6.QtHelp','PySide6.QtLocation','PySide6.QtPositioning','PySide6.QtPdf','PySide6.QtPdfWidgets','PySide6.QtQml','PySide6.QtQuick','PySide6.QtQuickWidgets','PySide6.QtQuickControls2','PySide6.QtSql','PySide6.QtTest','PySide6.QtWebChannel','PySide6.QtWebEngineCore','PySide6.QtWebEngineQuick','PySide6.QtWebEngineWidgets','PySide6.QtWebSockets']


def arguments(root,onefile=False):
    data=root/'lantern/data';args=['--noconfirm','--windowed','--onefile' if onefile else '--onedir','--name','CraftDock','--optimize','1','--noupx','--icon',str(data/'app.ico'),'--distpath',str(root/'dist'),'--workpath',str(root/'.build'),'--specpath',str(root/'.build'),'--copy-metadata','minecraft-launcher-lib','--copy-metadata','PySide6-Fluent-Widgets','--collect-data','qfluentwidgets','--collect-data','qframelesswindow','--collect-data','minecraft_launcher_lib','--add-data',str(data)+';lantern/data']
    for module in EXCLUDES:args+=['--exclude-module',module]
    return [*args,str(root/'main.py')]


def main():
    parser=argparse.ArgumentParser();parser.parse_args();onefile=False;root=Path(__file__).resolve().parent
    if sys.version_info[:2]!=(3,13):raise SystemExit('Build with CPython 3.13 x64.')
    subprocess.run([sys.executable,'-m','PyInstaller',*arguments(root,onefile)],cwd=root,check=True)
    target=root/'dist/CraftDock';exe=root/'dist/CraftDock.exe' if onefile else target/'CraftDock.exe'
    if not onefile:
        subprocess.run([sys.executable,str(root/'fix_bundle.py'),str(target)],check=True)
        for name in ['LICENSE','LICENSE-MIT-ORIGINAL','THIRD_PARTY_NOTICES.md']:shutil.copy2(root/name,target/name)
        shutil.copytree(root/'third_party_licenses',target/'third_party_licenses',dirs_exist_ok=True)
        (target/'READ-ME.txt').write_text('Run CraftDock.exe. Keep the _internal folder beside it.\nUser settings: %APPDATA%/CraftDock\n',encoding='utf-8')
    size=sum(f.stat().st_size for f in target.rglob('*') if f.is_file()) if not onefile else exe.stat().st_size
    report=dict(python=sys.version.split()[0],mode='onefile' if onefile else 'onedir',exe=str(exe),exe_bytes=exe.stat().st_size,bundle_bytes=size)
    (root/'dist/build-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))

if __name__=='__main__':main()
