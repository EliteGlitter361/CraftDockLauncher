"""Resolve missing covers off the UI thread, with two concurrent lookups."""
from collections import deque
from PySide6.QtCore import QObject,Signal,Slot
from threading import Thread
from .mcmod import McmodClient,match_entry

class LookupSignals(QObject):
    done=Signal(object,object,int)

class Lookup:
    def __init__(self,hit,revision,cache,proxy):
        self.hit=hit;self.revision=revision;self.cache=cache;self.proxy=proxy;self.signals=LookupSignals()
    def run(self):
        entry=None
        try:entry=match_entry(self.hit,McmodClient(self.cache,self.proxy).lookup(self.hit.get('title',''),2))
        except Exception:pass
        self.signals.done.emit(self.hit,entry,self.revision)

class CoverResolver(QObject):
    resolved=Signal(object,object,int)
    def __init__(self,cache,parent=None):
        super().__init__(parent);self.cache=cache;self.queue=deque();self.active=[];self.seen=set();self.revision=0;self.proxy=''
    def reset(self,revision,proxy=''):
        self.revision=revision;self.proxy=proxy;self.queue.clear();self.seen.clear()
    def request(self,hit,revision):
        key=(hit.get('platform'),hit.get('project_id'))
        if revision!=self.revision or key in self.seen:return
        self.seen.add(key);self.queue.append((dict(hit),revision));self._pump()
    def _pump(self):
        while self.queue and len(self.active)<2:
            hit,revision=self.queue.popleft();job=Lookup(hit,revision,self.cache,self.proxy)
            job.signals.done.connect(self._done);self.active.append(job);Thread(target=job.run,daemon=True,name='MCmod-cover').start()
    @Slot(object,object,int)
    def _done(self,hit,entry,revision):
        self.active=[job for job in self.active if not (job.hit==hit and job.revision==revision)]
        self.resolved.emit(hit,entry,revision);self._pump()
