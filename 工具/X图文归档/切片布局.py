import json,hashlib,os,zipfile,time
from pathlib import Path
root=Path(__file__).resolve().parent
cache=root/'切片布局_v1'
session=None
def segment(p):
    global session
    cache.mkdir(exist_ok=True)
    sig=hashlib.sha256(p.read_bytes()).hexdigest()
    target=cache/(sig+'.json')
    if target.exists():return json.loads(target.read_bytes())
    from PIL import Image
    with Image.open(p) as im:
        w,h=im.size
        if h/w<=1.65:
            from 微信布局 import detect
            return detect(p)
        count=max(2,round(h/(w*1.28)))
        boxes=[]
        for i in range(count):
            y0=i*h//count;y1=(i+1)*h//count
            top=max(0,y0-int(.22*w));bottom=min(h,y1+int(.22*w))
            for row in run_tile(im.crop((0,top,w,bottom))):
                row[3]+=top;row[5]+=top
                if y0<=(row[3]+row[5])/2<y1:boxes.append(row)
    data=dict(sig=sig,w=w,h=h,boxes=boxes)
    tmp=target.with_suffix('.'+str(os.getpid())+'.tmp')
    tmp.write_text(json.dumps(data),encoding='utf8');tmp.replace(target)
    return data
def run_tile(im):
    global session
    import cv2,numpy as np,onnxruntime as ort
    from PIL import Image
    from wechat_ui_detect.onnx_detect import letterbox,ONNX,CLASS_NAMES
    if session is None:
        assert hashlib.sha256(ONNX.read_bytes()).hexdigest()=='fca6b18a7d43b9be71747987328cb60079514049cded0b1ccabc3dba580d46a3'
        opt=ort.SessionOptions();opt.intra_op_num_threads=int(os.getenv("X_LAYOUT_THREADS","2"));opt.enable_cpu_mem_arena=False;opt.inter_op_num_threads=1
        session=ort.InferenceSession(str(ONNX),opt,providers=['CPUExecutionProvider'])
    w,h=im.size
    img,s,x,y=letterbox(im.convert('RGB'),960)
    spec=session.get_inputs()[0]
    a=session.run(None,{spec.name:(np.asarray(img,dtype=np.float32)/255).transpose(2,0,1)[None]})[0][0].T
    assert a.shape[1]==15
    a=a[a[:,4:].max(1)>.25]
    boxes=[]
    for i in np.unique(a[:,4:].argmax(1)):
        b=a[a[:,4:].argmax(1)==i]
        xy=b[:,:4].copy();xy[:,:2]-=xy[:,2:]/2
        for j in np.asarray(cv2.dnn.NMSBoxes(xy.tolist(),b[:,4+i].tolist(),.25,.45)).flatten():
            l,t,bw,bh=xy[j];l=(l-x)/s;t=(t-y)/s
            boxes.append([CLASS_NAMES[i],round(float(b[j,4+i]),3),*[int(z) for z in [max(0,l),max(0,t),min(w,l+bw/s),min(h,t+bh/s)]]])
    return boxes
