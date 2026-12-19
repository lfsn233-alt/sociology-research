import ctypes,os,json,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED

def spare():
 b=(ctypes.c_ulonglong*13)()
 if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(b),ctypes.sizeof(b)):return 4
 return min(b[2]-b[1],b[5])*b[10]/2**30

def limit():
 return max(1,min(10,int(os.getenv('X_REVIEW_WORKERS','10')),(os.cpu_count() or 2)//2,int((spare()-4)/.8)))

def review(p):
 import cv2,微信布局,切片布局,复读
 cv2.setNumThreads(1);os.environ["X_LAYOUT_THREADS"]="1"
 if os.getenv('X_TEST_LAYOUT'):
    for mod in [微信布局,切片布局,复读]:mod.cache=Path(os.environ['X_TEST_LAYOUT'])/mod.cache.name
 复读.second(p)
 微信布局.detect(p)
 切片布局.segment(p)
 return os.getpid()

def batch(unique,show):
 todo=[]
 for h,p in unique.items():
    root=Path(os.getenv('X_TEST_LAYOUT','.'))
    f=root/'微信布局缓存_v7'/(h+'.json')
    if f.exists() and (root/'复读缓存_v1'/f.name).exists():
        z=json.loads(f.read_bytes())
        if z['h']<=1.65*z['w'] or (root/'切片布局_v1'/f.name).exists():continue
    todo.append(p)
 if not todo:return
 cap=min(limit(),len(todo));n=len(todo);pending=set();done=0;ids=set()
 print('增强复读及布局',n,'并行上限',cap,flush=True)
 with ProcessPoolExecutor(cap) as pool:
    while todo or pending:
        if spare()<1.8 and not pending:raise RuntimeError('内存不足，保留缓存，请释放内存后重新拖入')
        slots=min(cap,limit()) if spare()>2.5 else 1
        while todo and len(pending)<slots:pending.add(pool.submit(review,todo.pop()))
        show('并行复核',f'增强复读与布局 {done}/{n} · 当前并发 {len(pending)} · 上限 {cap}')
        ready,pending=wait(pending,return_when=FIRST_COMPLETED)
        for f in ready:ids.add(f.result());done+=1
 print('复核完成',done,'实际使用进程',len(ids),flush=True)
