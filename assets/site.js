'use strict'
const one=(s,p=document)=>p.querySelector(s), all=(s,p=document)=>[...p.querySelectorAll(s)]
const menu=one('#menu'),toggle=one('.mobile'),dialog=one('#search')
function showMenu(open){toggle.setAttribute('aria-expanded',String(open));menu.classList.toggle('open',open)}
toggle.onclick=()=>showMenu(!menu.classList.contains('open'))
function search(){showMenu(false);dialog.showModal();one('input',dialog).focus()}
one('#searchlink').onclick=e=>{if(!dialog.showModal)return;e.preventDefault();search()}
one('#close').onclick=()=>dialog.close()
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && menu.classList.contains('open')){showMenu(false);toggle.focus()}
  if(e.target.matches('input,textarea,select,[contenteditable]'))return
  if(e.key==='/' || (e.key.toLowerCase()==='k' && (e.metaKey||e.ctrlKey))){e.preventDefault();search()}
})
let data
const clean=s=>s.toLowerCase().replace(/[^a-z0-9 ]/g,' ').trim().replace(/\s+/g,' ')
function node(parent,type,txt,link){
  let a=document.createElement(type)
  a.textContent=txt
  if(link)a.href=link
  parent.append(a)
  return a
}
async function find(input,results){
  const q=clean(input.value)
  results.replaceChildren()
  if(!q){node(results,'p','Try “stuffy nose” or “nasal cycle”.');return}
  let entries
  try{
    data ||= fetch(dialog.dataset.index || '/search-index.json').then(r=>{if(!r.ok)throw Error();return r.json()})
    entries=await data
  }catch{data=null;node(results,'a','Browse all articles','/blog/');return}
  if(q!==clean(input.value))return
  results.replaceChildren()
  const common=new Set('a an and are at be can could did do does for from has have how i in is it me my of on or so the this to was what when where which who why will with would you your'.split(' '))
  const terms=[...new Set(q.split(' ').filter(t=>!common.has(t)))]
  const rows=entries.map(a=>{
    const fields=[a.title,a.filmTitle,a.aliases.join(' '),a.topicName+' '+a.subName,a.description,a.keyFacts.join(' '),(a.chapters||[]).join(' ')].map(clean).map(s=>s.split(' '))
    const scores=terms.map(t=>Math.max(0,...fields.map((words,i)=>words.some(w=>w===t||(t.length>=3&&w.startsWith(t))||w+'s'===t)?7-i:0)))
    const score=scores.reduce((s,n)=>s+n,0)
    return {a,score:score*(scores.every(Boolean)?2:1)+(clean(a.title)===q?100:0)}
  }).filter(x=>x.score>0).sort((a,b)=>b.score-a.score)
  if(!rows.length){node(results,'p','No matching films or articles yet.');node(results,'a','Suggest a question','/ask/')}
  for(const {a} of rows){
    const row=node(results,'div','');row.className='result'
    const img=node(row,'img','');img.src=a.image+'-640.webp';img.alt=''
    node(row,'a',a.title,a.path);node(row,'p',a.topicName+' · '+a.when);node(row,'a','Watch the film',a.watch)
  }
}
for (const form of all('.find')){
  const input=one('input',form), results=form.nextElementSibling
  if(!dialog.contains(form))input.value=new URLSearchParams(location.search).get('q')||''
  input.oninput=()=>find(input,results)
  input.oninput()
  if(dialog.contains(form))form.onsubmit=e=>{e.preventDefault();input.oninput()}
}
const filter=one('.filters')
if(filter){
  const kw=one('input',filter), topic=one('#topic'),sort=one('#sort'), list=one('.list')
  const params=new URLSearchParams(location.hash.slice(1))
  kw.value=params.get('q')||'';topic.value=params.get('topic')||'';sort.value=params.get('sort')||'new'
  function apply(){
    const rows=all('[data-entry]',list)
    rows.sort((a,b)=>sort.value==='quick'?a.dataset.time-b.dataset.time:a.dataset.date.localeCompare(b.dataset.date)*(sort.value==='old'?1:-1))
    let n=0
    for (const card of rows){
      card.hidden=!!((topic.value&&card.dataset.topic!==topic.value)||!clean(card.textContent+' '+card.dataset.alias).includes(clean(kw.value)))
      list.append(card)
      if(!card.hidden)n++
    }
    one('#count').textContent=n===0?'No matches':n+' article'+(n===1?'':'s')
    const p=new URLSearchParams()
    if(kw.value)p.set('q',kw.value)
    if(topic.value)p.set('topic',topic.value)
    if(sort.value!=='new')p.set('sort',sort.value)
    history.replaceState(null,'',location.pathname+(p.size?'#'+p:''))
  }
  filter.hidden=false
  filter.oninput=apply
  one('#reset').onclick=()=>{kw.value=topic.value='';sort.value='new';apply()}
  apply()
}
const input=one('#cycle')
if(input){
  input.oninput=()=>{
    const value=Number(input.value)
    one('#left').setAttribute('transform','translate(50 0) scale('+(0.40+value*.0057)+' 1)')
    one('#right').setAttribute('transform','translate(50 0) scale('+(0.97-value*.0057)+' 1)')
    const note=value>55?'More space on the right':value<45?'More space on the left':'Similar space on both sides'
    one('output[for=cycle]').textContent=note;input.setAttribute('aria-valuetext',note)
  }
  input.oninput()
}
const player=one('#film')
if(player){
  const url=player.src,chapters=all('[data-sec]')
  const seek=(t,play)=>{
    if(!chapters.some(a=>Number(a.dataset.sec)===t))return
    player.src=url+'&start='+t+(play?'&autoplay=1':'')
    chapters.forEach(a=>{if(Number(a.dataset.sec)===t)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')})
    if(play)player.scrollIntoView({block:'nearest'})
  }
  const init=()=>seek(Number(new URL(location.href).searchParams.get('t')||0),false)
  if(new URLSearchParams(location.search).has('t'))init()
  window.addEventListener('popstate',init)
  chapters.forEach(a=>a.onclick=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();const t=Number(a.dataset.sec);history.pushState(null,'','?t='+t);seek(t,true)})
}
const copy=one('#copy'),share=one('#share')
if(copy){
  const url=one('link[rel=canonical]').href
  copy.hidden=!navigator.clipboard
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(url);copy.textContent='Link copied'}catch{copy.textContent='Copy from address bar'}}
  if(navigator.share){share.hidden=false;share.onclick=()=>navigator.share({url,title:document.title}).catch(()=>{})}
}
