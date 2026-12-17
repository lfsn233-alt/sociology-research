from pathlib import Path
import json,hashlib,os,sys
cache=Path(__file__).resolve().parent/'复读缓存_v1'
engine=None
def second(p):
    global engine
    sig=hashlib.sha256(p.read_bytes()).hexdigest()
    cache.mkdir(exist_ok=True)
    target=cache/(sig+'.json')
    if target.exists():return json.loads(target.read_bytes())
    import cv2,numpy as np
    from rapidocr_onnxruntime import RapidOCR
    if engine is None:
        cv2.setNumThreads(1)
        engine=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
    im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),cv2.IMREAD_GRAYSCALE)
    h,w=im.shape
    scale=min(1.65,1120/w,4800/h)
    im=cv2.resize(im,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC if scale>1 else cv2.INTER_AREA)
    if im.mean()<110:im=255-im
    im=cv2.createCLAHE(clipLimit=1.7,tileGridSize=(8,8)).apply(im)
    H,W=im.shape
    count=max(1,(H+1239)//1240)
    lines=[]
    for j in range(count):
        y0=j*H//count;y1=(j+1)*H//count
        top=max(0,y0-120)
        tile=im[top:y1+120]
        result,_=engine(cv2.cvtColor(tile,cv2.COLOR_GRAY2BGR))
        for box,t,v in result or []:
            if y0<=top+sum(y for x,y in box)/4<y1:
                lines.append(dict(box=[[float(x*w/W),float((y+top)*h/H)] for x,y in box],text=t,score=float(v)))
    tmp=target.with_suffix('.'+str(os.getpid())+'.tmp')
    tmp.write_text(json.dumps(lines,ensure_ascii=False),encoding='utf8');tmp.replace(target)
    return lines
