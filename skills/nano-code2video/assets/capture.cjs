// SPDX-License-Identifier: Apache-2.0
// Adapted from NVlabs/nanolize (1eabee6) nano-code2video/skill/assets/capture.cjs
// Modified for Windows & portable <00Pipeline>/Hyperframes toolchain (relative paths).
const fs=require('node:fs'),path=require('node:path'),http=require('node:http')
const W=1920,H=1080,FPS=60,DUR=24,N=Math.round(FPS*DUR)
const {spawn,execFileSync}=require('node:child_process'),{once}=require('node:events')
const {chromium}=require('playwright-core')
const out=process.argv[2],ts=process.argv.slice(3).map(Number),pre=ts.length>0
const rw=pre?W>>1:W,rh=pre?H>>1:H,td=path.dirname(require.resolve('three')),jsm=path.join(td,'../examples/jsm')
const map={'/three.js':path.join(td,'three.module.js'),'/three.core.js':path.join(td,'three.core.js'),'/scene.js':path.join(__dirname,'scene.js')}
const html='<!doctype html><script type="importmap">{"imports":{"three":"/three.js","three/addons/":"/addons/"}}</script><script type=module src=/scene.js></script>'
const findPipelineRoot=()=>{if(process.env.PIPELINE_ROOT&&fs.existsSync(process.env.PIPELINE_ROOT))return path.resolve(process.env.PIPELINE_ROOT);let d=__dirname;for(let i=0;i<6;i++){if(fs.existsSync(path.join(d,'Hyperframes','toolchain','ffmpeg','bin')))return d;const p=path.dirname(d);if(p===d)break;d=p}return undefined}
const pipeRoot=findPipelineRoot(),isWin=process.platform==='win32'
const findFfmpeg=()=>{for(const k of ['FFMPEG_PATH','HYPERFRAMES_FFMPEG_PATH'])if(process.env[k]&&fs.existsSync(process.env[k]))return process.env[k];if(pipeRoot){const c=path.join(pipeRoot,'Hyperframes','toolchain','ffmpeg','bin',isWin?'ffmpeg.exe':'ffmpeg');if(fs.existsSync(c))return c}return 'ffmpeg'}
const findBrowser=()=>{const names=isWin?['chrome','msedge','chromium']:['chromium','google-chrome','msedge'];for(const b of names)try{const r=execFileSync(isWin?'where.exe':'which',[b],{encoding:'utf8',stdio:['ignore','pipe','ignore']}).split(/\r?\n/).find(x=>x.trim());if(r&&fs.existsSync(r.trim()))return r.trim()}catch{}if(pipeRoot&&isWin){const cdir=path.join(pipeRoot,'Hyperframes','.runtime','cache','chrome','chrome-headless-shell');if(fs.existsSync(cdir)){for(const v of fs.readdirSync(cdir)){const exe=path.join(cdir,v,'chrome-headless-shell-win64','chrome-headless-shell.exe');if(fs.existsSync(exe))return exe}}}return undefined}
const ff=spawn(findFfmpeg(),['-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s',`${rw}x${rh}`,'-r',String(FPS),'-i','pipe:0',
 '-vf','vflip,scale=out_color_matrix=bt709:out_range=tv','-an','-threads','6',
 ...(pre?['-q:v','2',path.join(out,'f%02d.jpg')]:['-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','15','-color_primaries','bt709','-colorspace','bt709','-color_trc','bt709','-movflags','+faststart',out])],{stdio:['pipe','inherit','inherit']})
ff.stdin.on('error',e=>{console.error(e);bad=true;browser?.close()})
const ffDone=once(ff,'close').then(([c])=>{if(c){process.exitCode=1;bad=true;browser?.close();console.error('ffmpeg '+c)}})
let got=0,bad=false,browser,t0=Date.now(),total=pre?ts.length:N
const srv=http.createServer((req,res)=>{
 if(req.url==='/f'&&req.method==='POST'){
  let n=0;req.on('data',c=>{n+=c.length});req.pipe(ff.stdin,{end:false})
  req.on('end',()=>{if(n!==rw*rh*4){bad=true;res.statusCode=400}else if(++got%180===0||got===total)console.error(`frame ${got}/${total} (${((Date.now()-t0)/1e3).toFixed(1)}s)`);res.end()})
 }else if(map[req.url]||req.url.startsWith('/addons/')){
  res.setHeader('Content-Type','text/javascript');fs.createReadStream(map[req.url]||path.join(jsm,req.url.slice(8))).pipe(res)
 }else if(req.url==='/'){res.setHeader('Content-Type','text/html');res.end(html)}else res.writeHead(204).end()
})
;(async()=>{
 srv.listen(0,'127.0.0.1');await once(srv,'listening')
 const exe=findBrowser()
 browser=await chromium.launch({...(exe?{executablePath:exe}:{}),headless:true,args:[
  '--headless=new','--js-flags=--expose-gc','--no-sandbox','--disable-gpu-sandbox','--disable-dev-shm-usage','--ignore-gpu-blocklist','--disable-gpu-watchdog','--use-angle=vulkan','--enable-features=Vulkan','--disable-background-timer-throttling','--disable-renderer-backgrounding']})
 const page=await browser.newPage({viewport:{width:rw,height:rh}})
 page.on('pageerror',e=>{console.error(e);bad=true;browser.close()})
 page.on('console',m=>{if(m.type()==='error'){console.error(m.text());bad=true;browser.close()}})
 await page.goto('http://127.0.0.1:'+srv.address().port)
 await page.waitForFunction(()=>typeof window.initFilm==='function',null,{timeout:60000})
 const list=pre?ts:Array.from({length:N},(_,i)=>i/FPS)
 await page.evaluate(async([w,h,frames])=>{
  const {draw,gl}=await window.initFilm(w,h),bufs=[new Uint8Array(w*h*4),new Uint8Array(w*h*4)]
  let req=Promise.resolve()
  for(let i=0;i<frames.length;i++){
   draw(frames[i]);const b=bufs[i&1];gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,b)
   if(gl.isContextLost()||gl.getError())throw Error('WebGL err '+i)
   await req;req=fetch('/f',{method:'POST',body:new Blob([b])}).then(r=>{if(!r.ok)throw Error('pipe '+r.status)})
   if((i&15)===15)gc()
  }
  await req
 },[rw,rh,list])
 if(bad||got!==list.length)throw Error(`failed: ${got}/${list.length} frames, error above`)
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{ff.stdin.end();await Promise.allSettled([ffDone,browser?.close()]);srv.close()})
