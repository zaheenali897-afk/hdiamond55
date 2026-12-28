import { clamp, mix } from '../lib/math.js';

/* Fallen snow: one body of particles in a box the size of the window. A FLIP fluid (particles carry the snow, a grid keeps it
   incompressible, so it can never be squeezed into a spike) with granular friction, so it rests in drifts instead of levelling like water. */
export function createSim(S, touch) {
  const o={asleep:true,count:0,N:0}, G=13, DEN=3.2, SMOOTH=14, STEEP=1.5, REPOSE=.75;
  // how hard a jolt must be to break flakes off the drift, the share of the surface and of deeper snow it lifts, how much harder it gets once the drift has set, and the jolt that makes the whole mass slide
  // base: how much of a jolt reaches snow deep in the drift (the bottom grips the ground, the top slides), grip: its friction there; air: how much flying flakes follow the window
  const LOFT=touch?{at:.4,top:.6,deep:.15,set:0,slide:.3,base:1,grip:0,air:.3,air2:.45,push:1,reach:0}:{at:1.8,top:.04,deep:0,set:1.5,slide:1.3,base:.03,grip:.8,air:.05,air2:.1,push:1.6,reach:.04};
  let r,h,nx=0,ny,nc,N,Wd,Hd,x,y,u,v,live,dn,gu,gv,du,dv,pu,pv,typ,den,cs,ci,H,Ht,M,Hp,Hi,px,py,al=1,bw,rs,dp,ctop,area=1,quiet=0,cur=0,sg=[0,-1],clock=0,jLo=1,jHi=1,lf,cg=[0,-1],lg=[0,-1],calm=0,stick=0,since=9;
  o.init=(w,hh,n)=>{
    if(!x){N=o.N=n;x=new Float32Array(n);y=new Float32Array(n);u=new Float32Array(n);v=new Float32Array(n);live=new Uint8Array(n);dn=new Uint8Array(n);ci=new Int32Array(n);lf=new Float32Array(n);bw=new Float32Array(n);rs=new Uint8Array(n);px=new Float32Array(n);py=new Float32Array(n);dp=new Float32Array(n);}
    const h0=Math.sqrt(S.depth*w/(3.46*N))/.3, old=Wd; nx=Math.max(8,Math.round(w/h0))+2; h=w/(nx-2); r=.3*h; ny=Math.ceil(hh/h)+2; nc=nx*ny; Wd=w; Hd=(ny-2)*h;
    gu=new Float32Array(nc);gv=new Float32Array(nc);du=new Float32Array(nc);dv=new Float32Array(nc);pu=new Float32Array(nc);pv=new Float32Array(nc);typ=new Int8Array(nc);den=new Float32Array(nc);cs=new Int32Array(nc+1);
    H=new Float32Array(nx);Ht=new Float32Array(nx);M=new Float32Array(nx);ctop=new Int16Array(nx);Hp=new Float32Array(nx);Hi=new Float32Array(nx);area=h*h/DEN;
    if(old)for(let i=0;i<N;i++)if(live[i]){x[i]=clamp((x[i]-old/2)*w/old+w/2,r,w-r);y[i]=Math.min(y[i],Hd-r);}   // window resized: the snow comes along
    Object.assign(o,{r,h,nx,W:Wd,H:Hd}); o.asleep=false; quiet=0; heights(1); px.set(x);py.set(y);Hp.set(H);Hi.set(H);al=1;
  };
  o.spawn=(X,Y,U,V)=>{ for(let k=0;k<N;k++){const i=(cur+k)%N;if(!live[i]){cur=i+1;live[i]=1;dn[i]=0;lf[i]=0;bw[i]=0;rs[i]=0;px[i]=x[i]=clamp(X+Wd/2,r,Wd-r);py[i]=y[i]=clamp(Y,r,Hd-r);u[i]=U;v[i]=V;o.count++;o.asleep=false;quiet=0;calm=0;return true;}} return false; };
  o.clear=f=>{ for(let i=0;i<N;i++)if(live[i]&&Math.random()<f){live[i]=0;o.count--;} heights(.3); Hp.set(H);Hi.set(H); };
  const hAt=xx=>{const t=clamp(xx/h+.5,1,nx-2),i=t|0;return mix(H[i],H[Math.min(nx-2,i+1)],t-i);}, hDraw=xx=>{const t=clamp(xx/h+.5,1,nx-2),i=t|0;return mix(Hi[i],Hi[Math.min(nx-2,i+1)],t-i);};
  o.heightAt=X=>hDraw(X+Wd/2);
  o.column=X=>clamp((X+Wd/2)/h+.5,1,nx-2);     // for the renderer: which height sample a world x reads
  o.heights=()=>Hi;
  o.melt=(X,rad,n)=>{ let k=0; const cx=X+Wd/2; // heat takes the top of the drift first
    for(let t=0;t<N*2&&k<n;t++){const i=Math.random()*N|0;if(!live[i]||Math.abs(x[i]-cx)>rad)continue;const top=hAt(x[i]);if(y[i]>top-.3-Math.random()*.25){live[i]=0;o.count--;k++;}}
    if(k){o.asleep=false;quiet=0;} return k; };
  o.pack=(a,z0)=>{ for(let i=0;i<N;i++){const j=i*4; if(!live[i]){a[j+1]=-99;a[j+3]=0;continue;} const X=px[i]+(x[i]-px[i])*al,Y=py[i]+(y[i]-py[i])*al;a[j]=X-Wd/2;a[j+1]=Y;a[j+2]=Y-hDraw(X);a[j+3]=.5+.5*bw[i];} };
  o.airborne=()=>{let n=0;for(let i=0;i<N;i++)if(live[i]&&!dn[i]&&!rs[i])n++;return n;};
  o.calib=()=>{let a=0,n=0;const top=new Float32Array(nx);for(let i=0;i<N;i++)if(live[i]&&(dn[i]||rs[i])){n++;const c=clamp(Math.round(x[i]/h+.5),1,nx-2);top[c]=Math.max(top[c],y[i]+r);}for(let c=1;c<nx-1;c++)a+=top[c]*h;return n?h*h/(a/n):0;};
  o.maxDen=()=>{let m=0;for(let c=0;c<nc;c++)m=Math.max(m,den[c]);return m;};
  o.peak=()=>{let m=0;for(let i=1;i<nx-1;i++)m=Math.max(m,Hi[i]);return m;};

  function heights(k){ // the drift's surface: every settled particle adds its own bit of height to the two nearest columns, so it rises and falls without steps
    M.fill(0); for(let i=0;i<N;i++){ if(!live[i]||bw[i]<=0)continue; const t=clamp(x[i]/h+.5,1,nx-2.001),c=t|0,f=t-c; M[c]+=bw[i]*(1-f);M[c+1]+=bw[i]*f; }
    const q=area/h; M[0]=M[1];M[nx-1]=M[nx-2];
    for(let i=1;i<nx-1;i++)Ht[i]=(M[i-1]+2*M[i]+M[i+1])*.25*q; Ht[0]=Ht[1];Ht[nx-1]=Ht[nx-2];
    for(let i=1;i<nx-1;i++)M[i]=(Ht[i-1]+2*Ht[i]+Ht[i+1])*.25; const st=STEEP*h;
    for(let i=2;i<nx-1;i++)if(M[i]>M[i-1]+st)M[i]=M[i-1]+st; for(let i=nx-3;i>0;i--)if(M[i]>M[i+1]+st)M[i]=M[i+1]+st;
    for(let i=1;i<nx-1;i++)H[i]+=(M[i]-H[i])*k; H[0]=H[1];H[nx-1]=H[nx-2];
  }
  function classify(){ const n=ny, vert=Math.abs(cg[1])>=Math.abs(cg[0]), back=vert?(cg[1]<0?-1:1):(cg[0]<0?-n:n); jLo=ny;jHi=0;
    for(let i=0;i<nx;i++)for(let j=0;j<ny;j++)typ[i*n+j]=(i===0||j===0||i===nx-1||j===ny-1)?2:0;
    const cell=(i,j)=>{const c=i*n+j,d=den[c]; if(d>=2&&(d>=5||typ[c+back]!==0)){typ[c]=1;if(j<jLo)jLo=j;if(j>jHi)jHi=j;}};
    if(vert){ if(cg[1]<0)for(let j=1;j<ny-1;j++)for(let i=1;i<nx-1;i++)cell(i,j); else for(let j=ny-2;j>0;j--)for(let i=1;i<nx-1;i++)cell(i,j); }
    else if(cg[0]<0)for(let i=1;i<nx-1;i++)for(let j=1;j<ny-1;j++)cell(i,j); else for(let i=nx-2;i>0;i--)for(let j=1;j<ny-1;j++)cell(i,j);
    const up=vert&&cg[1]<0; for(let i=1;i<nx-1;i++){let j=0; if(up){j=1;while(j<ny-1&&typ[i*n+j]===1)j++;j--;} ctop[i]=j;}   // how high the packed snow stands in each column, to tell the top of the drift from its base
  }
  function hash(){ cs.fill(0); for(let i=0;i<N;i++)if(live[i])cs[Math.min(nx-1,x[i]/h|0)*ny+Math.min(ny-1,y[i]/h|0)]++;
    let s=0;for(let c=0;c<nc;c++){s+=cs[c];cs[c]=s;} cs[nc]=s;
    for(let i=0;i<N;i++)if(live[i]){const c=Math.min(nx-1,x[i]/h|0)*ny+Math.min(ny-1,y[i]/h|0);ci[--cs[c]]=i;} }
  function apart(){ const m=2*r,m2=m*m;       // flakes can't overlap; every pair of neighbours is looked at once
    const pair=(i,q0,q1)=>{ for(let q=q0;q<q1;q++){const j=ci[q],dx=x[j]-x[i],dy=y[j]-y[i],d2=dx*dx+dy*dy;if(d2>m2||d2===0)continue;const d=Math.sqrt(d2),s=.5*(m-d)/d;x[i]-=dx*s;y[i]-=dy*s;x[j]+=dx*s;y[j]+=dy*s;} };
    for(let a=0;a<nx;a++)for(let b=0;b<ny;b++){ const c=a*ny+b,e=cs[c+1]; 
      for(let q=cs[c];q<e;q++){ const i=ci[q]; pair(i,q+1,e); if(b+1<ny)pair(i,cs[c+1],cs[c+2]);
        if(a+1<nx){ const d=c+ny; pair(i,cs[d-(b>0?1:0)],cs[d+(b+1<ny?2:1)]); } } }
  }
  function transfer(toGrid,flip){ const h2=h/2,ih=1/h,n=ny;
    if(toGrid){ pu.set(gu);pv.set(gv);du.fill(0);dv.fill(0);gu.fill(0);gv.fill(0);den.fill(0);
      jLo=ny;jHi=0;
      for(let i=0;i<N;i++)if(live[i]&&lf[i]<=0)den[Math.min(nx-2,(x[i]*ih|0)+1)*n+Math.min(ny-2,(y[i]*ih|0)+1)]++;
      classify(); }   // 2 wall, 1 packed snow, 0 air
    for(let comp=0;comp<2;comp++){ const dx=comp?h2:0,dy=comp?0:h2,f=comp?gv:gu,pf=comp?pv:pu,d=comp?dv:du,off=comp?1:n,pvl=comp?v:u;
      for(let i=0;i<N;i++){ if(!live[i]||lf[i]>0)continue; const X=x[i]+h,Y=y[i]+h; // grid space has one wall cell around the box
        const fx=(X-dx)*ih,fy=(Y-dy)*ih,x0=Math.min(fx|0,nx-2),y0=Math.min(fy|0,ny-2),tx=fx-x0,ty=fy-y0,x1=Math.min(x0+1,nx-2),y1=Math.min(y0+1,ny-2),sx=1-tx,sy=1-ty;
        const d0=sx*sy,d1=tx*sy,d2=tx*ty,d3=sx*ty,n0=x0*n+y0,n1=x1*n+y0,n2=x1*n+y1,n3=x0*n+y1;
        if(toGrid){const p=pvl[i];f[n0]+=p*d0;d[n0]+=d0;f[n1]+=p*d1;d[n1]+=d1;f[n2]+=p*d2;d[n2]+=d2;f[n3]+=p*d3;d[n3]+=d3;}
        else{ const v0=(typ[n0]===1||typ[n0-off]===1)?d0:0,v1=(typ[n1]===1||typ[n1-off]===1)?d1:0,v2=(typ[n2]===1||typ[n2-off]===1)?d2:0,v3=(typ[n3]===1||typ[n3-off]===1)?d3:0,s=v0+v1+v2+v3;
          if(s>0&&dn[i]){const pic=(v0*f[n0]+v1*f[n1]+v2*f[n2]+v3*f[n3])/s,cor=(v0*(f[n0]-pf[n0])+v1*(f[n1]-pf[n1])+v2*(f[n2]-pf[n2])+v3*(f[n3]-pf[n3]))/s;pvl[i]=(1-flip)*pic+flip*(pvl[i]+cor);} }
      }
      if(toGrid){ for(let c=0;c<nc;c++)if(d[c]>0)f[c]/=d[c];
        for(let i=0;i<nx;i++)for(let j=0;j<ny;j++){const c=i*n+j,w=typ[c]===2; if(comp===0){if(w||(i>0&&typ[c-n]===2))gu[c]=0;} else if(w||(j>0&&typ[c-1]===2))gv[c]=0;} }
    }
  }
  function solve(iters){ const n=ny,rest=3.1; pu.set(gu);pv.set(gv);
    for(let it=0;it<iters;it++)for(let i=1;i<nx-1;i++)for(let j=jLo;j<=jHi;j++){ const c=i*n+j; if(typ[c]!==1)continue;
      const s0=typ[c-n]!==2?1:0,s1=typ[c+n]!==2?1:0,s2=typ[c-1]!==2?1:0,s3=typ[c+1]!==2?1:0,s=s0+s1+s2+s3; if(!s)continue;
      let div=gu[c+n]-gu[c]+gv[c+1]-gv[c]; const k=den[c]-4.2; if(k>0)div-=.5*k;       // overfull cells push outward
      const p=-div/s*1.85; gu[c]-=s0*p;gu[c+n]+=s1*p;gv[c]-=s2*p;gv[c+1]+=s3*p; }
  }
  // One fixed step of 1/120 s. The simulation always advances in these, whatever the screen's frame rate, so the snow behaves the same on every device.
  function sub(sdt,gx,gy,ix,iy,loose,kick){
    o.kick=kick;o.mu=0;
    if(kick>LOFT.slide)since=0; else since+=sdt; loose=Math.max(loose,1-clamp((since-.3)/1.1)); const at=LOFT.at+LOFT.set*stick, shove=1+(LOFT.push-1)*clamp((kick-LOFT.slide*.6)/(LOFT.slide*.4)), deep=1-LOFT.reach*clamp((kick-LOFT.slide)/(LOFT.slide*2));   // a sharp move throws the loosened snow further, and reaches a little deeper into the drift   // a real jolt loosens the mass for a moment
    cg[0]=gx;cg[1]=gy; clock+=sdt; const vmax=.85*h/sdt,dmax=Math.min(vmax,9),mu=mix(mix(.45,1.2+LOFT.set*1.6*stick,clamp((calm-3)/3)),.1,loose),visc=mix(3.2,.7,loose); o.mu=mu;
    for(let i=0;i<N;i++){ if(!live[i])continue; const f=(i*.6180339)%1,f2=(i*.7548777)%1;
      if(dn[i]){ const cx=Math.min(nx-2,(x[i]/h|0)+1),cy=Math.min(ny-2,(y[i]/h|0)+1); dp[i]=Math.max(clamp((ctop[cx]-cy)/2)*deep,clamp(2.5-cy*.75)); } else dp[i]=0;   // deep in the drift, or lying right on the ground
      if(ix||iy){ const c=dn[i]?mix(1,LOFT.base,dp[i])*shove:LOFT.air+LOFT.air2*f; u[i]+=ix*c;v[i]+=iy*c; }
      if(dn[i]&&kick>at){ const cy=Math.min(ny-2,(y[i]/h|0)+1),cx=Math.min(nx-2,(x[i]/h|0)+1),top=typ[cx*ny+cy+1]!==1, p=Math.min(touch?1:.25,(kick-at)*(top?LOFT.top:LOFT.deep));   // the surface goes first, a hard jolt lifts deeper snow too
        if(f2<p){lf[i]=.25+.3*f;dn[i]=0;rs[i]=0; if(touch){v[i]+=kick*(.5+2.2*f)+1.2;u[i]*=.5+.6*f2;} else v[i]+=.6+Math.min(kick,5)*(.2+.8*f); } }   // thrown up and along the push, not straight up
      if(lf[i]>0)lf[i]-=sdt;
      if(dn[i]){ rs[i]=0;u[i]+=gx*G*sdt;v[i]+=gy*G*sdt; const sp=u[i]*u[i]+v[i]*v[i]; if(sp>dmax*dmax){const k=dmax/Math.sqrt(sp);u[i]*=k;v[i]*=k;} }
      else{ const cx=Math.min(nx-2,(x[i]/h|0)+1),cy=Math.min(ny-2,(y[i]/h|0)+1),b=cx*ny+cy-1, rest=rs[i]=lf[i]<=0&&gy<-.5&&u[i]*u[i]+v[i]*v[i]<1.2&&(typ[b]!==0||(den[b]>=1&&cy>1&&typ[b-1]!==0))&&Math.abs(H[cx+1]-H[cx-1])<REPOSE*2*h;   // lying on the drift, unless the bank is too steep to lie on
        if(rest){ u[i]=gx*.6;v[i]=0; }     // a flake lying on the drift stays put (and creeps downhill when the box is tilted)
        else{ const dr=Math.max(0,1-(1.15+.9*f)*sdt),dh=Math.max(0,1-(2.6+1.2*f2)*sdt),gust=Math.sin(clock*1.3+y[i]*.9+f*40)*3.2+Math.sin(clock*3.1+i*2.4+y[i]*2)*2.4; u[i]=(u[i]+gx*G*.34*sdt+gust*sdt)*(Math.abs(gx)>.3?dr:dh);v[i]=(v[i]+gy*G*.34*sdt+Math.cos(clock*2.7+i*1.7+x[i]*2)*sdt*1.5)*(Math.abs(gx)>.3?dh:dr); }
        const sp=u[i]*u[i]+v[i]*v[i]; if(sp>vmax*vmax){const k=vmax/Math.sqrt(sp);u[i]*=k;v[i]*=k;} }
      x[i]+=u[i]*sdt;y[i]+=v[i]*sdt; }
    hash(); apart();
    for(let i=0;i<N;i++){ if(!live[i])continue;   // walls of the window
      if(x[i]<r){x[i]=r;if(u[i]<0)u[i]*=dn[i]?0:-.25;} else if(x[i]>Wd-r){x[i]=Wd-r;if(u[i]>0)u[i]*=dn[i]?0:-.25;}
      if(y[i]<r){y[i]=r;if(v[i]<0)v[i]=0;} else if(y[i]>Hd-r){y[i]=Hd-r;if(v[i]>0)v[i]*=dn[i]?0:-.2;} }
    transfer(true); solve(touch?16:24);
    for(let i=0;i<N;i++)if(live[i])dn[i]=lf[i]<=0&&typ[Math.min(nx-2,(x[i]/h|0)+1)*ny+Math.min(ny-2,(y[i]/h|0)+1)]===1?1:0;
    transfer(false,.9);
    const vd=Math.max(0,1-visc*sdt),grip=Math.max(mu,LOFT.grip);
    for(let i=0;i<N;i++){ if(!live[i]||!dn[i])continue; const fr=mix(mu,grip,dp[i])*G*sdt; let sp=Math.sqrt(u[i]*u[i]+v[i]*v[i]); if(sp<=fr){u[i]=v[i]=0;continue;} const k=(sp-fr)/sp*vd;u[i]*=k;v[i]*=k; }   // grains rub: slow snow stops dead, so drifts hold their shape
    let m=0,fly=0,grow=0; const ku=sdt*6,kd=sdt*14;
    for(let i=0;i<N;i++)if(live[i]){ const s2=u[i]*u[i]+v[i]*v[i], t=(dn[i]||rs[i]||(lf[i]<=0&&s2<1.2&&y[i]<hAt(x[i])+.6*h))?1-clamp((s2-4)/12):0, d=t-bw[i]; if(s2>.05){m++;if(!dn[i])fly++;}
      if(d>.002){bw[i]+=Math.min(d,ku);grow++;} else if(d<-.002){bw[i]-=Math.min(-d,kd);grow++;} }   // lying in the drift or flying: changes over a few frames, never at once
    if(fly>o.count*.04)calm=Math.min(calm,1.5); else calm+=sdt;
    stick=clamp(stick+(fly>o.count*.04?0:sdt/3)-Math.max(0,kick-.3)*sdt*.8);      // the drift only stiffens once the snow has come down, so it can find its natural slope first
    if(calm>.8&&fly<3&&m<Math.max(3,o.count*.02)&&grow<Math.max(3,o.count*.01)){ quiet+=sdt; if(quiet>.4){o.asleep=true;sg=[gx,gy];u.fill(0);v.fill(0);} } else quiet=0;
    heights(o.asleep?1:1-Math.exp(-sdt*SMOOTH));
  }
  // dt: time since the last frame; gx,gy: direction of gravity; ix,iy: jolt from the moving window; loose 0..1: how fluid the snow is right now
  const FS=1/120, TAU=1/30; let accT=0,pix=0,piy=0,K=0,Ky=0;
  o.step=(dt,gx,gy,ix,iy,loose)=>{
    if(!o.count)return false;
    const rate=(Math.abs(ix)+Math.abs(iy))/Math.max(.5,dt*60);                        // the same jolt reads the same at any frame rate
    if(o.asleep){ if(rate>.06||Math.abs(gx-sg[0])+Math.abs(gy-sg[1])>.05){o.asleep=false;accT=0;} else return false; }
    pix+=ix;piy+=iy; K+=ix;Ky+=iy;                                            // a push and its undoing a frame later cancel out: only a lasting change of speed counts as a jolt
    if((Math.abs(K)+Math.abs(Ky))/(TAU*60)>LOFT.slide*(touch?.5:.75)||Math.abs(gx-lg[0])+Math.abs(gy-lg[1])>.12){calm=0;lg[0]=gx;lg[1]=gy;} accT=Math.min(accT+dt,FS*4.5);
    while(accT>=FS&&!o.asleep){ accT-=FS; px.set(x);py.set(y);Hp.set(H);
      sub(FS,gx,gy,pix,piy,loose,(Math.abs(K)+Math.max(0,Ky))/(TAU*60)); pix=piy=0; const d=Math.exp(-FS/TAU);K*=d;Ky*=d; }
    if(o.asleep){px.set(x);py.set(y);Hp.set(H);accT=0;K=Ky=0;}
    al=o.asleep?1:accT/FS; for(let i=0;i<nx;i++)Hi[i]=Hp[i]+(H[i]-Hp[i])*al;    // what is drawn is blended between the last two steps, so motion is even at any refresh rate
    return true;
  };
  return o;
}
