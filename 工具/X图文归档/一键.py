from pathlib import Path
import sys,os,json,hashlib,re,time,datetime,email.utils
import requests
from PIL import Image
from 归档 import key, home
engine=None
def save(p,text):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(text,encoding='utf8')
    tmp.replace(p)
def photos(y):
    field=y.get('media_urls') or ''
    return list(dict.fromkeys(re.findall(r'https://pbs\.twimg\.com/media/[\w-]+(?:\.\w+)?(?:\?[^,\s"<>]+)?', ' '.join(field) if isinstance(field,list) else field)))
def stamp(x):
    s=x['created_at']
    try:t=email.utils.parsedate_to_datetime(s)
    except ValueError:t=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
    return t.astimezone(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
def recognize(p,cache):
    global engine
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    f=cache/(digest+'.json')
    if not f.exists():
        if engine is None:
            from rapidocr_onnxruntime import RapidOCR
            engine=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
        res,_=engine(str(p))
        save(f,json.dumps(dict(sha256=digest,engine='RapidOCR',lines=[dict(box=b,text=t,score=float(v)) for b,t,v in res or []]),ensure_ascii=False,default=lambda a:a.tolist()))
    lines=json.loads(f.read_bytes())['lines']
    if not lines:return '未识别到文字'
    return ('（低分，请核对）\n\n' if min(v['score'] for v in lines)<.85 else '')+quote('\n'.join(v['text'] for v in lines))
def quote(s):return '> '+s.replace('\r','').replace('\n','  \n> ')
