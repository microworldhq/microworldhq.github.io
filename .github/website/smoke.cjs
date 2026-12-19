// Hosted CI only. Test reviewed static pages without calling embeds, trackers or external links.
const { chromium }=require('playwright-core');
const { readFile }=require('node:fs/promises');
const assert=require('node:assert/strict');
const path=require('node:path');
const arg=process.argv[2];
const site='https://microworldhq.com/';
const live=arg===site;
const headers={'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.json':'application/json','.svg':'image/svg+xml','.woff2':'font/woff2','.webp':'image/webp','.jpg':'image/jpeg','.png':'image/png'};
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await browser.newPage({serviceWorkers:'block'});
  page.setDefaultTimeout(7000);
  await page.route('**/*',async r=>{
   const u=new URL(r.request().url());
   if(u.origin+'/'!==site || r.request().method()!=='GET') return r.abort();
   if(live)return r.continue();
   const n=u.pathname.slice(1)+(u.pathname.endsWith('/')?'index.html':'');
   if(!/^[A-Za-z0-9_./-]+$/.test(n)||n.includes('..'))return r.abort();
   try{await r.fulfill({body:await readFile(path.join(arg,n)),contentType:headers[path.extname(n)]});}
   catch{await r.abort();}
  });
  async function load(url){
    const res=await page.goto(url);
    assert(res.ok());
    await page.evaluate(()=>document.fonts.ready);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    assert(await page.evaluate(()=>Array.from(document.images).every(i=>!i.complete||i.naturalWidth>0)));
  }
  for(const width of [1280,375]){
    await page.setViewportSize({width,height:840});
    await load(site);
    const guides=await page.locator('a.guide[href$="#diagram"]').evaluateAll(links=>links.map(a=>a.href));
    assert(new Set(guides).size===guides.length);
    await load(site+'videos/');
    const links=await page.locator('a').evaluateAll(links=>links.map(a=>a.href));
    for(const guide of guides){
      const url=guide.split('#')[0];
      assert(links.includes(guide)&&links.includes(url));
      await load(guide);
      const controls=page.locator('#diagram input[type=radio]');
      assert.equal(await controls.count(),3);
      const responses=new Set();
      for (let n=0;n<3;n++){
        if(n===0){
          await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
          await controls.first().focus();
        }else{
          const previous=controls.nth(n-1);
          assert(await previous.isChecked());
          await previous.press('ArrowRight');
          await page.waitForFunction(k=>document.querySelectorAll('#diagram input[type=radio]')[k]?.checked===true,n,{timeout:2500});
        }
        assert(await controls.nth(n).isChecked());
        assert(await page.locator('#pic'+n+' svg').isVisible());
        assert(await page.locator('#reply'+n).isVisible());
        responses.add(await page.locator('#reply'+n).innerText());
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      }
      assert.equal(responses.size,3);
      const film=await page.locator('article .wf-media a[href^="https://www.youtube.com/watch"]').first().getAttribute('href');
      assert(links.includes(film));
      const title=(await page.locator('h1').innerText()).replace(/\s+/g,' ').trim();
      await load(site+'search/?q='+encodeURIComponent(title.split(' ').filter(s=>/^[A-Za-z]+$/.test(s)).sort((a,b)=>b.length-a.length)[0]));
      await page.locator('a[href="'+new URL(url).pathname+'"]').first().waitFor({state:'visible'});
    }
  }
 }finally{await browser.close();}
})().catch(()=>{process.exitCode=1});
