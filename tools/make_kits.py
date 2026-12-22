# -*- coding: utf-8 -*-
"""미리 만든 놀이 틀(kits.json)을 만든다.  python3 make_kits.py <내보낼 kits.json>

놀이 틀은 AI가 코드를 새로 쓰지 않고 내용(data)만 채우면 되는 활동이다.
lesson_core.build_html이 이 코드를 custom 활동 자리에 끼워 넣으므로 lesson_template.html은 고치지 않는다.
틀을 고치거나 더하면 이 파일을 다시 실행해 kits.json을 새로 만든다.
"""
import json, sys

KITS = {}

def kit(key, name, plan, schema, fallback, js):
    KITS[key] = {"name": name, "plan": plan, "schema": schema, "fallback": fallback, "js": js.strip()}

CSS = r"""
.custom .kit-top{display:flex;flex-wrap:wrap;gap:.35em;align-items:center;justify-content:center;font-weight:800}
.custom .kit-chip{display:inline-flex;align-items:center;gap:.2em;padding:.1em .6em;border:3px solid #c9bfa8;border-radius:999px;background:#fff;font-size:.85em}
.custom .kit-chip.did{background:#e6f5e9;border-color:#2f8a4c;color:#1f6a37}
.custom .kit-chip.did::before{content:"✔"}
.custom .kit-chip.now{border-color:#e0902a;box-shadow:0 0 0 4px #f6d49a}
.custom .kit-row .card{--ah:13vh;flex:0 1 200px;font-size:.9em}
.custom .kit-row.small .card{--ah:8vh;flex:0 1 130px;font-size:.75em;min-height:0}
.custom .kit-glow{box-shadow:0 0 0 6px #f6d49a;border-color:#e0902a}
.custom .kit-box{border:4px dashed #b9a988;border-radius:18px;background:#fffaf0;padding:.4em;display:flex;flex-direction:column;align-items:center;gap:.3em;min-height:5em}
.custom .kit-still{pointer-events:none}
.custom .kit-box .row{width:100%}
.custom .kit-price{font-weight:800;color:#8a4b00;font-size:.85em}
.custom .kit-big{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.3em;min-height:26vh;--ah:30vh}
.custom .kit-big p{margin:0;font-weight:800;text-align:center}
.custom .kit-scene{position:relative;align-self:center;--sh:46vh}
.custom .kit-tile{position:absolute;border:2px solid #fff;background:#5a7f9e;color:#fff;font-size:1.2em;font-weight:800;padding:0;min-width:0;min-height:0;border-radius:6px}
.custom .kit-tile.open{visibility:hidden}
.custom .kit-back{font-size:2em;font-weight:800;color:#5a7f9e}
.custom .kit-mem{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.4em;--ah:12vh}
.custom .kit-mem .card{min-height:max(56px,16vh);font-size:.8em}
.custom .kit-stk{position:absolute;transform:translate(-50%,-50%);width:16%;padding:0;border:0;background:transparent;min-width:56px;min-height:56px;--ah:100%}
.custom .kit-count{font-weight:800;font-size:1.1em}
@media (orientation:portrait){.custom .kit-mem{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

kit("shop", "가게 놀이",
    "가게에서 살 것 목록을 보고 물건을 골라 담은 뒤 계산하기(사회·수학·직업·일상생활의 물건 사기, 준비물 챙기기)",
    '{"goods":[{"art":"이름","label":"우유","price":1000,"hint":"살 것이 아닐 때 힌트"}],"want":["우유","빵"],"bag":"장바구니","unit":"원"}  '
    "goods 4~6개(살 것과 헷갈리는 것을 섞는다), want는 살 물건의 label 2~4개. price를 적으면 다 담은 뒤 낼 돈을 고르게 한다(생략 가능). 가게가 아니면 bag을 '가방'·'준비물 통'처럼 바꾼다",
    "선생님과 함께 살 물건을 하나씩 찾아봐요.",
r"""
var goods=(data.goods||[]).slice(0,6),want=(data.want||[]).filter(function(w){return goods.some(function(g){return g.label===w;});}),got=[],total=0,priced=true;
var bagName=data.bag||"장바구니",unit=data.unit||"원",chips={};
if(!want.length)want=goods.slice(0,2).map(function(g){return g.label;});
var top=api.el("div","kit-top");top.appendChild(api.el("span","","담을 것:"));
want.forEach(function(w){var c=api.el("span","kit-chip",w);chips[w]=c;top.appendChild(c);});
var shelf=api.el("div","row kit-row"),box=api.el("div","kit-box"),inbox=api.el("div","row kit-row small"),sum=api.el("div","kit-count",bagName);
box.appendChild(sum);box.appendChild(inbox);
var pay=api.btn("bigbtn",data.pay||"계산하기",function(){
 pay.disabled=true;pay.style.display="none";
 if(!priced||!total||api.level===1){api.done();return;}
 var low=Math.min.apply(null,goods.map(function(g){return Number(g.price)||total;})),opts=[total,total+low];if(total-low>0)opts.push(total-low);
 shelf.textContent="";top.textContent="";top.appendChild(api.el("span","","모두 얼마를 낼까요?"));
 api.shuffle(opts).forEach(function(v){shelf.appendChild(api.btn("bigbtn",v+unit,function(){
  if(v===total){api.done();}else api.hint(bagName+"에 담은 물건의 값을 하나씩 더해 봐요.");}));});
});pay.disabled=true;
api.shuffle(goods.slice()).forEach(function(g){
 var c=api.card(g);if(g.price==null)priced=false;else c.appendChild(api.el("span","kit-price",g.price+unit));
 if(api.level===1&&want.indexOf(g.label)>=0)c.classList.add("kit-glow");
 c.addEventListener("click",function(){
  if(want.indexOf(g.label)<0){api.hint(g.hint||("‘"+g.label+"’ 말고, 위에 적힌 것을 찾아요."));return;}
  if(got.indexOf(g.label)>=0)return;
  got.push(g.label);c.disabled=true;c.classList.add("ok");c.classList.remove("kit-glow");chips[g.label].classList.add("did");
  var m=api.card(g);m.classList.add("kit-still");m.tabIndex=-1;inbox.appendChild(m);
  if(g.price!=null)total+=Number(g.price)||0;
  sum.textContent=bagName+" "+got.length+"개"+(priced&&total?" · 모두 "+total+unit:"");
  if(got.length>=want.length){pay.disabled=false;api.note("다 담았어요. ‘"+pay.textContent+"’를 눌러요.");}else api.note("‘"+g.label+"’ 담았어요.");
 });shelf.appendChild(c);});
