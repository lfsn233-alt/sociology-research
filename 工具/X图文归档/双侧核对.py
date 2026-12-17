import json,re,unicodedata,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t)).casefold()
def get(q):
 if isinstance(q,list):return (*q[1:],q[0],0)
 x,y=zip(*q['box']);return min(x),min(y),max(x),max(y),q['text'],q['score']
def area(x,y,u,v,a,b,c,d):
 return max(0,min(u,c)-max(x,a))*max(0,min(v,d)-max(y,b))
def align(p,item=None):
 key=hashlib.sha256(p.read_bytes()).hexdigest()+'.json'
 def read(folder,default):
    f=root/folder/key
    return json.loads(f.read_bytes()) if f.exists() else default
 lay=read('微信布局缓存_v7',{})
 if not lay:return item,None
 W,H=lay['w'],lay['h']
 boxes=lay['boxes']+read('切片布局_v1',{}).get('boxes',[])
 v4=read(p.parent.parent/'OCR',{}).get('lines',[])
 v5=read('高精度/v5server',[])
 win=read('高精度/windows',[])
 rec=read('复读缓存_v1',[])
 src=[v5,v4,rec,win]
 groups=[];buckets={}
 for j,ls in enumerate(src):
    for z in ls:
        x,y,u,v,t,score=get(z)
        if not norm(t) or u<=x or v<=y:continue
        best=.56;match=None
        bins=range(int(y//50),int(v//50)+1)
        for ii in {idx for z0 in bins for idx in buckets.get(z0,())}:
            g=groups[ii]
            a,b,c,d=g[0]
            i=area(x,y,u,v,a,b,c,d)/max(1,(u-x)*(v-y),(c-a)*(d-b))
            if i>best and j not in g[1]:best=i;match=g
        if match is None:
            for z0 in bins:buckets.setdefault(z0,[]).append(len(groups))
            match=[(x,y,u,v),{}];groups.append(match)
        match[1][j]=(t,score)
 import cv2,numpy as np
 image=None
 def colorbox(x,y,u,v):
    nonlocal image
    if not context or v-y<W*.022 or u-x>W*.76:return ''
    if image is None:image=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    if image is None:return ''
    X,Y,U,V=map(int,(x,y,u,v))
    sample=image[Y:V:2,X:U:2]
    if sample.size==0:return ''
    c=np.median(sample,axis=(0,1))
    if c.max()-c.min()<50 or c.max()<135:return ''
    if ((abs(sample-c).max(axis=2)<32).mean()<.5):return ''
    scan=image[max(0,Y+1):V:max(1,(V-Y)//8)]
    ok=(abs(scan-c).max(axis=2)<36).mean(axis=0)>.45
    idx=np.where(ok)[0]
    if len(idx)<.7*(U-X):return ''
    lo,hi=idx[0]/W,idx[-1]/W
    if ok[idx[0]:idx[-1]+1].mean()<.65:return ''
    if .77<=hi<=.97 and lo>.23 and U<=idx[-1]+W*.015:return '右'
    if .03<=lo<=.23 and hi<.77 and X>=idx[0]-W*.015:return '左'
    return ''
 rows=[];sides=set();pay=False;aud=[];flags=set()
 context=any(b[0] in ('msg_self','msg_other','msg_voice','msg_transfer','time_tip') for b in boxes)
 for (x,y,u,v),reads in sorted(groups,key=lambda g:(g[0][1],g[0][0])):
    def rank(j):
        t,conf=reads[j];same={i for i,z in reads.items() if norm(z[0])==norm(t)}
        return (len({1 if i==2 else i for i in same}),int(conf>=.85),-j)
    j=max(reads,key=rank);t,conf=reads[j];t=t.replace('\n',' ').strip()
    votes=rank(j)[0];agree=3 in reads and norm(reads[3][0])==norm(t) and j!=3
    repeat=item is not None and not v5 and not win and 1 in reads and 2 in reads and norm(reads[1][0])==norm(reads[2][0]) and min(reads[i][1] for i in (1,2))>=.95
    if repeat:
        votes=2
        flags.add('仅同引擎复读')
    risk=len({tuple(re.findall(r'\d+(?:[.:,]\d+)*|没|不|未|拒绝',norm(z[0]))) for z in reads.values()})>1
    kinds={b[0] for b in boxes if b[1]>=.55 and area(x,y,u,v,*b[2:])>=.63*(u-x)*(v-y)}
    side='左' if x<=.29*W and u<.75*W else '右' if u>=.71*W and x>.25*W else ''
    pred={s for k,s in [('msg_other','左'),('msg_self','右')] if k in kinds}
    conflict=len(pred)>1 or (side and pred and side not in pred)
    special=bool(kinds&{'msg_image_self','msg_image_other','msg_mini_program','msg_transfer','system_msg','time_tip','customer_name'})
    if 'msg_transfer' in kinds and re.search('收款|转账|已收|退还|[￥¥]',t) and conf>=.85:pay=True
    if risk:flags.add('数字或否定词分歧')
    if conflict:flags.add('左右线索冲突')
    region=side+'侧区域' if side else '位置待核'
    col=colorbox(x,y,u,v) if votes>=2 and conf>=.9 and not risk and not (kinds&{'msg_transfer','system_msg','time_tip','customer_name'}) else ''
    if col and (not side or col==side) and (not pred or col in pred) and len(pred)<=1 and (u-x)>.045*W:
        label=col+'侧候选·色块与位置'+('·双引擎' if agree else '·同引擎复读' if repeat else '·模型相符');sides.add(col)
    elif len(pred)==1 and not conflict and not special and conf>=.9 and votes>=2 and not risk:
        loc=next(iter(pred));label=loc+'侧候选'+('·双引擎' if agree else '·同引擎复读' if repeat else '·模型相符')
        sides.add(loc)
    else:
        label=region+'·'+('卡片或图片待核' if special else '归属待核')
    if risk:label+='·读数分歧'
    if re.search(r'[\w￥¥]',t) and (votes>=2 or conf>=.9) and y>H*.015:
        rows.append((label,t))
    aud.append((label,t,reads))
 chat=len(sides)==2 or (context and len(rows)>=2 and (sides or any(b[0] in ['msg_other','msg_self'] for b in boxes)))
 if chat and len(sides)<2:flags.add('未确认双侧')
 if chat and not sides:chat=False
 tags=(['聊天候选'] if chat else [])+(['转账候选'] if pay else [])
 if flags or (context and not chat) or (not chat and sum(len(t) for _,t in rows)>=30):tags.append('待复核')
 if not tags:tags=['其他']
 parts=[l+' · '+t for l,t in rows] if chat or pay or (context and len(rows)>1) else []
 strong=[b for b in boxes if b[0] in ('msg_self','msg_other') and b[1]>=.65]
 updated=(tags,sum(len(l['text']) for l in (v5 or v4)),item[2] if item else 0,len(strong),max([0]+[b[1] for b in boxes if b[0]=='msg_transfer']),parts,v5 or v4)
 return updated,(aud,sorted(flags),''.join(sorted(sides)),src)
