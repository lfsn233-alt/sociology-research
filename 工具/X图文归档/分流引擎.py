from pathlib import Path
import os,json,asyncio,hashlib,threading,time
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor,wait,FIRST_COMPLETED
from collections import deque
from 并行核对 import limit,spare,review
from 一键 import home,recognize,save

def screen(p,h):
 import 独立复核 as win
 w=home/'高精度/windows'/(h+'.json')
 w.parent.mkdir(exist_ok=True,parents=True)
 if not w.exists():
    data=asyncio.run(win.win(p.read_bytes()))
    save(w,json.dumps(data,ensure_ascii=False))
 text=recognize(p,p.parent.parent/'OCR')
 return text,bool(json.loads(w.read_bytes()))

def deep(p):
 from 精读V5 import single
 return bool(single(p))

def route(p,h):
 import cv2,numpy as np
 if os.getenv('X_FULL_REVIEW')=='1':return '全量模式'
 old=home/'复读缓存_v1'/(h+'.json')
 if old.exists() and json.loads(old.read_bytes()):return '既有复读文字'
 im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),0)
 H,W=im.shape
 if H/W>2.45 or W/H>2.2:return '长图保护'
 flat=(cv2.morphologyEx(im,cv2.MORPH_GRADIENT,np.ones((5,5),np.uint8))<5).mean()
 if flat>.32:return '界面保护'
 return '无字分流'

def runpipe(tasks,pictures,results,counts,show,offline,workers,fetch,init_worker):
 stop=threading.Event();seen={};first={};v5={};paths={};decisions={};finished=set()
 ready=deque();pending={};blank=set();started=time.monotonic()
 def enqueue(pool,kind,h,fn,*args):
    pending[pool.submit(fn,*args)]=(kind,h)
 def decide(h):
    if h in decisions or h not in first:return
    text,w=first[h]
    if text!='未识别到文字' or w:reason='首筛有字'
    elif h not in v5:return
    elif v5[h]:reason='V5 补检'
    else:reason=route(paths[h],h)
    decisions[h]=reason
    if reason=='无字分流':blank.add(h);finished.add(h)
    else:ready.append(('核验',h))
 with ThreadPoolExecutor(10) as net,ProcessPoolExecutor(workers,initializer=init_worker) as cpu,ProcessPoolExecutor(1) as gpu:
    for (a,k),url in tasks.items():enqueue(net,'下载',(a,k),fetch,home/a/'images',k,url,stop,offline)
    active=0
    while pending or ready:
        slots=min(workers,limit())
        if spare()<1.8 and not active and ready:raise RuntimeError('请释放内存后重新拖入，缓存已保留')
        while ready and active<slots:
            kind,h=ready.popleft()
            if kind=='首筛':enqueue(cpu,kind,h,screen,paths[h],h)
            else:enqueue(cpu,kind,h,review,paths[h])
            active+=1
        done,_=wait(pending,return_when=FIRST_COMPLETED)
        for f in done:
            kind,h=pending.pop(f)
            val=f.result()
            if kind=='下载':
                if not val:continue
                pictures[h]=val
                tag=hashlib.sha256(val.read_bytes()).hexdigest()
                seen.setdefault(tag,[]).append(h)
                if tag in paths:continue
                paths[tag]=val
                ready.append(('首筛',tag))
                cache=home/'高精度/v5server'/(tag+'.json')
                if cache.exists():v5[tag]=bool(json.loads(cache.read_bytes()))
                else:enqueue(gpu,'精读',tag,deep,val)
            elif kind=='精读':v5[h]=val;decide(h)
            elif kind=='首筛':
                active-=1;first[h]=val;decide(h)
            else:active-=1;finished.add(h)
        counts[:]=[len(pictures),sum(len(seen[h]) for h in finished.intersection(v5))]
        show('并行分流与精读',f'首筛 {len(first)} · V5 {len(v5)} · 跳过无字 {len(blank)} · 核验完成 {len(finished)-len(blank)} · CPU 并发 {active}/{slots}')
 assert finished==set(paths)==set(v5)
 skipped=set();log={}
 for h,refs in seen.items():
    cache=paths[h].parent.parent/'OCR'/(h+'.json')
    for a,k in refs:
        p=pictures[a,k];dst=p.parent.parent/'OCR'/cache.name
        if not dst.exists():save(dst,cache.read_text(encoding='utf8'))
        results[a,k]=first[h][0]
        if h in blank:skipped.add(p)
        log[p]=decisions[h]
 print('分流完成',len(paths),'跳过增强及布局',len(blank),'耗时',round(time.monotonic()-started,1),flush=True)
 return skipped,log