root.appendChild(top);root.appendChild(shelf);root.appendChild(box);root.appendChild(pay);
""")

kit("steps", "차례로 해 보기",
    "버튼을 차례대로 눌러 일을 한 단계씩 직접 해 보고, 누를 때마다 그림이 바뀌는 모의 실습(요리·씻기·실험 절차·작업 순서·이용 절차)",
    '{"start":{"art":"이름","text":"시작할 때 모습 설명"},"steps":[{"label":"버튼 낱말","art":"이 단계를 하면 보이는 그림","text":"하고 난 뒤 달라진 점 한 문장","hint":"차례가 아닐 때 힌트"}]}  '
    "steps는 올바른 순서대로 3~5개. 단계마다 그림이 달라져야 변화가 보인다",
    "선생님과 함께 차례대로 해 봐요.",
r"""
var steps=(data.steps||[]).slice(0,6),at=0,start=data.start||{};
var top=api.el("div","kit-top"),big=api.el("div","kit-big"),row=api.el("div","row"),chips=[],btns=[];
function show(o){big.textContent="";if(o&&o.art)big.appendChild(api.art(o.art));if(o&&o.text)big.appendChild(api.el("p","",o.text));}
function mark(){chips.forEach(function(c,i){c.className="kit-chip"+(i<at?" did":i===at?" now":"");});
 btns.forEach(function(b){b.el.classList.toggle("kit-glow",api.level===1&&b.i===at);});}
