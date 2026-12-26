/* The picture behind the chat: dots that form an aircraft, then regroup into the demo's real route network.
   AIR and ROUTES are copied from data/indigo_chatbot.db. */
const AIR={"DEL":["Delhi",28.56,77.1],"BOM":["Mumbai",19.09,72.87],"BLR":["Bengaluru",13.2,77.71],"HYD":["Hyderabad",17.24,78.43],"MAA":["Chennai",12.99,80.17],"CCU":["Kolkata",22.66,88.45],"AMD":["Ahmedabad",23.08,72.64],"PNQ":["Pune",18.58,73.92],"GOI":["Goa",15.38,73.83],"COK":["Kochi",10.15,76.4],"JAI":["Jaipur",26.82,75.81],"LKO":["Lucknow",26.76,80.89],"PAT":["Patna",25.59,85.09],"GAU":["Guwahati",26.11,91.59],"SXR":["Srinagar",33.99,74.77],"IXC":["Chandigarh",30.67,76.79],"VNS":["Varanasi",25.45,82.86],"IDR":["Indore",22.72,75.8],"VTZ":["Visakhapatnam",17.72,83.22],"VGA":["Vijayawada",16.53,80.8],"TIR":["Tirupati",13.63,79.54],"DXB":["Dubai",25.25,55.36],"DOH":["Doha",25.27,51.61],"SIN":["Singapore",1.36,103.99],"BKK":["Bangkok",13.68,100.75],"KUL":["Kuala Lumpur",2.75,101.71],"KTM":["Kathmandu",27.7,85.36],"CMB":["Colombo",7.18,79.88],"IST":["Istanbul",41.27,28.75]},ROUTES=[["AMD","DEL"],["BKK","CCU"],["BKK","DEL"],["BLR","BOM"],["BLR","CCU"],["BLR","COK"],["BLR","DEL"],["BLR","HYD"],["BLR","KUL"],["BLR","PNQ"],["BLR","SIN"],["BLR","VNS"],["BOM","CCU"],["BOM","COK"],["BOM","DEL"],["BOM","DXB"],["BOM","GOI"],["BOM","HYD"],["BOM","IDR"],["BOM","JAI"],["CCU","DEL"],["CCU","GAU"],["CCU","MAA"],["CMB","MAA"],["DEL","DXB"],["DEL","GAU"],["DEL","GOI"],["DEL","HYD"],["DEL","IST"],["DEL","IXC"],["DEL","KTM"],["DEL","LKO"],["DEL","MAA"],["DEL","PAT"],["DEL","PNQ"],["DEL","SXR"],["DOH","HYD"],["HYD","MAA"],["HYD","TIR"],["HYD","VGA"],["HYD","VTZ"],["MAA","SIN"]]
const ALIAS={Bangalore:'BLR',Bombay:'BOM',Calcutta:'CCU',Madras:'MAA',Banaras:'VNS',Vizag:'VTZ',Cochin:'COK'}
// All three outlines run clockwise: one drawn the other way would cut a hole where it overlaps the wing.
const PLANE='M0-100C7-96 10-86 10-74L10-28L95 20L97 30L36 11L10 13L9.500 58L7 70L37 90L37 98L5 91L0 100L-5 91L-37 98L-37 90L-7 70L-9.500 58L-10 13L-36 11L-97 30L-95 20L-10-28L-10-74C-10-86-7-96 0-100ZM33-35C39-35 39-27 38.500-8L27.500-8C27-27 27-35 33-35ZM-33-35C-27-35-27-27-27.500-8L-38.500-8C-39-27-39-35-33-35Z'
// Approximate coastlines drawn by hand as lon,lat pairs. Land and sea only: no country borders. The last two are inland seas.
const LAND=['5 85 5 41 24 41 26 40.7 26.3 39.5 26.8 38.3 27.3 37 28.3 36.7 30.6 36.8 32 36.1 34 36.3 36 36.8 35.8 35.5 35.1 33 34.3 31.3 32.5 31.2 32.7 29.8 34.2 27.8 34.9 29.5 36.5 26.2 39 21.8 41.5 17.8 42.7 15.5 43.5 12.7 45 12.9 48.5 14 52.2 15.6 55 17 57.7 19 59.8 22.5 58.6 23.7 56.8 24.4 56.4 26.2 55.2 25.3 54 24.2 51.6 24.2 51.5 25.9 50.8 25.4 50.1 26.6 48.6 28.3 48 29.8 49 30.4 50.8 29.2 51.6 27.8 54 26.6 56.3 27.1 57.3 25.7 61.5 25.1 64.5 25.2 66.6 25.3 67 24.7 68.2 23.7 68.6 23.2 70 22.9 70.3 22.6 69.1 22.4 69.2 22.1 70.3 20.95 71 20.75 72.1 21.2 72.3 22.2 72.7 22.1 72.6 21.2 72.85 20.4 72.75 19.2 72.9 18.4 73.3 17 73.8 15.5 74.3 14.5 74.8 12.9 75.6 11.5 76.2 10 76.6 8.8 77.5 8.05 78.1 8.6 78.4 9.1 79.2 9.3 79 9.7 79.85 10.3 79.8 11.9 80.3 13.2 80.1 14.5 80.2 15.6 81 15.8 82.3 16.6 83.4 17.7 85 19.3 86.4 19.95 87 20.8 87.2 21.4 88.2 21.6 89.5 21.7 90.5 22.2 91.8 22.4 92.3 20.9 94 19.2 94.5 17.5 94.3 16 95.4 15.7 96.8 17.1 97.7 15.8 98.2 14 98.7 12 98.6 10 98.3 8 99.3 7.2 100.3 6 100.7 4 101.4 2.8 103.4 1.35 104.1 1.4 103.4 3.5 103.3 5 102.2 6.2 100.6 7.2 99.9 9 99.2 10.3 99.9 12 100 13.3 100.9 13.4 101 12.7 102.5 12 103.5 10.7 104.8 10.3 104.8 8.6 106.7 10.3 109 11.4 109.3 13 108.8 15.3 106.7 17.8 105.7 19 106.7 20.5 108.2 21.5 110 21.4 110.4 20.4 110.7 21.3 114 22.3 118 24 135 40 135 85',
 '10 33 22 32.8 25 31.6 29 30.9 31 31.5 32.5 31.2 32.6 29.9 33.6 27.8 35.5 24 37.2 21 37.4 18.8 39.5 15.6 41.2 14.6 43.1 12.6 43.3 11.5 45 10.5 48 11.2 51.2 11.9 50.8 9.3 48 4.5 44 1 41.5 -2 40 -5 39.5 -12 10 -12','79.9 9.7 80.8 9.2 81.3 8.4 81.85 7.3 81.6 6.4 80.6 5.95 80 6.5 79.75 8',
 '95.3 5.6 97.5 5.2 100.3 2.6 103 .6 103.6 -1 106 -3 106 -6 104.5 -5.8 101.5 -3 98.8 1.6 97 3.4','109 1.8 109.1 -1 110.2 -3 116 -4 117 1 119 5 117 7 113 3.3 111 1.7','108.7 19.3 110.5 20 110.9 19.3 109.5 18.2',
 '28 41.4 31 41.2 33 42 35 42 38 41 41.5 41.5 39 44 37 45.2 33.5 44.5 33 46 30.5 46 28.6 44','49 37.6 51 36.8 54 37 53.8 39 53 41 52.5 42 51 44.5 53 46.5 49 46.5 47.5 43 49.5 40.5'].map(t=>{const n=t.split(' ').map(Number),o=[];for(let i=0;i<n.length;i+=2)o.push([n[i],n[i+1]]);return o})
