const $=id=>document.getElementById(id), dialog=document.querySelector('dialog')
const base='/api/matches/demo/'
let session=JSON.parse(sessionStorage.user||'null'), balls=JSON.parse(localStorage.balls||'[]')
let last=()=>balls[0], signup=false, live=false, messages=new Map()
let tabAlerts=false
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
function account(){
 $('account').textContent=session?session.user.name+' · Sign out':'Sign in'
}
account()
$('account').onclick=()=>{
 if(session){api('logout',{}).catch(()=>$('error').textContent='Signed out locally. Session could not be revoked.');session=null;sessionStorage.removeItem('user');account();render()}
 else dialog.showModal()
}
$('close').onclick=()=>dialog.close()
$('switch').onclick=()=>{
 signup=!signup
 const name=$('auth').elements.name
 $('auth').elements.password.autocomplete=signup?'new-password':'current-password'
 name.hidden=!signup;name.required=signup
 $('title').textContent=signup?'Create an account':'Sign in'
 $('switch').textContent=signup?'Sign in':'Create an account'
 $('problem').textContent=''
}
async function api(path,data){
 const res=await fetch(path.startsWith('/')?path:base+path,{
 method:data?'POST':'GET',body:JSON.stringify(data),
 headers:{'Content-Type':'application/json',Authorization:'Bearer '+(session?.token||'')}})
 if(!res.ok){
 if(res.status===401&&session){session=null;account();sessionStorage.clear();dialog.showModal()}
 throw Error(await res.text())
 }
 return res.json()
}
$('auth').onsubmit=async e=>{
 e.preventDefault()
 try{
 session=await api('/api/auth/'+(signup?'signup':'login'),Object.fromEntries(new FormData(e.target)))
 sessionStorage.user=JSON.stringify(session);account();dialog.close();e.target.reset();render()
 }catch(err){$('problem').textContent=err.message}
}
function chip(v){
 const name={W:'Wicket',Wd:'Wide',Nb:'No ball'}[v]||v+' runs'
 return '<span class="chip c'+v+'" role="img" aria-label="'+name+'">'+v+'</span>'
}
function key(b){return 'pick:'+session?.user.email+':'+b.next.join('-')}
function recap(data){
 if(!data||data.innings<Number($('recap').dataset.innings||0))return
 $('recap').dataset.innings=data.innings
 $('recapTitle').textContent='Innings '+data.innings+(data.ai?' · AI highlights':' · Highlights')
 $('highlights').innerHTML=data.highlights.map(line=>'<li>'+esc(line)+'</li>').join('')
 $('recap').hidden=false
 localStorage.recap=JSON.stringify(data)
}
function render(){
 const b=last()
 if(!b)return
 localStorage.balls=JSON.stringify(balls)
 $('innings').textContent='Innings '+b.innings
 $('score').innerHTML=b.team+' batting<br><strong>'+b.runs+'/'+b.wickets+'</strong> '+b.overs+' overs<p>Run rate '+b.rate.toFixed(2)+(b.target?' · Target '+b.target:'')+' · Over '+b.over+' · '+b.overRuns+' runs</p>'+b.recent.map(chip).join('')
 $('batters').textContent=b.ended?'Innings complete':(b.batting||[]).map((n,i)=>n+(i?'':' *')+'  '+(b.stats[n]||0)).join('     ·     ')
 $('feed').innerHTML=balls.map(x=>'<div class="line"><span>'+x.overs+'</span>'+chip(x.outcome)+'<span>'+esc(x.commentary)+'</span><small>'+x.runs+'/'+x.wickets+'</small></div>').join('')
 $('next').textContent='Innings '+b.next[0]+' · Over '+b.next[1]+' · How many runs?'
 const picked=localStorage.getItem(key(b))
 for(const btn of $('choices').children){
 btn.disabled=!!picked||!live
 btn.setAttribute('aria-pressed',String(picked===btn.textContent))
 btn.classList.toggle('selected',picked===btn.textContent)
 }
 $('pick').textContent=picked?'Locked in · '+picked+' runs':'Exact +10 · Adjacent +3'
}
$('choices').onclick=async e=>{
 if(e.target.tagName!=='BUTTON')return
 if(!session)return dialog.showModal()
 const b=last(), [innings,over]=b.next,bucket=e.target.textContent,k=key(b)
 try{await api('predictions',{innings,over,bucket});localStorage.setItem(k,bucket);render()}
 catch(err){$('pick').textContent=err.message}
}
function board(data){
 $('leaders').innerHTML=data.map((r,i)=>'<div>'+(i+1)+'. '+esc(r.name)+' · '+r.points+' pts</div>').join('')||'Scores appear after a predicted over.'
}
function chat(list){
 list.forEach(m=>messages.set(m.id,m))
 const sorted=[...messages.values()].sort((a,b)=>a.id-b.id).slice(-50)
 messages=new Map(sorted.map(m=>[m.id,m]))
 const log=$('messages')
 if(!sorted.length){log.textContent='Be the first to cheer.';return}
 if(!log.children.length)log.textContent=''
 for(const row of [...log.children])if(!messages.has(Number(row.dataset.id)))row.remove()
 sorted.forEach((m,i)=>{
  if(log.children[i]?.dataset.id===String(m.id))return
  const row=document.createElement('div')
  row.dataset.id=m.id
  row.innerHTML='<b>'+esc(m.name)+'</b> '+esc(m.text)
  log.insertBefore(row,log.children[i]||null)
 })
 $('messages').scrollTop=$('messages').scrollHeight
}
for(const id of ['chat','ask']){
 $(id).onsubmit=async e=>{
 e.preventDefault()
 if(!session)return dialog.showModal()
 const input=$(id).querySelector('input'),out=$(id==='ask'?'answer':'error')
 out.textContent=id==='ask'?'Checking scorecard…':'Sending…'
 try{
 const result=await api(id,{[id==='ask'?'question':'text']:input.value})
 out.textContent=result.answer||'';input.value=''
 }catch(err){out.textContent=err.message}
 }
}
$('sample').onclick=()=>{$('ask').querySelector('input').value=$('sample').textContent;$('ask').requestSubmit()}
const Voice=window.SpeechRecognition||window.webkitSpeechRecognition
if(Voice){
 $('mic').hidden=false
 $('mic').onclick=()=>{
 const voice=new Voice()
 voice.lang='en-IN';voice.onresult=e=>{$('ask').querySelector('input').value=e.results[0][0].transcript;$('ask').requestSubmit()}
 voice.onerror=()=>$('answer').textContent='Voice unavailable. Type your question.'
 voice.start()
 }
}
recap(JSON.parse(localStorage.recap||'null'))
render()
async function connect(){
 try{
 const m=(await api('/api/matches')).matches[0]
 $('mode').textContent=m.aiCommentary?'AI commentary':m.aiEnabled?'Local · '+m.aiStatus:'Local rules'
 recap(m.summary)
 if(!last()||last().seq>m.latest.seq){
 balls=(await api('balls?since='+Math.max(0,m.latest.seq-16))).balls.reverse().slice(0,16)
 render()
 }
 const ws=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws?matchId=demo&since='+last().seq)
 function sync(){
 live=last().seq>=m.latest.seq
 $('status').textContent=live?'● Live':'Catching up…'
 render()
 }
 ws.onopen=()=>{
 sync()
 api('leaderboard').then(x=>board(x.leaderboard)).catch(()=>$('leaders').textContent='Unavailable')
 api('chat').then(x=>chat(x.messages)).catch(()=>$('error').textContent='History unavailable')
 }
 ws.onmessage=e=>{
 const x=JSON.parse(e.data)
 if(x.type==='ball'){
 $('mode').textContent=x.ai?'AI commentary':'Local rules'
 if(x.seq!==last().seq+1)return ws.close()
 if(tabAlerts&&live&&x.seq>m.latest.seq&&x.outcome==='W'&&Notification.permission==='granted'){
  navigator.serviceWorker.ready.then(reg=>reg.showNotification('Wicket! '+x.team+' '+x.runs+'/'+x.wickets,{
   body:x.batter+' is out at '+x.overs+' overs.',tag:'wicket-'+x.seq,icon:'/icon.svg'
  })).catch(()=>$('alertState').textContent='Browser notification unavailable.')
 }
 balls=[x,...balls.slice(0,15)]
 if(x.seq>=m.latest.seq||x.seq%100===0)sync()
 }else if(x.type==='summary'){
 recap(x)
 }else if(x.type==='chat')chat([x])
 else if(x.type==='board')board(x.leaderboard)
 else if(x.type==='comment'){
 const item=balls.find(b=>b.seq===x.seq)
 if(item){item.commentary=x.commentary;item.ai=true;$('mode').textContent='AI commentary';render()}
 }
 }
 ws.onclose=retry
 }catch{retry()}
}
function retry(){
 live=false;$('status').textContent=last()?'Offline · saved':'Retrying…';render();setTimeout(connect,1800)
}
connect()

