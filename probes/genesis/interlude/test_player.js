"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const src = fs.readFileSync(__dirname + "/player.js", "utf8");
function lab() {
  let now = 10000, playout = false, timeout, paused = 0;
  const mk = () => ({
    events: {}, textContent: "", addEventListener(n,f) { this.events[n] = f; }
  });
  const reel = mk(), watch = mk(), receipt = mk(), document = mk();
  reel.currentTime = 0;
  reel.pause = () => { paused++; };
  reel.play = () => { playout = true; };
  const classes = new Set();
  document.body = {classList:{contains: k => classes.has(k),add:k=>classes.add(k),remove:k=>classes.delete(k)}};
  document.getElementById = k => ({reel, watch, receipt})[k];
  document.hidden = false;
  const window = {
    performance:{now:()=>now},innerWidth:1920,innerHeight:1080,
    clearTimeout:()=>{timeout=null;},setTimeout:(fn,ms)=>{timeout={fn,ms};return 1;},
    addEventListener:()=>{}
  };
  vm.runInNewContext(src,{window,document});
  return {reel,watch,receipt,document,classes,get playout(){return playout;},
          get timeout(){return timeout;},get paused(){return paused;},
          advance:ms=>{now+=ms;}};
}
{
  const x=lab();
  assert.equal(x.playout,false);
  x.watch.events.click();
  assert.equal(x.reel.width,1920);
  assert.equal(x.reel.height,1080);
  assert.equal(x.playout,true);
  x.reel.events.playing();
  x.reel.currentTime=8;
  x.advance(8000);
  x.reel.events.ended();
  assert.match(x.receipt.textContent,/Reel completed \| media 8.0s \| began at \+0s/);
  assert.equal(x.classes.has("playing"),false);
}
{
  const x=lab();
  x.document.events.webOSLaunch({detail:{mode:"trial"}});
  assert.equal(x.timeout.ms,600000);
  assert.equal(x.reel.muted,true);
  const t=x.timeout;
  x.document.events.webOSLaunch({detail:{mode:"smoke"}});
  assert.equal(x.timeout,t);
  x.document.hidden=true;
  x.document.events.visibilitychange();
  assert.equal(x.timeout,null);
  assert.equal(x.playout,false);
  assert.match(x.receipt.textContent,/interrupted/);
}
{
  const x=lab();
  x.document.events.webOSLaunch({detail:{mode:"baseline"}});
  assert.equal(x.timeout,undefined);
  assert.match(x.receipt.textContent,/No-video reference/);
  x.watch.events.click();
  x.document.events.keydown({keyCode:461});
  assert.equal(x.paused,0);
  x.document.events.keydown({keyCode:27,preventDefault(){}});
  assert.equal(x.paused,1);
  assert.match(x.receipt.textContent,/Skipped/);
}
console.log("Interlude lifecycle passed");
