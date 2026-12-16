// Canvas 2D · 绘制单帧，不读系统时间。章节时间使用剪后帧号。
'use strict';
const CaicaiBars = (() => {
  const ink='#432e36', rose='#eb759c', light='#efdee4';
  const clamp = x => Math.max(0, Math.min(1,x));
  const smooth = x => x*x*(3-2*x);
  const themes = new Map();
  function register(id, theme) {
    if (!id || themes.has(id) || typeof theme.draw !== 'function')
      throw new Error('需要唯一的款式名和绘制函数');
    themes.set(id,theme);
  }
  function layout(names, starts, fps) {
    const n=names.length;
    if (!Number.isFinite(fps) || fps<=0 || n<3 || n>6 ||
        names.some(s=>typeof s!=='string'||!s.trim()) ||
        starts.length!==n || starts[0]!==0 ||
        starts.some((v,i)=>!Number.isSafeInteger(v) || (i>0&&v<=starts[i-1])))
      throw new Error('请填 3–6 个章名，并给每章一个从 0 开始、严格递增的首字帧号');
    const xs=names.map((_,i)=>Math.round(151+764*i/(n-1)));
    return {names:names.slice(), starts:starts.slice(), fps, xs};
  }
  function state(plan,frame) {
    if (!Number.isSafeInteger(frame)||frame<0) throw new Error('请使用非负整数帧号');
    const {starts,xs,fps}=plan;
    let i=0;
    while (i+1<starts.length && frame>=starts[i+1]) ++i;
    const last=i===starts.length-1;
    const t=frame/fps, age=(frame-starts[i])/fps;
    const dur=last?Infinity:(starts[i+1]-starts[i])/fps;
    const hold=Math.min(i===0?1.45:1.2,dur*.42);
    const front=last||age<hold;
    const progress=front?0:clamp((age-hold)/(dur-hold));
    const x=front?xs[i]:xs[i]+progress*(xs[i+1]-xs[i]);
    return {i,t,age,last,front,x,progress,hold};
  }
  function line(g,path,color,width,fill) {
    const p=new Path2D(path);
    if(fill){g.fillStyle=fill;g.fill(p)}
    if(width){g.strokeStyle=color;g.lineWidth=width;g.stroke(p)}
  }
  function circle(g,x,y,r,color) {
    g.beginPath(); g.arc(x,y,r,0,2*Math.PI); g.fillStyle=color; g.fill();
  }
  function rect(g,x,y,w,h,r,color) {
    g.beginPath(); g.roundRect(x,y,w,h,r);g.fillStyle=color;g.fill();
  }
  function labels(g,plan,i,y,christmas) {
    const {names,xs}=plan;
    g.textAlign='center';
    names.forEach((name,j)=>{
      const active=j===i, x=xs[j];
      const max=xs[1]-xs[0]-36;
      let size=active?37:34;
      do {g.font=size+'px CaicaiChalk';size--} while (g.measureText(name).width>max && size>=28);
      const b=g.measureText(name);
      if(b.width>max) throw new Error('请缩短章名「'+name+'」');
      if(active&&!christmas)rect(g,x-b.width/2-12,y-24,b.width+24,48,24,'#ffe5ee');
      const cy=y+(b.actualBoundingBoxAscent-b.actualBoundingBoxDescent)/2;
      g.strokeStyle=g.fillStyle=active?'#cf487b':j<i?'#64525a':'#93858b';
      g.lineWidth=active ? .72 : .25;
      g.fillText(name,x,cy);g.strokeText(name,x,cy);
    });
  }
  function draw(canvas,heads,id,plan,frame,bg='#ffffff') {
    const theme=themes.get(id);
    if(!theme)throw new Error('请先注册进度条款式');
    const g=canvas.getContext('2d'), s=state(plan,frame);
    if (canvas.width*240!==canvas.height*1080) throw new Error('画布需等比使用 1080 × 240');
    g.save();
    try {
      g.scale(canvas.width/1080,canvas.height/240);
      g.clearRect(0,0,1080,240);
      if(bg){g.fillStyle=bg;g.fillRect(0,0,1080,240)}
      g.lineCap=g.lineJoin='round';g.imageSmoothingQuality='high';
      const y=theme.y??101;
      const bob=s.front?-3*Math.sin(Math.PI*clamp(s.age/.31)):Math.sin(s.age*5)*1.55;
      g.save();
      try {theme.draw(g,s,plan,y)} finally {g.restore()}
      const show=theme.reveal?theme.reveal(s):1;
      if(show>0){
        const head=heads[(theme.heads||'plain')+(s.front?'Front':'Side')];
        const k=theme.heads==='xmas'?98/head.height:(s.front?85/385:92/330);
        g.save(); g.globalAlpha=show;
        g.drawImage(head,s.x-head.width*k/2,y+bob-(theme.heads==='xmas'?head.height/2:235)*k,head.width*k,head.height*k);
        g.restore();
      }
      labels(g,plan,s.i,theme.labelY??190,theme.heads==='xmas');
    } finally {g.restore()}
    return s;
  }

  register('mouse',{
    reveal:s=>s.i===0?smooth(clamp((s.t-.62)/.22)):1,
    draw(g,s,plan,y) {
      g.translate(0,y-124);
      const track='M86 139 C122 147 165 140 188 113 C222 69 151 78 174 118 C199 157 336 134 423 136 C516 137 619 148 700 138 C796 126 878 156 931 136 C961 125 954 77 983 80 C1008 83 1017 91 1019 99';
      line(g,track,light,8);line(g,track,'#ead5df',3);
      g.save();g.beginPath();g.rect(0,0,s.last?1080:s.x,180);g.clip();
      line(g,track,'#e86796',7.5);line(g,track,'#ffb0cb',3);g.restore();
      g.save();g.translate(1019,124);g.rotate(-.12);g.scale(.84,.84);
      line(g,'M-28 3 C-28 -45 24 -44 25 1 L25 16 C24 52 -30 51 -28 16 Z',ink,3.5,'#ffb1c7');
      line(g,'M-28 1 Q-4 5 25 1 M-1 -31 L-1 0',ink,3);
      rect(g,-5,-19,8,14,4,'white');g.strokeStyle=ink;g.lineWidth=2.4;g.stroke();
      line(g,'M-19 15 Q-18 28 -8 30','#ffe7ef',4);g.restore();
      const click=clamp((s.t-.19)/.34), launch=smooth(clamp((s.t-.45)/.46));
      g.save();g.translate(76-30*launch,100+10*launch);
      if(click>0&&click<1){
        g.globalAlpha=1-click;g.beginPath();g.arc(0,0,7+click*23,0,7);
        g.strokeStyle=rose;g.lineWidth=3;g.stroke();g.globalAlpha=1;
      }
      const z=(1.36-.33*launch)*(1-.14*Math.sin(Math.PI*click));g.scale(z,z);
      line(g,'M0 0 L8 32 L15 23 L24 34 L30 29 L21 18 L33 15 Z',ink,2.7,'#ffa4c0');
      line(g,'M6 7 L9 16','#ffe3ea',2.3);g.restore();
      const q=clamp((s.age-(s.i?0:.73))/.57);
      if(s.front&&q>0&&q<1){
        g.globalAlpha=1-q*q;
        for(const a of [-2.83,-2.35,-.78,-.31]){
          const d=48+6*q,e=d+13*Math.sin(Math.PI*q);
          g.beginPath();g.moveTo(s.x+Math.cos(a)*d,124+Math.sin(a)*d);
          g.lineTo(s.x+Math.cos(a)*e,124+Math.sin(a)*e);g.strokeStyle=rose;g.lineWidth=4;g.stroke();
        }
      }
    }
  });
  register('voice',{
    draw(g,s,plan,y) {
      g.translate(0,y);
      // 固定波形作导航，随进度染色，避免暗示真实响度。
      line(g,'M35 -11 Q35 -25 50 -25 H64 Q79 -25 79 -10 V6 Q79 18 66 18 H55 L43 28 L45 17 Q35 15 35 5 Z',ink,3,'#ffdae7');
      for(const x of [47,57,67])circle(g,x,-3,2.5,ink);
      for(let j=0;j<90;j++){
        const x=103+j*9.8;
        if(Math.abs(x-s.x)<(s.front?55:43))continue;
        const h=5+Math.pow(Math.sin(j*.23),2)*(.35+.65*Math.pow(Math.cos(j*1.18),2))*49;
        rect(g,x-3.1,-h/2,6.2,h,3.1,x<s.x||s.last?'#e57299':'#e9dce1');
      }
      const pulse=s.front?Math.sin(Math.PI*clamp(s.age/.48)):0;
      g.translate(1018,0);g.scale(1+.1*pulse,1+.1*pulse);
      rect(g,-25,-25,50,50,25,'#ffe3ed');
      line(g,'M-7 -12 L12 0 L-7 12 Z',ink,2.5,'#fa92b6');
    }
  });
  register('xmas',{
    heads:'xmas',labelY:49,y:146,
    draw(g,s,plan,y) {
      g.translate(0,y);
      for(let x=88;x<977;x+=18)circle(g,x,Math.sin(x/32)*1.6,3.4,'#d4c9cf');
      const end=s.last?972:s.x;
      for(let x=87;x<=end;x+=1.4)circle(g,x,Math.sin(x/32)*1.6,4.6+.5*Math.cos(x*3),'#ee8aae');
      for(const x of plan.xs)if(Math.abs(x-s.x)>30){
        circle(g,x,0,7,x<s.x?rose:'#c9bfc4');circle(g,x,0,4,'#fff');
      }
      g.translate(1008,0);g.rotate(s.last ? .18*Math.sin(6*clamp(s.age/.7)):0);
      line(g,'M0 -18 L5 -6 L19 -4 L9 5 L12 19 L0 12 L-12 19 L-9 5 L-19 -4 L-5 -6 Z',ink,2.8,'#ffdf97');
    }
  });
  return {register,layout,state,draw};
})();
if(typeof module!=='undefined')module.exports=CaicaiBars;
