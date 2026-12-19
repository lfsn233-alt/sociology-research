const $=id=>document.getElementById(id),valid=s=>/^\w{1,15}$/.test(s)
function handle(s){return s.trim().replace(/^(?:https?:\/\/(?:www\.)?(?:twitter|x)\.com\/|@)/i,'').split(/[/?#]/)[0]}
function match(u,terms){
 const bio=(u.bio||'').normalize('NFKC').replace(/🏧/g,'ATM').replace(/貢/g,'贡').replace(/賬|帳/g,'账').replace(/單/g,'单').replace(/報/g,'报').replace(/銷/g,'销').replace(/給/g,'给').replace(/貼/g,'贴').replace(/願/g,'愿').replace(/贈/g,'赠').replace(/與/g,'与').replace(/機/g,'机').replace(/\s+/g,'').toLowerCase()
 if(u.protected||!valid(u.username)||!/[一-龥]/.test(bio)||!(+u.tweet_count>100))return []
 const hits=[...new Set(terms.map(t=>t.replace(/貢/g,'贡')).filter(t=>bio.includes(t.toLowerCase())))]
 return hits.some(t=>!['账单','报销','白给','倒贴','atm','提款机','自愿赠与','自愿赠予','代付','门槛','压榨'].includes(t.toLowerCase()))||hits.length>=2?hits:[]
}

function init(seeds,terms,depth){
 const s={terms,depth,date:new Date().toLocaleString(),queue:[],nodes:{},notes:[],pages:0,read:0,done:0}
 for(const k of new Set(seeds))add(s,k,0,[],null)
 return s
}
function add(s,k,level,hits,n,id){
 const node=s.nodes['@'+k]={k,level,hits,n,from:[],status:'边界'}
 if(!s.depth||level<s.depth){
  node.status='排队'
  s.queue.push({name:k,id,level,page:0})
 }
 return node
}
function finish(s,reason){
 const q=s.queue.shift()
 s.nodes['@'+q.name].status=reason||'完成'
 if(reason)s.notes.push('@'+q.name+' '+reason)
 else s.done++
 s.cursors=[]
}
function consume(s,p){
 const q=s.queue[0]
 const partial=!!p.partial
 const suspect=!p.next&&!p.raw&&(!q.page?q.expected!==0:true)
 const repeated=p.next&&(s.cursors||[]).includes(p.next)
 if((suspect||partial||repeated)&&(q.retries||0)<2){
   q.retries=(q.retries||0)+1
   if(partial&&p.users.length)q.recovered=p.users
   s.retry=(partial?'响应不完整':repeated?'分页重复':'空页')+'，正在重试 '+q.retries+'/2'
   return
 }
 const combined=new Map()
 for(const u of [...(q.recovered||[]),...p.users])combined.set(u.username||u.id,u)
 delete q.recovered
 q.retries=0;s.retry=''
 const stats={name:q.name,page:q.page+1,raw:p.raw,private:Math.max(0,p.raw-p.users.length),added:0,known:0,low:0,missing:0,weak:0}
 s.last=stats
 q.page++;s.pages++;s.read+=combined.size
 for(const u of combined.values()){
  if(!u.username||!valid(u.username)||u.protected){stats.missing++;continue}
  const k=u.username.toLowerCase()
  if(k===q.name){stats.known++;continue}
  let node=s.nodes['@'+k]
  if(!node){
   if(!u.bio||!(+u.tweet_count>0)){stats.missing++;continue}
   if(+u.tweet_count<=100){stats.low++;continue}
   const hits=match(u,s.terms)
   if(!hits.length){stats.weak++;continue}
   node=add(s,k,q.level+1,hits,+u.tweet_count,u.id);stats.added++
  }else{
   stats.known++
   if(!node.level&&u.id){
    const seed=s.queue.find(v=>v.name===k&&!v.id)
    if(seed){seed.id=u.id;seed.expected=u.following_count;node.n=u.tweet_count}
   }
  }
  if(!node.from.includes(q.name))node.from.push(q.name)
 }
 if(partial)s.notes.push('@'+q.name+' 第 '+q.page+' 页结果不完整')
 if(suspect)return finish(s,'重试后仍为空，待核实')
 if(repeated)return finish(s,'分页重复，未读完')
 if(!p.next)return finish(s)
 s.cursors??=[];s.cursors.push(p.next);q.cursor=p.next
}
function sorted(s){return Object.values(s.nodes).sort((a,b)=>b.from.length-a.from.length||b.n-a.n)}
function graph(s){
 const nodes=sorted(s)
 return {nodes,edges:nodes.flatMap(t=>t.from.map(source=>({source,target:t.k})))}
}
function report(s){
 const {nodes,edges}=graph(s)
 let rows=['# 中文关注网络 · '+s.date,'','起点 '+nodes.filter(t=>!t.level).length+' 个，新增候选 '+nodes.filter(t=>t.level).length+' 个，关注关系 '+edges.length+' 条，待查 '+s.queue.length+' 个。','只沿正在关注方向展开。候选须中文简介命中且帖子超过 100。来源数是本轮样本内的直接关注者数。关注不能证明交易、身份或立场。','','|主页|最短层级|帖子量|命中|来源数|来源|检查状态|','|---|---:|---:|---|---:|---|---|']
 for(const t of nodes)rows.push('|[@'+t.k+'](https://x.com/'+t.k+')|'+t.level+'|'+(t.n??'—')+'|'+(t.hits.join('、').replaceAll('|','、').replace(/[<>]/g,'')||'起点')+'|'+t.from.length+'|'+t.from.join('、')+'|'+t.status+'|')
 return [...rows,'','## 未能完整读取',...(s.notes.length?s.notes:['无已记录异常'])].join('\n')
}
function svg(s){
 const {nodes,edges}=graph(s),loc=new Map(),layers=new Map()
 for(const n of nodes){if(!layers.has(n.level))layers.set(n.level,[]);layers.get(n.level).push(n)}
 const height=Math.max(420,...Array.from(layers.values(),a=>a.length*34+100))
 const width=layers.size*315+50
 let body=''
 for(const [level,list] of layers){
  body+='<text x="'+(level*315+40)+'" y="32">'+(level?'第 '+level+' 层':'档案及起点')+' · '+list.length+'</text>'
  list.forEach((n,i)=>loc.set(n.k,[level*315+40,70+i*34]))
 }
 for(const e of edges){
  const [x,y]=loc.get(e.source),[u,v]=loc.get(e.target)
  body+='<path d="M'+x+' '+y+' Q'+((x+u)/2+(x===u?-45:0))+' '+((y+v)/2)+' '+u+' '+v+'" fill="none" stroke="#6993a5" opacity=".42"><title>'+e.source+' → '+e.target+'</title></path>'
 }
 for(const n of nodes){
  const [x,y]=loc.get(n.k)
  body+='<circle cx="'+x+'" cy="'+y+'" r="6" fill="'+(n.level?'#007969':'#c65928')+'"/><text style="paint-order:stroke;stroke:white;stroke-width:4px" x="'+(x+11)+'" y="'+(y+5)+'">@'+n.k+' ('+n.from.length+')</text>'
 }
 return '<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" font-family="sans-serif" font-size="15" fill="#133347"><rect width="100%" height="100%" fill="white"/>'+body+'</svg>'
}
function download(ext,data){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:ext==='svg'?'image/svg+xml':'text/plain;charset=utf-8'}));a.download='中文关注网络.'+ext;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}