steps.forEach(function(s,i){var c=api.el("span","kit-chip",(i+1)+"");chips.push(c);top.appendChild(c);
 var b=api.btn("bigbtn",s.label||((i+1)+"번째"),function(){
  if(i!==at){api.hint((steps[at]&&steps[at].hint)||"지금은 그 차례가 아니에요. 먼저 할 일을 찾아봐요.");return;}
  b.disabled=true;at++;show(s);mark();
  if(at>=steps.length)api.done();else api.note(s.text||("‘"+s.label+"’ 했어요."));});
 btns.push({el:b,i:i});});
(api.level===3?api.shuffle(btns.slice()):btns).forEach(function(b){row.appendChild(b.el);});
root.appendChild(top);root.appendChild(big);root.appendChild(row);show(start);mark();
""")

kit("reveal", "가려진 그림 열기",
    "가려진 그림의 조각을 눌러 하나씩 열어 보고 무엇인지 알아맞히기(도입의 예상·발견, 특징 살펴보기)",
    '{"art":"가려 둘 그림","open":3,"question":"무엇일까요?","choices":[{"label":"낱말","art":"이름(선택)","correct":true,"hint":"...","why":"..."}]}  '
    "조각을 open개(2~5) 열면 choices 2~4개가 나온다. 일부만 보여도 알아볼 단서가 있는 그림을 쓴다",
    "선생님과 함께 그림을 조금씩 살펴보며 무엇인지 이야기해요.",
r"""
var need=Math.max(1,Math.min(5,Number(data.open)||3)),opened=0,shown=false,tiles=[];
var sc=api.scene(data.art);sc.classList.add("kit-scene");
var top=api.el("div","kit-top"),row=api.el("div","row kit-row small");
top.appendChild(api.el("span","kit-count","조각을 "+need+"개 열어 봐요."));
for(var y=0;y<3;y++)for(var x=0;x<3;x++)(function(x,y){
 var t=api.btn("kit-tile","?",function(){if(t.classList.contains("open"))return;t.classList.add("open");opened++;
  if(opened>=need&&!shown){shown=true;top.textContent="";top.appendChild(api.el("span","kit-count",data.question||"무엇일까요?"));ask();}
  else if(!shown)top.firstChild.textContent="조각을 "+(need-opened)+"개 더 열어 봐요.";});
 t.style.left=(x*100/3)+"%";t.style.top=(y*100/3)+"%";t.style.width=(100/3)+"%";t.style.height=(100/3)+"%";
 tiles.push(t);sc.appendChild(t);})(x,y);
function ask(){var cs=(data.choices||[]).slice(0,api.level===1?2:4);
 if(!cs.some(function(c){return c.correct;})&&data.choices)cs[cs.length-1]=data.choices.filter(function(c){return c.correct;})[0]||cs[cs.length-1];
 if(!cs.length){api.done();return;}
 api.shuffle(cs).forEach(function(c){var b=api.card(c);b.addEventListener("click",function(){
  if(c.correct){tiles.forEach(function(t){t.classList.add("open");});b.classList.add("ok");api.done(c.why);}
  else{b.classList.add("no");api.hint(c.hint||"조각을 더 열어서 자세히 봐요.");}});row.appendChild(b);});}
