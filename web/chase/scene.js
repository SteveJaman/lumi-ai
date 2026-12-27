// The wake-up screen's picture: Lux chases Lumi for her tablet. The end of it is ending.js.
// From workshop/design/chase-render/clean/scene.mjs. A 16:9 canvas with no `room` draws exactly that scene;
// fit() moves the camera for every other shape. `seconds` loops every 60 without a seam, `exit` is
// seconds since the ending began (0 = still running), `room` the canvas pixels kept free at the bottom.
import { PUSHES, SHATTER_S, SLAM_S, climb, cracks, drop, pressed, shake, shards, tablet } from './ending.js';

const CAST_W = 1160;                 // both runners at their widest gap, in stage units

/** Where the parts of the 1600 x 900 stage go on a W x H canvas: {s, x, y} per part. */
function fit(W, H, room) {
  const cover = Math.max(W/1600, H/900);
  const bg = {s: cover, x: (W - 1600*cover)/2, y: (H - 900*cover)/2};
  const tight = W/cover < 1420;                                       // narrower than their usual sway: follow them
  const s = Math.min(cover, tight ? W/CAST_W : cover, (H - room)/640);
  const spare = Math.max(0, W/s - CAST_W)/2;
  const middle = Math.max((H - 900*s)/2, tight ? H*.64 - 745*s : -Infinity);     // a tall screen: feet on the deck, not mid-air
  const cast = {s, x: W/2 - 800*s, y: Math.min(middle, H - room - 760*s),
                follow: tight ? 1 - Math.min(1, spare/141) : 0};
  const h = Math.min(W/1600, H/900);
  const hit = {s: h, x: (W - 1600*h)/2, y: H - 900*h, kx: W/h/1600, ky: H/h/900};
  return {bg, cast, hit, stacked: H > W*1.6};
}

const smooth = (x) => { const v = Math.min(1, Math.max(0, x)); return v*v*(3 - 2*v); };

/** Both sisters with their faces and palms on the glass, in stage units of `hit`: nearer and trembling with every push. */
function press(ctx, images, view, exit, look) {
  const {hit: to, stacked} = view;
  let width = 1000 + 760*smooth((exit - SLAM_S + .05)/.13);
  for (const at of PUSHES) width += 45*smooth((exit - at)/.08) + (exit > at ? 75*Math.sin(Math.min(1, (exit - at)/.2)*Math.PI) : 0);
  const shiver = 5*Math.sin(exit*83)*smooth((SHATTER_S - exit)/.02);
  ctx.save();
  ctx.translate(shiver, 0);
  const one = (who, x, y, s) => (palms) => { ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.rotate(who * -.03); pressed(ctx, images, who, look, exit, palms); ctx.restore(); };
  // their hands go over Lux's tablet, squeezed against the glass between them
  const both = (a, b, x, y, s) => { a(false); b(false); ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.rotate(-.06 + .03*Math.sin(exit*61)); tablet(ctx); ctx.restore(); a(true); b(true); };
  if (stacked) {
    // A tall screen: Lumi above, Lux below, each as wide as the screen.
    const s = width*.00082, tall = 900*to.ky, high = 1168*s;
    const step = Math.min(high*.86, tall - high*.78);      // a shorter screen: halos past the top, sleeves past the bottom
    const y0 = 900 - tall + (tall - high - step)*.4;
    both(one(1, 800, y0 + high, s), one(-1, 800, y0 + step + high + 60*s, s), 800, y0 + high - 120*s, s);
  } else {
    const s = width*.00044;
    both(one(-1, 800 - width*.236, 900 + width*.045, s), one(1, 800 + width*.236, 900 + width*.045, s), 800, 900 + width*.045 - 560*s, s);
  }
  ctx.restore();
}

/** After the glass breaks: `shot` (the cracked view without them) falls away in pieces, and the two pop out in front
    of the app, hang there for a blink and drop off the bottom. */
function through(ctx, images, shot, exit) {
  const W = ctx.canvas.width, H = ctx.canvas.height, t = exit - SHATTER_S;
  shards(ctx, shot, exit, W, H);
  const fall = Math.max(0, t - .36), y = H*7*fall*fall - H*.35*fall*(fall < .1 ? 1 : .1/fall);
  if (y < H*1.3) {
    const view = fit(W, H, 0), big = 1 + .14*(1 - Math.exp(-t*16)*Math.cos(t*24));
    ctx.save();
    ctx.translate(W/2, H + y + H*.03*(big - 1)/.14);
    ctx.rotate(.05*smooth(fall/.3));
    ctx.scale(big, big);
    ctx.translate(-W/2, -H);
    ctx.translate(view.hit.x, view.hit.y);
    ctx.scale(view.hit.s, view.hit.s);
    press(ctx, images, view, exit, t < .1 ? ['squeeze', 1.3] : null);
    ctx.restore();
  }
  shards(ctx, null, exit, W, H);
}

