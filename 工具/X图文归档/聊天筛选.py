from 微信布局 import detect,root
import re,collections,csv,io,json,zipfile
from pathlib import Path
HEAD=re.compile(r'^## (\d{4}-\d\d-\d\d)$|^### ([^\n]+)$|^\*\*((?:正文|引用)图 \d+) · OCR\*\* · \[本地原图\]\(图片/([^)]+)\)',re.M)
def classify(a,p):
    d=detect(p)
    cache=p.parent.parent/'OCR'/(d['sig']+'.json')
    lines=json.loads(cache.read_bytes())['lines'] if cache.exists() else []
    return evaluate(d,lines)
def evaluate(d,lines):
    chars=sum(len(''.join(l['text'].split())) for l in lines)
    area=0
    for l in lines:
        xs,ys=zip(*l['box'])
        area+=(max(xs)-min(xs))*(max(ys)-min(ys))
    density=round(100*area/(d['w']*d['h']),1)
    bubbles=[b for b in d['boxes'] if b[0] in ('msg_other','msg_self')]
    strong=[b for b in bubbles if b[1]>=.65]
    transfer=max([b[1] for b in d['boxes'] if b[0]=='msg_transfer'] or [0])
    parts=[];sides=set();used=set();payment=[];length=0
    for b in sorted(strong+[b for b in d['boxes'] if b[0]=='msg_transfer' and b[1]>=.65],key=lambda b:b[3]):
        kind,conf,x1,y1,x2,y2=b
        words=[]
        for i,line in enumerate(lines):
            if i in used or line['score']<.90:continue
            t=line['text'].strip()
            if not re.search(r'\w|[￥¥]',t) or re.fullmatch(r'\d{1,2}:\d{2}',t):continue
            xs,ys=zip(*line['box'])
            w,h=max(xs)-min(xs),max(ys)-min(ys)
            overlap=max(0,min(x2,max(xs))-max(x1,min(xs)))*max(0,min(y2,max(ys))-max(y1,min(ys)))
            if overlap<.65*max(w*h,1):continue
            words.append(t);used.add(i)
        if not words:continue
        if kind=='msg_transfer':
            if re.search('转账|收款|已收|退还|[￥¥]', ''.join(words)):payment.extend(words)
        else:
            sides.add(kind);length+=len(re.findall(r'\w',''.join(words)))
            parts.append(('左' if kind=='msg_other' else '右')+'侧候选 · '+''.join(words))
    tags=[]
    if len(parts)>=2 and (len(sides)==2 or len(parts)>=3) and length>=6:tags.append('聊天候选')
    else:parts=[]
    if payment:
        tags.append('转账候选');parts.append('卡片候选 · '+' / '.join(payment))
    if not tags:tags=['待复核' if bubbles or transfer or any(b[0]=='msg_voice' for b in d['boxes']) else '其他']
    return tags,chars,density,len(strong),transfer,parts,lines

def excerpt(item):
    return '  \n'.join('> '+s.replace('\n',' ') for s in item[5])

def build(docs,paths,show,selected=None,skipped=(),audits=None):
    import os
    from 复核层 import check,pages as review_pages,raw
    extra={}
    nav=['# 聊天与转账候选','点击账号下的数字查看摘录。按账号内图片文件计数，聊天与转账可重叠。摘录按原帖时间排列，重复引用会再次显示。','双侧核对位置、气泡边界、色块及多次识别结果。区域文字不视为发言。待复核与其他标签可重叠。其他图片仍在原帖和 CSV 中。','正文只列候选，整图文字见各账号的图片文字对照。左右为模型预测位置，不能确认身份、对话完整性或真实支付。时间为发帖时间。外观不同的应用、拼图和长图可能漏检。','|账号|图片|聊天|转账|待复核|其他|异常|','|---|---:|---:|---:|---:|---:|---:|']
    cats=['聊天候选','转账候选','待复核']
    total=sum(len(v) for v in paths.values());i=0
    for a,s in docs.items():
        review={};refs={};info={};count=collections.Counter();pages={c:['# @'+a+' · '+c,'以下是机器筛选结果，请核对原图。左右仅为气泡位置预测。'] for c in cats}
        csvio=io.StringIO();writer=csv.writer(csvio)
        writer.writerow(['图片','分类','字符数','文字外接框面积和占比%','强文字气泡数','转账最高分','北京时间','来源'])
        for n,p in paths.get(a,{}).items():
            i+=1
            if i==1 or i%10==0 or i==total:show('识别聊天界面 · '+a,f'图片 {i} / {total} · {i/total:.1%}')
            if p in skipped:
                info[n]=(['其他','无字分流'],0,0,0,0,[],[])
                count.update(info[n][0])
                if selected is not None:selected[a,n]=info[n]
                continue
            try:info[n]=classify(a,p)
            except Exception as err:
                print('分类异常',a,n,str(err)[:140]);info[n]=(['待复核','异常'],0,0,0,0,[],[])
            try:
                show('复核图片 · '+a,f'正在核对第 {i} / {total} 张')
                info[n],review[n]=check(a,p,info[n],True)
            except Exception as err:
                print('复读失败',a,n,str(err)[:120])
                info[n][0].append('异常')
            from 双侧核对 import align
            info[n],audit=align(p,info[n])
            if audits is not None:audits[p]=audit
            count.update(info[n][0])
            if selected is not None:selected[a,n]=info[n]
        seen=set()
        for m in HEAD.finditer(s.replace("\r\n","\n")):
            day,heading,role,n=m.groups()
            if day:date=day;continue
            if heading:head=heading;continue
            tags,ch,density,num,transfer,parts,lines=info[n]
            seen.add(n);refs.setdefault(n,(date,head,role))
            url=head.split('](')[-1].rstrip(')')
            writer.writerow(['图片/'+n,'、'.join(tags),ch,density,num,transfer,date+' '+head[:8],url])
            for c in cats:
                if c not in tags:continue
                page=pages[c]
                page.extend(['## '+date+' '+head+' · '+role,f'[打开原图](图片/{n}) · {ch} 字 · {num} 个文字气泡 · 转账检测分数 {transfer}'])
                if c=='转账候选':
                    corroborated=any(re.search('转账|收款|已收|退还|¥|￥',v['text']) for v in lines)
                    page.append('OCR 有金额符号或收付款字样' if corroborated else '**未找到收付款字样或金额符号，请优先核图**')
                if parts:page+=['**按气泡位置试排**','  \n'.join('> '+l.replace('\n',' ') for l in parts)]
                page.append('[两轮文字对照](图片文字对照.md#'+Path(n).stem+')')
                if c=='待复核':
                    page+=['**首轮文字，尚未确认对话结构**',raw(lines)]
                    if review.get(n):page+=['**第二轮文字**',raw(review[n][1])]
        extra.update(review_pages(a,info,review,refs))
        if seen!=set(info):raise ValueError(a+' 图片引用数量不一致')
        for c,page in pages.items():extra[a+'/'+c+'.md']='\n\n'.join(page)
        extra[a+'/图片分类.csv']='\ufeff'+csvio.getvalue()
        nav.append(f'|[{a}]({a}/{a}.md)|{len(info)}|'+'|'.join(f'[{count[c]}]({a}/{c}.md)' for c in cats)+f'|{count["其他"]}|{count["异常"]}|')
    extra['01_聊天筛选.md']='\n\n'.join(nav[:4])+'\n\n'+'\n'.join(nav[4:])
    return extra
def append(z,extra):
    for n,s in extra.items():z.writestr(n,s,compress_type=zipfile.ZIP_DEFLATED)
