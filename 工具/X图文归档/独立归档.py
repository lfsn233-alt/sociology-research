from 并行核对 import limit,batch
from 一键 import home,photos,stamp,recognize,quote,save,key
from pathlib import Path
from PIL import Image
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor
import queue
import datetime,json,zipfile,re,sys,os,requests,threading,hashlib

def init_worker():
    from rapidocr_onnxruntime import RapidOCR
    import cv2,一键
    import 复读
    cv2.setNumThreads(1)
    一键.engine=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
    复读.engine=一键.engine

def fetch(folder,k,url,stop,offline):
    for ext in ['jpg','png','webp','gif']:
        p=folder/(k+'.'+ext)
        if p.is_file():
            try:
                with Image.open(p) as im: im.verify()
                return p
            except Exception: pass
    if offline or stop.is_set(): return
    orig=re.sub(r'([?&]name=)[\w-]+',r'\g<1>orig',url)
    if url.endswith(('.jpg','.png','.webp')):
        orig=url.rsplit('.',1)[0]+'?format='+url.split('.')[-1]+'&name=orig'
    for u in [orig,url,orig]:
        try:
            r=requests.get(u,timeout=25,allow_redirects=False)
            if r.status_code in (401,403,429):
                stop.set()
                print('下载暂停 HTTP',r.status_code)
                return
            if r.status_code!=200: continue
            tmp=folder/(k+'.part')
            tmp.write_bytes(r.content)
            with Image.open(tmp) as im:
                ext={'JPEG':'jpg','PNG':'png','WEBP':'webp','GIF':'gif'}[im.format]
                im.verify()
            return tmp.replace(folder/(k+'.'+ext))
        except Exception as err: print('下载异常',k,str(err)[:90])

