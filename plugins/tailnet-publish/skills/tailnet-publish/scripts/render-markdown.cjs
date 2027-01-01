// Markdown is rendered at publication time. Only the local view/copy controls need browser JavaScript.
const fs = require('fs');
const MarkdownIt = require('../assets/markdown-it.cjs');
const markdown = fs.readFileSync(process.argv[2], 'utf8');
const md = new MarkdownIt({ html: false, linkify: false, typographer: false });
const escape = md.utils.escapeHtml;
const ids = new Map();
md.renderer.rules.heading_open = (tokens, index, options, env, renderer) => {
  const text = tokens[index + 1].content;
  const base = text.toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu, '').trim().replace(/\s+/g, '-') || 'section';
  const count = ids.get(base) || 0;
  ids.set(base, count + 1);
  tokens[index].attrSet('id', count ? `${base}-${count}` : base);
  return renderer.renderToken(tokens, index, options);
};
const tokens = md.parse(markdown, {});
const firstHeading = tokens.findIndex(t => t.type === 'heading_open');
const title = firstHeading >= 0 ? tokens[firstHeading + 1].content : require('path').basename(process.argv[2]);
const content = md.renderer.render(tokens, md.options, {});
const css = `:root{color-scheme:light;--bg:#f8f6fd;--paper:#fff;--ink:#1d1730;--muted:#5c5273;--line:#e4ddf3;--link:#6d28d9;--code:#efeafb}*{box-sizing:border-box}html{scroll-padding-top:24px}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.75 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1020px;margin:32px auto;padding:30px 56px 60px;background:var(--paper);border:1px solid var(--line);border-radius:12px}nav{display:flex;justify-content:space-between;gap:16px;font-size:13px;color:var(--muted);border-bottom:1px solid var(--line);padding-bottom:16px;margin-bottom:30px}a{color:var(--link);text-underline-offset:3px}h1{font-size:2.3em;line-height:1.2;letter-spacing:-1px}h2{font-size:1.6em;line-height:1.3;margin-top:48px;border-top:1px solid var(--line);padding-top:24px}h3{font-size:1.2em;margin-top:32px}h1,h2,h3,h4{overflow-wrap:anywhere}p,li{overflow-wrap:anywhere}pre{padding:20px;overflow:auto;background:var(--code);border:1px solid var(--line);border-radius:7px;font:13px/1.65 ui-monospace,SFMono-Regular,Consolas,monospace}code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.88em}pre code{font-size:inherit}p code,li code,td code{background:var(--code);padding:2px 4px;border-radius:3px}table{display:block;max-width:100%;overflow-x:auto;border-collapse:collapse;font-size:14px;margin:24px 0}th,td{padding:10px 14px;text-align:left;vertical-align:top;border:1px solid var(--line);min-width:120px}th{background:var(--code)}blockquote{border-left:3px solid var(--link);padding-left:18px;margin-left:0;color:var(--muted)}img{max-width:100%;height:auto}hr{border:0;border-top:1px solid var(--line)}footer{color:var(--muted);font-size:12px;margin-top:48px;border-top:1px solid var(--line);padding-top:20px}@media screen{:root[data-theme="dark"]{color-scheme:dark;--bg:#100c1c;--paper:#18132a;--ink:#eeeaf7;--muted:#aca3c4;--line:#2e2648;--link:#b69cff;--code:#231c3a}}@media(max-width:650px){main{margin:0;border:0;border-radius:0;padding:20px}h1{font-size:1.9em}pre{font-size:12px;padding:14px}}@media print{body{background:white;color:black}main{margin:0;max-width:none;border:0;padding:0}nav,footer{display:none}pre{white-space:pre-wrap}table{display:table}tr{break-inside:avoid}}`;
const controls = `<style>
#tailnet-md-toolbar{position:fixed;top:calc(var(--tailnet-nav,0px) + 12px);right:16px;z-index:10001;display:flex;align-items:center;gap:7px;font:13px/1.4 system-ui,sans-serif;color:light-dark(#1d1730,#eeeaf7)}
#tailnet-md-toolbar button{margin:0;padding:6px 10px;border:1px solid light-dark(#8b80a6,#776c99);border-radius:6px;background:light-dark(#fff,#1f1934);color:light-dark(#1d1730,#eeeaf7);font:inherit;cursor:pointer;box-shadow:0 2px 6px #102c3e0d}
#tailnet-md-toolbar button:hover{background:light-dark(#ede5ff,#2d2152)}
#tailnet-md-toolbar button:focus-visible{outline:2px solid light-dark(#6d28d9,#b69cff);outline-offset:2px}
#tailnet-md-status{background:light-dark(#fff,#1f1934);border-radius:4px;font-size:12px}
#tailnet-md-view{position:fixed;inset:var(--tailnet-nav,0px) 0 0;z-index:10000;background:light-dark(#f8f6fd,#100c1c);overflow:auto;padding:64px 24px 24px;color:light-dark(#1d1730,#eeeaf7)}
#tailnet-md-view[hidden]{display:none}
#tailnet-md-view pre{max-width:1100px;margin:0 auto;white-space:pre-wrap;overflow-wrap:anywhere;background:light-dark(#fff,#1f1934);color:light-dark(#1d1730,#eeeaf7);border:1px solid light-dark(#e4ddf3,#2e2648);border-radius:8px;padding:24px;font:13px/1.65 ui-monospace,SFMono-Regular,Consolas,monospace}
#tailnet-md-view code{font:inherit;background:none;color:inherit;padding:0}
@media(max-width:650px){#tailnet-md-toolbar{top:calc(var(--tailnet-nav,0px) + 8px);right:10px}#tailnet-md-view{padding:54px 10px 10px}#tailnet-md-view pre{padding:16px;font-size:12px}}
@media print{#tailnet-md-toolbar,#tailnet-md-view{display:none!important}}
</style>
<div id="tailnet-md-toolbar" role="group" aria-label="Markdown actions"><span id="tailnet-md-status" role="status" aria-live="polite"></span><button id="tailnet-md-toggle" type="button" aria-controls="tailnet-md-view" aria-expanded="false">View MD</button><button id="tailnet-md-copy" type="button">Copy as MD</button></div>
<section id="tailnet-md-view" aria-label="Markdown source" hidden><pre><code id="tailnet-md-text"></code></pre></section>
<script type="application/json" id="tailnet-md-data">${JSON.stringify(markdown).replace(/</g, '\\u003c')}</script>
<script id="tailnet-md-controls">(()=>{
const source=JSON.parse(document.getElementById('tailnet-md-data').textContent);
const view=document.getElementById('tailnet-md-view');
const text=document.getElementById('tailnet-md-text');
const toggle=document.getElementById('tailnet-md-toggle');
const copy=document.getElementById('tailnet-md-copy');
const status=document.getElementById('tailnet-md-status');
text.textContent=source;
let previousOverflow=document.body.style.overflow;
function show(showSource,updateURL=true){
 view.hidden=!showSource;
 toggle.textContent=showSource?'View page':'View MD';
 toggle.setAttribute('aria-expanded',String(showSource));
 document.body.style.overflow=showSource?'hidden':previousOverflow;
 if(updateURL){const url=new URL(location.href);if(showSource)url.searchParams.set('view','md');else url.searchParams.delete('view');history.replaceState(null,'',url);}
}
toggle.addEventListener('click',()=>show(view.hidden));
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!view.hidden){show(false);toggle.focus();}});
copy.addEventListener('click',async()=>{
 try{
  try{await navigator.clipboard.writeText(source);}
  catch(error){
   const field=document.createElement('textarea');field.value=source;field.style.cssText='position:fixed;top:0;left:-9999px';document.body.append(field);field.select();
   let copied=false;try{copied=document.execCommand('copy');}finally{field.remove();copy.focus();}
   if(!copied)throw new Error('Clipboard unavailable');
  }
  status.textContent='Copied';
 }catch(error){show(true);const range=document.createRange();range.selectNodeContents(text);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);status.textContent='Select and copy the Markdown';}
});
show(new URL(location.href).searchParams.get('view')==='md',false);
})();</script>`;
const page = process.argv[3] ? fs.readFileSync(process.argv[3], 'utf8') : `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escape(title)}</title><style>${css}</style></head><body><main><nav><span>Markdown document</span></nav><article>${content}</article><footer>Published from Markdown. Fenced diagrams remain source code.</footer></main></body></html>`;
if (!/<\/body\s*>/i.test(page)) throw new Error('HTML requires a closing body tag to add Markdown controls.');
if (page.includes('id="tailnet-md-toolbar"')) throw new Error('The HTML already contains Markdown controls. Publish the original HTML source.');
process.stdout.write(page.replace(/<\/body\s*>/i, () => controls + '</body>'));
