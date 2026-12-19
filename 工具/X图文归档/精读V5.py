from pathlib import Path
import os,sys,json,numpy as np,cv2,time,hashlib
base=Path('高精度').resolve()
sys.path.insert(0,str(base/'gpu'))
dirs=[str(p) for p in (base/'gpu/nvidia').glob('*/bin')]
dlls=[os.add_dll_directory(p) for p in dirs]
os.environ['PATH']=';'.join(dirs)+';'+os.environ['PATH']
import onnxruntime as ort
import ctypes
def spare():
 b=(ctypes.c_ulonglong*13)();assert ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(b),ctypes.sizeof(b))
 return min(b[2]-b[1],b[5])*b[10]/2**30
ort.set_default_logger_severity(4)
o=ort.SessionOptions();o.intra_op_num_threads=2;o.inter_op_num_threads=1;o.log_severity_level=4
def model(p):
 sess=ort.InferenceSession(str(p),o,providers=[('CUDAExecutionProvider',{'arena_extend_strategy':'kSameAsRequested','cudnn_conv_algo_search':'HEURISTIC','cudnn_conv_use_max_workspace':'0'}),'CPUExecutionProvider'])
 print(p.name,sess.get_providers(),sess.get_inputs()[0].shape,sess.get_outputs()[0].shape)
 if 'CUDAExecutionProvider' not in sess.get_providers():print('使用 CPU 推理')
 return lambda arr:sess.run(None,{sess.get_inputs()[0].name:arr})[0]
from rapidocr_onnxruntime.ch_ppocr_det.utils import DBPostProcess
cv2.setNumThreads(1)
db=DBPostProcess(thresh=.3,box_thresh=.48,unclip_ratio=1.65)
det=model(base/'det.onnx');rec=model(base/'rec.onnx')
keys=['']+(base/'dict.txt').read_text(encoding='utf8').splitlines()+[' ']
def v5(im):
 h,w=im.shape[:2];crops=[]
 cnt=max(1,round(h/w/1.28))
 for j in range(cnt):
    y0,y1=h*j//cnt,h*(j+1)//cnt
    top=max(0,y0-int(.16*w))
    tile=im[top:y1+int(.16*w)]
    ht=tile.shape[0]
    scale=min(1.65,864/w,1088/ht)
    W,H=[max(32,round(s*scale/32)*32) for s in (w,ht)]
    pic=cv2.resize(tile,(W,H))
    arr=(pic.astype(np.float32)/255.-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
    padded=np.zeros((1,3,1088,864),np.float32);padded[0,:,:H,:W]=arr.transpose(2,0,1)
    boxes,_=db(det(padded)[:,:,:H,:W],(ht,w))
    for box in boxes:
        b=box.astype(np.float32)
        b[:,1]+=top
        if not y0<=b[:,1].mean()<y1:continue
        bw,bh=[int(np.linalg.norm(b[0]-b[k])) for k in (1,3)]
        if min(bw,bh)<4:continue
        if bh>=bw*1.6:b=np.roll(b,-1,axis=0);bw,bh=bh,bw
        width=max(8,min(960,round(48*bw/bh)))
        mat=cv2.getPerspectiveTransform(b,np.array([[0,0],[width,0],[width,48],[0,48]],np.float32))
        crop=cv2.warpPerspective(im,mat,(width,48),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
        crops.append((width,crop,b.tolist()))
 lines=[]
 crops.sort(key=lambda x:x[0])
 step=max(1,min(12,int(os.getenv("X_GPU_BATCH","8"))))
 for j in range(0,len(crops),step):
    batch=crops[j:j+step];width=max(320,((batch[-1][0]+31)//32)*32)
    arr=np.zeros((len(batch),3,48,width),np.float32)
    for k,(bw,crop,b) in enumerate(batch):arr[k,:,:,:bw]=crop.transpose(2,0,1)/127.5-1
    out=rec(arr)
    for (_,_,b),pred in zip(batch,out):
        ids=pred.argmax(1);keep=(ids!=0)&np.r_[True,ids[1:]!=ids[:-1]]
        if not keep.any():continue
        score=float(pred[np.arange(len(ids)),ids][keep].mean())
        t=''.join(keys[q] for q in ids[keep]).strip()
        if t and score>=.45:lines.append(dict(text=t,box=b,score=round(score,4)))
 return sorted(lines,key=lambda l:(round(l['box'][0][1]/12),l['box'][0][0]))
def single(p):
 raw=p.read_bytes();sig=hashlib.sha256(raw).hexdigest()
 target=base/'v5server';target.mkdir(exist_ok=True)
 f=target/(sig+'.json')
 if f.exists():return json.loads(f.read_bytes())
 x=v5(cv2.imdecode(np.frombuffer(raw,np.uint8),1))
 tmp=f.with_suffix('.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False),encoding='utf8');tmp.replace(f)
 return x
