const optic = element("optic");
if (optic.getContext("2d")) {
  const draw = opticalBench(optic);
  const motion = element("motion");
  let playing=true, visible=false, frame=0, clock=0, last=0, angle=0, target=0, tilt=0;
  let stacked=false;
  function paint(now=0) {
    frame=0;
    const still = reducedMotion.matches || !playing;
    const mobile = stacked;
    if (!still && now) clock+=Math.min(55,now-last)*.001;
    last=now;
    angle+=(target-angle)*.12;
    const t=clock*.75+3.35;
    draw({t,stage:stage(),cx:mobile?.51:.751,cy:.5,spread:1.38,
      yaw:-.52+.145*Math.sin(clock*.67)+(still?0:angle),roll:-.1+.04*Math.sin(clock*.4),
      pitch:.7+.06*Math.sin(t)+tilt,z:mobile?1.13:1.16,light:document.documentElement.dataset.theme==="light",
      pulse:still?0:Math.max(0,(clock%6)-4)*.5,detail:mobile?.41:.72});
    if (!still && visible && !document.hidden) frame=requestAnimationFrame(tick);
  }
  function tick(now) {
    if (now-last<1000/30) frame=requestAnimationFrame(tick);
    else paint(now);
  }
  function refresh() {
    cancelAnimationFrame(frame);
    const d=Math.min(1.75,devicePixelRatio,2000/Math.max(1,optic.clientWidth));
    stacked=getComputedStyle(optic).getPropertyValue("--stacked").trim()==="1";
    const w=Math.round(optic.clientWidth*d),h=Math.round(optic.clientHeight*d);
    if (optic.width!==w) optic.width=w;
    if (optic.height!==h) optic.height=h;
    paint();
  }
  new ResizeObserver(refresh).observe(optic);
  new IntersectionObserver(([e])=>{visible=e.isIntersecting;refresh()}).observe(optic);
  new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
  new MutationObserver(refresh).observe(scene,{attributes:true,attributeFilter:["data-step"]});
  document.addEventListener("visibilitychange",refresh);
  document.fonts.ready.then(refresh);
  reducedMotion.addEventListener("change",refresh);
  optic.onpointermove=e=>{
    if (!pointer.matches || reducedMotion.matches) return;
    target=(e.offsetX/optic.clientWidth-.7)*.82;
    tilt=(e.offsetY/optic.clientHeight-.5)*.19;
  };
  optic.onpointerleave=()=>{target=tilt=0};
  motion.onclick=()=>{
    playing=!playing;
    motion.textContent=playing?"Ⅱ":"▶";
    motion.setAttribute("aria-label",playing?"Pause animation":"Play animation");
    refresh();
  };
}
element("copySetup").onclick=()=>copyText(element("copySetup"),element("setup").textContent);
let caseStep=0;
function showRetained() {
  const record=data.retained, i=caseStep;
  element("caseIndex").textContent=["01 / Initial selection","02 / New failure","03 / Selection recheck","04 / Repair"][i];
  element("liveInput").textContent=i===1?"charge(−2)":"charge(−1)";
  element("keptInput").textContent=i===0?"—":i===1?"−2 saved":"charge(−2)";
  element("caseRule").textContent=i===3?"if quantity < 1:":"if quantity in (−1, 0):";
  const status=record.selections[i];
  element("caseStatus").parentNode.dataset.result=status;
  element("caseStatus").textContent="Selection "+status;
  element("caseResult").textContent=[
    "The first check used −1. The narrower guard passed.",
    "A follow-up changed only a comment. Testing −2 exposed an error. Apply is blocked.",
    record.output+". The active test went back to −1. Diff Diet replayed −2 on the earlier selection.",
    "The restored guard rejects both −1 and −2. Review the new preview before applying."
  ][i];
  element("caseHash").textContent=i?"Retained input · SHA-256 "+record.digest.slice(0,12)+"…":"Recorded checkout run";
  element("caseNext").textContent=["Try −2 →","Recheck the selection →","Repair the guard →","Replay ↺"][i];
}
element("caseNext").onclick=()=>{caseStep=(caseStep+1)%4;showRetained();saveChapter("replay");
  if (!reducedMotion.matches) {
    const el=element("caseIndex").parentElement;
    for (const node of el.querySelectorAll("#caseIndex,#liveInput,#caseResult,#caseStatus")) {
      node.animate([{opacity:0,transform:"translateY(7px)"},{opacity:1,transform:"none"}],{duration:280,easing:"ease-out"});
    }
    if (caseStep===1) element("keptInput").animate([{transform:"translateX(-80%)",opacity:0},{transform:"none",opacity:1}],{duration:520,easing:"cubic-bezier(.22,.84,.2,1)"});
  }};
showRetained();
const panorama=document.querySelector(".panorama"), views=[...panorama.children];
let currentView=1, touchStart;
function selectView(index,save=true) {
  currentView=(index+views.length)%views.length;
  for(const [i,v] of views.entries()){
    const slot=(i-currentView+7)%5-2;
    v.style.setProperty("--slot",slot);
    v.style.setProperty("--away",Math.abs(slot));
    v.style.setProperty("--lum",slot?".62":"1");
    v.tabIndex=slot?-1:0;
    v.setAttribute("aria-hidden",String(Boolean(slot)));
  }
  if(save) saveChapter("tour");
  const item=views[currentView];
  element("openView").textContent="Open "+item.dataset.title+" ↗";
  element("openView").href=item.href;
  element("viewNote").textContent=item.dataset.description;
}
views.forEach((v,i)=>v.onclick=e=>{if(i!==currentView){e.preventDefault();selectView(i)}});
element("prevView").onclick=()=>selectView(currentView-1);
element("nextView").onclick=()=>selectView(currentView+1);
panorama.onkeydown=e=>{
  if (["ArrowLeft","ArrowRight"].includes(e.key)){
    e.preventDefault();selectView(currentView+(e.key==="ArrowRight"?1:-1));views[currentView].focus({preventScroll:true});
  }
};
panorama.addEventListener("touchstart",e=>{touchStart=e.touches[0].clientX},{passive:true});
panorama.addEventListener("touchend",e=>{
  const delta=e.changedTouches[0].clientX-touchStart;
  if(Math.abs(delta)>44)selectView(currentView+(delta<0?1:-1));
});
selectView(1,false);
function openExperiment(){
  const params=new URLSearchParams(location.hash.slice(1));
  if (params.has("chapter")) return restoreChapter(true);
  if (params.has("patch")) element(params.has("inspect")?"inspect":"experiment").scrollIntoView({block:"start"});
}
window.addEventListener("load",openExperiment);
window.addEventListener("hashchange",()=>requestAnimationFrame(openExperiment));
