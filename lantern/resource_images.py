"""Bounded, asynchronous project cover loading using Qt only."""
from collections import OrderedDict,deque
from pathlib import Path
import hashlib,time,os
from PySide6.QtCore import QObject,Signal,QUrl,QByteArray,QBuffer,QIODevice,QSize,Qt,QTimer
from PySide6.QtGui import QImageReader,QPixmap,QImage,QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkReply,QNetworkProxy


class ResourceImageCache(QObject):
    ready=Signal(str)
    unavailable=Signal(str)
    MAX_BYTES=8*1024*1024
    def __init__(self,directory=None,parent=None):
        super().__init__(parent)
        self.directory=Path(directory) if directory else None
        self.manager=QNetworkAccessManager(self)
        self.memory=OrderedDict();self.pending=deque();self.requested=set();self.active={};self.failed={};self.deadlines={}

    def retry_failed(self):
        self.requested.difference_update(self.failed);self.failed.clear()

    def set_proxy(self,url):
        parsed=QUrl(url)
        if url and parsed.host():
            self.manager.setProxy(QNetworkProxy(QNetworkProxy.HttpProxy,parsed.host(),parsed.port(8080)))
        else:self.manager.setProxy(QNetworkProxy(QNetworkProxy.DefaultProxy))

    def path_for(self,url):
        return self.directory/(hashlib.sha256(url.encode()).hexdigest()+'.png') if self.directory else None

    def pixmap(self,url):
        value=self.memory.get(url)
        if value is not None:self.memory.move_to_end(url)
        return value

    def _store(self,url,image):
        self.memory[url]=QPixmap.fromImage(image);self.memory.move_to_end(url)
        while len(self.memory)>96:
            old,_=self.memory.popitem(last=False);self.requested.discard(old)
        self.ready.emit(url)

    def fetch(self,url):
        if not isinstance(url,str) or not url:return False
        if url in self.requested:return True
        parsed=QUrl(url)
        if not parsed.isValid() or parsed.scheme() not in {'https','http'} or parsed.userInfo():return False
        if parsed.scheme()=='http' and parsed.host() not in {'127.0.0.1','localhost','::1'}:return False
        self.requested.add(url)
        path=self.path_for(url)
        try:
            if path and path.is_file() and path.stat().st_size<=self.MAX_BYTES and time.time()-path.stat().st_mtime<7*86400:
                image=self.decode(path.read_bytes())
                if image is not None:self._store(url,image);return
        except OSError:pass
        self.pending.append(url);self._pump()

    @staticmethod
    def decode(data):
        if len(data)>ResourceImageCache.MAX_BYTES:return None
        if b'<svg' in bytes(data[:4096]).lower():
            if b'<!DOCTYPE' in bytes(data).upper() or b'<!ENTITY' in bytes(data).upper():return None
            renderer=QSvgRenderer(QByteArray(data));renderer.setAspectRatioMode(Qt.KeepAspectRatio)
            if not renderer.isValid():return None
            image=QImage(128,128,QImage.Format_ARGB32_Premultiplied);image.fill(Qt.transparent)
            painter=QPainter(image);renderer.render(painter);painter.end();return image
        buffer=QBuffer();buffer.setData(QByteArray(data));buffer.open(QIODevice.ReadOnly)
        reader=QImageReader(buffer);reader.setDecideFormatFromContent(True)
        size=reader.size()
        if not size.isValid() or size.width()*size.height()>16_000_000:return None
        reader.setScaledSize(size.scaled(QSize(128,128),Qt.KeepAspectRatio))
        image=reader.read()
        return None if image.isNull() else image

    def _pump(self):
        while self.pending and len(self.active)<4:
            url=self.pending.popleft();request=QNetworkRequest(QUrl(url))
            request.setRawHeader(b'User-Agent',b'CraftDock/0.5.3 (project icons)')
            if QUrl(url).host().endswith('.mcmod.cn'):request.setRawHeader(b'Referer',b'https://www.mcmod.cn/')
            request.setTransferTimeout(12000)
            request.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.NoLessSafeRedirectPolicy)
            reply=self.manager.get(request);reply.setReadBufferSize(self.MAX_BYTES+1);self.active[reply]=(url,bytearray())
            deadline=QTimer(reply);deadline.setSingleShot(True);deadline.timeout.connect(reply.abort);deadline.start(15000);self.deadlines[reply]=deadline
            reply.readyRead.connect(lambda r=reply:self._read(r))
            reply.finished.connect(lambda r=reply:self._finished(r))

    def _read(self,reply):
        if reply not in self.active or not reply.isOpen() or not reply.isReadable() or reply.bytesAvailable()<=0:return
        data=self.active[reply][1];data.extend(bytes(reply.readAll()))
        if len(data)>self.MAX_BYTES and not reply.isFinished():reply.abort()

    def _finished(self,reply):
        if reply not in self.active:return
        deadline=self.deadlines.pop(reply,None)
        if deadline:deadline.stop()
        self._read(reply)
        entry=self.active.pop(reply,None)
        if entry is None:return
        url,data=entry
        image=self.decode(data) if reply.error()==QNetworkReply.NoError else None
        if image is not None:
            path=self.path_for(url)
            if path:
                try:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    temporary=path.with_suffix('.tmp');image.save(str(temporary),'PNG');os.replace(temporary,path)
                except OSError:pass
            self._store(url,image)
        else:
            self.failed[url]=reply.errorString() if reply.error()!=QNetworkReply.NoError else 'Invalid or oversized image'
            self.unavailable.emit(url)
        reply.deleteLater();self._pump()
