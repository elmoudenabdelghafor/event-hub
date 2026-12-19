const {chromium} = require('playwright');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
(async () => {
  const browser = await chromium.launch({channel:process.platform==='win32'?'msedge':'chromium'});
  try {
    const page = await browser.newPage();
    await page.goto(pathToFileURL(path.resolve('../.venv/report.html')).href);
    await page.addScriptTag({path:'../.venv/report/node_modules/mermaid/dist/mermaid.min.js'});
    await page.evaluate(async () => {
      mermaid.initialize({startOnLoad:false, theme:"neutral",securityLevel:"strict"});
      let i=0;
      for(const code of document.querySelectorAll('code.language-mermaid')){
        const el=document.createElement('figure');
        let {svg}=await mermaid.render('figure'+(++i),code.textContent);
        el.innerHTML=svg;
        code.parentElement.replaceWith(el);
      }
      if([...document.images].some(img => !img.naturalWidth))throw Error("Missing image");
    });
    await page.pdf({path:'../docs/EventHub.pdf',printBackground:true,preferCSSPageSize:true,
      displayHeaderFooter:true,headerTemplate:'<div></div>',
      footerTemplate:'<div style="width:100%;padding:0 17mm;font:9px Arial;color:#235068">EVENTHUB &nbsp; / &nbsp; CLOUD APPLICATION DEVELOPMENT <span style="float:right" class="pageNumber"></span></div>'});
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