root.appendChild(top);root.appendChild(sc);root.appendChild(row);
""")

kit("memory", "짝 찾기 뒤집기",
    "뒤집힌 카드를 두 장씩 열어 서로 짝이 되는 것을 찾기(그림과 낱말, 사물과 쓰임, 원인과 결과 짝)",
    '{"pairs":[{"a":{"art":"이름","label":"낱말"},"b":{"art":"이름","label":"낱말"},"why":"짝인 이유"}]}  '
    "3~4쌍. 도움 단계에 따라 프로그램이 앞에서부터 2~4쌍만 보여 주므로 쉬운 짝부터 적는다",
    "선생님과 함께 카드를 펼쳐 놓고 짝을 찾아봐요.",
r"""
var pairs=(data.pairs||[]).slice(0,api.level===1?2:api.level===2?3:4),cards=[],open=[],found=0;
var grid=api.el("div","kit-mem"),top=api.el("div","kit-top");top.appendChild(api.el("span","kit-count","카드 두 장을 눌러 짝을 찾아요."));
pairs.forEach(function(p,i){cards.push({k:i,it:p.a,why:p.why});cards.push({k:i,it:p.b,why:p.why});});
function face(c,up){c.el.textContent="";if(up){var f=api.card(c.it);while(f.firstChild)c.el.appendChild(f.firstChild);}else c.el.appendChild(api.el("span","kit-back","?"));c.up=up;}
api.shuffle(cards).forEach(function(c){c.el=api.btn("card","",function(){
 if(c.done||c.up&&open.length<2)return;
 if(open.length>=2){open.forEach(function(o){if(!o.done){face(o,false);o.el.classList.remove("no");}});open=[];}
 face(c,true);open.push(c);if(c.it&&c.it.label)api.say(c.it.label);
 if(open.length===2){var a=open[0],b=open[1];
  if(a.k===b.k){a.done=b.done=true;a.el.classList.add("ok","kit-still");b.el.classList.add("ok","kit-still");open=[];found++;
   if(found>=pairs.length)api.done();else api.note(c.why||"짝을 찾았어요!");}
  else{a.el.classList.add("no");b.el.classList.add("no");api.hint("짝이 아니에요. 어디에 있었는지 기억하고 다른 카드를 눌러요.");}}});
 face(c,false);grid.appendChild(c.el);});
root.appendChild(top);root.appendChild(grid);
""")

kit("collect", "골라 모으기",
    "여러 그림 가운데 조건에 맞는 것만 골라 바구니·통에 정해진 수만큼 모으기(종류 찾기, 준비물·재료 모으기, 수만큼 담기)",
    '{"box":{"art":"이름(선택)","label":"바구니"},"need":3,"items":[{"art":"이름","label":"낱말","ok":true,"hint":"맞지 않을 때 힌트"}]}  '
    "items 5~8개(ok가 true인 것이 need개 이상, 나머지는 헷갈리는 것). need를 생략하면 ok인 것을 모두 모은다",
    "선생님과 함께 알맞은 것을 하나씩 골라 모아요.",
r"""
var items=(data.items||[]).slice(0,api.level===1?5:8),oks=items.filter(function(i){return i.ok;}).length,need=Math.min(oks,Number(data.need)||oks)||1,got=0,fin=false;
var bx=data.box||{},box=api.el("div","kit-box"),head=api.el("div","kit-top"),count=api.el("span","kit-count",""),inbox=api.el("div","row kit-row small"),shelf=api.el("div","row kit-row");
if(bx.art)head.appendChild(api.art(bx.art));head.appendChild(count);head.style.setProperty("--ah","7vh");box.appendChild(head);box.appendChild(inbox);
function tell(){count.textContent=(bx.label||"바구니")+" "+got+" / "+need;}
api.shuffle(items.slice()).forEach(function(it){var c=api.card(it);
 c.addEventListener("click",function(){if(fin)return;
  if(!it.ok){c.classList.add("no");api.hint(it.hint||("‘"+(it.label||"이것")+"’은 여기에 담는 것이 아니에요. 다시 살펴봐요."));return;}
  c.disabled=true;c.classList.add("ok");var m=api.card(it);m.classList.add("kit-still");m.tabIndex=-1;inbox.appendChild(m);got++;tell();
  if(got>=need){fin=true;api.done();}else api.note((need-got)+"개 더 담아요.");});
 shelf.appendChild(c);});
