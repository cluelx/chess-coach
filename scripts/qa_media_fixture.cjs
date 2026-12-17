/* Offline fixture built from authored moves and the packaged piece assets. */
'use strict';
const { _electron } = require('playwright-core');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const executablePath=path.resolve(process.argv[2]), output=path.resolve(process.argv[3]);
fs.mkdirSync(output,{recursive:true});
const profile=fs.mkdtempSync(path.join(output,'profile-'));
const env={...process.env,HOME:profile,USERPROFILE:profile,APPDATA:profile,LOCALAPPDATA:profile};
for(const k of Object.keys(env))if(/^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_API_)/i.test(k))delete env[k];
async function main(){
 const app=await _electron.launch({executablePath,env,args:['--user-data-dir='+profile,'--disable-background-networking']});
 try {
  const page=await app.firstWindow({timeout:50000});
  await page.waitForFunction(()=>!!window.Chess,null,{timeout:40000});
  const boardFrames=await page.evaluate(async()=>{
    const upright=[['e4','white plays e four'],['e5','black plays e five'],['Nf3','the white knight develops'],['Nc6','black develops too'],['Bc4','white bishop moves to c four']];
    const pieces={};
    for(const key of 'bB bK bN bP bQ bR wB wK wN wP wQ wR'.split(' ')){
      const img=new Image();img.src='/static/vendor/pieces/'+key+'.svg';await img.decode();pieces[key]=img;
    }
    const game=new Chess(), frames=[];
    const c=document.createElement('canvas');c.width=1120;c.height=856;
    const g=c.getContext('2d'),left=212,top=88,size=80,side=size*8;
    function render(){
      g.fillStyle='#161920';g.fillRect(0,0,c.width,c.height);
      g.fillStyle='#22262c';g.fillRect(left-6,top-6,side+12,side+12);
      g.font='18px sans-serif';
      g.fillStyle='#fff';g.fillText('Offline chess video QA',left,38);
      const board=game.board();
      for(let y=0;y<8;y++)for(let x=0;x<8;x++){
        const a=left+x*size,b=top+y*size;
        g.fillStyle=(x+y)%2?'#769656':'#eeeed2';g.fillRect(a,b,size,size);
        const p=board[y][x];if(p)g.drawImage(pieces[p.color+p.type.toUpperCase()],a,b,size,size);
      }
      g.fillStyle='#d1d7e0';g.font='13px sans-serif';
      for(let i=0;i<8;i++){g.fillText('abcdefgh'[i],left+i*size+36,top+side+16);g.fillText(String(8-i),left-24,top+40+i*size);}
      return c.toDataURL('image/png').split(',')[1];
    }
    frames.push(render());
    for(const [san] of upright){if(!game.move(san))throw Error(san);frames.push(render());}
    return frames;
  });
  assert.equal(boardFrames.length,6);
  const itinerary=[];
  for(let i=0;i<boardFrames.length;i++){
    const n='stage-'+i+'.png';fs.writeFileSync(path.join(output,n),Buffer.from(boardFrames[i],'base64'));
    itinerary.push("file '"+n+"'",'duration 2.4');
  }
  fs.writeFileSync(path.join(output,'frames.txt'),[...itinerary,"file 'stage-5.png'"].join('\n')+'\n');
  fs.writeFileSync(path.join(output,'lecture.srt'),
    '1\n00:00:02,200 --> 00:00:04,200\nWhite plays e4, a central pawn.\n\n2\n00:00:05,000 --> 00:00:07,600\nBlack answers e5, then White develops the knight to f3.\n\n3\n00:00:09,300 --> 00:00:13,600\nFollow the changes on the board and review the moves.\n');
  console.log('Created',boardFrames.length,'shareable QA board frames, no personal data.');
 } finally {await app.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
