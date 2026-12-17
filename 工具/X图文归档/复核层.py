from pathlib import Path
import re,csv,io,json,collections,unicodedata
from 复读 import second
from 切片布局 import segment
from 微信布局 import detect

def clean(t):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',t)).lower()
def size(lines):
    return sum(len(''.join(x['text'].split())) for x in lines)
def raw(lines):
    return '  \n'.join('> '+x['text'].replace('\n',' ') for x in lines) or '未检出文字'
def check(a,p,first,force=False):
    from 聊天筛选 import evaluate
    lay=detect(p);before=first[6]
    old=first[0]
    if not force and not ('待复核' in old or ('其他' in old and first[1]>=35) or (lay['h']>=lay['w']*1.8 and (first[1]==0 or first[3]<5))):
        return first,None
    after=second(p)
    tiled=segment(p)
    # Only add new dialogue when independently processed views share text.
    texts=[''.join(clean(l['text']) for l in ls) for ls in (before,after)]
    def agree(l,j):
        t=clean(l['text'])
        return len(t)>=2 and t in texts[1-j]
    verified=[]
    for j,ls in enumerate((before,after)):
        verified.append([l for l in ls if agree(l,j) and l['score']>=.9])
    allchoices=[first]
    for layout in (tiled,lay):
        for ls in verified:
            allchoices.append(evaluate(layout,ls))
    def best(prefix):
        opts=[[v for v in x[5] if v.startswith(prefix)] for x in allchoices]
        return max(opts,key=lambda z:(sum(len(v.split(' · ',1)[-1]) for v in z),len(z)))
    chat=best(('左','右'));pay=best('卡片')
    tags=(['聊天候选'] if chat else [])+(['转账候选'] if pay else [])
    if not tags:
        if '待复核' in old or any(b[0] in ('msg_self','msg_other','msg_transfer','msg_voice') for b in tiled['boxes']):
            tags=['待复核']
        else:tags=['其他']
    new=(tags,first[1],first[2],max(first[3],sum(b[0] in ('msg_other','msg_self') and b[1]>=.65 for b in tiled['boxes'])),max(first[4],max([0]+[b[1] for b in tiled['boxes'] if b[0]=='msg_transfer'])),chat+pay,before)
    return new,(old,after,verified[0],first[3])
def pages(a,info,review,refs):
    extra={}
    header='机器复读，未经人工逐字校订。两轮使用相同识别引擎、不同预处理。文字数量含界面和水印，识别分数不能证明真实身份或交易。'
    full=['# @'+a+' · 图片文字对照',header]
    supplement=['# @'+a+' · 文字补录',header,'未通过气泡分类但两轮都有较多相同文字。按原图顺序保留首轮高分且复读也出现的行，不推断说话人。']
    former=['# @'+a+' · 首轮待复核逐图对照',header]
    stream=io.StringIO();w=csv.writer(stream)
    w.writerow(['图片','发帖时间','原帖','首轮分类','复读后分类','首轮字数','复读字数','两轮重合的高分首轮行数','首轮强气泡','复核强气泡','复读状态'])
    for n,(date,head,role) in refs.items():
        tags,ch,_,num,tr,parts,lines=info[n]
        result=review.get(n)
        old,after,matched,nb=result if result else (tags,[],[],num)
        st='二次识别完成' if result else ('处理异常' if '异常' in tags else '未触发二次识别')
        w.writerow(['图片/'+n,date+' '+head[:8],head.split('](')[-1].rstrip(')'),'、'.join(old),'、'.join(tags),ch,size(after) if result else '',len(matched),nb,num,st])
        entry=['## '+Path(n).stem,date+' '+head+' · '+role+' · [原图](图片/'+n+')','、'.join(old)+' → '+'、'.join(tags)+' · '+st,'**首轮整图 OCR · '+str(ch)+' 字**',raw(lines)]
        if result:
            entry+=['**第二轮 OCR · '+str(size(after))+' 字**',raw(after) if clean(raw(after))!=clean(raw(lines)) else '忽略空白后与首轮相同。']
        if not parts and len(matched)>=3 and size(matched)>=30:
            supplement.extend([entry[0],entry[1],raw(matched)])
        full+=entry
        if '待复核' in old:former+=entry
    extra[a+'/文字补录.md']='\n\n'.join(supplement)
    extra[a+'/图片文字对照.md']='\n\n'.join(full)
    extra[a+'/首轮待复核对照.md']='\n\n'.join(former)
    extra[a+'/复读核验.csv']='\ufeff'+stream.getvalue()
    return extra