tell();root.appendChild(shelf);root.appendChild(box);
""")

kit("switch", "눌러서 바꾸기",
    "그림 속 물건을 눌러 상태를 바꾸어(켜기·끄기, 열기·닫기, 더러움·깨끗함) 목표 모습으로 만들기(생활 습관, 안전, 절약, 정리)",
    '{"items":[{"label":"전등","art":"처음 그림","on":{"art":"눌렀을 때 그림","label":"꺼진 전등"},"goal":true,"text":"바꾸면 나오는 설명","hint":"바꾸면 안 되는 것일 때 힌트"}]}  '
    "items 3~6개. goal이 true인 것은 눌러서 바꿔야 하고 false인 것은 그대로 두어야 한다(false를 한두 개 섞는다). 누르면 처음 그림과 on 그림이 번갈아 나온다",
    "선생님과 함께 무엇을 바꿔야 할지 하나씩 이야기해요.",
r"""
var items=(data.items||[]).slice(0,6),state=[],els=[],fin=false,row=api.el("div","row kit-row"),top=api.el("div","kit-top"),count=api.el("span","kit-count","");
var goals=items.filter(function(i){return i.goal!==false;}).length;top.appendChild(count);
function draw(i){var it=items[i],on=state[i],v=on&&it.on?{art:it.on.art||it.art,label:it.on.label||it.label}:it,f=api.card(v),b=els[i];
 b.textContent="";while(f.firstChild)b.appendChild(f.firstChild);b.classList.toggle("ok",!!on&&it.goal!==false);b.classList.toggle("no",!!on&&it.goal===false);}
function check(){var right=0,wrong=0;items.forEach(function(it,i){if(it.goal!==false&&state[i])right++;if(it.goal===false&&state[i])wrong++;});
 count.textContent="바꾼 것 "+right+" / "+goals;if(right>=goals&&!wrong&&!fin){fin=true;els.forEach(function(b){b.classList.add("kit-still");});api.done();}}
items.forEach(function(it,i){state.push(false);var b=api.btn("card","",function(){if(fin)return;state[i]=!state[i];draw(i);
 if(state[i]&&it.goal===false)api.hint(it.hint||("‘"+it.label+"’은 그대로 두어야 해요. 한 번 더 눌러 되돌려요."));
 else if(state[i])api.note(it.text||("‘"+it.label+"’을 바꿨어요."));else api.clear();check();});
 if(api.level===1&&it.goal!==false)b.classList.add("kit-glow");els.push(b);row.appendChild(b);draw(i);});
check();root.appendChild(top);root.appendChild(row);
""")

kit("spin", "뽑아서 해 보기",
    "‘뽑기’를 눌러 나온 그림의 동작이나 말을 직접 해 보고 ‘했어요’를 누르기. 정답 없음(체육 동작, 인사말·표현 연습, 역할 맡기, 노래 동작)",
    '{"items":[{"art":"이름","label":"낱말","text":"이렇게 해 봐요(몸으로 하거나 말할 것)"}],"need":3,"button":"뽑기"}  '
    "items 4~6개. need번(2~5) 해 보면 끝난다. 화면 밖에서 몸을 움직이거나 말하게 하는 안내를 text에 적는다",
    "선생님이 그림을 하나 골라 주면 함께 따라 해요.",
r"""
var items=(data.items||[]).slice(0,6),need=Math.max(1,Math.min(items.length,Number(data.need)||3)),did=0,cur=-1,left=[];
var top=api.el("div","kit-top"),big=api.el("div","kit-big"),row=api.el("div","row"),chips=[];
for(var i=0;i<need;i++){var c=api.el("span","kit-chip",(i+1)+"");chips.push(c);top.appendChild(c);}
var pick=api.btn("bigbtn",data.button||"뽑기",function(){
 if(!left.length)left=api.shuffle(items.map(function(_,i){return i;}).filter(function(i){return i!==cur||items.length<2;}));
 cur=left.pop();var it=items[cur];big.textContent="";if(it.art)big.appendChild(api.art(it.art));big.appendChild(api.el("p","",it.label||""));
 if(it.text){big.appendChild(api.el("p","",it.text));api.note(it.text);}pick.disabled=true;ok.disabled=false;});
