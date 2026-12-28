// HF-3 (docs/HOME_FIELD.md): the light and the weather drawn over a stadium photo, on a transparent canvas under the
// header's own fade. It never reads the photo's pixels, and lib/gameday.ts decides what there is to draw.
export type Light = 'Original' | 'Day' | 'Dusk' | 'Night';
export type Sky = 'Clear' | 'Clouds' | 'Rain' | 'Snow' | 'Fog';
export interface Atmosphere { light: Light; sky: Sky; wind: number; amount: number } // amount: 1 = steady rain or snow
export const STILL: Atmosphere = { light: 'Original', sky: 'Clear', wind: 0, amount: 1 };
/** What the API knows about the air at a game (api/league_lab_api/venues.py). A missing field is not known, never zero. */
export interface GameAir {
  latitude: number;
  longitude: number;
  roof?: 'fixed' | 'closed' | 'undecided'; // set: the weather does not reach the field, and none is sent
  sky?: Sky;
  temp_f?: number;
  wind?: number; // mph
  precip_in?: number; // over the game's first three hours
  source?: 'forecast' | 'archive' | 'nflverse_observed';
  forecast_at?: string;
}
const nativeNight = new Set(['chi', 'den', 'was']);
const enclosed = new Set(['lv','det','min','ari','ind','dal','hou','atl']);
const aerial = new Set(['jax','ne','ten']);

// Solar altitude in degrees at a timestamp with an explicit zone.
export function gameLight(iso: string | null | undefined, air?: GameAir): Light {
  if (!air || !iso || !/(Z|[+-]\d\d:\d\d)$/i.test(iso) || !Number.isFinite(Date.parse(iso))) return 'Original';
  const rad = Math.PI / 180, d = Date.parse(iso)/86400000-10957.5;
  const g=(357.529+.98560028*d)*rad;
  const l=(280.459+.98564736*d+1.915*Math.sin(g)+.020*Math.sin(2*g))*rad;
  const e=(23.439-.00000036*d)*rad, dec=Math.asin(Math.sin(e)*Math.sin(l));
  const h=(280.46061837+360.98564736629*d+air.longitude)*rad-Math.atan2(Math.cos(e)*Math.sin(l),Math.cos(l));
  const lat=air.latitude*rad;
  const altitude=Math.asin(Math.sin(lat)*Math.sin(dec)+Math.cos(lat)*Math.cos(dec)*Math.cos(h))/rad;
  return altitude>5?'Day':altitude< -6?'Night':'Dusk';
}