async function configureAlerts(){
 if(!('serviceWorker' in navigator))return
 await navigator.serviceWorker.register('/sw.js')
 if(!('PushManager' in window)||!('Notification' in window))return
 const registration=await navigator.serviceWorker.ready
 const toggle=$('alerts'),state=$('alertState')
 const {publicKey}=await api('push')
 const bytes=atob(publicKey.replaceAll('-','+').replaceAll('_','/')+'='.repeat((4-publicKey.length%4)%4))
 const key=Uint8Array.from(bytes,c=>c.charCodeAt(0))
 if(key.length!==65||key[0]!==4)throw Error('Invalid push configuration')
 let sub=await Promise.race([
  registration.pushManager.getSubscription().catch(()=>null),
  new Promise(resolve=>setTimeout(()=>resolve(null),4000))
 ])
 const matchesKey=s=>{
  const existing=s?.options?.applicationServerKey
  return !existing||(existing.byteLength===key.length&&new Uint8Array(existing).every((v,i)=>v===key[i]))
 }
 if(sub&&!matchesKey(sub)){
  await sub.unsubscribe()
  sub=null
 }
 function label(){
  toggle.textContent=tabAlerts?'Disable tab alerts':sub?'Disable wicket alerts':'Enable wicket alerts'
  toggle.setAttribute('aria-pressed',String(!!sub||tabAlerts))
 }
 label()
 toggle.hidden=false
 toggle.onclick=async()=>{
  if(tabAlerts){tabAlerts=false;label();state.textContent='Wicket alerts disabled.';return}
  if(!session)return dialog.showModal()
  toggle.disabled=true
  let created,timer
  try{
   if(sub){
    const old=sub
    await old.unsubscribe()
    sub=null
    await api('push',{subscription:old,remove:true})
    state.textContent='Wicket alerts disabled.'
    return
   }
   // Request permission directly from the user's click. The key is already loaded.
   if(Notification.permission==='default'){
    if(await Notification.requestPermission()==='granted'){
     state.textContent='Permission granted. Select Enable wicket alerts again to subscribe.'
     return
    }
   }
   if(Notification.permission!=='granted'){
    state.textContent='Allow notifications for this site in your browser settings.'
    return
   }
   const pending=registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key})
   state.textContent='Connecting to the browser push service…'
   created=await Promise.race([pending,new Promise((_,reject)=>{
    timer=setTimeout(()=>reject(Error('Push service timed out')),20000)
   })])
   clearTimeout(timer)
   await api('push',{subscription:created})
   sub=created
   state.textContent='Background wicket alerts enabled on this browser.'
  }catch(err){
   if(created)await created.unsubscribe().catch(()=>{})
   if(!sub&&Notification.permission==='granted'){
    tabAlerts=true
    state.textContent='Background push unavailable. Alerts work in this tab. Disable tab alerts to retry.'
   }else state.textContent='Could not update alerts. Check your connection and site permissions.'
  }finally{clearTimeout(timer);label();toggle.disabled=false}
 }
}
configureAlerts().catch(()=>{if(navigator.onLine)$('alertState').textContent='Push setup unavailable. Reload to retry.'})
