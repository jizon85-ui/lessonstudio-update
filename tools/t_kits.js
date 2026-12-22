const {chromium}=require('playwright');
(async()=>{
 const [file,prefix,w,h,shot]=process.argv.slice(2);
 const b=await chromium.launch();const p=await b.newPage({viewport:{width:+w,height:+h},hasTouch:true});
 const errs=[];p.on('console',m=>{if(m.type()==='error')errs.push(m.text());});p.on('pageerror',e=>errs.push('PAGEERR '+e.message));
 await p.goto('file://'+file);await p.waitForTimeout(500);
 const S=await p.evaluate(()=>window.LESSON.steps.map(s=>s.data||{}));
 const done=()=>p.evaluate(()=>document.getElementById('next').classList.contains('go'));
 const info=()=>p.evaluate(()=>{const s=document.getElementById('stage');let small=0;document.querySelectorAll('#stage button').forEach(b=>{const r=b.getBoundingClientRect();if(r.width&&(r.width<55||r.height<55))small++;});
  return {over:s.scrollHeight-s.clientHeight,xo:document.documentElement.scrollWidth-innerWidth,k:document.documentElement.style.getPropertyValue('--k'),small,fallback:!!document.querySelector('.custom')&&/다 했어요/.test(document.querySelector('.custom').textContent)};});
 const tap=async(sel,text)=>{const l=text?p.locator(sel,{hasText:text}).first():p.locator(sel).first();await l.click();await p.waitForTimeout(60);};
 const acts=[
  async d=>{for(let i=0;i<3;i++)await p.locator('.kit-tile:not(.open)').first().click();await tap('.kit-row .card','바나나');await tap('.kit-row .card','사과');},
  async d=>{await tap('.kit-row .card','사탕');for(const w of d.want)await p.locator('.kit-row:not(.small) .card:not([disabled])',{hasText:w}).first().click();await tap('.bigbtn','계산하기');
            if(await p.locator('.bigbtn',{hasText:'2500원'}).count())await tap('.bigbtn','2500원');},
  async d=>{await tap('.bigbtn',d.steps[1].label);for(const s of d.steps)await tap('.bigbtn',s.label);},
  async d=>{const n=await p.locator('.kit-mem .card').count();
            for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){if(await done())return;const c=p.locator('.kit-mem .card');
              if(await c.nth(i).evaluate(e=>e.classList.contains('kit-still'))||await c.nth(j).evaluate(e=>e.classList.contains('kit-still')))continue;await c.nth(i).click();await c.nth(j).click();await p.waitForTimeout(30);}},
  async d=>{await tap('.kit-row .card','당근');for(const it of d.items.filter(i=>i.ok))await p.locator('.kit-row:not(.small) .card',{hasText:it.label}).first().click();},
  async d=>{await tap('.kit-row .card','시계');await tap('.kit-row .card','멈춘 시계');await tap('.kit-row .card','전구');await tap('.kit-row .card','텔레비전');},
  async d=>{for(let i=0;i<2;i++){await tap('.bigbtn','뽑기');await tap('.bigbtn','했어요');}},
  async d=>{await tap('.kit-row .card','나무');const sc=p.locator('.kit-scene');const bx=await sc.boundingBox();await p.mouse.click(bx.x+bx.width*0.3,bx.y+bx.height*0.4);
            await tap('.kit-row .card','꽃');await p.mouse.click(bx.x+bx.width*0.7,bx.y+bx.height*0.6);await p.waitForTimeout(60);await tap('.bigbtn','다 꾸몄어요');},
 ];
 let fail=0;
 for(let i=0;i<acts.length;i++){
  await p.waitForTimeout(350);const before=await info();
  try{await acts[i](S[i]);}catch(e){console.log(i,'ACT ERROR',e.message.split('\n')[0]);}
  await p.waitForTimeout(250);const ok=await done(),after=await info();
  if(!ok||before.fallback||after.over>4||after.xo>0||before.small)fail++;
  console.log(i,ok?'완료':'미완료',JSON.stringify(before),JSON.stringify(after));
  if(shot)await p.screenshot({path:prefix+'_'+i+'.png'});
  // 다시 하기 뒤에도 처음 상태로
  await p.click('#next');
 }
 console.log(w+'x'+h,'fail',fail,'errors',errs.length,errs.slice(0,4));
 await b.close();
})();