var ok=api.btn("bigbtn","했어요",function(){chips[did].classList.add("did");did++;ok.disabled=true;
 if(did>=need){pick.disabled=true;api.done();}else{pick.disabled=false;api.note("잘했어요. 한 번 더 뽑아요.");}});
ok.disabled=true;big.appendChild(api.el("p","","‘"+pick.textContent+"’를 눌러요."));
row.appendChild(pick);row.appendChild(ok);root.appendChild(top);root.appendChild(big);root.appendChild(row);
""")

kit("decorate", "붙여서 꾸미기",
    "붙임 그림을 고른 뒤 바탕 그림의 원하는 곳을 눌러 붙여 나만의 장면 꾸미기. 정답 없음(미술 꾸미기, 방·교실·밥상 차리기, 지도에 놓기)",
    '{"scene":"바탕 그림","stickers":[{"art":"이름","label":"낱말"}],"need":3}  '
    "stickers 3~6개. need개(2~6) 이상 붙이면 ‘다 꾸몄어요’를 누를 수 있다. 붙인 그림을 다시 누르면 떼어진다",
    "선생님과 함께 어디에 무엇을 놓을지 이야기하며 꾸며요.",
r"""
var st=(data.stickers||[]).slice(0,6),need=Math.max(1,Math.min(6,Number(data.need)||3)),sel=null,n=0,cards=[];
var sc=api.scene(data.scene||"");sc.classList.add("kit-scene");
var top=api.el("div","kit-top"),count=api.el("span","kit-count",""),row=api.el("div","row kit-row small");top.appendChild(count);
var fin=api.btn("bigbtn","다 꾸몄어요",function(){fin.disabled=true;api.done();});fin.disabled=true;
function tell(){count.textContent="붙인 것 "+n+"개"+(n<need?" · "+(need-n)+"개 더 붙여요":"");fin.disabled=n<need;}
st.forEach(function(s,i){var c=api.card(s);c.addEventListener("click",function(){sel=s;cards.forEach(function(x){x.classList.remove("sel");});c.classList.add("sel");
 api.note("그림에서 ‘"+(s.label||"이것")+"’을 놓을 곳을 눌러요.");});cards.push(c);row.appendChild(c);});
sc.addEventListener("click",function(e){if(e.target.closest&&e.target.closest(".kit-stk"))return;
 if(!sel){api.hint("먼저 아래에서 붙일 그림을 골라요.");return;}
 var r=sc.getBoundingClientRect(),b=api.el("button","kit-stk");b.type="button";b.appendChild(api.art(sel.art));
 b.style.left=Math.max(8,Math.min(92,(e.clientX-r.left)*100/r.width))+"%";b.style.top=Math.max(8,Math.min(92,(e.clientY-r.top)*100/r.height))+"%";
 b.setAttribute("aria-label",(sel.label||"붙인 그림")+" 떼기");
 b.addEventListener("click",function(){sc.removeChild(b);n--;tell();});sc.appendChild(b);n++;tell();api.clear();});
tell();root.appendChild(top);root.appendChild(sc);root.appendChild(row);root.appendChild(fin);
""")

if __name__ == "__main__":
    doc = {"about": "미리 만든 놀이 틀. make_kits.py로 만든다. 손으로 고치지 않는다.", "css": CSS.strip(), "kits": KITS}
    json.dump(doc, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(KITS), "개")