const inside=(q,x,y)=>{let c=false;for(let i=0,j=q.length-1;i<q.length;j=i++){const[a,b]=q[i],[d,e]=q[j];if(b>y!==e>y&&x<(d-a)*(y-b)/(e-b)+a)c=!c}return c}
const isLand=(x,y)=>LAND.slice(0,6).some(q=>inside(q,x,y))&&!LAND.slice(6).some(q=>inside(q,x,y))
const cityCode={...ALIAS};for(const k in AIR)cityCode[AIR[k][0]]=cityCode[k]=k
const NAMES=Object.keys(cityCode).sort((a,b)=>b.length-a.length).join('|')
const LEG=new RegExp(`\\b(${NAMES})\\b(?:\\s*\\([A-Z]{3}\\))?\\s*(?:to|se|→|-)\\s*(${NAMES})\\b`,'i')
const codeOf=s=>cityCode[Object.keys(cityCode).find(k=>k.toLowerCase()===s.toLowerCase())]
function findLeg(text){const m=LEG.exec(text||'');if(!m)return null;const a=codeOf(m[1]),b=codeOf(m[2]);return a&&b&&a!==b?[a,b]:null}
function km(a,b){const r=Math.PI/180,[,p,q]=AIR[a],[,u,v]=AIR[b],h=Math.sin((u-p)*r/2)**2+Math.cos(p*r)*Math.cos(u*r)*Math.sin((v-q)*r/2)**2;return Math.round(12742*Math.asin(Math.sqrt(h)))}