/** `bare`: without the sisters on the glass, for the picture that breaks. */
function paint(ctx, images, seconds, exit=0, room=0, bare=false) {
  const {sin,cos,PI,max,min}=Math
  const tau=2*PI, t=seconds%60, phase=t*tau/60
  const W=ctx.canvas.width, H=ctx.canvas.height
  const view=fit(W,H,room)
  const place=v=>{ctx.translate(v.x,v.y);ctx.scale(v.s,v.s)}
  ctx.save()
  if(exit>0){
    // the camera jolts; a little closer so no edge of the bay shows
    const [jx,jy]=shake(exit),j=max(1,H/900)
    ctx.translate(W/2+jx*j,H/2+jy*j)
    const near=1+.03*smooth(exit/.4)
    ctx.scale(near,near)
    ctx.translate(-W/2,-H/2)
  }
  place(view.bg)
  ctx.drawImage(images.bay,-48+44*cos(phase*3),-32,1696,954)
  const band=ctx.createLinearGradient(0,600,0,900)
  band.addColorStop(0,'#07154000')
  band.addColorStop(1,'#031036ba')
  ctx.fillStyle=band
  ctx.fillRect(0,600,1600,300)
  for(let i=0;i<35;i++){
    ctx.fillStyle=i%2?'#bbffff77':'#ffd6ff88'
    ctx.fillRect((i*293+1900-(t*950)%1900)%1900-220,685+i*47%210,30+i%7*17,1.6)
  }
  function glint(x,y,size,color){
    ctx.fillStyle=color
    ctx.beginPath()
    ctx.moveTo(x-size,y)
    ctx.quadraticCurveTo(x,y,x,y-size*1.5)
    ctx.quadraticCurveTo(x,y,x+size,y)
    ctx.quadraticCurveTo(x,y,x,y+size*1.5)
    ctx.quadraticCurveTo(x,y,x-size,y)
    ctx.fill()
  }
  for(let i=0;i<58;i++)glint((i*167+1700-t*85%1700)%1700-50,40+i*139%599,3+3*sin(phase*40+i),'#ecffffbe')
  const drift=95*sin(phase*4)+46*sin(phase*7)
  const gap=485+89*cos(phase*9)+32*sin(phase*14)
  ctx.restore()
  function runner(lux){
    const sheet=lux?images.lux:images.lumi
    const stride=phase*(lux?139:135)/tau+(lux?.27:0)
    const index=Math.floor(stride*8)%4
    const row=index>>1,col=index%2
    const left=col*627, top=row*627
    const base=lux?736:713
    const x=800+drift+(lux?-1:1)*gap*.5
    const jump=max(0,sin(phase*8-(lux?.45:0))-.93)*1090
    const fall=exit>0?drop(exit,lux?.06:0)*((H-view.cast.y)/view.cast.s-150):0
    const y=base-jump-10*cos(stride*tau*2)+fall
    if(view.cast.y+view.cast.s*(y-530)>H)return
    const color=lux?'#ff6689':'#91fff8'
    if(!exit){
      ctx.fillStyle='#08153988'
      ctx.beginPath()
      ctx.ellipse(x,base,151-jump*.6,13,0,0,tau)
      ctx.fill()
    }
    if(!exit)for(let j=0;j<10;j++){
      const age=(stride*2+j*.1)%1
      glint(x-42-age*270,base-16-age*age*(34+j%3*25),8*(1-age),color)
    }
    const size=lux?.8:.83
    const offset=lux?[0,6,11,12]:[0,-3,-2,-4]
    ctx.save()
    ctx.translate(x+offset[index],y)
    ctx.scale(size,size)
    const feet=lux?617:606
    if(lux && index===1){
      ctx.drawImage(sheet,left,top,627,440,-314,-feet,627,440)
      ctx.drawImage(sheet,left+32,440,595,187,-282,440-feet,595,187)
    }else ctx.drawImage(sheet,left,top,627,627,-314,-feet,627,627)
    // Lux's extended boot crosses the atlas gutter in the first pose.
    if(lux && index===0)ctx.drawImage(sheet,627,450,24,145,313,450-feet,24,145)
    ctx.strokeStyle=lux?'#ff5977':'#fff4b2'
    ctx.lineWidth=8
    ctx.lineCap='round'
    for(let j=0;j<3;j++){
      const a=-.7+j*.39
      const length=14+8*sin(phase*32+j)
      const sx=235+cos(a)*45,sy= -440+sin(a)*58
      ctx.beginPath()
      ctx.moveTo(sx,sy)
      ctx.lineTo(sx+cos(a)*length,sy+sin(a)*length)
      ctx.stroke()
    }
    ctx.restore()
  }
  const cam=view.cast
  ctx.save()
  place(cam)
  ctx.translate(-drift*cam.follow,0)
  if(exit<.6){
    runner(true)
    runner(false)
  }
  ctx.restore()
  if(exit>0){
    ctx.save()
    const [jx,jy]=shake(exit),j=max(1,H/900)
    ctx.translate(jx*j,0)
    climb(ctx,images,exit,W,H)
    ctx.restore()
  }
  if(exit>SLAM_S){
    const since=exit-SLAM_S
    const {hit:to}=view
    ctx.save()
    place(to)
    const hit=smooth((since+.05)/.13)
    // no fade: the flash covers the frame where they go from the edge to the glass
    if(!bare)press(ctx,images,view,exit,['squeeze',1+.3*sin(exit*52)])
    const mid=900-450*to.ky                 // the middle of the screen: `hit` stands on its bottom edge
    for(let j=0;j<36;j++){
      const angle=tau*j/36
      const r=620+80*sin(j*13)-hit*130
      ctx.strokeStyle=j%2?'#ffccdfbf':'#dcfffecc'
      ctx.lineWidth=2+j%4
      ctx.beginPath()
      ctx.moveTo(800+cos(angle)*r*to.kx,mid+sin(angle)*r*.77*to.ky)
      ctx.lineTo(800+cos(angle)*1140*to.kx,mid+sin(angle)*1140*to.ky)
      ctx.stroke()
    }
    ctx.restore()
    ctx.save()
    ctx.globalAlpha=.94*(1-smooth(since/.2))
    ctx.fillStyle='#ffffff'
    ctx.fillRect(0,0,W,H)
    ctx.restore()
  }
  if(exit>0)cracks(ctx,exit,W,H)
}

export { fit, paint, through };
