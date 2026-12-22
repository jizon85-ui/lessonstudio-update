const {chromium}=require('playwright');const path=require('path');
const med=a=>{a=[...a].sort((x,y)=>x-y);return a[Math.floor(a.length/2)]};
(async()=>{const html=process.argv[2];const R=+process.argv[3]||7;const b=await chromium.launch();
const res={fcp:[],load:[],step:[],stepmax:[],frames:[],gap:[],layout:[],style:[],paintless:[]};
for(let r=0;r<R;r++){const ctx=await b.newContext({viewport:{width:1280,height:800}});const p=await ctx.newPage();
 const c=await ctx.newCDPSession(p);await c.send('Emulation.setCPUThrottlingRate',{rate:6});await c.send('Performance.enable');
 await p.goto('file://'+path.resolve(html),{waitUntil:'load'});
 await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
 const t=await p.evaluate(()=>{const n=performance.getEntriesByType('navigation')[0];const f=performance.getEntriesByName('first-contentful-paint')[0];return {fcp:f?f.startTime:-1,load:n.loadEventEnd}});
 res.fcp.push(t.fcp);res.load.push(t.load);
 const m0=await c.send('Performance.getMetrics');
 const st=await p.evaluate(async()=>{const out=[];const n=LESSON.steps.length;const raf=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  for(let k=0;k<2;k++)for(let i=0;i<n;i++){const j=(i+1)%n;const t0=performance.now();document.querySelectorAll('.dot')[j].click();await raf();out.push(performance.now()-t0);await new Promise(r=>setTimeout(r,120));}
  return out;});
 const m1=await c.send('Performance.getMetrics');const g=(m,k)=>m.metrics.find(x=>x.name===k).value;
 res.layout.push((g(m1,'LayoutDuration')-g(m0,'LayoutDuration'))*1000);res.style.push((g(m1,'RecalcStyleDuration')-g(m0,'RecalcStyleDuration'))*1000);
 res.step.push(med(st));res.stepmax.push(Math.max(...st));
 const fr=await p.evaluate(async()=>{const ok=[...document.querySelectorAll('#work .choice')].find(x=>x._ok);if(ok)ok.click();
  let n=0,last=performance.now(),gap=0;const end=last+2000;return await new Promise(r=>{function f(t){n++;gap=Math.max(gap,t-last);last=t;if(t<end)requestAnimationFrame(f);else r({n,gap});}requestAnimationFrame(f);});});
 res.frames.push(fr.n);res.gap.push(fr.gap);await ctx.close();}
const o={};for(const k in res)if(res[k].length)o[k]=+med(res[k]).toFixed(1);console.log(path.basename(html),JSON.stringify(o));await b.close();})();