export function paintAir(c: CanvasRenderingContext2D, w: number, h: number, id: string, a: Atmosphere, t: number) {
  c.clearRect(0,0,w,h);
  const night=a.light==='Night', dusk=a.light==='Dusk', rain=a.sky==='Rain', snow=a.sky==='Snow';
  const fog=a.sky==='Fog', cloudy=a.sky==='Clouds', dark=nativeNight.has(id);
  const indoor=enclosed.has(id), above=aerial.has(id);
  const scale=Math.max(.6, Math.min(1.55,w/840));
  const wash=(top:string, mid:string, bottom:string)=>{
    const g=c.createLinearGradient(0,0,0,h);
    g.addColorStop(0,top);g.addColorStop(.57,mid);g.addColorStop(1,bottom);
    c.fillStyle=g;c.fillRect(0,0,w,h);
  };
  c.save();
  if (night && !dark) {
    if (indoor) wash('#0712244a','#0b1e3215','#081e3020');
    else if (above) wash('#06162eaf','#0a1d3766','#081b32bc');
    else wash('#03112bf7','#06183162','#07132880');
  } else if (dusk && !dark) {
    wash('#31265294','#ff864424','#431e4233');
  }
  if (rain||cloudy) wash('#243b5399','#4353703e','#192d422b');
  if (snow||fog) wash(fog?'#a8bbced9':'#93aabf6e',fog?'#cfdae695':'#dce7fa30',fog?'#b4c0cd35':'#bdced914');
  const mist=(x:number,y:number,size:number,color:string)=>{
    const g=c.createRadialGradient(x,y,0,x,y,size);
    g.addColorStop(0,color);g.addColorStop(1,'rgba(204,225,250,0)');
    c.fillStyle=g;c.fillRect(x-size,y-size,size*2,size*2);
  };
  c.globalCompositeOperation='screen';
  if(night||dusk||dark){
    for (const x of [.12,.87]) {
      c.globalAlpha=.7+.08*Math.sin(t*1.6+x*21);
      mist(x*w,-.045*h,Math.min(.42*w,h*.72),'#cde6ff5e');
    }
  }
  // A broad moving reflection supplies a short, dry atmospheric cue on player headers.
  if(!rain&&!snow){
    c.globalAlpha=fog?.56:cloudy?.31:.125;
    c.save();c.scale(1,.52);
    for(let i=0;i<3;i++)mist((((t*(.036+i*.004)+.34*i+.23)%1)*1.8-.4)*w,(.47+i*.39)*h,w*.4,'#bdd8ecda');
    c.restore();
  }
  if (snow||rain) {
    const amount=Math.max(40,Math.min(1200,Math.round(a.amount*w*h/(snow?380:360))));
    let seed=74241;
    const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
    const wind=Math.max(0,Math.min(40,a.wind));
    c.fillStyle='#f7fcff';c.strokeStyle='#daeeff';
    for(let i=0;i<amount;i++){
      const z=rand(),depth=.23+.77*z*z, phase=rand()*6.283;
      const drift=scale*depth*(snow?10+wind*2.45:45+wind*6.6);
      const vy=scale*(snow?22+depth*65:265+depth*480);
      const x=(rand()*(w+64)+drift*t+32+(snow?11*Math.sin(t*1.25+phase):0))%(w+64)-32;
      const y=(rand()*(h+60)+vy*t)%(h+60)-30;
      c.globalAlpha=(above?.73:1)*(snow?.55+.45*depth:.38+.47*depth);
      c.beginPath();
      if(snow){
        c.arc(x,y,(1+2.5*depth*depth)*Math.max(.85,scale),0,Math.PI*2);c.fill();
      }else{
        c.lineWidth=(.7+1*depth)*Math.max(.85,scale);
        c.moveTo(x,y);c.lineTo(x+drift*.034,y+vy*.034);c.stroke();
      }
    }
  }
  c.restore();
}

// Svelte action. Keep the fade, title and buttons above the canvas. Freeze when out of view.
export function animateAir(node: HTMLCanvasElement, settings: { id:string; air:Atmosphere; continuous?:boolean; paused?:boolean }) {
  const c=node.getContext('2d');
  if(!c)return;
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  let visible=false, frame=0, previous=0, elapsed=0, w=0, h=0;
  const render=()=>{if(w&&h)paintAir(c,w,h,settings.id,settings.air,elapsed)};
  function tick(ms:number){
    if(ms-previous>=40){
      elapsed+=Math.min(.1,(ms-previous)/1000);previous=ms;render();
    }
    if(settings.continuous||elapsed<4.7)frame=requestAnimationFrame(tick);
  }
  function sync(){
    cancelAnimationFrame(frame);previous=performance.now();render();
    if(visible&&w&&h&&!document.hidden&&!settings.paused&&!reduced.matches&&(settings.continuous||elapsed<4.7))frame=requestAnimationFrame(tick);
  }
  const visibility=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()});
  const size=new ResizeObserver(()=>{
    w=node.clientWidth;h=node.clientHeight;
    const d=Math.min(window.devicePixelRatio||1,1.5);
    node.width=Math.round(w*d);node.height=Math.round(h*d);c.setTransform(d,0,0,d,0,0);sync();
  });
  visibility.observe(node);size.observe(node);
  document.addEventListener('visibilitychange',sync);reduced.addEventListener('change',sync);
  return {
    update(next:typeof settings){if(settings.id!==next.id||settings.air.sky!==next.air.sky)elapsed=0;settings=next;sync()},
    destroy(){cancelAnimationFrame(frame);size.disconnect();visibility.disconnect();document.removeEventListener('visibilitychange',sync);reduced.removeEventListener('change',sync)}
  };
}
