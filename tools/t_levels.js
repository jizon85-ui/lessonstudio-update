const {chromium}=require('playwright');
(async()=>{
 const b=await chromium.launch();
 const errs=[];
 async function open(file,w,h){const p=await b.newPage({viewport:{width:w,height:h}});p.on('console',m=>{if(m.type()==='error')errs.push(file+': '+m.text());});p.on('pageerror',e=>errs.push(file+' PAGEERR '+e.message));await p.goto('file://'+require('path').resolve(file));await p.waitForTimeout(500);return p;}
 const info=p=>p.evaluate(()=>{const s=document.getElementById('stage');const top=document.getElementById('top');return {over:s.scrollHeight-s.clientHeight,xo:document.documentElement.scrollWidth-innerWidth,topH:top.offsetHeight,choices:document.querySelectorAll('#work .choice,#work .piece,#work .node,#work .target').length,small:[...document.querySelectorAll('button')].filter(x=>x.offsetParent&&!x.classList.contains('dot')&&(x.offsetWidth<55||x.offsetHeight<55)).map(x=>x.textContent.slice(0,8)+x.offsetWidth+'x'+x.offsetHeight)};});
 for(const file of process.argv.slice(2)){
  for(const [w,h] of [[1920,1080],[1280,800],[1180,820],[820,1180]]){
   const p=await open(file,w,h);const n=await p.evaluate(()=>window.LESSON.steps.length);
   for(let i=0;i<n;i++){
    for(const lv of [1,3,2]){await p.click('#lv button[data-lv="'+lv+'"]');await p.waitForTimeout(250);const r=await info(p);
     if(r.over>1||r.xo>0||r.small.length||(w>=1180&&r.topH>(w>=1900?110:90)))console.log(file,w+'x'+h,'step',i,'lv',lv,JSON.stringify(r));
}
    if(i<n-1)await p.click('#next');await p.waitForTimeout(150);
   }
   await p.close();
  }
 }
 console.log('errors',errs.length,errs.slice(0,8));
 await b.close();
})();
