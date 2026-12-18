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
    if(a.image){const img=node(row,'img','');img.src=a.image+(a.external?'-270.webp':'-640.webp');img.alt=''}else{node(row,'span','▶')}
    node(row,'a',a.title,a.path);node(row,'p',a.topicName+' · '+a.when+(a.external?' · YouTube ↗':''));if(!a.external)node(row,'a','Watch the film',a.watch)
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
const activityPrint=one('.print-flow')
if(activityPrint && typeof window.print==='function'){
  activityPrint.hidden=false
  activityPrint.onclick=()=>{
    if(document.body.classList.contains('printing-flow'))return
    const paper=one('#airflow-sheet .flow-paper').cloneNode(true)
    paper.classList.add('flow-print-copy')
    document.body.append(paper)
    document.body.classList.add('printing-flow')
    function restore(){
      paper.remove()
      document.body.classList.remove('printing-flow')
      window.removeEventListener('afterprint',restore)
      window.removeEventListener('pageshow',restore)
    }
    window.addEventListener('afterprint',restore)
    window.addEventListener('pageshow',restore)
    try{window.print()}catch{restore()}
  }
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
  const url=player.src.split('&start=')[0],chapters=all('[data-sec]')
  const seek=(t,play,initial=false)=>{
    if(!chapters.some(a=>Number(a.dataset.sec)===t))return
    if(!initial && !player.seekChapter?.(t,play))player.src=url+'&start='+t+(play?'&autoplay=1':'')
    chapters.forEach(a=>{if(Number(a.dataset.sec)===t)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')})
    if(play)player.scrollIntoView({block:'nearest'})
  }
  const init=()=>seek(Number(new URL(location.href).searchParams.get('t')||0),false)
  const selected=new URL(player.src).searchParams.get('start')
  if(selected!==null)seek(Number(selected),false,true)
  window.addEventListener('popstate',init)
  chapters.forEach(a=>a.onclick=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();const t=Number(a.dataset.sec);history.pushState(null,'','?t='+t);seek(t,true)})
}
// Analytics is optional. No external script or ping until a saved yes.
function setupMetrics(panel){
  const id=panel.dataset.id, key='mw-analytics-v1', maxAge=180*86400
  const canonical=one('link[rel=canonical]')?.href
  const allowedPage=location.origin==='https://microworldhq.com' &&
    id==='G-Z7M5CSKT56' && canonical?.startsWith(location.origin+'/')
  const disable='ga-disable-'+id
  let started=false, opener, timer
  function choice(){
    try{
      const value=JSON.parse(localStorage.getItem(key))
      if(value && value.until>Date.now() && ['yes','no'].includes(value.answer))return value
    }catch{}
    return null
  }
  function clearCookies(){
    for(const name of ['_ga','_ga_'+id.slice(2)]){
      for(const domain of ['', '; Domain=microworldhq.com']){
        document.cookie=name+'=; Max-Age=0; Path=/; Secure; SameSite=Lax'+domain
      }
    }
  }
  function stop(){
    window[disable]=true
    clearTimeout(timer)
    if(allowedPage)clearCookies()
    if(started)location.reload()
  }
  // Only known Micro World campaign labels may reach GA. Never pass a raw query string.
  function campaign(){
    const p=new URL(location.href).searchParams
    const source=p.get('utm_source'), medium=p.get('utm_medium'), placement=p.get('utm_content')
    if(!['youtube','instagram','facebook','tiktok','x'].includes(source) ||
       medium!==(source==='youtube'?'video':'social') ||
       p.get('utm_campaign')!=='micro_world' ||
       !['profile','post','description','comment'].includes(placement) ||
       ['utm_source','utm_medium','utm_campaign','utm_content'].some(k=>p.getAll(k).length!==1))return {}
    return {campaign_source:source,campaign_medium:medium,campaign_name:'micro_world',campaign_content:placement}
  }
  function observeStory(end,count){
    if(!end || !window.IntersectionObserver)return
    let reached=false, elapsed=0, since=document.hidden?null:performance.now(), wake
    const observer=new window.IntersectionObserver(entries=>{
      if(!document.hidden && entries.some(r=>r.isIntersecting))reached=true
      check()
    })
    function check(){
      clearTimeout(wake)
      const now=performance.now()
      if(since!==null)elapsed+=Math.max(0,now-since)
      since=document.hidden?null:now
      if(!reached || document.hidden)return
      if(elapsed<30000){wake=setTimeout(check,Math.ceil(30000-elapsed));return}
      observer.disconnect()
      document.removeEventListener('visibilitychange',check)
      count('article_engaged')
    }
    document.addEventListener('visibilitychange',check)
    observer.observe(end)
  }
  function observeFilm(frame,count){
    if(!frame || !new URL(frame.src).searchParams.has('enablejsapi'))return
    const videoId=new URL(frame.src).pathname.split('/').pop()
    let startedFilm=false,ended=false,watched=0,previous=null,poll,ready=false
    function attach(){
      if(window[disable] || choice()?.answer!=='yes' || !window.YT?.Player)return
      function sameFilm(api){
        try{return new URL(api.getVideoUrl()).searchParams.get('v')===videoId}catch{return false}
      }
      function clearSample(){previous=null}
      function sample(api){
        if(window[disable] || document.hidden || api.getPlayerState()!==1 || !sameFilm(api)){
          clearSample()
          return
        }
        if(!startedFilm){startedFilm=true;count('film_start')}
        const now=performance.now(), pos=api.getCurrentTime()
        if(previous){
          const seconds=(now-previous.now)/1000, advance=pos-previous.pos
          // Ignore skips, buffering, inactive tabs and long gaps between samples.
          if(seconds>0 && seconds<2.5 && advance>0 && advance<=seconds*api.getPlaybackRate()+0.5){
            watched+=Math.min(seconds,advance/api.getPlaybackRate())
          }
        }
        previous={now,pos}
        if(watched>=30){clearInterval(poll);poll=null;count('film_30s')}
      }
      function state(api,code){
        clearInterval(poll);poll=null;clearSample()
        if(code===1 && watched<30){
          poll=setInterval(()=>sample(api),1000)
          sample(api)
        }else if(code===0 && startedFilm && !ended && sameFilm(api)){
          ended=true
          count('film_end')
        }
      }
      try{
        new window.YT.Player(frame,{events:{
          onReady:({target:api})=>{
            ready=true
            frame.seekChapter=(t,play)=>{
              if(!ready || !sameFilm(api))return false
              try{
                clearSample()
                if(!play)api.pauseVideo()
                api.seekTo(t,true)
                if(play)api.playVideo()
                return true
              }catch{return false}
            }
            state(api,api.getPlayerState())
          },
          onStateChange:({target,data})=>state(target,data),
          onError:()=>{ready=false;clearInterval(poll)}
        }})
      }catch{ready=false}
      document.addEventListener('visibilitychange',clearSample)
    }
    if(window.YT?.Player){attach();return}
    window.onYouTubeIframeAPIReady=attach
    const loader=document.createElement('script')
    loader.async=true
    loader.referrerPolicy='origin'
    loader.src='https://www.youtube.com/iframe_api'
    document.head.append(loader)
  }
  function begin(until){
    if(!allowedPage)return
    clearTimeout(timer)
    timer=setTimeout(sync,Math.max(1,Math.min(86400000,until-Date.now()+1)))
    if(started)return
    started=true
    window[disable]=false
    window.dataLayer=window.dataLayer||[]
    function tag(){window.dataLayer.push(arguments)}
    window.gtag=tag
    let source=''
    try{
      const ref=new URL(document.referrer)
      if(ref.protocol==='https:' && /(^|\.)(google\.com|google\.co\.uk|bing\.com|youtube\.com|youtu\.be|facebook\.com|instagram\.com|tiktok\.com|x\.com|t\.co|microworldhq\.com)$/.test(ref.hostname)){
        source=ref.origin+'/'
      }
    }catch{}
    tag('consent','default',{analytics_storage:'denied',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'})
    tag('consent','update',{analytics_storage:'granted'})
    tag('js',new Date())
    // The Google configuration is the sole source of the initial page view.
    tag('set',{page_location:canonical,page_referrer:source,page_title:document.title})
    tag('config',id,{...campaign(),page_location:canonical,page_referrer:source,
      page_title:document.title,allow_google_signals:false,allow_ad_personalization_signals:false,
      cookie_expires:maxAge,cookie_update:false,cookie_flags:'SameSite=Lax;Secure'})
    function count(name){
      if(!window[disable] && choice()?.answer==='yes'){
        tag('event',name,{send_to:id,page_location:canonical,page_referrer:source})
      }
    }
    // Send event names only, never input values, mailto targets or arbitrary hrefs.
    const diagram=one('#cycle')||one('[data-diagram]')
    diagram?.addEventListener('input',()=>count('diagram_use'),{once:true})
    observeStory(one('.story > :last-child'),count)
    const transcript=one('#transcript')
    transcript?.addEventListener('toggle',function opened(){
      if(!transcript.open)return
      count('transcript_open')
      transcript.removeEventListener('toggle',opened)
    })
    document.addEventListener('mw-copy',()=>count('copy_link'))
    document.addEventListener('mw-share',()=>count('share'))
    document.addEventListener('click',e=>{
      const link=e.target.closest('a')
      if(!link)return
      if(link.hasAttribute('data-sec') || link.hasAttribute('data-chapter') || link.closest('.replay'))count('chapter_click')
      else if(link.closest('#business') && link.protocol==='mailto:')count('business_email_click')
      else if(link.closest('.subscribe'))count('subscribe_click')
      else if(link.closest('.share'))count('share_click')
      else if(['www.youtube.com','youtube.com','youtu.be'].includes(link.hostname))count('youtube_click')
      else if(link.origin===location.origin && /^\/videos\/[a-z0-9-]+\/$/.test(link.pathname))count('film_link_click')
    },true)
    const script=document.createElement('script')
    script.async=true
    script.referrerPolicy='origin'
    script.src='https://www.googletagmanager.com/gtag/js?id='+id
    document.head.append(script)
    observeFilm(one('#film'),count)
  }
  function display(show){
    panel.hidden=!show
    document.body.style.paddingBottom=show?(panel.offsetHeight+28)+'px':''
    document.documentElement.style.scrollPaddingBottom=document.body.style.paddingBottom
  }
  function sync(){
    const saved=choice()
    display(!saved && !!canonical && !location.pathname.startsWith('/privacy/'))
    if(saved?.answer==='yes')begin(saved.until)
    else if(started || saved?.answer==='no')stop()
  }
  for(const btn of all('[data-preferences]')){
    btn.hidden=false
    btn.onclick=()=>{
      opener=btn
      const current=choice()?.answer
      one('#metrics-current').textContent=current==='yes'?'Currently allowed':current==='no'?'Currently declined':''
      display(true)
      one('#metrics-heading').focus({preventScroll:true})
    }
  }
  for(const btn of all('[data-answer]',panel)){
    btn.onclick=()=>{
      const answer=btn.dataset.answer
      try{
        localStorage.setItem(key,JSON.stringify({answer,until:Date.now()+maxAge*1000}))
        if(choice()?.answer!==answer)throw Error()
      }catch{
        try{localStorage.removeItem(key)}catch{}
        stop()
        display(false)
        return
      }
      display(false)
      opener?.focus({preventScroll:true})
      if(answer==='yes')begin(choice().until)
      else stop()
    }
  }
  window.addEventListener('storage',e=>{if(!e.key||e.key===key)sync()})
  window.addEventListener('pageshow',e=>{if(e.persisted)sync()})
  window.addEventListener('resize',()=>{if(!panel.hidden)display(true)})
  sync()
}
if(one('#metrics'))setupMetrics(one('#metrics'))
const copy=one('#copy'),share=one('#share')
if(copy){
  const url=one('link[rel=canonical]').href
  copy.hidden=!navigator.clipboard
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(url);copy.textContent='Link copied';document.dispatchEvent(new Event('mw-copy'))}catch{copy.textContent='Copy from address bar'}}
  if(navigator.share){share.hidden=false;share.onclick=()=>navigator.share({url,title:document.title}).then(()=>document.dispatchEvent(new Event('mw-share'))).catch(()=>{})}
}
