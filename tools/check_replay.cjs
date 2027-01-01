// Optional browser-level check. No requests leave the local file.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const ROOT=path.resolve(__dirname,'..');
const src=path.resolve(ROOT,process.argv[2]||'replay/index.html');
const read=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),'utf8'));
const legacy=JSON.parse(require('node:child_process').execFileSync(process.env.PYTHON||'python',
 ['-B','-X','utf8','tools/read_study.py'],{cwd:ROOT,encoding:'utf8',windowsHide:true,maxBuffer:4e6}));
const keys=['sports_fan','entertainment_fan','current_affairs_fan'];
const outputs=process.env.REPLAY_SCREENSHOTS;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1360,height:920},offline:true});
  const err=[],net=[];
  page.on('pageerror',e=>err.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith('file:'))net.push(r.url())});
  page.setDefaultTimeout(4000);
  await page.goto(pathToFileURL(src).href);
  assert.deepEqual(err,[]);
  const frames=await page.evaluate(()=>JSON.parse(document.getElementById('records').textContent));
  let games=0,turns=0;
  const cap=async name=>{
   if(outputs)await page.screenshot({fullPage:true,path:path.resolve(outputs,name+'.png')});
  };
  assert.equal(frames.games.length,14);
  assert.equal(await page.inputValue('#date'),'11');
  await cap('replay');
  await page.click('[data-tab=finals]');
  assert.equal(await page.locator('tbody tr').count(),3);
  await cap('finals');
  await page.click('[data-game="11"]');
  for(let [i,g] of frames.games.entries()){
   await page.selectOption('#date',String(i));
   const seen=new Set();
   for(const [arm,id] of Object.entries(g.ids)){
    if(Object.keys(g.ids).length>1)await page.selectOption('#policy',arm);
    assert.equal(await page.locator('.board .mono').getAttribute('title'),id);
    if(seen.has(id))continue;
    seen.add(id);
    const data=i>=11?read('submission/'+g.phase+'.json'):legacy[id];
    const board=g.boards[id];
    assert.deepEqual(board.words,data.words);
    assert.deepEqual(board.grid,data.grid);
    assert.equal(await page.locator('.item a').count(),8);
    for(let [n,person] of keys.entries()){
     await page.click('[data-fan="'+n+'"]');
     const play=data.plays.find(x=>x.persona===person);
     const sequence=board.plays[person];
     assert.equal(sequence.score,play.words_solved);
     assert.equal(sequence.turns.length,play.attempts.length);
     turns+=play.attempts.length;
     games++;
     const actual=await page.evaluate(()=>{
      const results=[];
      do{
       results.push([document.querySelector('#guess').textContent,document.querySelector('#pattern').textContent,
                    document.querySelectorAll('.cell.solved').length,document.querySelector('.clue').textContent]);
       const next=document.getElementById('next');
       if(next.disabled)break;
       next.click();
      }while(results.length<10);
      return results;
     });
     const known=new Map();
     const expected=play.attempts.map(a=>{
      const w=data.words.find(x=>x.id===a.word);
      const cells=Array.from(w.answer,(_,k)=>9*(w.row-1)+(w.col-1)+k*(w.direction==='across'?1:9));
      const pattern=cells.map(c=>known.get(c)||'_').join('');
      if(w.answer===a.guess)cells.forEach((c,k)=>known.set(c,a.guess[k]));
      return [a.guess||'Abstain',pattern,known.size,w.clue];
     });
     assert.deepEqual(actual,expected);
    }
    await page.click('#show');
    assert.equal((await page.locator('.grid .cell b').allTextContents()).join(''),data.grid.join('').replace(/#/g,''));
   }
  }
  if(frames.evaluation){
   assert.deepEqual(frames.evaluation,read('study/evaluation.json'));
   await page.click('[data-tab=learn]');
   for(let i=0;i<5;i++)await page.click('[data-round="'+i+'"]');
   await cap('learning');
   await page.click('[data-tab=test]');
   await cap('evaluation');
   assert.equal(await page.locator('table').count(),3);
   await page.click('[data-game="6"]');
  }
  await page.setViewportSize({width:390,height:850});
  for(const tab of frames.evaluation?['finals','learn','test','play']:['play']){
   await page.click('[data-tab='+tab+']');
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  }
  await cap('mobile');
  assert.deepEqual(net,[]);assert.deepEqual(err,[]);
  console.log(JSON.stringify({dates:frames.games.length,games,turns,network:net.length,errors:err.length}));
 } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});

