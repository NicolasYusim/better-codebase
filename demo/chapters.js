// Only synthetic chapter IDs and small enumerated state belong in the URL.
function saveChapter(chapter) {
  const url=new URLSearchParams(fragmentFor(choices.find(c=>c.checked).value).slice(1));
  url.set("chapter",chapter);
  url.set("case",caseStep+1);
  url.set("gallery",views[currentView].dataset.title.toLowerCase());
  history.replaceState({...history.state,caseStep,currentView,theme:document.documentElement.dataset.theme}, "", "#"+url);
}
function restoreChapter(scroll=false) {
  const params=new URLSearchParams(location.hash.slice(1));
  const idx=views.findIndex(item=>item.dataset.title.toLowerCase()===params.get("gallery"));
  const step=Number(params.get("case"));
  if (Number.isInteger(step) && step>=1 && step<=4) caseStep=step-1;
  else if (Number.isInteger(history.state?.caseStep)) caseStep=history.state.caseStep;
  showRetained();
  selectView(idx<0?(history.state?.currentView??currentView):idx,false);
  if (scroll && ["replay","tour"].includes(params.get("chapter"))) element(params.get("chapter")).scrollIntoView();
}
window.addEventListener("pageshow",()=>requestAnimationFrame(()=>restoreChapter()));
element("theme").addEventListener("click",()=>selectView(currentView,false));
const chapterBar=document.querySelector(".chapters");
const chapters=[...chapterBar.children];
const chapterIndex=new IntersectionObserver(entries=>{
  for (const e of entries) if (e.isIntersecting) {
    for (const a of chapters) {
      if (a.hash==="#"+e.target.id) a.setAttribute("aria-current","location");
      else a.removeAttribute("aria-current");
    }
  }
},{rootMargin:"-12% 0px -54%"});
for(const a of chapters) chapterIndex.observe(document.querySelector(a.hash));

const easeOut="cubic-bezier(.19,.87,.26,1)";
function arrive(node,from,duration=440) {
  if (!reducedMotion.matches && node?.animate)
    node.animate([from,{opacity:1,transform:"none"}],{duration,easing:easeOut});
}
function revealPatch(){
  arrive(element("patch"),{opacity:.2,transform:"translateY(7px)"},240);
  arrive(element("checks"),{opacity:.1,transform:"translateX(8px)"},280);
}
function focusDiff(code,name) {
  const from=code.querySelector("mark").getBoundingClientRect();
  element("inspect").scrollIntoView({block:"start"});
  const line=[...document.querySelectorAll("#patch .plus code")].find(el=>el.textContent.includes("if quantity"));
  if(!line || name==="remove") return;
  const to=line.getBoundingClientRect();
  arrive(line.parentNode,{opacity:.4,transform:"translate("+ (from.left-to.left)+"px,"+(from.top-to.top)+"px) scale(1.18)"},500);
}
document.querySelector(".launchers .primary").addEventListener("click",e=>{
  if(e.metaKey||e.shiftKey||e.ctrlKey||e.altKey||reducedMotion.matches) return;
  e.preventDefault();
  const box=optic.getBoundingClientRect(), stacked=getComputedStyle(optic).getPropertyValue("--stacked").trim()==="1";
  history.pushState(history.state,"","#experiment");
  scene.scrollIntoView();
  toggle.focus({preventScroll:true});
  // Match the two projected centers to the real, fully operable result cards.
  const size=Math.min(box.width/810,box.height/735);
  const cards=[element("inline"),element("zero")];
  const positions=cards.map(card=>card.getBoundingClientRect());
  cards.forEach((card,i)=>{
    const to=positions[i],x=box.left+box.width*(stacked?.51:.751)-to.left-to.width/2;
    const y=box.top+box.height*.5+(i?139:-139)*size-to.top-to.height/2;
    const ratio=Math.max(.32,Math.min(1,400*size/to.width));
    arrive(card,{transform:"perspective(960px) translate("+x+"px,"+y+"px) rotateX(48deg) rotateZ(7deg) scale("+ratio+")",opacity:.75},760);
  });
  arrive(document.querySelector(".intro"),{opacity:0,transform:"translateY(-12px)"},620);
});
for(const a of chapters) a.addEventListener("click",e=>{
  if (e.ctrlKey||e.metaKey||e.shiftKey||e.altKey) return;
  const section=document.querySelector(a.hash);
  arrive(section,{transform:"translateY(16px)",opacity:.6});
});
for(const a of document.querySelectorAll(".panorama a,#openView,.layers a[href^=report]"))
  a.addEventListener("click",()=>saveChapter("tour"));

const filmDialog=element("cinema");
if(filmDialog){
  const filmPlayer=filmDialog.querySelector("video");
  document.querySelector(".film").onclick=e=>{
    if(e.metaKey||e.shiftKey||e.ctrlKey||e.altKey||!filmDialog.showModal) return;
    e.preventDefault(); filmDialog.showModal();
    arrive(filmDialog,{transform:"translateY(10px) scale(.94)",opacity:.25});
    filmPlayer.play().catch(()=>{/* Native controls remain available. */});
  };
  filmDialog.onclose=filmDialog.oncancel=()=>filmPlayer.pause();
  filmDialog.onclick=e=>{if(e.target===filmDialog)filmDialog.close()};
  for(const link of filmDialog.querySelectorAll(".film-next a")){
    link.addEventListener("click",e=>{
      if(e.metaKey||e.shiftKey||e.ctrlKey||e.altKey) return;
      filmDialog.close();
      (link.hash==="#install"?element("client"):toggle).focus({preventScroll:true});
    });
  }
}


const probes=[
  ["Checkout","−2 items","charge zero for a nonpositive count"],
  ["Credit","401 cents","cap the credit at 400"],
  ["Expiry","second 60","expire at the boundary"],
  ["Empty","[]","return zero for an empty list"],
  ["Retry","attempt 4","stop before a fifth attempt"],
  ["Pages","26 rows","allocate two pages"],
  ["Unicode","é","count two UTF-8 bytes"],
  ["Clock","01:00 at UTC+3","wrap to 22:00 UTC"],
  ["Tax","5 cents","round half up to 3"],
  ["Stock","2 units","clamp remaining stock to zero"],
  ["Groups","5 items","form zero full groups of six"],
  ["Search","Straße","match using case folding"]
];
for (const [name,probe,rule] of probes) {
  const button=cell("button",name);
  button.onclick=()=>{
    for(const item of element("pairs").children) item.setAttribute("aria-pressed",String(button===item));
    element("probe").textContent=probe+" → "+rule+". Regression blocked · Control passed.";
    arrive(element("probe"),{opacity:.1,transform:"translateY(4px)"},200);
  };
  element("pairs").append(button);
}
element("pairs").firstElementChild.click();
const lastGlass=element("finalGlass");
if (lastGlass.getContext("2d")) {
  const renderEnd=opticalBench(lastGlass);
  const finish=()=>renderEnd({stage:"extended",cx:.59,z:1.12,yaw:.42,pitch:.75,roll:.12,spread:1.27,t:4,detail:.38});
  document.fonts.ready.then(finish);
}
