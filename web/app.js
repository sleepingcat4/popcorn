'use strict';
const $=s=>document.querySelector(s);
const params=new URLSearchParams(location.search);
const state={q:params.get('q')||'',source:['all','threads','yappy','kwai','pinterest'].includes(params.get('source'))?params.get('source'):'all',kind:['all','image','video'].includes(params.get('type'))?params.get('type'):'all',category:params.get('topic')||'',sort:['relevance','recent','popular','quality'].includes(params.get('sort'))?params.get('sort'):'relevance',page:0,busy:false,more:false,request:0};
let controller,timer,suggestTimer,stats,lastFocus,currentViewer;
function qualityText(q){return q?.status==='scored'?'Experimental quality · '+Math.round(q.score)+'/100':q?.status==='failed'?'Quality unavailable':q?.status==='queued'||q?.status==='working'?'Quality scoring…':'Not scored';}

const nice=s=>s.replace(/[_-]+/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
const number=n=>new Intl.NumberFormat().format(n);
function el(tag,className,text){const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;}
function syncControls(){
 if(state.source==='yappy'){if(state.category!=='exciting')state.category='';if(state.kind==='image')state.kind='video';}$('#topics').hidden=state.source==='yappy'&&!stats?.excitement?.enabled;document.querySelectorAll('[data-category]').forEach(b=>{b.hidden=state.source==='yappy'&&!['','exciting'].includes(b.dataset.category);});
 $('#source').value=state.source;$('#query').value=state.q;$('#clear-query').hidden=!state.q;$('#sort').value=state.sort;
 document.querySelectorAll('[data-kind]').forEach(b=>{const on=b.dataset.kind===state.kind;b.classList.toggle('active',on);b.setAttribute('aria-pressed',String(on));});
 document.querySelectorAll('[data-category]').forEach(b=>{const on=b.dataset.category===state.category;b.classList.toggle('active',on);b.setAttribute('aria-pressed',String(on));});
 const query=new URLSearchParams();if(state.q)query.set('q',state.q);if(state.source!=='all')query.set('source',state.source);if(state.kind!=='all')query.set('type',state.kind);if(state.category)query.set('topic',state.category);if(state.sort!=='relevance')query.set('sort',state.sort);history.replaceState(null,'',location.pathname+(query.size?'?'+query:''));paintCollectionProgress();
}
function duration(n){if(!n||!Number.isFinite(n))return 'Video';const seconds=Math.round(n);return Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');}
function openViewer(item,button){
 lastFocus=button;currentViewer=item.id;const container=$('#viewer-media');container.replaceChildren();let media;
 if(item.type==='video'){media=el('video');media.controls=true;media.playsInline=true;media.preload='metadata';media.setAttribute('controlslist','nodownload noremoteplayback');media.disablePictureInPicture=true;media.disableRemotePlayback=true;}
 else{media=el('img');media.draggable=false;media.alt=item.caption?item.caption.slice(0,200):'Image from the collection';}
 media.src=item.media_url;container.append(media,el('span','viewer-watermark','PopCorn · Sleeping AI'));$('#viewer-kind').textContent=(item.type==='video'?'VIDEO':'IMAGE')+' · '+({yappy:'Yappy',kwai:'Kwai',pinterest:'Pinterest'}[item.source]||'Threads')+' · '+nice(item.category);$('#viewer-title').textContent=item.type==='video'?'Video':'Image';$('#viewer-caption').textContent=item.caption||'No caption was included in the source metadata.';
 const facts=[];if(item.width&&item.height)facts.push(item.width+' × '+item.height);if(item.duration)facts.push(duration(item.duration));if(item.published){const date=new Date(item.published);if(!Number.isNaN(date.valueOf()))facts.push(date.toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'}));}$('#viewer-facts').textContent=facts.join(' · ');
 $('#viewer-quality').hidden=!stats?.quality?.enabled;if(stats?.quality?.enabled){$('#viewer-quality').textContent=qualityText(item.quality)+' · Technical estimate; video motion and aesthetic appeal are not assessed.';fetch('/api/quality/'+item.id).then(r=>r.ok?r.json():null).then(q=>{if(q&&currentViewer===item.id)$('#viewer-quality').textContent=qualityText(q)+' · Experimental spatial quality; not a human rating.';}).catch(()=>{});}$('#viewer').showModal();
}
function closeViewer(){currentViewer=null;const video=$('#viewer-media video');if(video){video.pause();video.removeAttribute('src');video.load();}$('#viewer-media').replaceChildren();if($('#viewer').open)$('#viewer').close();lastFocus?.focus();}
function card(item){
 const article=el('article','media-card');const button=el('a','media-button');button.href='/view/'+item.id;button.setAttribute('aria-label',(item.type==='video'?'Play video':'View image'));
 if(item.type==='image'){
  const image=el('img');image.loading='lazy';image.draggable=false;image.decoding='async';image.referrerPolicy='no-referrer';image.alt=item.caption?item.caption.slice(0,180):'Collection image';if(item.width&&item.height){image.width=item.width;image.height=item.height;}image.src=item.media_url;
  image.addEventListener('error',()=>{button.replaceChildren(el('span','media-unavailable','Media temporarily unavailable'));},{once:true});button.append(image);
 }else{
  const preview=el('div','video-preview'+(item.width>item.height?' landscape':''));preview.append(el('span','play-symbol','▶'));if(item.caption)preview.append(el('span','video-caption',item.caption.slice(0,160)));button.append(preview,el('span','duration',duration(item.duration)));
 }
 button.addEventListener('contextmenu',event=>event.preventDefault());button.addEventListener('click',event=>{if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey||event.button!==0)return;event.preventDefault();openViewer(item,button);});const info=el('div','card-info');if(item.caption)info.append(el('p','card-caption',item.caption));const quality=el('span','quality-badge',qualityText(item.quality));quality.dataset.qualityFor=item.id;quality.hidden=!item.quality;quality.title='Experimental technical-quality estimate, not a human or aesthetic rating. Video motion is not assessed.';info.append(quality);if(item.excitement)info.append(el('span','quality-badge','Visual excitement · '+Math.round(item.excitement.score)+'/100 · experimental'));info.append(el('span','card-tag',({yappy:'Yappy',kwai:'Kwai',pinterest:'Pinterest'}[item.source]||'Threads')+' · '+nice(item.category)));article.append(button,info);return article;
}
async function load(reset=true){
 if(!reset&&state.busy)return;
 if(reset){state.page=0;controller?.abort();}
 const id=++state.request;controller=new AbortController();state.busy=true;$('#loading').hidden=false;$('#load-more').hidden=true;$('#error').hidden=true;$('#empty').hidden=true;syncControls();
 const query=new URLSearchParams({q:state.q,source:state.source,kind:state.kind,category:state.category,sort:state.sort,page:String(state.page),size:'30'});
 try{
  const response=await fetch('/api/search?'+query,{signal:controller.signal});if(!response.ok)throw new Error('Search unavailable');const data=await response.json();if(id!==state.request)return;if(data.quality&&stats){stats.quality=data.quality;paintCollectionProgress();}
  if(reset)$('#results').replaceChildren();const fragment=document.createDocumentFragment();data.items.forEach(item=>fragment.append(card(item)));$('#results').append(fragment);state.more=data.has_more;
  $('#results-heading').textContent=state.q?'A moment for “'+state.q+'”.':state.category?nice(state.category)+', a little closer.':'A fresh perspective.';
  $('#result-count').textContent=(data.limited?'Top matches · ':number(data.total)+' '+(state.kind==='video'?'videos':state.kind==='image'?'images':'moments')+' · ')+(state.q?'Matched by caption or topic':stats?number(stats.total)+' indexed in the collection':'Explore the collection');$('#empty').hidden=!(reset&&data.items.length===0);$('#load-more').hidden=!state.more;
 }catch(error){if(error.name!=='AbortError'&&id===state.request)$('#error').hidden=false;}
 finally{if(id===state.request){state.busy=false;$('#loading').hidden=true;}}
}
async function getSuggestions(){
 const value=$('#query').value.trim();if(value.length<2){$('#suggestions').replaceChildren();return;}
 try{const response=await fetch('/api/suggest?'+new URLSearchParams({q:value,source:state.source,kind:state.kind}));if(!response.ok)return;const data=await response.json();if($('#query').value.trim()!==value)return;const prefix=value.replace(/[^\s]*$/,'');$('#suggestions').replaceChildren(...data.suggestions.map(word=>{const option=el('option');option.value=prefix+word;return option;}));}catch{}
}
$('#search-form').addEventListener('submit',event=>{event.preventDefault();clearTimeout(timer);clearTimeout(suggestTimer);state.q=$('#query').value.trim();if(window.matchMedia('(max-width: 720px)').matches)$('#query').blur();load();});
$('#clear-query').addEventListener('click',()=>{clearTimeout(timer);clearTimeout(suggestTimer);state.q='';$('#suggestions').replaceChildren();load();$('#query').focus();});
$('#query').addEventListener('input',event=>{$('#clear-query').hidden=!$('#query').value;clearTimeout(timer);if(event.isComposing)return;clearTimeout(suggestTimer);suggestTimer=setTimeout(getSuggestions,250);timer=setTimeout(()=>{state.q=$('#query').value.trim();load();},600);});
document.querySelectorAll('[data-kind]').forEach(button=>button.addEventListener('click',()=>{state.kind=button.dataset.kind;load();}));
$('#source').addEventListener('change',()=>{clearTimeout(timer);state.q=$('#query').value.trim();state.source=$('#source').value;load();});
$('#sort').addEventListener('change',()=>{state.sort=$('#sort').value;load();});
$('#topics').addEventListener('click',event=>{const button=event.target.closest('[data-category]');if(!button)return;state.category=button.dataset.category;load();});
$('#load-more').addEventListener('click',()=>{state.page++;load(false);});$('#retry').addEventListener('click',()=>load(state.page===0));
$('#reset').addEventListener('click',()=>{state.q='';state.source='all';state.category='';state.kind='all';load();});$('#viewer-media').addEventListener('contextmenu',event=>event.preventDefault());$('#close-viewer').addEventListener('click',closeViewer);$('#viewer').addEventListener('cancel',event=>{event.preventDefault();closeViewer();});$('#viewer').addEventListener('click',event=>{if(event.target===$('#viewer'))closeViewer();});
function paintCollectionProgress(){
 if(!stats)return;const excitement=stats.excitement;$('#excitement-coverage').hidden=state.category!=='exciting'||!excitement?.enabled;if(!$('#excitement-coverage').hidden)$('#excitement-coverage').textContent='Exciting · experimental · '+number(excitement.scored)+' items analyzed. Visual energy and drama from sampled frames; no motion analysis or human ratings.';const quality=stats.quality;$('#quality-coverage').hidden=!quality?.enabled;if(quality?.enabled)$('#quality-coverage').textContent='Experimental quality · '+number(quality.scored)+' / '+number(stats.total)+' scored. Unscored items remain unrated; video motion and aesthetic appeal are not assessed.';$('#collection-label').textContent=number(stats.counts.image||0)+' IMAGES · '+number(stats.counts.video||0)+' VIDEOS';const collections=['yappy','kwai','pinterest'].filter(name=>stats.sources?.[name]);$('#collection-progress').hidden=!collections.length;$('#collection-progress').textContent=collections.map(name=>{const c=stats.sources[name],delayed=c.last_checked&&Date.now()/1000-c.last_checked>9000;return ({yappy:'Yappy',kwai:'Kwai',pinterest:'Pinterest'}[name])+' · '+number(c.total)+' / '+number(c.target)+' uploaded '+(name==='pinterest'?'images':'videos')+' indexed'+(c.complete?' · Collection complete':delayed?' · Collection in progress · Refresh delayed':' · Collection in progress · Refreshes hourly');}).join('  |  ');
}
async function refreshCollectionStats(){try{const response=await fetch('/api/stats');if(response.ok){stats=await response.json();paintCollectionProgress();}}catch{}}
async function start(){
 try{const response=await fetch('/api/stats');if(!response.ok)throw new Error();stats=await response.json();if(stats.excitement?.enabled){const button=el('button','topic','Exciting · experimental');button.dataset.category='exciting';button.setAttribute('aria-pressed','false');$('#topics').append(button);}const entries=Object.entries(stats.categories).filter(([name])=>name!=='general').sort((a,b)=>b[1]-a[1]).slice(0,9);for(const [name] of entries){const button=el('button','topic',nice(name));button.dataset.category=name;button.setAttribute('aria-pressed','false');$('#topics').append(button);}if(state.category&&state.category!=='exciting'&&!entries.some(([name])=>name===state.category)){const button=el('button','topic',nice(state.category));button.dataset.category=state.category;$('#topics').append(button);}$('#collection-label').textContent=number(stats.counts.image||0)+' IMAGES · '+number(stats.counts.video||0)+' VIDEOS';paintCollectionProgress();}catch{}
 syncControls();load();
}
start();
setInterval(()=>{if(!document.hidden)refreshCollectionStats();},300000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshCollectionStats();});

async function refreshVisibleQuality(){
 if(document.hidden||!stats?.quality?.enabled)return;const nodes=[...document.querySelectorAll('[data-quality-for]')].slice(-60);const ids=nodes.map(n=>n.dataset.qualityFor);if(currentViewer&&!ids.includes(currentViewer))ids.unshift(currentViewer);if(!ids.length)return;
 try{const response=await fetch('/api/quality?'+new URLSearchParams({ids:ids.slice(0,60).join(',')}));if(!response.ok)return;const data=await response.json();for(const node of nodes){const q=data.items[node.dataset.qualityFor];if(q){node.hidden=false;node.textContent=qualityText(q);}}if(currentViewer&&data.items[currentViewer])$('#viewer-quality').textContent=qualityText(data.items[currentViewer])+' · Experimental spatial quality; not a human rating.';if(data.stats){stats.quality=data.stats;paintCollectionProgress();}}catch{}
}
setInterval(refreshVisibleQuality,15000);
