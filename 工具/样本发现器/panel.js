const $=id=>document.getElementById(id),sleep=ms=>new Promise(r=>setTimeout(r,ms))
let stop=false,tab,records=[],known=new Set()
fetch('known.json').then(r=>r.json()).then(a=>known=new Set(a))
const num=s=>{let m=s.replace(/[,，\s]/g,'').match(/([\d.]+)([KM万萬亿億]?)(?:posts?|tweets?|条帖子|則貼文|帖子|貼文|推文|条推文)/i);return m?Number(m[1])*({K:1000,M:1e6,万:1e4,萬:1e4,亿:1e8,億:1e8}[m[2].toUpperCase()]||1):null}
async function page(url,search){
 if(!tab)tab=(await chrome.tabs.create({url,active:false})).id
 else await chrome.tabs.update(tab,{url})
 let found=new Set()
 for(let i=0;i<18&&!stop;i++){
  await sleep(1300)
  let result
  try{result=(await chrome.scripting.executeScript({target:{tabId:tab},args:[url,search],func:(url,search)=>{
   let u=new URL(url)
   if(location.pathname.toLowerCase()!=u.pathname.toLowerCase()||new URL(location.href).searchParams.get('q')!=u.searchParams.get('q'))return
   let col=document.querySelector('[data-testid=primaryColumn]')
   if(!col)return
   if(search){
    let ids=[...col.querySelectorAll('[data-testid=UserCell] a[href]')].map(a=>a.pathname.slice(1)).filter(k=>/^\w{1,15}$/.test(k))
    if(ids.length)scrollBy(0,innerHeight*.85)
    return ids
   }
   let name=col.querySelector('[data-testid=UserName]')
   if(!name?.innerText.toLowerCase().includes('@'+u.pathname.slice(1).toLowerCase()))return
   let h=col.querySelector('h2')
   return [col.querySelector('[data-testid=UserDescription]')?.innerText||'',(h?.parentElement?.parentElement?.innerText||'').split('\n').slice(1).join(' ')]
  }}))[0].result}catch{continue}
  if(!result)continue
  if(search){result.forEach(x=>found.add(x));if(found.size>=40||i>=7&&found.size)break}
  else if(i>=2&&num(result[1])!=null)return result
 }
 return search?[...found]:null
}
$('stop').onclick=()=>stop=true
$('go').onclick=async()=>{
 stop=false;$('go').disabled=true;records=[];tab=null;$('list').innerText=''
 const terms=$('terms').value.split(/[\n,，]+/).map(s=>s.trim()).filter(Boolean)
 const seeds=$('seed').value.split(/[\s,，]+/).map(s=>s.replace(/^@|^https:\/\/x\.com\//,'').split('/')[0]).filter(s=>/^\w{1,15}$/.test(s))
 const seen=new Set(seeds.map(x=>x.toLowerCase())),todo=seeds.map(x=>[x,0]),depth=Math.max(1,Math.min(3,+$('depth').value||2))
 let empty=0
 async function visit(id,source,d){
  const k=id.toLowerCase()
  if(seen.has(k)||stop)return false
  seen.add(k)
  const url='https://x.com/'+id
  $('msg').innerText='第 '+d+' 层 · 核对 '+id+' · 已处理 '+records.length
  const data=await page(url,false)
  if(stop)return false
  const b=data?.[0]||'',hits=terms.filter(t=>b.toLowerCase().includes(t.toLowerCase()))
  const n=data?num(data[1]):null
  const related=/[一-龥]/.test(b)&&hits.length&&(/上贡|上貢|上供|贡奴|贡主|贡畜|报销奴|账单奴|收ATM|ATM奴|无脑贡|贡猪|工资奴|打钱奴|压榨奴|贡瘾|戒贡/i.test(b)||hits.length>=2)
  const status=known.has(k)?'已归档':!data?'待核实':related&&n>100?'候选':'未达条件'
  records.push([status,url,n,hits.join('、'),source,d])
  if(status==='候选')$('list').innerText+=url+' · '+n+' · '+hits.join('、')+' · '+source+'\n'
  return related&&n>100
 }
 try{
 while(todo.length&&!stop){
  const [parent,level]=todo.shift()
  $('msg').innerText='正在关注 · @'+parent
  const ids=await page('https://x.com/'+parent+'/following',true)
  if(!ids.length){empty++;$('list').innerText+='未读到关注列表 @'+parent+'\n'}
  let branches=0
  for(const id of ids){
   if(stop)break
   if(await visit(id,'@'+parent,level+1)&&level+1<depth&&branches<3){todo.push([id,level+1]);branches++}
  }
 }
 if($('also').checked)for(const term of terms){
  if(stop)break
  $('msg').innerText='用户搜索 '+term
  for(const id of await page('https://x.com/search?f=user&q='+encodeURIComponent(term),true)){
   if(stop)break
   await visit(id,'搜索 '+term,0)
  }
 }
 $('msg').innerText=(stop?'停止':'结束')+' · 已处理 '+records.length+' · 候选 '+records.filter(r=>r[0]=='候选').length+' · 未读到列表 '+empty
 }catch(e){$('msg').innerText=e.message}finally{$('go').disabled=false}
}
$('save').onclick=()=>{
 let a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob(['\ufeff状态,主页,帖子量,简介关键词,来源,层级\r\n'+records.map(r=>r.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'String(v??'')").replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv'}))
 a.download='样本筛选.csv';a.click()
}