const Stage=(()=>{
 const cv=document.querySelector('#stage'),cx=cv.getContext('2d'),still=matchMedia('(prefers-reduced-motion:reduce)').matches
 const hit=document.createElement('canvas').getContext('2d'),plane=new Path2D(PLANE),TILT=.86,dir=[Math.sin(TILT),-Math.cos(TILT)]
 let W=0,H=0,dots=[],mode='plane',chat=false,leg=null,legAt=0,flyAt=0,mapA=0,last=0,mouse=[-999,-999],view={x:0,y:0,s:1,lon:81,lat:21}
 const wide=()=>W>=900
 const area=()=>wide()?{x:24,y:84,w:W*.42-48,h:H-250}:{x:0,y:0,w:W,h:H}
 function shape(){ // where the aircraft sits
  if(chat){const a=area();return{x:a.x+a.w/2,y:a.y+a.h/2,R:Math.min(a.w,a.h)*.46}}
  return wide()?{x:W*.715,y:H*.47,R:Math.min(W*.33,H*.52)}:{x:W*.56,y:H*.235,R:Math.min(W*.5,H*.25)}}
 function build(){const step=wide()?1/47:1/30,c=Math.cos(TILT),s=Math.sin(TILT),out=[]
  // the grid follows the fuselage, so both halves of the aircraft match dot for dot
  const n=Math.ceil(1.1/step)
  for(let j=-n;j<=n;j++)for(let i=-n;i<=n;i++){const px=i*step,py=j*step
   if(!hit.isPointInPath(plane,px*100,py*100))continue
   const far=Math.abs(px),size=far<.11?1-far*2.2:.88-far*.4
   out.push({ax:px*c-py*s,ay:px*s+py*c,ar:step*.47*size,sky:false})}
  for(const e of[-.33,.33])for(let i=0;i<34;i++)out.push({trail:i/34,ex:e,ar:step*.36,sky:true})
  dots=out.map((d,i)=>({...d,x:W*(wide()?.45+Math.random()*.6:Math.random()),y:Math.random()*H*(wide()?1:.5),r:0,k:3+((i*7919)%100)/22,n:i}))
  land()}
 // the same dots, as an even grid over land for the view we are moving to
 function land(){const f=fit(),g=wide()?12:11,w=wide()?W*.43:W,cells=[]
  for(let y=78;y<H+g;y+=g)for(let x=g/2;x<w;x+=g)if(isLand(f.lon+(x-f.x)/.93/f.s,f.lat-(y-f.y)/f.s))cells.push([x,y])
  while(dots.length<cells.length){const d=dots[Math.random()*dots.length|0];dots.push({...d,ar:0,trail:undefined,ax:d.ax??0,ay:d.ay??0,r:0})}
  dots.forEach((d,i)=>{const c=cells[Math.floor(i*cells.length/dots.length)],first=!i||Math.floor((i-1)*cells.length/dots.length)!==Math.floor(i*cells.length/dots.length);d.mx=c?c[0]:0;d.my=c?c[1]:0;d.mr=first?2.3:0})}
 const P=(lon,lat)=>[view.x+(lon-view.lon)*.93*view.s,view.y-(lat-view.lat)*view.s]
 const at=k=>P(AIR[k][2],AIR[k][1])
 function arc(a,b,u){const[p,q]=at(a),[r,s]=at(b),mx=(p+r)/2+(s-q)*.13,my=(q+s)/2-Math.abs(r-p)*.13-6,v=1-u;return[v*v*p+2*v*u*mx+u*u*r,v*v*q+2*v*u*my+u*u*s]}
 function fit(){let a=68.5,b=94,c=7,d=35.5;if(leg)for(const k of leg){a=Math.min(a,AIR[k][2]-4);b=Math.max(b,AIR[k][2]+4);c=Math.min(c,AIR[k][1]-2);d=Math.max(d,AIR[k][1]+2)}
  const r=area();return{x:r.x+r.w/2,y:r.y+r.h/2,s:Math.min(r.w/((b-a)*.93),r.h/(d-c)),lon:(a+b)/2,lat:(c+d)/2}}
 function frame(now){const t=now/1000,dt=still?9:Math.min(.3,t-last||.016);last=t
  if(!still)requestAnimationFrame(frame)
  if(chat&&!wide()&&!flyAt)return cx.clearRect(0,0,W,H)                     // covered by the chat on phones
  const f=fit();for(const k in f)view[k]+=(f[k]-view[k])*(view.on?1-Math.exp(-dt*3.2):1);view.on=1
  const isMap=mode==='map';mapA+=((isMap?1:0)-mapA)*(1-Math.exp(-dt*2.5))
  const s=shape();let fx=0,fy=still?0:Math.sin(t*.9)*7
  if(flyAt){const q=t-flyAt;if(q>1.5){const z=(q-1.5)**2*900;fx=dir[0]*z;fy+=dir[1]*z}if(q>3){flyAt=0;mode='map'}}
  cx.clearRect(0,0,W,H)
  const sweep=still?-9:(t*.55%3.4)-1.7
  for(const pass of[0,1]){cx.fillStyle=pass||isMap?'#8fdcff':'#fff';cx.globalAlpha=1-mapA*.28;cx.beginPath()
   for(const d of dots){if(+d.sky!==pass)continue;let tx,ty,tr
    if(isMap){tx=d.mx;ty=d.my;tr=d.mr}
    else if(d.trail!=null){const u=still?d.trail:(d.trail+t*.09)%1,py=.2+u*2.3,c=Math.cos(TILT),n=Math.sin(TILT);tx=s.x+(d.ex*c-py*n)*s.R+fx;ty=s.y+(d.ex*n+py*c)*s.R+fy;tr=d.ar*s.R*(1-u)}
    else{tx=s.x+d.ax*s.R+fx;ty=s.y+d.ay*s.R+fy;tr=d.ar*s.R*(1+.38*Math.exp(-((((d.ax-d.ay)*.7-sweep)/.16)**2)))}
    const k=1-Math.exp(-dt*(flyAt&&t-flyAt>1.5?16:d.k));d.x+=(tx-d.x)*k;d.y+=(ty-d.y)*k;d.r+=(tr-d.r)*k
    if(d.trail!=null&&!isMap&&Math.hypot(tx-d.x,ty-d.y)>60&&d.r>1)d.r=0
    let x=d.x,y=d.y;const gx=x-mouse[0],gy=y-mouse[1],g=Math.hypot(gx,gy);if(g<120&&g>0){const w=(1-g/120)**2*34;x+=gx/g*w;y+=gy/g*w}
    if(d.r>.2){cx.moveTo(x+d.r,y);cx.arc(x,y,d.r,0,6.283)}}cx.fill()}
  if(mapA>.02)map(t);cx.globalAlpha=1}
// Labels sit on the sea side where they can. With no route chosen, one demo flight at a time crosses the map.
 const MAJOR={DEL:1,BOM:-1,BLR:-1,HYD:1,MAA:1,CCU:1,AMD:-1,GAU:1},LOCAL=ROUTES.filter(l=>l.every(k=>AIR[k][2]>70&&AIR[k][2]<93)),TURN=4.6
 function label(k,side,big,dim){const[x,y]=at(k);cx.font=`${big?600:500} ${big?17:14}px Poppins,"Segoe UI",sans-serif`;const w=cx.measureText(AIR[k][0]).width,g=big?14:10;let s=side;if(s<0&&x-g-w<6)s=1;if(s>0&&wide()&&x+g+w>W*.42-8)s=-1
  const p=s>0?x+g:x-g-w;cx.lineJoin='round';cx.lineWidth=5;cx.strokeStyle='#00007d';cx.strokeText(AIR[k][0],p,y);cx.fillStyle=big?'#fff':'#d1efff';cx.fillText(AIR[k][0],p,y)}
 function map(t){cx.globalAlpha=mapA;cx.textBaseline='middle'
  const n=Math.floor(t/TURN),now=leg||(still?null:LOCAL[n*11%LOCAL.length]),t0=leg?legAt:n*TURN
  cx.globalAlpha=mapA*(leg?.55:1);cx.fillStyle='#fff';cx.beginPath();for(const k in AIR){if(now&&now.includes(k))continue;const[x,y]=at(k);cx.moveTo(x+3.6,y);cx.arc(x,y,3.6,0,6.283)}cx.fill()
  cx.globalAlpha=mapA;if(!leg)for(const k in MAJOR)if(!now||!now.includes(k))label(k,MAJOR[k])
  if(!now)return
  const[a,b]=now,q=still?1:Math.min(1,(t-t0)/1.3),e=1-(1-q)**3
  if(!leg)cx.globalAlpha=mapA*Math.min(1,(TURN-(t-t0))/.5)
  cx.strokeStyle='#fff';cx.lineWidth=leg?3:2;cx.lineCap='round';cx.beginPath()
  for(let i=0;i<=40;i++){const p=arc(a,b,e*i/40);i?cx.lineTo(...p):cx.moveTo(...p)}cx.stroke()
  const east=at(b)[0]>=at(a)[0]?1:-1
  for(const[k,side]of[[a,-east],[b,east]]){const[x,y]=at(k);cx.fillStyle='#ffbd12';cx.beginPath();cx.arc(x,y,leg?6:5,0,6.283);cx.fill();label(k,side,true)}
  const u=still?.5:leg?((t-t0)/6)%1:Math.min(1,(t-t0)/(TURN-.4)),p=arc(a,b,Math.min(u,e)),m=arc(a,b,Math.max(0,Math.min(u,e)-.01)),z=arc(a,b,Math.min(1,Math.min(u,e)+.01)),c=leg?.17:.13
  cx.save();cx.translate(...p);cx.rotate(Math.atan2(z[1]-m[1],z[0]-m[0])+Math.PI/2);cx.scale(c,c);cx.fillStyle='#fff';cx.strokeStyle='#000099';cx.lineWidth=18;cx.stroke(plane);cx.fill(plane);cx.restore()}
 function size(){const d=Math.min(2,devicePixelRatio||1),w0=wide();W=innerWidth;H=innerHeight;cv.width=W*d;cv.height=H*d;cx.setTransform(d,0,0,d,0,0);if(!dots.length||w0!==wide())build();else land();view.on=0;if(still)redraw()}
 const redraw=()=>still&&requestAnimationFrame(t=>{frame(t);frame(t)})
 addEventListener('resize',size);addEventListener('pointermove',e=>{if(e.pointerType==='mouse'&&!still)mouse=[e.clientX,e.clientY]})
 document.documentElement.addEventListener('pointerleave',()=>mouse=[-999,-999])
 size();still?redraw():requestAnimationFrame(frame)
 return{home(){chat=false;mode='plane';leg=null;land();flyAt=0;redraw()},chat(){if(!chat){chat=true;mode='map';redraw()}},
  leg(l){if(!l||leg&&l+''===leg+'')return;leg=l;legAt=performance.now()/1000;land();redraw()},
  takeoff(){if(!still&&wide()){mode='plane';flyAt=performance.now()/1000}}}
})()
