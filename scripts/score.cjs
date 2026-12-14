// Original stereo score. Usage: node scripts/score.cjs launch 24 > launch.pcm
// Raw stereo signed 16-bit little-endian, 48000 Hz. No samples or input files.
const seconds=Number(process.argv[3]),rate=48000,N=rate*seconds;
const wave=new Float32Array(N*2),{sin,cos,PI,exp}=Math, TAU=PI*2;
function voice(start,len,hz,gain,pan=0,kind="bell") {
  let seed=111,noise=0;
  const n=Math.floor(len*rate),a=Math.round(start*rate);
  for(let i=0;i<n && a+i<N;i++){
    const t=i/rate,s=i/n,attack=1-exp(-t*140);
    let y;
    if(kind==="air"){
      seed=(1664525*seed+1013904223)>>>0;
      noise=.94*noise+.06*(seed/2147483648-1);
      y=(noise+.065*sin(TAU*(hz*t+190*t*t)))*sin(PI*s)**3;
    }else if(kind==="pad"){
      y=(sin(TAU*hz*t)+.38*sin(TAU*(hz+.52)*t)+.18*sin(TAU*hz*2*t))*sin(PI*s)**2;
    }else if(kind==="kick"){
      y=sin(TAU*(hz*t+3.5*(1-exp(-31*t))))*exp(-7*s)*attack;
    }else{
      const f=TAU*hz*t;
      y=(sin(f)+.28*sin(2.012*f)*exp(-5*t)+.1*sin(4.9*f)*exp(-30*t))*exp(-5*s)*attack;
    }
    wave[(a+i)*2]+=y*gain*(1-pan*.62);
    wave[(a+i)*2+1]+=y*gain*(1+pan*.62);
  }
}
const scale=seconds/24;
for(let i=0;i<6;i++) {
  const root=[55,73.42,65.41,49,55,73.42][i];
  for(const [j,f] of [1,2,3,4.5].entries())voice((i*4-.0)*scale,(i===5?4:6)*scale,root*f,.087/(1+j*.55),j%2?.46:-.46,"pad");
}
const vertical=process.argv[2]==="vertical";
const cuts=vertical?[.6,3,6,9.6,12.5]:[.6,3,6,10,13.1,17,22,27];
for(const [i,beat] of cuts.entries()){
  voice(beat-.54,.82,110,.24,i%2?.56:-.5,"air");
  voice(beat,.92,beat===13.1?39:58,.21,0,"kick");
}
for(const [s,f] of [[.38,880],[1.28,659],[4.52,587],[6.88,880],[9,440],[9.22,466],[13,220],[13.18,165],[17,392],[17.76,494],[18.5,587],[20.4,659],[21,880],[22.14,587],[22.34,880],[22.56,1175]]){
  voice(s*scale,1.37,f,.118,s%2-1);
  voice(s*scale+.19,1.1,f,.034,1-s%2);
}
for(const [i,t] of cuts.entries()) {
  voice(t+.04,.64,i%2?587:1175,.062,-.5);
  voice(t+.15,.64,i%2?880:784,.062,.5);
}
const pcm=Buffer.alloc(N*4);
wave.forEach((v,i)=>pcm.writeInt16LE(Math.round(Math.tanh(v*1.55)*29700*Math.min(1,(2*N-i)/rate)),2*i));
process.stdout.write(pcm);
