'use strict';
const assert=require('node:assert/strict');
const bars=require('../scripts/progress_themes.js');
for(let n=3;n<=6;n++)for(const fps of [24,25,29.97,30,60]){
  const starts=[0,12,101,173,357,412].slice(0,n);
  const p=bars.layout(['开场','画画','整理手机','玩游戏','剪视频','测人格'].slice(0,n),starts,fps);
  let previous=-1;
  for(let f=0;f<starts.at(-1)+fps;f++){
    const s=bars.state(p,f);
    assert(s.x>=previous&&s.x<=p.xs.at(-1));
    previous=s.x;
    if(starts.includes(f)){
      assert.equal(s.i,starts.indexOf(f));
      assert.equal(s.x,p.xs[s.i]);
      assert(s.front);
      if(f>0)assert.equal(bars.state(p,f-1).i,s.i-1);
    }
    if(s.last)assert(s.front);
  }
  assert.equal(bars.state(p,10).front,false);
}
for(const frames of [[1,2,3],[0,3,3],[0,4,1],[0,5],[0,NaN,9],[0,1.2,4]])
  assert.throws(()=>bars.layout(['一','二','三'],frames,30));
assert.throws(()=>bars.layout(['一','','三'],[0,3,6],30));
assert.throws(()=>bars.layout(['一','二','三'],[0,3,6],0));
assert.throws(()=>bars.register('voice',{draw(){}}));
bars.register('custom',{draw(){}});
console.log('PASS · 3–6 章 × 5 种帧率，含短章、首字前后、末站、无效输入和自定义主题注册');
