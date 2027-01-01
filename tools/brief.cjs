// Regenerate the one-page brief after verifying the completed evidence.
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const load=p=>JSON.parse(fs.readFileSync(path.join(root,'study',p),'utf8'));
const e=load('evaluation.json'), a=e.arms, p=e.prediction;
const group={R0:'Initial',base:'Four groups',visible:'Visibility'};
const finals=JSON.parse(fs.readFileSync(path.join(root,'evidence/outcomes.json'),'utf8')).results;
const table=finals.map(r=>`<tr><td>${r.id} · ${r.day}</td><td>${r.metrics.scores.sports_fan}</td><td>${r.metrics.scores.entertainment_fan}</td><td>${r.metrics.scores.current_affairs_fan}</td><td>${r.metrics.hits}/3</td></tr>`).join('');
const adopted=a[e.choice],b=e.brier_delta.by_date;
const html=`<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Learning to choose a news crossword · Poshith Nandyala</title>
<style>
@page{size:A4;margin:0}
*{box-sizing:border-box}body{margin:0;font:9.8pt/1.32 'Segoe UI',Arial,sans-serif;color:#142d2f}
main{width:210mm;padding:12mm 14mm 8mm}
h1,h2,h3,p{margin:0}h1{font:700 30pt/1.07 Georgia;letter-spacing:-1.3pt;margin:16pt 0 7pt}
h2{font:700 15pt/1.12 Georgia;margin:11pt 0 4pt}
p{color:#344d4e}.small{font:8.8pt/1.32 'Segoe UI',Arial,sans-serif;color:#4d6061}
.label{font:700 9pt/1.3 Consolas,monospace;letter-spacing:1pt;color:#006550;text-transform:uppercase}
header,footer{display:flex;align-items:center;justify-content:space-between;border-bottom:1.5pt solid #142d2f;padding-bottom:7pt}
.flow{display:flex;justify-content:space-between;align-items:center;background:#143b3a;color:white;padding:10pt 13pt;border-radius:5pt;margin:12pt 0 0;font-size:10pt}
.flow b{color:#ffc851;font-size:11pt}.cols{display:grid;grid-template-columns:1fr 1fr;gap:20pt}
.math{background:#edf4ef;font:700 9.8pt/1.35 Consolas,monospace;color:#0b5440;border-left:3pt solid #018365;padding:8pt 10pt;margin-top:10pt}
table{border-collapse:collapse;width:100%;font-size:10pt;margin:6pt 0}td,th{padding:5pt;text-align:right;border-bottom:1px solid #d6ded9}
td:first-child,th:first-child{text-align:left}th{font-size:9pt;color:#52706c}.choice{font-weight:bold;background:#dff3e4}
footer{border:0;border-top:1pt solid #97aaa5;padding:8pt 0 0;margin-top:14pt}
</style></head><body><main>
<header><div class="label">Dubdub &nbsp;/&nbsp; Content engine &nbsp;·&nbsp; January 1, 2027</div><strong>Poshith Nandyala</strong></header>
<h1>Choosing a fair news crossword</h1>
<p>The creator’s job is to find one 9×9 board where three fans can each solve five or six of eight words. A perfect score overshoots the target. I kept the player fixed so changes in selection could be measured.</p>
<div class="flow"><span>Verified news</span><b>→</b><span>Clue review</span><b>→</b><span>Legal boards</span><b>→</b><span>Forecast &amp; select</span><b>→</b><span>Play &amp; update</span></div>
<div class="cols"><div><h2>01 &nbsp; Create from verified news</h2>
<p>Gemini 3.1 Flash-Lite proposes entries and reviews them in a separate call. Python checks source dates, quotations and title completions. I chose bounded backtracking over model-drawn grids because connectivity, numbering and collisions are exact constraints.</p></div>
<div><h2>02 &nbsp; Give each fan a fair turn</h2>
<p>Qwen3.5 4B reads all headlines and full articles for its topic. A mask allows any matching word or a blank. I dropped a reading-derived list that could exclude a correct guess. Python reveals only confirmed letters and stops after 3, 4 or 6 consecutive misses.</p></div></div>
<h2>03 &nbsp; Learn from five rounds without intervention</h2>
<p>I used four Beta(2,2) groups combining topic familiarity and headline support for the fact. A second predictor asks whether the answer itself appears in any headline. Sparse splits borrow eight observations at the parent rate. The controller chose visibility on forward calibration loss (0.2570 versus 0.2676).</p>
<div class="math">115 submitted guesses · 5 unplayed &nbsp; | &nbsp; P(solve) = (hits + 2) / (attempts + 4)</div>
<p style="margin-top:6pt">The estimated solve rate for other-topic details fell from 69% after round one to 42% after five. A probability tree follows clue order and stopping. I rank boards by the weakest fan’s chance of scoring 5–6, then mean chance, editorial quality and stable ID. Only the counts change.</p>
<h2>04 &nbsp; Did selection improve? &nbsp;·&nbsp; Earlier five-date study</h2>
<p>The initial, four-group and visibility policies reached the target in <b>3, 8 and 10 of 15</b> fan games. Visibility lowered Brier loss on 114 shared guesses from 0.2237 to 0.2121 versus four groups. Its forecast of band hits was worse, predicting 6.35 instead of the observed 10. Five dates give limited evidence.</p>
<h2>05 &nbsp; Three new release dates &nbsp;·&nbsp; Frozen R5</h2>
<table><thead><tr><th>Puzzle · IST date</th><th>Sports</th><th>Entertainment</th><th>Affairs</th><th>In range</th></tr></thead><tbody>${table}</tbody></table>
<p class="small">The release excluded ambiguous clues before locking all boards. All three dates were new to the V2 creator. A separate V1 project used December 31. No final score fed back into learning or choice.</p>
<h2>Limits of the simulation</h2>
<p>Real people can revisit clues and recognize alternate spellings. This player gets one exact guess, can invent words and may know facts from pretraining. A human playtest is still needed to assess enjoyment.</p>
<footer><span class="label">Crossword Lab &nbsp;/&nbsp; Engineering note</span><span class="small">replay/index.html &nbsp; · &nbsp; RESULTS.md &nbsp; · &nbsp; 1 / 1</span></footer>
</main></body></html>`;
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true});
 try{
  const page=await browser.newPage({offline:true});
  await page.setContent(html);
  await page.emulateMedia({media:'print'});
  const height=await page.locator('main').evaluate(n=>n.offsetHeight);
  if(height>1121)throw new Error('Page exceeds A4 at '+height+' px');
  await page.pdf({path:path.join(root,'submission/Engineering.pdf'),printBackground:true,preferCSSPageSize:true});
  console.log('Brief content height',height);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
