const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const ctx=await b.newContext({viewport:{width:1280,height:800}});const p=await ctx.newPage();const errs=[];
p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});p.on('pageerror',e=>errs.push('PAGEERR '+e.message));
await p.goto('file://'+require('path').resolve(process.argv[2]));await p.waitForTimeout(400);
const ev=(f,a)=>p.evaluate(f,a);const ok=(n,c)=>console.log(c?'ok  ':'FAIL',n);
const n=await ev(()=>LESSON.steps.length);
for(let i=0;i<n-1;i++)await p.click('#next');
await p.click('#lv button[data-lv="1"]');await p.waitForTimeout(200);
ok('quiz lv1 2 questions',(await ev(()=>document.querySelector('.qhead').textContent)).endsWith('/ 2'));
ok('lv1 two choices',await ev(()=>document.querySelectorAll('#work .choice').length)===2);
ok('level message',(await ev(()=>document.getElementById('fb').textContent)).includes('쉽게'));
await ev(()=>{[...document.querySelectorAll('#work .choice')].find(x=>!x._ok).click()});
ok('lv1 peek after 1 wrong',await ev(()=>document.querySelectorAll('.peek').length)===1);
await ev(()=>{[...document.querySelectorAll('#work .choice')].find(x=>x._ok).click()});await p.waitForTimeout(100);
ok('fx burst on correct',await ev(()=>document.getElementById('fx').children.length)===8);
await p.click('#lv button[data-lv="3"]');await p.waitForTimeout(200);
ok('lv3 all questions',(await ev(()=>document.querySelector('.qhead').textContent)).endsWith('/ '+await ev(()=>LESSON.steps[LESSON.steps.length-1].questions.length)));
const nc=await ev(()=>document.querySelectorAll('#work .choice').length);
for(let k=0;k<nc-1;k++)await ev(()=>{[...document.querySelectorAll('#work .choice')].find(x=>!x._ok&&!x.classList.contains('no')).click()});
ok('lv3 no peek',await ev(()=>document.querySelectorAll('.peek').length)===0);
// finish quiz
for(let q=0;q<6;q++){await ev(()=>{const c=[...document.querySelectorAll('#work .choice')].find(x=>x._ok);if(c)c.click()});await p.waitForTimeout(80);await ev(()=>{const c=[...document.querySelectorAll('#work .bigbtn')].find(x=>/다음 문제|마무리/.test(x.textContent));if(c)c.click()});await p.waitForTimeout(80);}
ok('finish screen',await ev(()=>!!document.querySelector('.finish .stars')));
ok('stars 1',(await ev(()=>document.getElementById('stars').textContent))==='⭐ 2');
await p.waitForTimeout(300);await p.screenshot({path:'/tmp/fin.png'});
await p.waitForTimeout(3300);ok('fx cleaned',await ev(()=>document.getElementById('fx').children.length)===0);
// theme
await p.click('#deco');await p.click('#panel .ths button:nth-child(5)');
ok('theme changed',(await ev(()=>document.documentElement.style.getPropertyValue('--main')))==='#b0336a');
await p.click('#panel .rowp button:nth-child(2)');
await p.click('#stage');ok('panel closes',await ev(()=>!document.getElementById('panel').classList.contains('show')));
await p.reload();await p.waitForTimeout(400);
ok('theme kept',(await ev(()=>document.documentElement.style.getPropertyValue('--main')))==='#b0336a');
ok('level kept',await ev(()=>document.querySelector('#lv button[data-lv="3"]').getAttribute('aria-pressed'))==='true');
// fx off
await ev(()=>{const c=[...document.querySelectorAll('#work .choice')].find(x=>x._ok);c.click()});
ok('fx off',await ev(()=>document.getElementById('fx').children.length)===0);
// sort lv1 wrong -> bin peek ; go to sort step
const si=await ev(()=>LESSON.steps.findIndex(s=>s.engine==='sort'));
await ev(i=>document.querySelectorAll('.dot')[i].click(),si);await p.click('#lv button[data-lv="1"]');await p.waitForTimeout(200);
await ev(()=>{const pc=document.querySelector('.tray .piece');pc.click();const z=[...document.querySelectorAll('.bin')].find(z=>z.dataset.id!==String(pc._it.bin));z.click();});
ok('sort peek bin',await ev(()=>document.querySelectorAll('.bin.peek').length)===1);
const ci=await ev(()=>LESSON.steps.findIndex(s=>s.engine==='connect'));
await ev(i=>document.querySelectorAll('.dot')[i].click(),ci);await p.waitForTimeout(200);
await ev(()=>{const a=document.querySelector('.node[data-side=a]');const bb=[...document.querySelectorAll('.node[data-side=b]')].find(x=>x.dataset.i!==a.dataset.i);
 const fire=(e,t)=>{const r=e.getBoundingClientRect();e.dispatchEvent(new PointerEvent(t,{bubbles:true,pointerId:1,clientX:r.left+5,clientY:r.top+5}))};fire(a,'pointerdown');fire(a,'pointerup');fire(bb,'pointerdown');fire(bb,'pointerup');});
ok('connect peek',await ev(()=>document.querySelectorAll('.node.peek').length)===1);
await p.screenshot({path:'/tmp/peek.png'});
// high contrast
await ev(()=>{});
console.log('errors',errs);await b.close();})();
