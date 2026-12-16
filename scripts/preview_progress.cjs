// 生成可离线打开的预览，不需要外部服务器或 npm 包。
const fs=require('node:fs'),path=require('node:path');
const read=(...p)=>fs.readFileSync(path.join(__dirname,...p));
const heads={};
for(const [k,file] of Object.entries({plainFront:'plain_front',plainSide:'plain_side',xmasFront:'xmas_front_B',xmasSide:'xmas_side_C'})){
  heads[k]='data:image/png;base64,'+read('..','assets','caicai_poses','caicai_head_'+file+'.png').toString('base64');
}
const html=read('progress_preview.html').toString()
  .replace('/* RENDERER */',()=>read('progress_themes.js').toString())
  .replace('/* HEADS */',()=>JSON.stringify(heads))
  .replace('/* FONT */',()=>read('..','assets','fonts','fenbi.ttf').toString('base64'));
const output=path.resolve(process.argv[2]||'progress-preview.html');
fs.writeFileSync(output,html,{flag:'wx'});
console.log(output);
