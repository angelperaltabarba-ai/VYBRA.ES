/* Caché de la gala: tras la primera carga funciona aunque la red del salón de actos falle */
const V='gala-v38';
self.addEventListener('install',e=>{self.skipWaiting()});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
const isDoc=u=>/\/gala\/?$|\/gala\/(m|movil|index)$|\.html$|\.json$|\.js$/.test(u.pathname);
self.addEventListener('fetch',e=>{const r=e.request,u=new URL(r.url);
  if(r.method==='GET'&&/^(cdnjs\.cloudflare\.com|fonts\.googleapis\.com|fonts\.gstatic\.com)$/.test(u.hostname)){e.respondWith(caches.open(V).then(async c=>{const m=await c.match(r);if(m)return m;try{const n=await fetch(r);if(n.ok||n.type==='opaque')c.put(r,n.clone());return n}catch(x){return Response.error()}}));return}
  if(r.method!=='GET'||u.origin!==location.origin||!u.pathname.startsWith('/gala/'))return;
  const key=u.origin+u.pathname;
  if(isDoc(u)){e.respondWith(fetch(r).then(n=>{if(n.ok){const c=n.clone();caches.open(V).then(x=>x.put(key,c))}return n}).catch(()=>caches.match(key).then(m=>m||Response.error())));return}
  e.respondWith(caches.open(V).then(async c=>{
    let m=await c.match(key);
    if(!m){try{const n=await fetch(u.href);if(n.ok&&n.status===200){c.put(key,n.clone());m=n}else return fetch(r)}catch(x){return fetch(r)}}
    const rg=r.headers.get('range');if(!rg)return m;
    const b=await m.clone().blob(),h=rg.match(/bytes=(\d+)-(\d*)/);if(!h)return m;const s=+h[1],t=h[2]?Math.min(+h[2]+1,b.size):b.size;
    return new Response(b.slice(s,t),{status:206,headers:{'Content-Type':m.headers.get('Content-Type')||'video/mp4','Content-Range':'bytes '+s+'-'+(t-1)+'/'+b.size,'Content-Length':String(t-s)}})}))});
