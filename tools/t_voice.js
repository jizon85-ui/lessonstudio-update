// 음성 읽어주기 시험: 가짜 목소리 목록을 넣고, 어떤 목소리로 무엇을 읽는지 본다.
// 쓰는 법: node tools/t_voice.js <수업.html>
const {chromium}=require('playwright');const path=require('path'),fs=require('fs'),os=require('os');
// 시험에서만 say를 바깥에서 부를 수 있게 한 사본을 만든다
const SRC=path.join(os.tmpdir(),'t_voice_'+process.pid+'.html');fs.writeFileSync(SRC,fs.readFileSync(process.argv[2],'utf8').replace('function say(t){','window.__say=function(t){say(t);};\nfunction say(t){'));
const V=(name,local,lang)=>({name,voiceURI:name,localService:local,lang:lang||'ko-KR'});
const HEAMI=V('Microsoft Heami - Korean (Korean)',true),SUNHI=V('Microsoft SunHi Online (Natural) - Korean (Korea)',false),
 INJOON=V('Microsoft InJoon Online (Natural) - Korean (Korea)',false),GOOG=V('Google 한국의',false),YUNA=V('Yuna',true),YUNAE=V('Yuna (Enhanced)',true),
 EN=V('Microsoft David - English (United States)',true,'en-US'),AND=V('Korean South Korea',true,'ko_KR');
const SETS={edge:[EN,HEAMI,INJOON,SUNHI],chrome:[EN,HEAMI,GOOG],ipad:[EN,YUNA,YUNAE],android:[EN,AND],old:[EN,HEAMI],none:[EN],late:[]};
let fails=0;const ok=(n,c,x)=>{if(!c)fails++;console.log(c?'ok  ':'FAIL',n,c?'':JSON.stringify(x));};
async function open(b,set,opt){opt=opt||{};const ctx=await b.newContext({viewport:{width:1280,height:800}});const p=await ctx.newPage();const errs=[];
 p.on('pageerror',e=>errs.push(e.message));p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});
 await p.addInitScript(([voices,opt])=>{
  const log=window.__log=[];let q=[],lst=[];window.__voices=voices;window.__dead=opt.dead||[];window.__silent=opt.silent||[];
  if(opt.offline)Object.defineProperty(navigator,'onLine',{get:()=>false});
  window.SpeechSynthesisUtterance=function(t){this.text=t;this.rate=1;this.pitch=1;this.voice=null;this.lang='';};
  const ss={getVoices:()=>window.__voices,cancel(){q.forEach(u=>{u.__x=true;});q=[];log.push({cancel:1});},
   speak(u){q.push(u);const nm=u.voice?u.voice.name:'';
    setTimeout(()=>{if(u.__x)return;if(window.__silent.includes(nm))return;
     if(window.__dead.includes(nm)){log.push({err:nm,text:u.text});u.onerror&&u.onerror({error:'network'});return;}
     log.push({text:u.text,voice:nm,rate:u.rate,lang:u.lang});u.onstart&&u.onstart();setTimeout(()=>{if(!u.__x)u.onend&&u.onend();},5);},5);},
   addEventListener(t,f){lst.push(f);},__fire(){lst.forEach(f=>f());}};
  Object.defineProperty(window,'speechSynthesis',{value:ss,configurable:true});
 },[SETS[set],opt]);
 await p.goto('file://'+SRC);await p.waitForTimeout(300);
 const said=async(ms)=>{await p.evaluate(()=>{window.__log.length=0;});await p.click('#again');await p.waitForTimeout(ms||200);return (await p.evaluate(()=>window.__log)).filter(x=>x.text&&!x.err);};
 return {p,ctx,errs,said};}