let s,archive
function view(i){
 if(i&&!s)i=0
 ;['config','progress','output'].forEach((v,j)=>$(v).hidden=i!==j)
 ;['setup','task','exports'].forEach((v,j)=>$(v).classList.toggle('active',j===i))
}
let pulse
function tick(){
 if(!s)return
 const q=s.queue[0],el=$('pulse')
 if(s.phase!=='running'||!q){el.textContent='';return}
 const e=pulse&&pulse.time>=(s.updated||0)?pulse:{}
 const age=Math.max(0,Math.floor((Date.now()-(e.time||s.updated||Date.now()))/1000))
 const sec=Math.max(0,Math.ceil(((e.until||0)-Date.now())/1000))
 const status=({cooldown:'请求间隔',rate_limited:'X 限流',error:'网络异常，等待重试',retrying:'正在重试',fetching:'等待 X 返回'})[e.status]||'准备请求'
 el.textContent=[s.retry,status,sec?'剩余 '+sec+' 秒':'已等 '+age+' 秒',!sec&&age>90?'长时间无响应，可暂停后继续':''].filter(Boolean).join(' · ')
}
function render(data){
 if(data?.width&&(!s||s.width!==data.width))$('width').value=String(data.width)
 s=data
 $('task').disabled=$('exports').disabled=!s
 if(!s)return
 const live=s.phase==='running',q=s.queue[0],nodes=sorted(s),found=nodes.filter(n=>n.level)
 $('badge').textContent=live?'● 采样中':q?'已暂停':'已完成'
 $('go').disabled=false
 $('go').textContent='保存当前任务，开始新任务'
 $('width').disabled=live
 $('pause').disabled=!live
 $('again').disabled=$('skip').disabled=live||!q
 $('found').textContent=found.length;$('todo').textContent=s.queue.length;$('done').textContent=s.done
 const group=s.queue.slice(0,s.width||3).filter(a=>a.level===q?.level)
 $('now').textContent=!q?'队列已处理完毕':live?group.length+' 路 · '+group.map(a=>'@'+a.name+(a.id?' P'+(a.page+1):' ID')).join(' · '):'待继续 · @'+q.name+' 第 '+(q.page+1)+' 页'
 $('details').textContent='累计读取 '+s.pages+' 页 · '+s.read+' 条公开记录'
 tick()
 const x=s.last
 $('why').textContent=x?'上页 @'+x.name+' · 返回 '+x.raw+' · 新增 '+x.added+' · 已知 '+x.known+' · 非公开 '+x.private+' · ≤100 帖 '+x.low+' · 字段缺失或零帖 '+x.missing+' · 简介未达标 '+x.weak:'等待读取首份关注列表'
 $('warn').textContent=[s.message,...s.notes.slice(-2)].filter(Boolean).join(' · ')
 $('total').textContent=found.length+' 个候选 · '+nodes.reduce((n,x)=>n+x.from.length,0)+' 条关系'
 $('list').replaceChildren()
 if(!found.length)$('list').textContent='暂无符合条件的账号'
 for(const t of found.slice(0,4)){
 let a=document.createElement('a');a.href='https://x.com/'+t.k;a.target='_blank'
 a.textContent='@'+t.k+' · '+t.n+' 帖 · '+t.from.length+' 个来源';$('list').append(a)
 }
}
async function handshake(){
 const r=await chrome.runtime.sendMessage({type:'CN_SAMPLE_VERSION'})
 if(r?.version!=='2.2.0')throw Error('后台版本不匹配，请在夸克扩展管理中重新加载「关注采样」，不要卸载。')
 $('version').textContent='2.2.0 · 后台已连接'
}
async function command(op,params={}){
 try{
 $('err').textContent='正在处理…'
 await handshake()
 const r=await chrome.runtime.sendMessage({type:'SAMPLE_CONTROL',op,width:+$('width').value,...params})
 if(!r?.ok)throw Error(r?.error||'请重新加载扩展')
 $('err').textContent='';render((await chrome.storage.local.get('networkV2')).networkV2);view(1)
 }catch(e){$('err').textContent=e.message}
}
async function main(){
 archive=await (await fetch('seeds.json')).json()
 $('size').textContent=archive.length+' 个起点'
 $('setup').onclick=()=>view(0);$('task').onclick=()=>view(1);$('exports').onclick=$('results').onclick=()=>view(2)
 $('save').onclick=()=>download('md',report(s))
 $('graph').onclick=()=>download('json',JSON.stringify(graph(s),null,2))
 $('svg').onclick=()=>download('svg',svg(s))
 $('edges').onclick=()=>download('csv','\ufeffSource,Target,Type\r\n'+graph(s).edges.map(e=>e.source+','+e.target+',Directed').join('\r\n'))
 $('pause').onclick=()=>command('pause')
 $('swap').onclick=()=>command('swap')
 $('newJob').onclick=()=>view(0)
 $('again').onclick=()=>command('continue')
 $('skip').onclick=()=>command('skip')
 const terms=()=>[...new Set($('words').value.split(/[\s,，]+/).filter(Boolean))]
 $('words').oninput=()=>$('termTitle').textContent='编辑关键词 · '+terms().length+' 个'
 $('words').oninput()
 $('go').onclick=()=>{
 const seeds=$('name').value.split(/[\s,，]+/).filter(Boolean).map(x=>handle(x).toLowerCase())
 if($('archive').checked)seeds.push(...archive)
 if(!seeds.length||!seeds.every(valid)||!terms().length){$('err').textContent='请检查起点和关键词';return}
 
 command('start',{seeds,terms:terms(),depth:+$('depth').value})
 }
 pulse=(await chrome.storage.local.get('cnPulse')).cnPulse;setInterval(tick,1000);chrome.storage.onChanged.addListener((c,a)=>{if(a==='local'&&c.cnPulse){pulse=c.cnPulse.newValue;tick()}if(a==='local'&&c.networkPrevious)$('swap').hidden=!c.networkPrevious.newValue;if(a==='local'&&c.networkV2)render(c.networkV2.newValue)})
 $('swap').hidden=!(await chrome.storage.local.get('networkPrevious')).networkPrevious
 render((await chrome.storage.local.get('networkV2')).networkV2);view(s?1:0)
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true})
 if(/^https:\/\/(x|twitter)\.com\//.test(tab?.url||'')){
 const id=handle(tab.url);if(valid(id)&&!['home','search','i','explore','notifications','messages','settings'].includes(id))$('name').value=id
 }
}
main().then(handshake).catch(e=>$('err').textContent=e.message)