def run(files,offline=False,report=lambda *args:None):
    report('正在读取 JSON',None,0,0,'正在整理帖子并按账号去重…',None,False)
    groups={}
    for f in sorted(map(Path,files),key=lambda p:p.name):
        data=json.loads(f.read_bytes())
        if not isinstance(data,list) or not data:raise ValueError('需要 XPorter 帖子数组 '+f.name)
        match=re.fullmatch(r'XPorter_posts_(\w+)_exported_.+',f.stem)
        acc=match[1] if match else data[0]['author_username']
        if not re.fullmatch(r'[a-zA-Z0-9_]+',acc):raise ValueError(acc)
        group=groups.setdefault(acc,{})
        for row in data:
            pid=str(row['id'])
            if not pid.isdigit():raise ValueError('帖子 ID 格式异常')
            post=group.setdefault(pid,{'fields':{},'pics':{}})
            post['row']=row
            for role,y in [('正文',row),('引用',row.get('quoted_post') or {})]:
                if not y:continue
                fields=post['fields'].setdefault(role,{})
                for name in ['text','article_title','article_text','author_username']:
                    if y.get(name) and len(y[name])>=len(fields.get(name,'')):fields[name]=y[name]
                for url in photos(y):
                    k=key(url)
                    if re.fullmatch(r'[\w-]+',k):post['pics'][role,k]=url
    dest=home/'归档结果'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    dest.mkdir(parents=True)
    pending={};tasks={};pictures={};docs={};results={}
    for a,group in groups.items():
        d=home/a
        for sub in ('images','OCR'):(d/sub).mkdir(exist_ok=True,parents=True)
        lines=['# @'+a+' · 帖子与图片文字','北京时间，从早到晚。图片文字为机器识别。']
        day=''
        for pid,post in sorted(group.items(),key=lambda item:(stamp(item[1]['row']),int(item[0]))):
            row=post['row'];t=stamp(row)
            if t[:10]!=day:
                day=t[:10];lines.append('## '+day)
            lines.append(f"### {t[11:]} · @{row.get('author_username',a)} · {row.get('type','')} · [{pid}]({row['tweet_url']})")
            for role,y in post['fields'].items():
                if role=='引用':lines.append('**引用** @'+y.get('author_username',''))
                lines.extend(quote(y[f]) for f in ['text','article_title','article_text'] if y.get(f))
                i=0
                for (part,k),url in post['pics'].items():
                    if part!=role:continue
                    i+=1
                    tasks[a,k]=url
                    mark=f'<!-- OCR:{a}:{pid}:{role}:{k} -->'
                    pending[mark]=(a,k,role,i,url)
                    lines.append(mark)
            lines.append(' · '.join(label+' '+str(row.get(field,'—')) for label,field in [('浏览','view_count'),('点赞','favorite_count'),('转发','retweet_count'),('回复','reply_count'),('引用','quote_count'),('收藏','bookmark_count')]))
        draft=dest/(a+'.md')
        save(draft,'\n\n'.join(lines)+'\n')
        docs[a]=draft
    print('帖子',sum(map(len,groups.values())),'图片',len(tasks),'输出',dest,flush=True)
    counts=[0,0];lock=threading.Lock()
    def show(msg,info,final=False):
        report(msg,len(tasks),*counts,info,dest,final)
    workers=max(1,min(limit(),int(os.getenv("X_OCR_WORKERS","10")),len(tasks)))
    from 分流引擎 import runpipe
    audits={}
    skipped,log=runpipe(tasks,pictures,results,counts,show,offline,workers,fetch,init_worker)
    show("正在插入 OCR 文字","按帖子 ID 和图片编号匹配")
    used=set()
    selected={}
    def fill(m):
        tag=m[0];a,k,role,i,url=pending[tag];used.add(tag)
        p=pictures.get((a,k))
        ref=f'[本地原图](图片/{p.name})' if p else '未下载'
        txt=results.get((a,k),'识别失败' if p else '缺图，可重新运行补齐')
        if p and (a,p.name) in selected:
            from 聊天筛选 import excerpt
            item=selected[a,p.name]
            txt=excerpt(item)
            ref+=' · [文字对照](图片文字对照.md#'+p.stem+')'
            return f'**{role}图 {i} · {"、".join(item[0])}** · {ref} · [图片来源](<{url}>)'+('\n\n'+txt if txt else '')
        return f'**{role}图 {i} · OCR** · {ref} · [图片来源](<{url}>)\n\n{txt}'
    index=['# 图文索引','单独解压文字包可直接阅读。把图片包也解压到同一目录即可使用本地原图链接。低分标记表示至少一行置信度低于 0.85。','|账号|帖子|图片|已下载|已识别|无字|低分|','|---|---:|---:|---:|---:|---:|---:|']
    drafts={a:f.read_text(encoding='utf8') for a,f in docs.items()}
    for a,f in docs.items():
        text=re.sub(r'^<!-- OCR:[^ \n]+ -->$',fill,f.read_text(encoding='utf8'),flags=re.M)
        assert text.count('\n### ')==len(groups[a])
        save(f,text)
        vals=[v for (name,k),v in results.items() if name==a]
        index.append(f'|[{a}]({a}/{a}.md)|{len(groups[a])}|{sum(b==a for b,k in tasks)}|{sum(b==a for b,k in pictures)}|{len(vals)}|{vals.count("未识别到文字")}|{sum(v.startswith("（低分") for v in vals)}|')
    assert used==set(pending)
    index+=['','## 缺图或识别失败']+([f'- {a} [{k}]({u})' for (a,k),u in tasks.items() if (a,k) not in results] or ['无'])
    from 聊天筛选 import build,append
    paths={a:{} for a in docs}
    for (a,k),p in pictures.items():paths[a][p.name]=p
    extra=build({a:f.read_text(encoding='utf8') for a,f in docs.items()},paths,show,selected,skipped,audits)
    for a,f in docs.items():save(f,re.sub(r'^<!-- OCR:[^ \n]+ -->$',fill,drafts[a],flags=re.M))
    for a,f in docs.items():
        save(f,f.read_text(encoding='utf8').replace('\n\n北京时间', '\n\n[文字补录](文字补录.md) · [图片文字对照](图片文字对照.md) · [首轮待复核对照](首轮待复核对照.md) · [核验表](复读核验.csv)\n\n北京时间',1))
    index.insert(1,'[打开聊天与转账筛选](01_聊天筛选.md)')
    import shutil
    from 双侧核对 import align
    for a,f in docs.items():
        root=dest/'成稿'/a
        aux=root/'辅助材料';images=root/'图片'
        aux.mkdir(parents=True);images.mkdir()
        rows=['# 双侧对照','左右仅表示界面位置，分歧请核实原图。']
        for n,p in paths[a].items():
            shutil.copy2(p,images/n)
            if p in skipped:
                rows+=['## '+p.stem,'[原图](图片/'+n+') · 三轮未检出文字，已跳过增强与布局']
                continue
            audit=audits.pop(p,None)
            if audit is None:_,audit=align(p)
            if not audit:raise RuntimeError('缺少布局 '+n)
            aud,flags,_,_=audit
            rows+=['## '+p.stem,'[原图](图片/'+n+') '+'、'.join(flags)]
            for loc,t,reads in aud:
                rows.append('> '+loc+' ｜ '+' / '.join(['V5','V4','复读','Windows'][j]+' '+v[0].replace('\n',' ') for j,v in reads.items()))
            if not aud:rows.append('未检出文字')
        extra[a+'/分流记录.csv']='\ufeff图片,分流依据,增强及布局\n'+''.join('图片/'+n+','+log[p]+','+('跳过' if p in skipped else '核验')+'\n' for n,p in paths[a].items())
        extra[a+'/双侧对照.md']='\n\n'.join(rows)
        text=f.read_text(encoding='utf8').replace('\n','\n\n[聊天候选](聊天候选.md) · [双侧对照](双侧对照.md) · [待复核](待复核.md)\n',1)
        for k,v in extra.items():
            if not k.startswith(a+'/'):continue
            name=k.split('/')[1]
            if name.endswith('.csv'):v=re.sub('(?m)^图片/','../图片/',v)
            else:v=v.replace('](图片/','](../图片/').replace(']('+a+'.md)','](../'+a+'.md)')
            save(aux/name,v)
            text=text.replace(']('+name,'](辅助材料/'+name)
        save(root/f.name,text)
        save(f,text)
    for label in ['文字包','图片包']:
        show("正在生成"+label,"正在压缩并检查文件完整性…")
        tmp=dest/(label+'.part')
        with zipfile.ZipFile(tmp,'w') as z:
            if label=='文字包':
                z.writestr('00_目录.md','\n'.join(index),compress_type=zipfile.ZIP_DEFLATED)
                z.writestr('01_聊天筛选.md',extra['01_聊天筛选.md'])
                for file in (dest/'成稿').glob('*/辅助材料/*'):
                    z.write(file,file.relative_to(dest/'成稿').as_posix(),compress_type=zipfile.ZIP_DEFLATED)
                for a,f in docs.items():z.write(f,a+'/'+f.name,compress_type=zipfile.ZIP_DEFLATED)
            else:
                for (a,k),p in pictures.items():z.write(p,a+'/图片/'+p.name)
        with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
        tmp.replace(dest/(label+'.zip'))
    for f in docs.values():f.unlink()
    print('完成',len(results),'张，插入',len(used),'处，失败',len(tasks)-len(results))
    show("归档完成",f"插入 {len(used)} 处，缺图或识别失败 {len(tasks)-len(results)} 张。点击下方按钮查看两个压缩包。",True)
    return dest