(async()=>{const b=await chromium.launch();let t,s;
 // 목소리 고르기
 for(const [set,want] of [['edge','SunHi'],['chrome','Google'],['ipad','Enhanced'],['android','Korean South'],['old','Heami']]){
  t=await open(b,set);s=await t.said();ok(set+' picks '+want,s.length>0&&s.every(x=>x.voice.includes(want)),s);ok(set+' no errors',t.errs.length===0,t.errs);await t.ctx.close();}
 t=await open(b,'none');s=await t.said();ok('no korean voice: still speaks with ko-KR',s.length>0&&s[0].voice===''&&s[0].lang==='ko-KR',s);
 await t.p.click('#deco');ok('no korean voice: tip shown',(await t.p.textContent('#panel')).includes('한국어 목소리가 없어요'));await t.ctx.close();
 // 인터넷이 끊겼을 때
 t=await open(b,'edge',{offline:true});s=await t.said();ok('offline uses device voice',s.length>0&&s.every(x=>x.voice.includes('Heami')),s);await t.ctx.close();
 t=await open(b,'edge',{dead:[SUNHI.name,INJOON.name]});s=await t.said(600);ok('online voice fails -> device voice, nothing skipped',s.length>0&&s.every(x=>x.voice.includes('Heami')),s);
 const full=await t.p.evaluate(()=>window.__log.filter(x=>x.text&&!x.err).map(x=>x.text).join(' '));
 s=await t.said();ok('failed voice remembered',s.every(x=>x.voice.includes('Heami')),s);await t.ctx.close();
 t=await open(b,'edge',{silent:[SUNHI.name]});s=await t.said(5600);ok('silent online voice -> next voice after wait',s.length>0&&!s[0].voice.includes('SunHi'),s);await t.ctx.close();
 // 끊어 읽기·기호
 t=await open(b,'edge');
 const run=async(text)=>{await t.p.evaluate(()=>{window.__log.length=0;});await t.p.evaluate(text=>window.__say(text),text);await t.p.waitForTimeout(250);return (await t.p.evaluate(()=>window.__log)).filter(x=>x.text).map(x=>x.text);};
 await t.p.click('#stage');
 const has=await t.p.evaluate(()=>typeof window.__say);
 if(has!=='function'){ok('test hook',false,has);}
 else{
  let r=await run('잘했어요! 이제 다음 그림을 보세요. 무엇이 보이나요?');ok('splits sentences',r.length===3,r);
  r=await run('3 + 2 = ?');ok('math question',r.join(' ')==='3 더하기 2는 얼마일까요?',r);
  r=await run('5 − 2 = 3');ok('math minus',r.join(' ')==='5 빼기 2는 3',r);
  r=await run('4 × 2 = 8, 6 ÷ 3 = 2');ok('math times',r.join(' ')==='4 곱하기 2는 8, 6 나누기 3은 2',r);
  r=await run('🎯 오늘의 목표 · 전기가 통하는 물건(쇠, 구리)을 찾아요 ⭐');ok('symbols',r.join(' ')==='오늘의 목표, 전기가 통하는 물건, 쇠, 구리, 을 찾아요',r);
  r=await run('① 사과 → ② 배');ok('circled numbers',r.join(' ')==='1번 사과, 2번 배',r);
  r=await run('맞으면 ○표, 틀리면 ×표');ok('o x',r.join(' ')==='맞으면 동그라미표, 틀리면 가위표',r);
  r=await run('1~10까지 세어요. 50%');ok('range percent',r.join(' ')==='1에서 10까지 세어요. 50 퍼센트',r);
  r=await run('⭐🎉');ok('only symbols: silent',r.length===0,r);
  r=await run('우리 교실에는 종이를 버리는 파란 통과, 플라스틱을 버리는 노란 통과, 캔을 버리는 빨간 통과, 유리병을 버리는 초록 통이 있어요');ok('long sentence split at commas',r.length>=2&&r.every(x=>x.length<=70),r);
  r=await run('7');ok('single digit',r.join('')==='7',r);
 }
 // 목소리 단추
 await t.p.click('#deco');let names=await t.p.$$eval('#panel .vcs button',a=>a.map(x=>x.textContent+'|'+x.getAttribute('aria-pressed')));
 ok('voice buttons',names.join(',')==='★ 선희|true,★ 인준|false,혜미|false',names);
 await t.p.evaluate(()=>{window.__log.length=0;});await t.p.click('#panel .vcs button:nth-child(2)');await t.p.waitForTimeout(200);
 s=(await t.p.evaluate(()=>window.__log)).filter(x=>x.text);ok('pick voice plays sample',s.length===2&&s[0].voice.includes('InJoon'),s);
 await t.p.click('#panel .rowp:nth-last-child(2) button:nth-of-type(1)');await t.p.waitForTimeout(200);
 await t.p.reload();await t.p.waitForTimeout(300);s=await t.said();ok('voice and speed kept after reload',s.length>0&&s[0].voice.includes('InJoon')&&Math.abs(s[0].rate-0.76)<0.001,s);
 // 소리 끔
 await t.p.click('#snd');await t.p.evaluate(()=>{window.__log.length=0;});await t.p.click('#again');await t.p.waitForTimeout(150);
 ok('sound off: silent',(await t.p.evaluate(()=>window.__log)).filter(x=>x.text).length===0);ok('edge no errors',t.errs.length===0,t.errs);await t.ctx.close();
 // 목소리가 늦게 뜨는 기기
 t=await open(b,'late');await t.p.click('#deco');await t.p.evaluate(v=>{window.__voices=v;speechSynthesis.__fire();},SETS.chrome);await t.p.waitForTimeout(100);
 ok('late voices: panel refreshes',(await t.p.$$eval('#panel .vcs button',a=>a.length))===2);
 await t.p.click('#stage');s=await t.said();ok('late voices: picks Google',s.length>0&&s[0].voice.includes('Google'),s);
 await t.p.click('#deco');await t.p.screenshot({path:'/tmp/voice_panel.png'});await t.ctx.close();
 t=await open(b,'old');await t.p.click('#deco');ok('robotic only: tip shown',(await t.p.textContent('#panel')).includes('더 자연스러운 목소리'));
 for(const w of [360,768]){await t.p.setViewportSize({width:w,height:640});await t.p.click('#deco');await t.p.click('#deco');const r=await t.p.$eval('#panel',e=>{const r=e.getBoundingClientRect();return [r.left,r.right,r.bottom,innerWidth,innerHeight];});ok('panel fits '+w,r[0]>=0&&r[1]<=r[3]+1&&r[2]<=r[4]+1,r);}
 await t.ctx.close();
 await b.close();fs.unlinkSync(SRC);console.log(fails?fails+' FAILED':'all ok');process.exit(fails?1:0);})();
