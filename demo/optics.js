// A small perspective renderer shared by the landing page and the film camera.
// Distances are in scene units. Draw back to front, with type on the glass itself.
function opticalBench(canvas) {
  const ctx=canvas.getContext("2d",{alpha:true});
  const {cos,sin,PI,pow}=Math, tau=2*PI;
  let seed=31;
  const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  const dust=Array.from({length:460},()=>[rand()*2-1,rand()*2-1,rand(),rand()]);
  const fibers=Array.from({length:150},()=>[rand()-.5,rand(),rand(),rand()]);
  const colors={ice:"#67cfff",jade:"#55ffd2",red:"#ff614e",gold:"#ffb650",white:"#ebfaff"};
  const stops=(g,a)=>{for(const [t,c] of a)g.addColorStop(t,c);return g;};
  function haze(x,y,r,c,a,aspect=1){
    ctx.save();ctx.translate(x,y);ctx.scale(1,aspect);
    const g=ctx.createRadialGradient(0,0,0,0,0,r);
    ctx.fillStyle=stops(g,[[0,c],[.33,c+"76"],[1,c+"00"]]);
    ctx.globalAlpha*=a;ctx.fillRect(-r,-r,2*r,2*r);ctx.restore();
  }
  function spark(x,y,r,c) {
    haze(x,y,r,c,.66);haze(x,y,r*1.75,c,.55,.028);haze(x,y,r*.2,"#ffffff",.99,.27);
  }
  function path(points,close=false) {
    ctx.beginPath();ctx.moveTo(...points[0]);
    for (let i=1;i<points.length;i++)ctx.lineTo(...points[i]);
    if(close) ctx.closePath();
  }
  function stroke(style,width){ctx.strokeStyle=style;ctx.lineWidth=width;ctx.stroke();}
  function frame({t=0,yaw=-.55,pitch=.56,roll=-.14,z=1,cx=.5,cy=.5,pan=0,spread=1,
      stage="extended",pulse=0,opacity=1,light=false,feed=true,only=null,detail=1,repair=false,range=false}={}) {
    const w=canvas.width,h=canvas.height;
    ctx.clearRect(0,0,w,h);ctx.save();
    ctx.translate(w*cx,h*cy);ctx.scale(z*Math.min(w/810,h/735),z*Math.min(w/810,h/735));
    ctx.globalAlpha=opacity;
    const col=repair?colors.jade:stage==="gap"?colors.gold:stage==="extended"?colors.red:colors.ice;
    const ay=cos(yaw),by=sin(yaw),ax=cos(pitch),bx=sin(pitch),ar=cos(roll),br=sin(roll);
    const project=(x,y,d)=>{
      const u=x*ay+d*by,k=d*ay-x*by,v=y*ax+k*bx,depth=k*ax-y*bx;
      const zoom=1270/(1390-depth);
      return [(u*ar-v*br)*zoom,(u*br+v*ar)*zoom+pan];
    };
    haze(38,pan-82,460,light?"#7ec8fd":"#105be4",.29,.78);
    haze(-140,pan+48,320,"#1979e2",.18,.72);
    haze(110,pan+200,310,col,.19,.42);
    for(const [x,y,f,r] of dust){
      ctx.fillStyle=light?"#0a4977":"#a7ddff";
      ctx.globalAlpha=opacity*r*.47*(.7+.3*sin(t*2+f*30));
      ctx.fillRect(570*x+25*sin(t*.25+f*22),y*383+pan,f*1.52+.3,f*1.52+.3);
    }
    ctx.globalAlpha=opacity;
    const layer=(j)=>j*113*spread;
    function rails(j,c) {
      const endpoint=project(-182,layer(j),5);
      ctx.save();if(!light)ctx.globalCompositeOperation="lighter";
      const stream=stops(ctx.createLinearGradient(endpoint[0]-830,0,endpoint[0],0),[[0,c+"00"],[.46,c+"4c"],[1,c]]);
      for(const [a,f,r,k] of fibers.slice(0,Math.ceil(112*detail))){
        const P=[];
        for(let m=0;m<=34;m++){
          const s=m/34,v=1-s;
          P.push([endpoint[0]-v*1050,endpoint[1]+v*(j*135+a*245)+sin(s*7.4+t*.66+f*.7)*v*104+v*v*k*37]);
        }
        ctx.globalAlpha=opacity*(.09+.4*r)*(.8-.3*j);path(P);stroke(stream,.25+.68*f);
        if(k>.8){
          const p=P[Math.floor((t*.38+r)%1*34)];
          haze(p[0],p[1],5,c,.98,.72);
        }
      }
      spark(...endpoint,29,c);ctx.restore();
    }
    function glass(j,c,id,rule,caption) {
      const y=layer(j),L=223,D=143,R=23;
      const loop=(pad,off)=>{
        const poly=[];
        for(let corner=0;corner<4;corner++){
          const sx=corner===0||corner===3?1:-1,sz=corner<2?1:-1;
          for(let i=0;i<=10;i++){
            const a=corner*PI/2+i*PI/20;
            poly.push(project(sx*(L-R)+(R-pad)*cos(a),y+off,sz*(D-R)+(R-pad)*sin(a)));
          }
        }
        return poly;
      };
      const top=loop(0,-8),base=loop(0,11);
      const X=top.map(p=>p[0]),lo=Math.min(...X),hi=Math.max(...X);
      const center=project(0,y,0),mid=center[1],shine=.42+.14*sin(t*.72+j);
      const line=(colors)=>stops(ctx.createLinearGradient(lo,mid,hi,mid),colors);
      const trim=line([[0,c],[.025,"#faffff"],[.08,c],[.21,"#314563"],[shine,"#edfcff"],
        [shine+.055,c],[.67,"#121a32"],[.88,c],[.978,"#ffffff"],[1,c]]);
      const metal=line([[0,"#042248"],[.01,"#dafeff"],[.024,"#263a60"],[.12,"#091323"],[.28,"#577a93"],
        [.34,"#dcf5ff"],[.365,"#446687"],[.42,"#0a1630"],[.8,"#102346"],[.9,c],[.96,"#14243b"],[1,"#daf2ff"]]);
      ctx.save();
      ctx.shadowBlur=20;ctx.shadowColor=c+"7c";
      path(base,true);ctx.fillStyle="#060f20";ctx.fill();stroke(trim,2);
      ctx.shadowBlur=0;
      for(let i=0;i<top.length;i++){
        const n=(i+1)%top.length;
        if(top[n][0]<top[i][0]){
          path([base[i],base[n],top[n],top[i]],true);ctx.fillStyle=metal;ctx.fill();stroke(metal,.7);
        }
      }
      for(const [o,a,size] of [[10,.8,1.3],[7,.85,.7],[4,.5,1],[0,.73,2],[-4,.9,.8]]){
        ctx.globalAlpha=opacity*a;path(loop(0,o),true);stroke(trim,size);
      }
      ctx.globalAlpha=opacity;
      path(top,true);ctx.save();ctx.clip();
      const film=stops(ctx.createLinearGradient(lo,mid-180,hi,mid+154),
        [[0,c+"c9"],[.12,"#49657fe8"],[.23,"#0a1d39ef"],[.55,"#081224fc"],[.81,"#101f36fc"],[1,c+"90"]]);
      ctx.fillStyle=film;ctx.fill();
      haze(lo+60,mid-35,236,c,.47,.75);
      haze(hi-14,mid+36,155,c,.63);
      haze(center[0]+29,mid-120,155,"#80c0ff",.24,.48);
      // Project reflected softboxes and a thin dispersion band on the polished bevel.
      ctx.save();
      ctx.globalCompositeOperation="screen";
      const edge=sin(t*.58+j)*215;
      for(const [dx,color] of [[-4,"#62aeff22"],[0,"#f4ffff36"],[3,"#ffbd791f"]]) {
        const x=edge+dx;
        path([project(x-37,y-8,145),project(x-26,y-8,145),project(x+35,y-8,-145),project(x+34,y-8,-145)],true);
        ctx.fillStyle=color;ctx.fill();
      }
      ctx.restore();
      const sweep=lo+(hi-lo)*(.45+.57*sin(t*.52+j));
      ctx.fillStyle=stops(ctx.createLinearGradient(sweep-115,mid-55,sweep+120,mid+15),
        [[0,"#bcffff00"],[.39,"#8ccbff05"],[.52,"#e5feff20"],[.53,"#ffffff08"],[1,"#ffffff00"]]);
      ctx.fillRect(lo,mid-238,hi-lo,476);
      for(let i=0;i<22;i++){
        const x=-191+i*18;
        path([project(x,y-8,105),project(x,y-8,-105)]);
        stroke("#c3edff0e",.68);
      }
      for(let i=-5;i<=5;i++){
        path([project(-194,y-8,i*20),project(194,y-8,i*20)]);stroke("#e0f1ff0e",.68);
      }
      ctx.restore();
      path(top,true);stroke(trim,2.4);
      path(loop(4,-8),true);stroke("#dcfcff77",1.1);
      path(loop(12,-8),true);stroke(c+"77",.8);
      // Tangent plane text remains sharp even when the camera moves close.
      function engrave(str,x,d,size,color,mono=true) {
        const a=project(x,y-9,d),b=project(x+1,y-9,d),f=project(x,y-9,d+1);
        ctx.save();ctx.transform(b[0]-a[0],b[1]-a[1],(f[0]-a[0])*.88,(f[1]-a[1])*1.12,...a);
        ctx.font=(mono?"500 ":"700 ")+size+"px "+(mono?'"IBM Plex Mono",monospace':'"Space Grotesk",sans-serif');
        ctx.fillStyle=color;ctx.fillText(str,0,0);ctx.restore();
      }
      engrave("PATCH  /  "+id,-178,-68,18,c);
      engrave(rule,-174,24,rule.length>5?47:72,"#f8fcff");
      engrave(caption,-172,86,21,c);
      for(let i=0;i<24;i++){
        const x=62+5*i;
        path([project(x,y-9,-87),project(x,y-9,-68)]);
        stroke(i%4===1?"#8babca":"#d6faff55",i%3===0?3:1.4);
      }
      for(const [n,r] of [[10,30],[40,48],[0,23]])spark(...top[n],r*(1+.2*sin(t*1.2+n)),c);
      if(pulse>0){
        const s=-206+pulse*410;
        const a=project(s,y-10,-128),b=project(s,y-10,128);
        ctx.globalAlpha=opacity*sin(pulse*PI);ctx.shadowBlur=22;ctx.shadowColor=c;
        path([a,b]);stroke("#f4ffff",3.6);spark(...b,52,c);
      }
      ctx.restore();
    }
    if(feed){if(only!==1)rails(-1,colors.jade);if(only!==-1)rails(1,col);}
    if(only!==-1)glass(1,col,range?"RANGE":"B",repair?"< 1":range?"in (−1, 0)":"== 0",repair?"REPAIRED":stage==="extended"?(range?"RETURNS  −4":"RETURNS  −2"):stage==="gap"?"UNVERIFIED":"2 / 2 PASSED");
    if(only!==1)glass(-1,colors.jade,"A","< 1",stage==="extended"?"VALUEERROR":"2 / 2 PASSED");
    ctx.restore();
  }
  return frame;
}
