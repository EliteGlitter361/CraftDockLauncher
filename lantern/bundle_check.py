"""Opt-in frozen application smoke test; uses a temporary, isolated profile."""
import ctypes,json,os,sys,tempfile,wave
from pathlib import Path


def memory():
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('faults',wintypes.DWORD),('peak_ws',ctypes.c_size_t),('ws',ctypes.c_size_t),('peak_paged',ctypes.c_size_t),('paged',ctypes.c_size_t),('peak_nonpaged',ctypes.c_size_t),('nonpaged',ctypes.c_size_t),('pagefile',ctypes.c_size_t),('peak_pagefile',ctypes.c_size_t),('private',ctypes.c_size_t)]
    value=Counters();value.cb=ctypes.sizeof(value);kernel=ctypes.WinDLL('kernel32');kernel.GetCurrentProcess.restype=ctypes.c_void_p
    api=ctypes.WinDLL('psapi');api.GetProcessMemoryInfo.argtypes=[ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD]
    if not api.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(value),value.cb):raise ctypes.WinError()
    return dict(working_set_bytes=value.ws,private_commit_bytes=value.private,peak_working_set_bytes=value.peak_ws)


def main():
    report=Path(sys.argv[sys.argv.index('--bundle-smoke-test')+1]).resolve();report.parent.mkdir(parents=True,exist_ok=True)
    from PySide6.QtCore import QTimer,QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImageReader
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest
    from .fluent import FluentLauncher
    from .core import Settings
    app=QApplication([]);temporary=tempfile.TemporaryDirectory(dir=report.parent);window=FluentLauncher(Settings(temporary.name));window.version_catalog.auto_fetch=False;window.show()
    output=dict(frozen=bool(getattr(sys,'frozen',False)),python=sys.version.split()[0],checks={});manager=QNetworkAccessManager();reply=None
    def request():
        nonlocal reply
        reply=manager.get(QNetworkRequest(QUrl('https://bmclapi2.bangbang93.com/neoforge/meta/api/maven/details/releases/net/neoforged/neoforge')))
        def finished():
            output['checks']['qt_https_status']=reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            output['checks']['qt_https_error']=reply.errorString() if reply.error().value else ''
        reply.finished.connect(finished)
    QTimer.singleShot(0,request)
    def initial():
        output['idle']=memory();output['checks']['webp']='webp' in [bytes(f).decode() for f in QImageReader.supportedImageFormats()];output['checks']['svg']=QSvgRenderer(b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"><rect width="8" height="8" fill="red"/></svg>').isValid();walk(0)
    def walk(index):
        if index<19:window.navigate(index);QTimer.singleShot(380,lambda:walk(index+1));return
        window.navigate(0);QTimer.singleShot(800,finish)
    def finish():
        output['after_visiting_pages']=memory();window.grab().save(str(report.with_suffix('.png')))
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
        audio=QAudioOutput();player=QMediaPlayer();player.setAudioOutput(audio)
        wav=Path(temporary.name)/'silence.wav'
        with wave.open(str(wav),'wb') as stream:stream.setparams((1,2,8000,0,'NONE','not compressed'));stream.writeframes(b'\0\0'*8000)
        player.setSource(QUrl.fromLocalFile(str(wav)))
        def complete():
            output['checks']['audio_error']=player.errorString();output['checks']['audio_loaded']=player.mediaStatus()==QMediaPlayer.LoadedMedia;output['checks']['science_modules']=[name for name in ['numpy','scipy','PIL'] if name in sys.modules]
            report.write_text(json.dumps(output,indent=2),encoding='utf-8');player.setSource(QUrl());player.deleteLater();window.close();QTimer.singleShot(200,app.quit)
        QTimer.singleShot(600,complete)
    QTimer.singleShot(1600,initial);app.exec();temporary.cleanup()
