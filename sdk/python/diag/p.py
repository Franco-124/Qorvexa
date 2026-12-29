import time,sys
from qorvexa import Client
from qorvexa.transport import *
import qorvexa.transport as T
def measure(label, **kw):
    c=Client(api_key="qvx_test",endpoint="http://127.0.0.1:9",max_retries=0,max_queue_size=200000,**kw)
    r=[]
    for _ in range(5):
        with c.trace("b"):
            t=time.thread_time(); w=time.perf_counter()
            for _ in range(2000):
                with c.span("step","tool"): pass
            r.append(((time.thread_time()-t)/2000*1e6,(time.perf_counter()-w)/2000*1e6))
    print(sys.version.split()[0],label,"cpu %.1f wall %.1f"%min(r)); c.close(timeout=1)
measure("normal")
orig=T.Transport._ensure_worker if hasattr(T,"Transport") else None
for n,o in vars(T).items():
    if isinstance(o,type) and hasattr(o,"_ensure_worker"):
        o._ensure_worker=lambda self,ch:None
measure("no worker")
import os,secrets,threading
def each(label,f,n=20000):
    t=time.thread_time()
    for _ in range(n): f()
    print(label,"%.2f us"%((time.thread_time()-t)/n*1e6))
each("urandom",lambda:os.urandom(8)); each("randbits",lambda:secrets.randbits(74)); each("time_ns",time.time_ns); each("perf_ns",time.perf_counter_ns); each("thread_time",time.thread_time)
each("loop",lambda:sum(range(100)))
