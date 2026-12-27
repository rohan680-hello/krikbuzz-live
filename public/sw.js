const assets=['/','/app.js','/style.css','/icon.svg','/manifest.webmanifest']
self.oninstall=e=>e.waitUntil(caches.open('krik5').then(c=>c.addAll(assets)).then(()=>self.skipWaiting()))
self.onactivate=e=>e.waitUntil(Promise.all(['krik1','krik2','krik3','krik4'].map(k=>caches.delete(k))).then(()=>self.clients.claim()))
self.onpush=e=>{
 const data=e.data.json()
 e.waitUntil(self.registration.showNotification(data.title,{body:data.body,icon:'/icon.svg',tag:'wicket-'+data.seq}))
}
self.onnotificationclick=e=>{
 e.notification.close()
 e.waitUntil(self.clients.matchAll({type:'window'}).then(tabs=>tabs.length?tabs[0].focus():self.clients.openWindow('/')))
}
self.onfetch=e=>{
 const url=new URL(e.request.url)
 if(url.origin===self.location.origin&&assets.includes(url.pathname))
 e.respondWith(fetch(e.request).catch(()=>caches.match(url.pathname)))
}
