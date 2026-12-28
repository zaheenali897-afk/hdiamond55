/* The scene: a fir tree buried in snow in front of a wooden marquee 404, the snow that falls from it, and everything a
   visitor can do to it. One three.js renderer, custom shaders throughout, no textures loaded.

   createScene(canvas, { rec, sound }) builds it and starts it. With rec there is no loop: call step(1 / 60) and draw(). */
import * as T from 'three';
import { S, DEMO } from '../settings.js';
import { COPY, HOME_URL } from '../content.js';
import { clamp, mix, ss, cssEase } from '../lib/math.js';
import { createSound } from '../lib/sound.js';
import { createDemo } from '../lib/demo.js';
import { createSim } from './snow-sim.js';

export function createScene(canvas, { rec = false, sound: soundOn = false, code = '404' } = {}) {
  const life = new AbortController();           // every window listener ends with it
  const listen = (type, fn, opts) => addEventListener(type, fn, { ...opts, signal: life.signal });
  const now = () => rec ? time * 1000 : performance.now();   // milliseconds; the scene clock while recording

  const $ = id => document.getElementById(id);
  const touch = matchMedia('(pointer:coarse)').matches;
  const calm = !rec && matchMedia('(prefers-reduced-motion:reduce)').matches;
  let seed = 7; const R = () => { seed = (seed*1664525+1013904223)>>>0; return seed/4294967296; };
  const rr = (a,b) => a+(b-a)*R();

  /* ───────── Scene ───────── */
  const gl = new T.WebGLRenderer({canvas, antialias:true, powerPreference:'high-performance'});
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(30,1,.5,80);
  let W=1,H=1,wide=false;

  const U = {                                  // shared by every material
    uNight:{value:0}, uTime:{value:0}, uSway:{value:new T.Vector2()}, uPx:{value:1},
    uState:{value:null}, uHeat:{value:new T.Vector4(0,0,0,0)}, uRes:{value:new T.Vector2(1,1)}, uLit:{value:0}, uHor:{value:.35},
  };
  const GLSL = `
  uniform float uNight,uTime,uLit,uPx,uHor; uniform vec2 uSway,uRes; uniform vec4 uHeat;
  float hash(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
  float noise(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
   return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
   mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);}
  float fbm(vec3 x){mat3 r=mat3(.0,.8,.6,-.8,.36,-.48,-.6,-.48,.64);return noise(r*x)*.6+noise(r*(r*x)*2.13+4.)*.4;}
  const vec3 KEY=normalize(vec3(-.55,.75,.5));
  vec3 skyAmb(){return mix(vec3(.56,.67,.82),vec3(.125,.175,.295),uNight);}
  vec3 keyCol(){return mix(vec3(.5,.45,.4),vec3(.16,.21,.32),uNight);}
  vec3 snowLit(vec3 n,float ao,vec3 glow,vec3 wp){
   float w=clamp(dot(n,KEY)*.62+.38,0.,1.);
   vec3 c=vec3(.97,.985,1.)*(skyAmb()*(.74+.26*n.y)*mix(.66,1.,ao)+keyCol()*w*1.02);
   float sp=step(.986,hash(floor(wp*62.)))*pow(max(0.,sin(uTime*1.6+hash(floor(wp*62.)+3.)*40.)),8.);
   return c+sp*(.25+.3*uNight)*w+glow;}
  `;
  const HEAT = `
  vec3 heatGlow(){float d=distance(gl_FragCoord.xy,uHeat.xy);return vec3(1.,.5,.18)*uHeat.z*exp(-d*d/(uHeat.w*uHeat.w))*.55;}
  `;
  const HANDFUL = `
  float handful(vec2 q,vec2 R,float s,float px){q=mat2(R.x,R.y,-R.y,R.x)*q;q.x*=1.+.35*fract(s*.37);float r=length(q)*2.,own=fract(s*.6180339); // some are single soft flakes, some a loose cluster
   float one=pow(max(0.,1.-length(q-vec2(own-.5,fract(s*.411)-.5)*.3)*mix(4.6,2.9,own)),1.1);
   vec2 g=(q+.5)*3.2+own,i=floor(g);float a=hash(vec3(i,s)),b=hash(vec3(i.yx+3.,s+7.)),c=hash(vec3(i+9.,s+1.));vec2 o=.5+(vec2(a,b)-.5)*.5;
   float d=pow(max(0.,1.-length(fract(g)-o)/mix(.2,.5,c*c)),.8)*step(r*.6+.1,hash(vec3(i,s+4.))+.12);
   float k=smoothstep(8.,17.,px)*step(.38,own);return mix(one,min(1.,d*1.5+.13*pow(max(0.,1.-r),1.2)),k)*smoothstep(1.,.8,r);}
  `;
  const BRANCH = `
  uniform sampler2D uState;
  vec3 bp(vec3 l,vec4 s,vec4 d,out vec3 X,out vec3 Y,out vec3 Z){
   float u=clamp(l.x/s.w,0.,1.2),p=s.z+.24*u*u+d.x*(.35+.65*u),a=s.y+d.y*u;
   vec3 D=vec3(cos(a),0.,sin(a));Z=vec3(-sin(a),0.,cos(a));
   X=D*cos(p)+vec3(0.,sin(p),0.);Y=-D*sin(p)+vec3(0.,cos(p),0.);
   float k=s.x/6.2;k*=k;
   return vec3(uSway.x*k,s.x,uSway.y*k)+X*l.x+Y*l.y+Z*l.z;}
  vec4 st(float i,int r){return texelFetch(uState,ivec2(int(i+.5),r),0);}
  `;
  const mat = (vs,fs,o={}) => new T.ShaderMaterial({uniforms:{...U,...(o.uniforms||{})},vertexShader:GLSL+BRANCH+vs,fragmentShader:GLSL+HEAT+fs,...o.p});

  /* Branches: static shape + spring state, mirrored to a texture so the GPU does the bending */
  const B = [];
  for (let l=0;l<S.levels;l++){
    const t=l/(S.levels-1), n=Math.round(mix(11,4,t));
    for(let k=0;k<n;k++){
      const y=mix(.85,S.treeH-.32,Math.pow(t,.94))+rr(-.07,.07);
      const L=mix(S.radius,.3,Math.pow(t,.88))*rr(.9,1.1);
      B.push({y,a:(k/n)*Math.PI*2+l*2.4+rr(-.12,.12),p:mix(-.2,.62,t*t)+rr(-.06,.06),L,q:0,qv:0,w:0,wv:0,load:1,full:0,now:0,t});
    }
  }
  const NB=B.length, stateArr=new Float32Array(NB*4*4);
  const stateTex=new T.DataTexture(stateArr,NB,4,T.RGBAFormat,T.FloatType); U.uState.value=stateTex;
  B.forEach((b,i)=>{ stateArr.set([b.y,b.a,b.p,b.L],i*4);
    b.below=B.map((c,j)=>j).filter(j=>{const c=B[j];const d=Math.abs(Math.atan2(Math.sin(c.a-b.a),Math.cos(c.a-b.a)));return c.y<b.y-.15&&c.y>b.y-1.4&&d<.6;});
  });
  const sway={x:0,z:0,vx:0,vz:0,ax:0,az:0};
  function bpoint(b,x,y,z,out){                  // JS twin of bp()
    const u=clamp(x/b.L,0,1.2),p=b.p+.24*u*u+b.q*(.35+.65*u),a=b.a+b.w*u,c=Math.cos(p),s=Math.sin(p),ca=Math.cos(a),sa=Math.sin(a);
    let k=b.y/6.2;k*=k; const r=x*c-y*s;
    return out.set(sway.x*k+ca*r-sa*z,b.y+x*s+y*c,sway.z*k+sa*r+ca*z);
  }
  const half=x=>.36*Math.pow(Math.max(0,1-x),.75)*Math.min(1,.35+x*2.6)+.035;

  /* Needles: one branch, instanced */
  {
    const root=[],off=[],tip=[]; const v=new T.Vector3();
    const needle=(x,y,z,dx,dz)=>{                // around a twig heading (dx,dz)
      const a=rr(0,Math.PI*2), len=rr(.1,.165), up=Math.sin(a)*.75+.18, side=Math.cos(a);
      v.set(dx*.75-dz*side,up,dz*.75+dx*side).normalize().multiplyScalar(len);
      const w=.0085, px=-dz*w, pz=dx*w, r=R();
      root.push(x,y,z,x,y,z,x,y,z); off.push(px,0,pz,-px,0,-pz,v.x,v.y,v.z); tip.push(0,r,0,r,1,r);
    };
    const dens=touch?1:1.35;
    for(let i=0;i<110*dens;i++) needle(Math.pow(R(),.8),0,0,1,0);
    for(let s=-1;s<=1;s+=2) for(let i=0;i<13;i++){
      const x0=mix(.07,.95,i/12)+rr(-.02,.02), tl=(half(x0)+.03)/.72, ang=rr(.72,.9);
      const dx=Math.cos(ang),dz=Math.sin(ang)*s, n=Math.round((14+95*tl)*dens);
      for(let k=0;k<n;k++){const d=R()*tl; needle(x0+dx*d,-d*d*.15,dz*d,dx,dz);}
    }
    const g=new T.InstancedBufferGeometry(); g.instanceCount=NB;
    const at=(n,a,s)=>g.setAttribute(n,new T.Float32BufferAttribute(a,s));
    at('position',root,3);at('aOff',off,3);at('aTip',tip,2);
    g.setAttribute('aI',new T.InstancedBufferAttribute(Float32Array.from(B,(_,i)=>i),1));
    const m=new T.Mesh(g,mat(`
    attribute vec3 aOff;attribute vec2 aTip;attribute float aI;varying vec3 vC;varying vec3 vG;
    void main(){vec4 s=st(aI,0),d=st(aI,1),b1=st(aI,2),b2=st(aI,3);vec3 X,Y,Z;
     vec3 l=vec3(position.x*s.w,position.y*s.w,position.z*s.w);
     vec3 w=bp(l+aOff*mix(.62,1.,clamp(s.w/1.6,0.,1.)),s,d,X,Y,Z);
     float u=position.x,out_=smoothstep(.05,.9,u+abs(position.z)*.6);
     vec3 n=normalize(X*aOff.x+Y*(aOff.y+.07)+Z*aOff.z);
     vec3 base=mix(vec3(.035,.085,.075),vec3(.15,.31,.2),aTip.x*(.55+.45*aTip.y))*(.35+.9*out_);
     float lam=clamp(dot(n,KEY)*.5+.5,0.,1.);
     vec3 li=skyAmb()*(.8+.35*n.y)+keyCol()*lam*1.5;
     float fr=clamp(d.z*1.25,0.,1.)*smoothstep(.15,.75,aTip.y+n.y*.35)*(.45+.55*aTip.x);
     vC=mix(base*li*1.25,vec3(.95,.97,1.)*li*(.45+.5*out_),fr*.85);
     vec3 p1=bp(vec3(abs(b1.w)*s.w,.07,0.),s,d,X,Y,Z),p2=bp(vec3(b2.w*s.w,.07,0.),s,d,X,Y,Z);
     float d1=dot(w-p1,w-p1),d2=dot(w-p2,w-p2);
     vec3 alb=mix(vec3(.46,.47,.25),vec3(1.),fr)*(.5+.5*aTip.x);
     vG=alb*(b1.rgb*(exp(-d1*9.)*1.15+exp(-d1*70.)*1.4)+b2.rgb*(exp(-d2*9.)*1.15+exp(-d2*70.)*1.4));
     gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}`,
    `varying vec3 vC,vG;void main(){gl_FragColor=vec4(vC+vG+heatGlow()*.35,1.);}`,{p:{side:T.DoubleSide}}));
    m.frustumCulled=false; scene.add(m);
  }
  /* Trunk + dark core so you never see through the middle */
  {
    const tr=new T.Mesh(new T.CylinderGeometry(.03,.17,S.treeH,10,12).translate(0,S.treeH/2,0),mat(`varying vec3 n;void main(){n=normal;vec3 p=position;float k=p.y/6.2;p.xz+=uSway*k*k;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);}`,
     `varying vec3 n;void main(){gl_FragColor=vec4(vec3(.34,.22,.16)*(skyAmb()+vec3(.3,.2,.1)*uLit+keyCol()*max(0.,dot(normalize(n),KEY))),1.);}`));
    const core=new T.Mesh(new T.ConeGeometry(S.radius*.36,S.treeH-1.3,14,8,true).translate(0,S.treeH/2+.42,0),mat(`void main(){vec3 p=position;float k=p.y/6.2;p.xz+=uSway*k*k;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);}`,
     `void main(){gl_FragColor=vec4(mix(vec3(.045,.085,.095),vec3(.02,.035,.06),uNight),1.);}`));
    scene.add(tr,core);
  }

  /* Lump of snow used everywhere */
  function lump(detail){
    const g=new T.IcosahedronGeometry(1,detail),p=g.attributes.position,v=new T.Vector3();
    for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);
      const n=1+.13*Math.sin(v.x*3.1+1)*Math.cos(v.z*3.7)+.07*Math.sin(v.y*6+v.x*5);
      v.multiplyScalar(n); v.y*=v.y>0?.72:.42; p.setXYZ(i,v.x,v.y,v.z);}
    // smooth normals on a non-indexed sphere: use direction, softened toward up
    const n=g.attributes.normal; for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);v.y*=1.5;v.normalize();n.setXYZ(i,v.x,v.y,v.z);}
    return g;
  }
  const SNOWF=`varying vec3 vN,vW,vG;varying float vA;
  void main(){vec3 q=vW*9.;float e=noise(q);vec3 n=normalize(vN+vec3(noise(q+5.)-.5,e-.4,noise(q+11.)-.5)*.75+vec3(noise(q*2.7)-.5,noise(q*2.7+7.)-.5,0.)*.3);
   vec3 c=snowLit(n,vA,vG,vW);gl_FragColor=vec4(c+heatGlow(),1.);}`;
  const SNOWV=`varying vec3 vN,vW,vG;varying float vA;`;

  /* Snow on branches */
  const C=[];                                   // every clump, on branches and on ornaments
  B.forEach((b,i)=>{
    const n=Math.round(12+b.L*(touch?15:20));
    for(let k=0;k<n;k++){
      const x=k<n*.4?rr(.22,1.02):rr(.2,.97), z=k<n*.4?0:rr(-1,1)*half(x)*.95;
      const s=S.snow*rr(.085,.18)*mix(.72,1.08,clamp(b.L/2))*(1-.28*Math.max(0,x-.6));
      C.push({b:i,x:x*b.L,z:z*b.L,y:.035+s*.2+(k%3===0?s*.35:0),s,amt:1,vol:s*s*s*200,adh:rr(.35,3.2)*S.stick*(k<n*.15?1.5:1),stub:R()<S.stubborn,rise:rr(0,1)});
      b.full+=C.at(-1).vol;
    }
  });
  const NC=C.length; C.forEach(c=>c.adh0=c.adh);
  const snowGeo=new T.InstancedBufferGeometry(); {const g=lump(1);snowGeo.setAttribute('position',g.attributes.position);snowGeo.setAttribute('normal',g.attributes.normal);snowGeo.instanceCount=NC;}
  const cA=new Float32Array(NC*4),cP=new Float32Array(NC*4);
  C.forEach((c,i)=>{cP.set([c.x,c.y,c.z,c.s],i*4);cA.set([c.b,1,R()*6.28,c.x/B[c.b].L],i*4);});
  snowGeo.setAttribute('aP',new T.InstancedBufferAttribute(cP,4));
  const aAttr=new T.InstancedBufferAttribute(cA,4); aAttr.setUsage(T.DynamicDrawUsage); snowGeo.setAttribute('aA',aAttr);
  {
    const m=new T.Mesh(snowGeo,mat(SNOWV+`attribute vec4 aP,aA;
    void main(){vec4 s=st(aA.x,0),d=st(aA.x,1),b1=st(aA.x,2),b2=st(aA.x,3);vec3 X,Y,Z;
     float k=aA.y,c=cos(aA.z*.12-.37),n_=sin(aA.z*.12-.37);vec3 p=position;p.xz=mat2(c,n_,-n_,c)*p.xz;vec3 nn=normal;nn.xz=mat2(c,n_,-n_,c)*nn.xz;
     p*=aP.w*(k<.001?0.:mix(.35,1.,k));p.x*=1.5;p.y*=.92;nn=normalize(vec3(nn.x*.8,nn.y+.22,nn.z));
     vec3 w=bp(vec3(aP.x,aP.y*k,aP.z),s,d,X,Y,Z);w+=X*p.x+Y*p.y+Z*p.z;
     vN=normalize(X*nn.x+Y*nn.y+Z*nn.z);vW=w-vec3(uSway.x,0.,uSway.y)*.5;
     vA=smoothstep(.0,.75,aA.w)*(.72+.28*smoothstep(-.4,.5,nn.y));
     vec3 q1=bp(vec3(abs(b1.w)*s.w,.07,0.),s,d,X,Y,Z),q2=bp(vec3(b2.w*s.w,.07,0.),s,d,X,Y,Z);
     float d1=dot(w-q1,w-q1),d2=dot(w-q2,w-q2);
     vG=b1.rgb*(exp(-d1*11.)*.75)+b2.rgb*(exp(-d2*11.)*.75);
     gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}`,SNOWF));
    m.frustumCulled=false; scene.add(m);
    const F=touch?4:7,P=[],Dr=[],I=[];for(let i=0;i<F;i++){const a=i/F*6.28+R(),e=rr(-.05,1),dx=Math.cos(a)*Math.sqrt(1-e*e*.8),dz=Math.sin(a)*Math.sqrt(1-e*e*.8),k=P.length/3;for(const [x,y] of [[-1,-1],[1,-1],[1,1],[-1,1]]){P.push(x,y,rr(.5,.95));Dr.push(dx,e,dz);}I.push(k,k+1,k+2,k,k+2,k+3);}
    const z=P.length/12;for(let i=0;i<z;i++){const s=P[i*12+2];for(let j=1;j<4;j++)P[i*12+j*3+2]=s;}
    const g=new T.InstancedBufferGeometry();g.setIndex(I);g.setAttribute('position',new T.Float32BufferAttribute(P,3));g.setAttribute('aD',new T.Float32BufferAttribute(Dr,3));g.setAttribute('aP',snowGeo.attributes.aP);g.setAttribute('aA',aAttr);g.instanceCount=NC;
    const f=new T.Mesh(g,mat(`attribute vec3 aD;attribute vec4 aP,aA;varying vec2 vU;varying vec3 vC,vG;varying float vA;
    void main(){vec4 s=st(aA.x,0),d=st(aA.x,1),b1=st(aA.x,2),b2=st(aA.x,3);vec3 X,Y,Z;float k=aA.y,q=k<.001?0.:mix(.35,1.,k),c=cos(aA.z),n_=sin(aA.z);vec3 o=aD;o.xz=mat2(c,n_,-n_,c)*o.xz;
     vec3 w=bp(vec3(aP.x,aP.y*k,aP.z),s,d,X,Y,Z);vec3 l=X*o.x*1.45+Y*o.y*.75+Z*o.z;w+=l*aP.w*q*.86;vec3 n=normalize(l+vec3(0.,.35,0.));
     vec4 v=viewMatrix*vec4(w,1.);v.xy+=position.xy*aP.w*q*position.z*.62;v.z+=aP.w*.25;vU=position.xy;gl_Position=projectionMatrix*v;
     float ao=smoothstep(.0,.75,aA.w)*(.75+.25*o.y),li=clamp(dot(n,KEY)*.55+.45,0.,1.);vC=vec3(.98,.99,1.)*(skyAmb()*(.78+.26*n.y)*mix(.7,1.,ao)+keyCol()*li*1.02);
     vec3 q1=bp(vec3(abs(b1.w)*s.w,.07,0.),s,d,X,Y,Z),q2=bp(vec3(b2.w*s.w,.07,0.),s,d,X,Y,Z);float d1=dot(w-q1,w-q1),d2=dot(w-q2,w-q2);vG=b1.rgb*(exp(-d1*11.)*.75)+b2.rgb*(exp(-d2*11.)*.75);vA=k<.001?0.:1.;}`,
    `varying vec2 vU;varying vec3 vC,vG;varying float vA;void main(){float r=length(vU);if(r>1.||vA<.5)discard;gl_FragColor=vec4(vC+vG+heatGlow(),pow(1.-r,1.25)*.85);}`,{p:{transparent:true,depthWrite:false}}));
    f.frustumCulled=false;f.renderOrder=1;scene.add(f);
  }

  /* Bulbs hidden under the snow */
  const L=[];
  B.forEach((b,i)=>{ const n=b.L>1.05?2:1;
    for(let k=0;k<n;k++){ const x=k?rr(.42,.55):rr(.78,.93);
      const c=new T.Color().setStyle(S.bulbs[Math.floor(R()*S.bulbs.length)],T.LinearSRGBColorSpace);
      L.push({b:i,k,x,c,on:0,target:0,delay:0,near:C.filter(q=>q.b===i&&Math.abs(q.x/b.L-x)<.17&&Math.abs(q.z)<.22)}); }
    if(n===1) stateArr.set([0,0,0,.5],(NB*3+i)*4);
  });
  const NL=L.length, lA=new Float32Array(NL*4), lC=new Float32Array(NL*3);
  L.forEach((l,i)=>{lA.set([l.b,l.x*B[l.b].L,0,R()],i*4);lC.set([l.c.r,l.c.g,l.c.b],i*3);});
  const bulbAttr=new T.InstancedBufferAttribute(lA,4); bulbAttr.setUsage(T.DynamicDrawUsage);
  {
    const g=new T.InstancedBufferGeometry(),s=new T.SphereGeometry(1,10,8); g.index=s.index; g.setAttribute('position',s.attributes.position); g.instanceCount=NL;
    g.setAttribute('aB',bulbAttr); g.setAttribute('aC',new T.InstancedBufferAttribute(lC,3));
    const m=new T.Mesh(g,mat(`attribute vec4 aB;attribute vec3 aC;varying vec3 vN,vC;varying float vO;
     void main(){vec4 s=st(aB.x,0),d=st(aB.x,1);vec3 X,Y,Z;vec3 w=bp(vec3(aB.y,.075,0.),s,d,X,Y,Z);
     vec3 p=position;w+=X*p.x*.036+Y*p.y*.062+Z*p.z*.036;vN=normalize(X*p.x+Y*p.y+Z*p.z);vC=aC;vO=aB.z;gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}`,
     `varying vec3 vN,vC;varying float vO;void main(){float f=max(0.,normalize((viewMatrix*vec4(vN,0.)).xyz).z);
     vec3 off=vC*.35*(skyAmb()+keyCol()*max(0.,dot(vN,KEY)))+pow(max(0.,dot(vN,normalize(KEY+vec3(0,0,1)))),40.)*.5;
     gl_FragColor=vec4(mix(off,mix(vC,vec3(1.,.97,.88),f*f*.85)*1.15,min(1.,vO)),1.);}`));
    m.frustumCulled=false; scene.add(m);
    const h=new T.InstancedBufferGeometry(),q=new T.PlaneGeometry(2,2); h.index=q.index; h.setAttribute('position',q.attributes.position); h.instanceCount=NL; h.setAttribute('aB',bulbAttr); h.setAttribute('aC',g.attributes.aC);
    const hm=new T.Mesh(h,mat(`attribute vec4 aB;attribute vec3 aC;varying vec2 vU;varying vec3 vC;
     void main(){vec4 s=st(aB.x,0),d=st(aB.x,1);vec3 X,Y,Z;vec3 w=bp(vec3(aB.y,.085,0.),s,d,X,Y,Z);vec4 v=viewMatrix*vec4(w,1.);
     v.z+=.12;v.xy+=position.xy*.34*min(1.2,aB.z);vU=position.xy;vC=aC*aB.z*mix(.28,.62,uNight)*(.92+.08*sin(uTime*2.+aB.w*30.));gl_Position=projectionMatrix*v;}`,
     `varying vec2 vU;varying vec3 vC;void main(){float r=length(vU);float a=pow(max(0.,1.-r),2.6);gl_FragColor=vec4(vC*a,1.);}`,
     {p:{blending:T.AdditiveBlending,depthWrite:false,transparent:true}}));
    hm.frustumCulled=false; hm.renderOrder=5; scene.add(hm);
  }

  /* A giant 404 standing in the snow behind the tree, and the star on top */
  const V2=a=>a.map(p=>new T.Vector2(...p));
  const shapes={                                // w, h = size, t = stroke; origin at bottom center
    4(w,h,t){const r=w/2,x1=r-t*1.32,x2=r-t*.32,c=h*.36,T2=t*.92; const s=new T.Shape(V2([[x1,0],[x2,0],[x2,c],[r,c],[r,c+T2],[x2,c+T2],[x2,h],[x1-t*.12,h],[-r,c+T2*1.05],[-r,c],[x1,c]]));
      s.holes.push(new T.Path(V2([[x1,c+T2],[-r+t*1.22,c+T2],[x1,h-t*2.25]])));return s;},
    0(w,h,t){const s=new T.Shape(),R0=w/2,q=w/2-t,rr_=(p,a,r,y0,y1)=>{p.moveTo(a,y0+r);p.lineTo(a,y1-r);p.absarc(a-r,y1-r,r,0,Math.PI/2,false);p.lineTo(r-a,y1);p.absarc(r-a,y1-r,r,Math.PI/2,Math.PI,false);p.lineTo(-a,y0+r);p.absarc(r-a,y0+r,r,Math.PI,Math.PI*1.5,false);p.lineTo(a-r,y0);p.absarc(a-r,y0+r,r,Math.PI*1.5,Math.PI*2,false);};
      rr_(s,R0,R0*.8,0,h);const p=new T.Path();rr_(p,q,q*.72,t*.92,h-t*.92);s.holes.push(p);return s;},
    // 5 and 3 for the other error pages, drawn like the compressed 0: same strokes, same corners
    5(w,h,t){const r=w/2,R0=r*.8,l=t-r,q=(r-t)*.72,T2=t*.92,yb=h*.6,s=new T.Shape(),P=Math.PI;
      s.moveTo(-r,h);s.lineTo(r*.94,h);s.lineTo(r*.94,h-T2);s.lineTo(l,h-T2);s.lineTo(l,yb);s.lineTo(r-R0,yb);s.absarc(r-R0,yb-R0,R0,P/2,0,true);s.lineTo(r,R0);s.absarc(r-R0,R0,R0,0,-P/2,true);s.lineTo(R0-r,0);s.absarc(R0-r,R0,R0,-P/2,-P,true);
      s.lineTo(-r,h*.24);s.lineTo(l,h*.24);s.lineTo(l,T2+q);s.absarc(l+q,T2+q,q,P,P*1.5,false);s.lineTo(-l-q,T2);s.absarc(-l-q,T2+q,q,-P/2,0,false);s.lineTo(-l,yb-T2-q);s.absarc(-l-q,yb-T2-q,q,0,P/2,false);s.lineTo(-r,yb-T2);s.closePath();return s;},
    3(w,h,t){const r=w/2,R0=r*.8,l=t-r,q=(r-t)*.72,T2=t*.92,ym=h*.52,a=ym+T2/2,b=ym-T2/2,k=t*.3,s=new T.Shape(),P=Math.PI;
      s.moveTo(-r,h*.77);s.lineTo(-r,h-R0);s.absarc(R0-r,h-R0,R0,P,P/2,true);s.lineTo(r-R0,h);s.absarc(r-R0,h-R0,R0,P/2,0,true);s.lineTo(r,ym+k);s.lineTo(r-k,ym);s.lineTo(r,ym-k);s.lineTo(r,R0);s.absarc(r-R0,R0,R0,0,-P/2,true);s.lineTo(R0-r,0);s.absarc(R0-r,R0,R0,-P/2,-P,true);
      s.lineTo(-r,h*.24);s.lineTo(l,h*.24);s.lineTo(l,T2+q);s.absarc(l+q,T2+q,q,P,P*1.5,false);s.lineTo(-l-q,T2);s.absarc(-l-q,T2+q,q,-P/2,0,false);s.lineTo(-l,b-q);s.absarc(-l-q,b-q,q,0,P/2,false);s.lineTo(l+t*.1,b);
      s.lineTo(l+t*.1,a);s.lineTo(-l-q,a);s.absarc(-l-q,a+q,q,-P/2,0,false);s.lineTo(-l,h-T2-q);s.absarc(-l-q,h-T2-q,q,0,P/2,false);s.lineTo(l+q,h-T2);s.absarc(l+q,h-T2-q,q,P/2,P,false);s.lineTo(l,h*.77);s.closePath();return s;},
    star(){const p=[];for(let i=0;i<10;i++){const a=Math.PI/2+i*Math.PI/5,r=i%2?.17:.38;p.push(new T.Vector2(Math.cos(a)*r,Math.sin(a)*r));}return new T.Shape(p);},
  };
  const D=[];
  function field(sh,x0,y0,w,h,range){           // signed distance to the outline: lights the glass from its core and shapes the halo
    const n=56,m=Math.round(n*h/w),a=new Uint8Array(n*m),loops=[sh.getPoints(14),...sh.holes.map(q=>q.getPoints(14))];
    for(let j=0;j<m;j++)for(let i=0;i<n;i++){const x=x0+(i+.5)/n*w,y=y0+(j+.5)/m*h;let d=9,ins=false;
      for(const l of loops)for(let k=0;k<l.length;k++){const p=l[k],q=l[(k+1)%l.length],dx=q.x-p.x,dy=q.y-p.y,t=clamp(((x-p.x)*dx+(y-p.y)*dy)/(dx*dx+dy*dy||1));
        d=Math.min(d,Math.hypot(x-p.x-dx*t,y-p.y-dy*t)); if((p.y>y)!==(q.y>y)&&x<dx*(y-p.y)/dy+p.x)ins=!ins;}
      a[j*n+i]=clamp((ins?d:-d)/range*.5+.5)*255;}
    const t=new T.DataTexture(a,n,m,T.RedFormat);t.minFilter=t.magFilter=T.LinearFilter;t.unpackAlignment=1;t.needsUpdate=true;return t;}
  /* Marquee letters: white enamel frames, oak boards inside, a run of globe bulbs.
     The broad version follows the numerals of Inter Black; phones get a compressed cut. */
  const MAXB=26, EM=1640;
  function glyph(k,f){                          // outlines and bulb positions in font units, scaled by f, centered on x
    const sh=new T.Shape(), cx=k==='4'?726:728, X=x=>(x-cx)*f, Y=k==='4'?y=>(y>0?y+150:0)*f:y=>y*f*EM/1490, poly=(p,a)=>{a.forEach((q,i)=>p[i?'lineTo':'moveTo'](X(q[0]),Y(q[1])));p.closePath();};
    if(k==='4'){ poly(sh,[[84,232],[84,546],[684,1490],[1196,1490],[1196,546],[1368,546],[1368,232],[1196,232],[1196,0],[808,0],[808,232]]);
      const h=new T.Path();poly(h,[[482,546],[818,546],[818,1088]]);sh.holes.push(h);
      return {sh,w:1284*f,run:[[1002,1362],[1002,1119],[1002,876],[1002,633],[1002,389],[1002,148],[1002,-40],[748,389],[494,389],[240,389],[1258,389],[331,622],[467,836],[603,1050],[739,1264]].map(p=>[X(p[0]),(p[1]+150)*f])}; }
    if(k==='5'||k==='3'){                       // off-curve points first, the last one lies on the curve; a single pair is a straight line
      const c5=k==='5', cx=c5?659:688, X=x=>(x-cx)*f, Y=y=>y*f*EM/1490, trace=q=>{sh.moveTo(X(q[0][0]),Y(q[0][1]));for(const c of q.slice(1)){if(c.length===1){sh.lineTo(X(c[0][0]),Y(c[0][1]));continue;}for(let i=0;i<c.length-1;i++){const a=c[i],b=c[i+1],e=i===c.length-2?b:[(a[0]+b[0])/2,(a[1]+b[1])/2];sh.quadraticCurveTo(X(a[0]),Y(a[1]),X(e[0]),Y(e[1]));}}};
      if(c5)trace([[656,-20],[[484,-20],[218,101],[66,315],[64,454]],[[458,454]],[[458,403],[512,327],[602,286],[656,286]],[[718,286],[811,339],[864,435],[864,500]],[[864,566],[811,663],[718,716],[656,716]],[[591,716],[484,654],[458,600]],[[102,670]],[[160,1490]],[[1162,1490]],[[1162,1166]],[[492,1166]],[[464,838]],[[472,838]],[[507,906],[679,994],[792,994]],[[891,994],[1060,924],[1185,795],[1254,618],[1254,512]],[[1254,356],[1106,116],[837,-20],[656,-20]]]);
      else trace([[680,-20],[[504,-20],[231,101],[76,315],[76,454]],[[482,454]],[[482,411],[534,344],[626,306],[684,306]],[[740,306],[825,346],[872,416],[872,462]],[[872,508],[817,577],[718,616],[652,616]],[[500,616]],[[500,896]],[[652,896]],[[712,896],[804,936],[856,1005],[856,1050]],[[856,1094],[812,1160],[735,1198],[684,1198]],[[628,1198],[541,1159],[492,1090],[492,1044]],[[104,1044]],[[104,1181],[253,1391],[515,1510],[684,1510]],[[849,1510],[1103,1398],[1246,1202],[1246,1076]],[[1246,952],[1073,791],[940,776]],[[940,766]],[[1060,753],[1220,662],[1300,519],[1300,428]],[[1300,297],[1142,94],[863,-20],[680,-20]]]);
      const along=(a,n,skip)=>new T.SplineCurve(V2(a)).getSpacedPoints(n).slice(skip).map(p=>[p.x,p.y]);
      const run=c5?[[1030,1328],[796,1328],[562,1328],[326,1328],[300,1070],...along([[283,800],[470,790],[656,855],[880,810],[1035,680],[1060,500],[1015,320],[860,180],[656,133],[450,180],[310,300],[262,400]],9,0)]
        :[...along([[300,1075],[350,1220],[500,1325],[684,1354],[880,1322],[1025,1210],[1050,1065],[985,915],[850,805],[610,756]],7,0),...along([[610,756],[850,712],[1015,630],[1086,450],[1025,270],[870,170],[684,143],[490,175],[340,290],[279,400]],8,2)];
      return {sh,w:(c5?1190:1224)*f,run:run.map(p=>[X(p[0]),Y(p[1])])}; }
    const ring=(p,q)=>{p.moveTo(X(q[0][0]),Y(q[0][1]));for(const c of q.slice(1))for(let i=0;i<c.length-1;i++){const a=c[i],b=c[i+1],e=i===c.length-2?b:[(a[0]+b[0])/2,(a[1]+b[1])/2];p.quadraticCurveTo(X(a[0]),Y(a[1]),X(e[0]),Y(e[1]));}};
    const O=[[728,-20],[[521,-20],[227,162],[70,503],[70,744]],[[70,985],[227,1328],[521,1510],[728,1510]],[[935,1510],[1230,1327],[1386,985],[1386,744]],[[1386,503],[1230,162],[936,-20],[728,-20]]];
    const I=[[728,308],[[805,308],[911,408],[966,603],[966,744]],[[966,886],[911,1082],[805,1184],[728,1184]],[[652,1184],[545,1082],[490,886],[490,744]],[[490,603],[544,408],[651,308],[728,308]]];
    ring(sh,O);const h=new T.Path();ring(h,I);sh.holes.push(h);
    const m=new T.Path(),a=448*f,b=601*f*EM/1490,cy=744*f*EM/1490;m.absellipse(0,cy,a,b,Math.PI/2,Math.PI*2.5,false);
    return {sh,w:1316*f,run:m.getSpacedPoints(14).slice(0,14).map(p=>{const u=Math.atan2((p.y-cy)/b,p.x/a),e=.86;return [a*Math.sign(Math.cos(u))*Math.abs(Math.cos(u))**e,cy+b*Math.sign(Math.sin(u))*Math.abs(Math.sin(u))**e];})};
  }
  function bulbRun(k,w,h,t){                    // bulbs follow the middle of each stroke at an even pitch
    const out=[], pitch=t*1.02, line=(a,b,first,last)=>{const n=Math.max(1,Math.round(Math.hypot(b[0]-a[0],b[1]-a[1])/pitch));for(let i=first?0:1;i<=(last?n:n-1);i++)out.push([mix(a[0],b[0],i/n),mix(a[1],b[1],i/n)]);};
    if(k==='4'){const r=w/2,x1=r-t*1.32,xs=r-t*.82,c=h*.36,T2=t*.92,cy=c+t*.46, xo=y=>mix(x1-t*.12,-r,(h-y)/(h-c-T2)), ya=h-t*2.25,yb=c+T2, P0=[(xo(ya)+x1)/2,ya],P1=[(xo(yb)-r+t*1.22)/2,yb], k2=(P0[0]-P1[0])/(P0[1]-P1[1]), yt=h-t*.6;
      line([xs-t*.06,h-t*.55],[xs,cy],true,true);line([xs,cy],[-r+t*.5,cy],false,true);line([xs,cy],[xs,t*.75],false,true);
      const n=out.length,di=[];const q0=[P1[0]+k2*(cy+pitch*.92-yb),cy+pitch*.92],q1=[P1[0]+k2*(yt-yb),yt],m=Math.round(Math.hypot(q1[0]-q0[0],q1[1]-q0[1])/pitch);for(let i=0;i<=m;i++)di.push([mix(q0[0],q1[0],i/m),mix(q0[1],q1[1],i/m)]);
      for(const q of di)if(out.slice(0,n).every(p=>Math.hypot(p[0]-q[0],p[1]-q[1])>pitch*.7))out.push(q);}
    else if(k==='5'||k==='3'){                  // the stroke's middle line, then the arm of the 3
      const P=Math.PI,a=w/2-t/2,r=Math.max(.05,w/2*.8-t/2),T2=t*.46,p=new T.Path(),y0=T2,y1=k==='5'?h*.6-T2:h-T2;
      if(k==='5'){p.moveTo(w*.47-t*.5,h-T2);p.lineTo(-a,h-T2);p.lineTo(-a,y1);}else{p.moveTo(-a,h*.77+t*.45);p.lineTo(-a,y1-r);p.absarc(r-a,y1-r,r,P,P/2,true);}
      p.lineTo(a-r,y1);p.absarc(a-r,y1-r,r,P/2,0,true);p.lineTo(a,y0+r);p.absarc(a-r,y0+r,r,0,-P/2,true);p.lineTo(r-a,y0);p.absarc(r-a,y0+r,r,-P/2,-P,true);p.lineTo(-a,h*.24-t*.45);
      const n=Math.min(MAXB-3,Math.round(p.getLength()/pitch)); for(const q of p.getSpacedPoints(n))out.push([q.x,q.y]);
      if(k==='3')for(let i=1;i<3;i++){const q=[a-pitch*i,h*.52];if(q[0]>t-w/2+t*.3)out.push(q);} }
    else{const a=w/2-t/2,r=Math.max(.05,w/2*.8-t/2),y0=t/2,y1=h-t/2,p=new T.Path();p.moveTo(a,y0+r);p.lineTo(a,y1-r);p.absarc(a-r,y1-r,r,0,Math.PI/2,false);p.lineTo(r-a,y1);p.absarc(r-a,y1-r,r,Math.PI/2,Math.PI,false);p.lineTo(-a,y0+r);p.absarc(r-a,y0+r,r,Math.PI,Math.PI*1.5,false);p.lineTo(a-r,y0);p.absarc(a-r,y0+r,r,Math.PI*1.5,Math.PI*2,false);
      const n=Math.min(MAXB,Math.round(p.getLength()/pitch));for(const q of p.getSpacedPoints(n).slice(0,n))out.push([q.x,q.y]);}
    return out.slice(0,MAXB);
  }
  function tray(sh,th,z0,z1){                   // a frame with a rounded lip swept around every outline, plus the back board
    const P=[],N=[],K=[], b=th*.46, prof=[[0,z0,1,0],[0,z1-b,1,0]];
    for(let i=1;i<=4;i++){const a=i/4*Math.PI/2;prof.push([b*(1-Math.cos(a)),z1-b+b*Math.sin(a),Math.cos(a),Math.sin(a)]);}
    for(let i=0;i<=4;i++){const a=Math.PI/2+i/4*Math.PI/2;prof.push([th-b-b*Math.cos(a),z1-b+b*Math.sin(a),Math.cos(a),Math.sin(a)]);} prof.push([th,z0,-1,0]);
    for(const [raw,dir] of [[sh.getPoints(14),1],...sh.holes.map(q=>[q.getPoints(14),-1])]){
      const pt=raw.filter((p,i)=>{const q=raw[(i+1)%raw.length];return Math.hypot(p.x-q.x,p.y-q.y)>.002;}),n=pt.length,ar=(T.ShapeUtils.area(pt)>0?1:-1)*dir;
      const seg=pt.map((a,i)=>{const c=pt[(i+1)%n],l=Math.hypot(c.x-a.x,c.y-a.y);return [(c.y-a.y)/l*ar,-(c.x-a.x)/l*ar];});
      const at=i=>{const a=seg[(i+n-1)%n],c=seg[i%n],d=a[0]*c[0]+a[1]*c[1],m=[a[0]+c[0],a[1]+c[1]],l=Math.hypot(...m)||1,u=[m[0]/l,m[1]/l];return {p:pt[i%n],u,k:Math.min(2.4,1/Math.max(.3,u[0]*c[0]+u[1]*c[1])),soft:d>.85};};
      for(let i=0;i<n;i++){const A=at(i),B_=at(i+1),g=seg[i],na=A.soft?A.u:g,nb=B_.soft?B_.u:g;
        for(let j=0;j<prof.length-1;j++){const q=prof[j],r=prof[j+1],v=(E,f)=>[E.p.x-E.u[0]*E.k*f[0],E.p.y-E.u[1]*E.k*f[0],f[1]],m=(n_,f)=>[n_[0]*f[2],n_[1]*f[2],f[3]];
          const V=[v(A,q),v(B_,q),v(B_,r),v(A,r)],M=[m(na,q),m(nb,q),m(nb,r),m(na,r)];for(const t of [0,1,2,0,2,3]){P.push(...V[t]);N.push(...M[t]);K.push(j===prof.length-2?1:0);}}}}
    const face=new T.ShapeGeometry(sh,14),fi=face.index.array,f=face.attributes.position; for(const i of fi){P.push(f.getX(i),f.getY(i),z0+.04);N.push(0,0,1);K.push(2);}
    const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(P,3));g.setAttribute('normal',new T.Float32BufferAttribute(N,3));g.setAttribute('aK',new T.Float32BufferAttribute(K,1));return g;
  }
  function fuzzGeo(){const F=touch?4:6,P=[],A=[],I=[];for(let i=0;i<F;i++){const a=i/F*6.28,e=rr(0,1),c=Math.sqrt(1-e*e*.8),s=rr(.6,1),k=P.length/3;for(const [x,y] of [[-1,-1],[1,-1],[1,1],[-1,1]]){P.push(x,y,s);A.push(Math.cos(a)*c,e,Math.sin(a)*c);}I.push(k,k+1,k+2,k,k+2,k+3);}
    const g=new T.BufferGeometry();g.setIndex(I);g.setAttribute('position',new T.Float32BufferAttribute(P,3));g.setAttribute('aD',new T.Float32BufferAttribute(A,3));return g;}
  function addMarquee(x,z,sh,run,w,h,t){
    const dz=Math.min(.62,t*.62), z0=-dz/2, z1=dz/2, br=Math.min(.18,t*.16), zb=z0+br*1.75, sink=h*.025;
    const pad=1.3, box=new T.Vector4(-w/2-pad,-pad,w+pad*2,h+pad*2), range=1.2;
    const bv=Array.from({length:MAXB},(_,i)=>new T.Vector3(run[i]?.[0]??0,run[i]?.[1]??-99,0));
    const u={uOn:{value:0},uFr:{value:1},uIn:{value:field(sh,box.x,box.y,box.z,box.w,range)},uBox:{value:box},uRg:{value:new T.Vector2(range,t*.5)},uB:{value:bv},uT1:{value:new T.Vector3(br*6.6,zb,z1)}};
    const pivot=new T.Group(), body=new T.Group(); pivot.add(body); pivot.position.set(x,baseH(x,z)-sink,z); pivot.rotation.y=-x*.02; scene.add(pivot);
    body.add(new T.Mesh(tray(sh,Math.min(.105,t*.1),z0,z1),mat(`attribute float aK;varying vec3 vN,vW,vL;varying float vK;void main(){vN=mat3(modelMatrix)*normal;vK=aK;vec4 w=modelMatrix*vec4(position,1.);vW=w.xyz;vL=position;gl_Position=projectionMatrix*viewMatrix*w;}`,
    `uniform float uOn,uFr;uniform sampler2D uIn;uniform vec4 uBox;uniform vec2 uRg;uniform vec3 uB[${MAXB}],uT1;varying vec3 vN,vW,vL;varying float vK;void main(){vec3 n=normalize(vN),v=normalize(cameraPosition-vW);
     float inner=step(.5,vK)*(1.-step(1.5,vK)),board=step(1.5,vK),t=uT1.x,l=clamp(dot(n,KEY)*.55+.45,0.,1.);
     // oak boards: plank tone, growth rings, fine fibers, a soft groove between planks
     float pw=.46,px=vL.x/pw+.31,id=floor(px),fx=fract(px);float tone=hash(vec3(id,3.,7.)),sh_=hash(vec3(id,9.,2.))*20.;
     float wav=fbm(vec3(fx*1.3+sh_,vL.y*.42+sh_,id))*1.0+fbm(vec3(fx*3.,vL.y*1.1+sh_,id+4.))*.22;
     float ring=abs(fract(wav*7.+fx*.9)-.5)*2.;ring=smoothstep(.15,1.,ring);
     float fib=noise(vec3(vL.x*62.,vL.y*2.1+sh_,id))*.6+noise(vec3(vL.x*120.,vL.y*4.3,id+9.))*.4;
     vec3 oak=mix(vec3(.60,.385,.215),vec3(.845,.625,.40),ring*.62+fib*.38);oak*=.86+.24*tone;oak=mix(oak,oak*vec3(1.05,.95,.84),hash(vec3(id,1.,1.)));
     float gr=min(fx,1.-fx)*pw;oak*=mix(.42,1.,smoothstep(.0,.016,gr))*mix(.9,1.,smoothstep(.016,.05,gr));
     vec3 enamel=vec3(.955,.945,.925);
     vec3 alb=mix(enamel,oak,board);float dep=clamp((uT1.z-vL.z)/(uT1.z*2.),0.,1.);
     float occ=mix(1.,mix(1.,.66,dep),inner);float sd=(texture2D(uIn,(vL.xy-uBox.xy)/uBox.zw).r-.5)*2.*uRg.x;occ*=mix(1.,mix(.5,1.,smoothstep(.05,.34,sd)),board);
     float ds=9.;vec3 gl=vec3(0.);float spec=0.;
     if(uOn>.004)for(int i=0;i<${MAXB};i++){vec3 q=vec3(uB[i].xy,uT1.y)-vL;float d2=dot(q,q)/(t*t);if(d2>9.)continue;vec3 L=normalize(q);float nl=max(.12,dot(n,L));
       gl+=uB[i].z*nl*(exp(-d2*9.)*1.15+exp(-d2*2.2)*.50);spec+=uB[i].z*pow(max(0.,dot(n,normalize(L+v))),24.)*exp(-d2*1.6);ds=min(ds,length(uB[i].xy-vL.xy)/t);}
     vec3 amb=skyAmb()*(.72+.3*n.y)+keyCol()*l*1.15;
     amb=mix(mix(amb,vec3(dot(amb,vec3(.333))),.45)*(1.+.75*uNight),amb,max(board,1.-uNight));vec3 c=alb*amb*occ;c*=mix(1.,mix(.55,1.,smoothstep(.12,.3,ds)),board);                        // socket shadow
     c+=pow(max(0.,dot(n,normalize(KEY+v))),26.)*mix(.4,.05,board)*(1.-.5*uNight);
     vec3 warm=alb*gl*mix(vec3(1.15,.82,.50),vec3(1.22,.92,.58),board)+vec3(1.,.70,.36)*spec*mix(.1,.16,board);
     c+=warm*mix(.42,1.,max(inner,board));
     float fz=smoothstep(.42,1.,fbm(vL*2.1)*.6+fbm(vL*6.5)*.35+(n.y*.4+.02)+uFr*.18-.2)*uFr;c=mix(c,vec3(.95,.97,1.)*(skyAmb()*.9+keyCol()*l*.8),fz*.5);
     c*=mix(.72,1.,smoothstep(0.,.9,vW.y));gl_FragColor=vec4(c+heatGlow()*.4,1.);}`,{uniforms:u,p:{side:T.DoubleSide}})));
    // bulbs: socket, clear globe, filament
    const bm=new T.Matrix4(), inst=(g,m)=>{const q=new T.InstancedMesh(g,m,run.length);run.forEach((p,i)=>{bm.makeTranslation(p[0],p[1],zb);q.setMatrixAt(i,bm);});q.frustumCulled=false;body.add(q);return q;};
    const onA=new T.InstancedBufferAttribute(new Float32Array(run.length),1); onA.setUsage(T.DynamicDrawUsage);
    const VB=`attribute float aOn;varying vec3 vN,vW,vP;varying float vO;void main(){mat4 m=modelMatrix*instanceMatrix;vN=mat3(m)*normal;vP=position;vec4 w=m*vec4(position,1.);vW=w.xyz;vO=aOn;gl_Position=projectionMatrix*viewMatrix*w;}`;
    const sock=new T.CylinderGeometry(br*.52,br*.62,br*1.1,14).rotateX(Math.PI/2).translate(0,0,-br*1.2); sock.setAttribute('aOn',onA);
    inst(sock,mat(VB,`varying vec3 vN,vW,vP;varying float vO;void main(){vec3 n=normalize(vN);float th=.75+.25*sin(vP.z*${(60/t).toFixed(1)});gl_FragColor=vec4(vec3(.62,.50,.34)*th*(skyAmb()+keyCol()*max(0.,dot(n,KEY)))+vec3(1.,.6,.25)*vO*.5*th,1.);}`));
    const globe=new T.SphereGeometry(br,20,14); globe.setAttribute('aOn',onA);
    inst(globe,mat(VB,`varying vec3 vN,vW,vP;varying float vO;void main(){vec3 n=normalize(vN),v=normalize(cameraPosition-vW);float f=1.-max(0.,dot(n,v)),r=length(vP.xy)/${br.toFixed(4)};
     vec3 glass=vec3(.50,.36,.26)*(skyAmb()+keyCol()*.5)*(.65+.35*r)+skyAmb()*pow(f,2.2)*.95;
     glass+=pow(max(0.,dot(n,normalize(KEY+v))),70.)*1.1+pow(max(0.,dot(n,normalize(vec3(.6,-.2,.7)+v))),30.)*.10;
     float fil=smoothstep(.17,.06,abs(abs(vP.x)/${br.toFixed(4)}-.2))*smoothstep(.45,.2,abs(vP.y)/${br.toFixed(4)});glass=mix(glass,vec3(.2,.12,.08),fil*.45*(1.-vO));
     vec3 hot=mix(vec3(1.,.97,.86),vec3(1.,.76,.36),smoothstep(.25,.8,r));hot=mix(hot,vec3(.80,.40,.14),smoothstep(.80,1.,r)*.85);hot+=fil*.2+pow(max(0.,dot(n,normalize(KEY+v))),70.)*.4;
     gl_FragColor=vec4(mix(glass,hot,vO)+heatGlow()*.3,1.);}`));
    const fl=new T.PlaneGeometry(br*8.4,br*8.4).translate(0,0,br*1.1); fl.setAttribute('aOn',onA);
    inst(fl,mat(VB,`varying vec3 vN,vW,vP;varying float vO;void main(){float r=length(vP.xy)/${(br*4.2).toFixed(4)};float a=pow(max(0.,1.-r),2.8),k=smoothstep(.235,.12,r);gl_FragColor=vec4((vec3(1.,.62,.25)*a*mix(.2,.36,uNight)+vec3(1.,.80,.46)*k*.42)*vO,1.);}`,{p:{blending:T.AdditiveBlending,depthWrite:false,transparent:true}})).renderOrder=7; // after the powder, so lamps shine through passing snow
    // snow on the top edges and lying inside the trays
    const caps=[];
    // An even blanket: lumps are spaced regularly along every edge that can hold snow, and kept clear of the corners, so none of it pokes through a wall or hangs past the end of a ledge.
    const lip=Math.min(.105,t*.1);
    for(const [raw,dir] of [[sh.getPoints(20),1],...sh.holes.map(q=>[q.getPoints(20),-1])]){ const ar=(T.ShapeUtils.area(raw)>0?1:-1)*dir;
      const pts=raw.filter((p,i)=>{const q=raw[(i+1)%raw.length];return Math.hypot(p.x-q.x,p.y-q.y)>.001;}), n=pts.length;
      for(let i=0;i<n;i++){const a=pts[i],b=pts[(i+1)%n],p0=pts[(i+n-1)%n],p1=pts[(i+2)%n],dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);
        const nx=dy/len*ar,ny=-dx/len*ar,top=ny>.42,ledge=ny<-.5; if(!top&&!ledge)continue;
        const sx=top?nx:-nx, sy=top?ny:-ny, size=Math.min(1,t/.6), c0=(top?.225*(dir<0?.85:1):.14)*size, hw=c0*1.25;       // sx,sy: the side the snow lies on
        const full=c0*1.6;                                                                                       // half the width a lump really takes up, soft edge included
        const end=(o,e,f)=>{ const ex=o.x-e.x,ey=o.y-e.y,l=Math.hypot(ex,ey)||1, turn=Math.abs((ex*dx+ey*dy)/(l*len)*f-1)>.12, wall=(ex*sx+ey*sy)/l>.2, nyA=-f*ex/l*ar, same=top?nyA>.42:nyA<-.5;   // is there a corner here, does a wall rise from it, does the snow carry on round it?
          return !turn||same?0:wall?hw*.95+(ledge?lip:0):top?full:hw*.8; };
        const m0=end(p0,a,-1), m1=end(p1,b,1), room=len-m0-m1, fit=room<hw*.5?clamp((len-(ledge?lip*2:0))/(full*2),.35,1):1; if(len<lip*2.2&&ledge)continue;
        const un=top?.07:.11, m=Math.max(1,Math.round(Math.max(0,room)/un)), inn0=top?-.22:.45;
        for(let j=0;j<m;j++){ const q=room<hw*.5?len/2:m0+room*(j+.5+rr(-.3,.3))/m, c=c0*fit*rr(.86,1.12), inn=c*inn0+(top?0:lip);
          const tilt=Math.atan2(dy,dx), rot=Math.abs(tilt)>Math.PI/2?tilt-Math.PI*Math.sign(tilt):tilt;
          caps.push({rot,px:a.x+dx/len*q-nx*inn,py:a.y+dy/len*q-ny*inn,pz:top?((j%3)-1)*.3*dz+rr(-.08,.08)*dz:z0+.12+((j%2)+rr(.1,.9))*(z1-z0-.14)/2,s:c*(1-.25*Math.min(1,Math.abs(rot))),amt:1,vol:c*c*c*200,adh:rr(.8,3.4)*S.stick,stub:false,rise:R()});}}}
    caps.forEach(c=>c.adh0=c.adh);
    const im=new T.InstancedMesh(lump(1),mat(SNOWV+`uniform float uOn;void main(){mat3 m=mat3(modelMatrix*instanceMatrix);vN=normalize(m*normal+vec3(0.,.15,0.));vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vW=w.xyz;
      vA=.7+.3*smoothstep(-.4,.4,normal.y);vG=vec3(1.,.58,.26)*uOn*(.12+.5*max(0.,-normal.y));gl_Position=projectionMatrix*viewMatrix*w;}`,SNOWF,{uniforms:u}),caps.length);
    im.frustumCulled=false; body.add(im);
    const fz=new T.InstancedMesh(fuzzGeo(),mat(`attribute vec3 aD;uniform float uOn;varying vec2 vU;varying vec3 vC;varying float vA;void main(){mat4 m=modelMatrix*instanceMatrix;vec3 o=mat3(m)*(aD*vec3(1.,.8,1.)*.82);float s=length(m[1].xyz);vec3 w=m[3].xyz+o;vec3 n=normalize(o/max(s,.0001)+vec3(0.,.35,0.));vec4 v=viewMatrix*vec4(w,1.);v.xy+=position.xy*s*position.z*.66;v.z+=s*.3;vU=position.xy;gl_Position=projectionMatrix*v;vA=s;
      float li=clamp(dot(n,KEY)*.55+.45,0.,1.);vC=vec3(.98,.99,1.)*(skyAmb()*(.80+.24*n.y)+keyCol()*li*1.02)+vec3(1.,.58,.26)*uOn*(.10+.4*max(0.,-n.y));}`,
     `varying vec2 vU;varying vec3 vC;varying float vA;void main(){float r=length(vU);if(r>1.||vA<.001)discard;gl_FragColor=vec4(vC+heatGlow(),pow(1.-r,1.25)*.85);}`,{uniforms:u,p:{transparent:true,depthWrite:false}}),caps.length);
    fz.instanceMatrix=im.instanceMatrix;fz.frustumCulled=false;fz.renderOrder=1;body.add(fz);
    const halo=new T.Mesh(new T.PlaneGeometry(box.z,box.w).translate(box.x+box.z/2,box.y+box.w/2,z0-.12),mat(`varying vec2 vU;void main(){vU=position.xy;gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.);}`,
     `uniform float uOn;uniform sampler2D uIn;uniform vec4 uBox;uniform vec2 uRg;varying vec2 vU;void main(){float d=max(0.,-(texture2D(uIn,(vU-uBox.xy)/uBox.zw).r-.5)*2.*uRg.x);vec2 q=(vU-uBox.xy)/uBox.zw;float m=smoothstep(0.,.14,min(min(q.x,1.-q.x),min(q.y,1.-q.y)));gl_FragColor=vec4(vec3(1.,.60,.30)*exp(-d/.5)*m*uOn*mix(.10,.30,uNight),1.);}`,{uniforms:u,p:{blending:T.AdditiveBlending,depthWrite:false,transparent:true}}));
    halo.renderOrder=-1; body.add(halo);
    D.push({star:false,pivot,body,im,fz,caps,u,onA,bv,n:run.length,on:0,target:0,delay:0,th:0,tv:0,by:0,w,h,dirty:true,vol:caps.reduce((q,c)=>q+c.vol,0)});
  }
  function addDigit(k,x,z,w,h,t){
    const star=k==='star', sh=shapes[k](w,h,t), dep=star?.1:.42, bv=star?.035:.07;
    const geo=new T.ExtrudeGeometry(sh,{depth:dep,bevelEnabled:true,bevelSize:bv,bevelOffset:star?0:-bv,bevelThickness:star?.05:.09,bevelSegments:4,curveSegments:26}).translate(0,0,-dep/2);
    const pad=star?.25:1.3, bx=star?[-.4,-.4,.8,.8]:[-w/2,0,w,h], box=new T.Vector4(bx[0]-pad,bx[1]-pad,bx[2]+pad*2,bx[3]+pad*2), range=star?.2:1.2;
    const u={uOn:{value:0},uFr:{value:1},uIn:{value:field(sh,box.x,box.y,box.z,box.w,range)},uBox:{value:box},uRg:{value:new T.Vector2(range,star?.12:t*.56)}};
    const pivot=new T.Group(), body=new T.Group(); pivot.add(body); pivot.position.set(x,star?S.treeH+.2:-.25,z); scene.add(pivot);
    const V=`varying vec3 vN,vW,vL;void main(){vN=normalize(mat3(modelMatrix)*normal);vec4 w=modelMatrix*vec4(position,1.);vW=w.xyz;vL=position;gl_Position=projectionMatrix*viewMatrix*w;}`;
    const SD=`uniform float uOn,uFr;uniform sampler2D uIn;uniform vec4 uBox;uniform vec2 uRg;float sdf(vec2 p){return (texture2D(uIn,(p-uBox.xy)/uBox.zw).r-.5)*2.*uRg.x;}`;
    body.add(new T.Mesh(geo,mat(V,SD+`varying vec3 vN,vW,vL;void main(){vec3 n=normalize(vN),v=normalize(cameraPosition-vW);
     float f=pow(1.-max(0.,dot(n,v)),2.5),l=clamp(dot(n,KEY)*.5+.5,0.,1.);
     vec3 gl=${star?'vec3(.95,.66,.2)':'vec3(.78,.07,.065)'};vec3 off=gl*(skyAmb()*(.75+.35*n.y)+keyCol()*l)*1.2+f*vec3(.35,.42,.5)*(.4+.6*(1.-uNight))+pow(max(0.,dot(n,normalize(KEY+v))),70.)*.5;
     float q=${star?'6.':'1.7'},fz=smoothstep(.35,.95,fbm(vL*q)*.6+fbm(vL*q*3.1)*.35+(n.y*.5+.1)+uFr*.25-.2)*uFr;off=mix(off,vec3(.95,.97,1.)*(skyAmb()*.9+keyCol()*l*.8),fz*.7);
     float core=clamp(sdf(vL.xy)/uRg.y+.12,0.,1.)*smoothstep(.2,.95,dot(n,v));
     vec3 hot=mix(${star?'vec3(1.,.55,.12)':'vec3(.74,.06,.035)'},${star?'vec3(1.,.8,.4)':'vec3(.97,.27,.09)'},smoothstep(.0,.55,core));hot=mix(hot,${star?'vec3(1.,.9,.65)':'vec3(1.,.74,.42)'},smoothstep(.5,1.1,core)*(.8+.2*fbm(vL*3.)));
     float ao=${star?'1.':'mix(.55,1.,smoothstep(0.,1.1,vW.y))'};gl_FragColor=vec4(mix(off*ao,hot,uOn)+heatGlow()*.4,1.);}`,{uniforms:u})));
    const caps=[], paths=[[sh.getPoints(20),1],...sh.holes.map(q=>[q.getPoints(20),-1])];
    for(const [pts,dir] of paths){ const area=T.ShapeUtils.area(pts)>0?1:-1;
      for(let i=0;i<pts.length;i++){const a=pts[i],b=pts[(i+1)%pts.length],dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);if(len<.001)continue;
        const ny=-dx/len*area*dir; if(ny<.42)continue; const un=star?.05:.1, n=Math.max(1,Math.round(len/un)*(star?1:2));
        for(let j=0;j<n;j++) if(len>un||R()<len/un*(star?1:2)){const tt=(j+R())/n, c=star?rr(.05,.08):rr(.13,.23)*(dir<0?.8:1);
          caps.push({px:a.x+dx*tt,py:a.y+dy*tt+(star?.02:c*.22),pz:rr(-1,1)*(star?.04:.2),s:c,amt:1,vol:c*c*c*200,adh:rr(.8,3.4)*S.stick,stub:false,rise:R()});}}}
    caps.forEach(c=>c.adh0=c.adh);
    const im=new T.InstancedMesh(lump(star?1:2),mat(SNOWV+`uniform float uOn;void main(){mat3 m=mat3(modelMatrix*instanceMatrix);vN=normalize(m*normal+vec3(0.,.15,0.));vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vW=w.xyz;
      vA=.7+.3*smoothstep(-.4,.4,normal.y);vG=vec3(1.,.4,.16)*uOn*(.12+.5*max(0.,-normal.y));gl_Position=projectionMatrix*viewMatrix*w;}`,SNOWF,{uniforms:u}),caps.length);
    im.frustumCulled=false; body.add(im);
    const halo=new T.Mesh(new T.PlaneGeometry(box.z,box.w).translate(box.x+box.z/2,box.y+box.w/2,-dep/2-.12),mat(`varying vec2 vU;void main(){vU=position.xy;gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.);}`,
     SD+`varying vec2 vU;void main(){float d=max(0.,-sdf(vU)),e=${star?'.07':'.36'};vec2 q=(vU-uBox.xy)/uBox.zw;float m=smoothstep(0.,.14,min(min(q.x,1.-q.x),min(q.y,1.-q.y)));gl_FragColor=vec4(${star?'vec3(1.,.6,.2)':'vec3(1.,.22,.08)'}*exp(-d/e)*m*uOn*mix(.2,${star?'.6':'.5'},uNight),1.);}`,{uniforms:u,p:{blending:T.AdditiveBlending,depthWrite:false,transparent:true}}));
    halo.renderOrder=-1; body.add(halo);
    D.push({star,pivot,body,im,caps,u,on:0,target:0,delay:0,th:0,tv:0,by:pivot.position.y,w,h,dirty:true,vol:caps.reduce((q,c)=>q+c.vol,0)});
  }
  let digitMode=null;
  function layoutDigits(vis,topPx){             // topPx: the letters must stay below the copy
    const z=-2.5, vw=W/ppu(z), yTop=cam.position.y+((vis.cy+vis.h/2-topPx/H*vis.h)-cam.position.y)*(camD-z)/camD;
    let f=Math.min(yTop/EM*1.02,vw*.86/([...code].reduce((s,k)=>s+glyph(k,1).w,0)+150)); const broad=W>=560&&(f*EM>4.1||W/H>1.15);
    const key=broad?'b'+(Math.round(f*EM*20)/20):'t'+(W/H).toFixed(2)+yTop.toFixed(1); if(key===digitMode)return;
    const had=digitMode!==null, keep=D.map(d=>[d.on,d.target,d.delay]); for(const d of D){scene.remove(d.pivot);d.pivot.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});d.u.uIn.value.dispose();} D.length=0; digitMode=key;
    feet.length=0;
    const row=(ws,g)=>{let x=-(ws.reduce((s,w)=>s+w,0)+g*(ws.length-1))/2;return ws.map(w=>{const c=x+w/2;x+=w+g;return c;});};   // centers of the numerals, side by side
    if(broad){const G=[...code].map(k=>glyph(k,f)),X=row(G.map(q=>q.w),75*f),t=340*f;G.forEach((q,i)=>{addMarquee(X[i],z,q.sh,q.run,q.w,EM*f,t);feet.push(code[i]==='4'?[X[i]+276*f,z,.9]:[X[i],z,1]);});}
    else{const rel=[...code].map(k=>k==='4'?1:1.22),w=Math.min(2.7,vw*.28)*3.22/rel.reduce((s,q)=>s+q,0),t=w*.36,h=Math.min(7.1,yTop),X=row(rel.map(q=>q*w),.05);
      rel.forEach((q,i)=>{const k=code[i],ww=q*w;addMarquee(X[i],z,shapes[k](ww,h,t),bulbRun(k,ww,h,t),ww,h,t);feet.push(k==='4'?[X[i]+w*.2,z,.6]:[X[i],z,.8]);});}
    addDigit('star',0,0,0,0,0);
    if(had&&keep.length)D.forEach((d,i)=>{[d.on,d.target,d.delay]=keep[i];if(d.target)d.caps.forEach(c=>c.amt=0);if(d.n&&d.target)for(let k=0;k<d.n;k++){d.bv[k].z=1;d.onA.array[k]=1;}});
    if(!had||stage===0&&!shaken)restSnow();
  }
  const feet=[];
  function restSnow(){ gh.fill(0); // before anyone touches it: a thin cover, banked against the letters
    for(const [x,z,r] of feet)for(let k=-2;k<=2;k++)dab(x+k*r*.42,z+.5+rr(-.1,.1),rr(.10,.17),.5); g0.set(gh); syncGround(); }
  const tmpM=new T.Matrix4(),tmpV=new T.Vector3(),tmpV2=new T.Vector3();
  function drawCaps(d){ d.caps.forEach((c,i)=>{const k=c.amt<.01?0:mix(.4,1,c.amt)*c.s; tmpM.makeRotationZ(c.rot||0);tmpM.scale(tmpV.set(k*(d.star?1.35:1.45),k*(d.star?.95:1.0),k*(d.star?1:1.15))); tmpM.setPosition(c.px,c.py,c.pz); d.im.setMatrixAt(i,tmpM);}); d.im.instanceMatrix.needsUpdate=true; if(d.fz)d.fz.instanceMatrix.needsUpdate=true; d.dirty=false; }

  /* Ground. The height of the snow here is drawn from the particle simulation below; gh is what the eye and the pointer see. */
  const GN=touch?132:160, GX=-8, GZ=-5.6, GW=16, cell=GW/(GN-1);
  const gh=new Float32Array(GN*GN), gw=new Float32Array(GN*GN), gHalf=new Uint16Array(GN*GN*2), g0=new Float32Array(GN*GN), colMap=new Float32Array(GN*GN).fill(1), prof=new Float32Array(GN*GN); // height, wetness; resting cover; which sim column each cell reads
  const gTex=new T.DataTexture(gHalf,GN,GN,T.RGFormat,T.HalfFloatType); gTex.minFilter=gTex.magFilter=T.LinearFilter;
  const baseH=(x,z)=>.07*Math.sin(x*.9+1.2)*Math.cos(z*.8)+.035*Math.sin(x*2.3+z*1.7)+.14*Math.exp(-(x*x+z*z)*.5);
  let gDirty=true, simDirty=true, lastJolt=-9, lastKick=-9;
  function drawGround(){const hf=T.DataUtils.toHalfFloat;for(let i=0;i<gh.length;i++){const k=i*2;gHalf[k]=hf(gh[i]);gHalf[k+1]=gw[i]>.001?hf(gw[i]):0;}gTex.needsUpdate=true;gDirty=false;}
  function pileAt(x,z){const u=(x-GX)/cell,v=(z-GZ)/cell,i=Math.floor(u),j=Math.floor(v);if(i<0||j<0||i>=GN-1||j>=GN-1)return 0;const f=u-i,g=v-j,q=j*GN+i;return mix(mix(gh[q],gh[q+1],f),mix(gh[q+GN],gh[q+GN+1],f),g);}
  const groundAt=(x,z)=>baseH(x,z)+pileAt(x,z);
  function dab(x,z,amp,rad,wet=0){
    const cx=(x-GX)/cell,cz=(z-GZ)/cell,k=Math.ceil(rad*2.3/cell);
    for(let j=Math.max(1,Math.floor(cz-k));j<=Math.min(GN-2,cz+k);j++)for(let i=Math.max(1,Math.floor(cx-k));i<=Math.min(GN-2,cx+k);i++){
      const e=Math.exp(-((i-cx)**2+(j-cz)**2)*cell*cell/(rad*rad)),q=j*GN+i; gh[q]=Math.max(0,gh[q]+amp*e); if(wet)gw[q]=Math.min(1,gw[q]+wet*e);}
    gDirty=true; }
  /* Fallen snow: one body of particles in a box the size of the window. A FLIP fluid (particles carry the snow, a grid keeps it
     incompressible, so it can never be squeezed into a spike) with granular friction, so it rests in drifts instead of levelling like water. */
  const SIM = createSim(S, touch);

  const Z0=1.5, SN=touch?1500:2200;             // depth of the plane the box is measured in; number of snow particles
  function syncGround(){ const Hs=SIM.heights(); if(Hs)for(let q=0;q<gh.length;q++){const t=colMap[q],i=t|0;gh[q]=g0[q]+(Hs[i]+(Hs[i+1]-Hs[i])*(t-i))*prof[q];} gDirty=true; }
  {
    const N=touch?150:210, g=new T.PlaneGeometry(2,2,N,N), p=g.attributes.position;   // denser toward the tree
    for(let i=0;i<p.count;i++){const u=p.getX(i),v=p.getY(i),f=a=>a*4.6+Math.sign(a)*Math.pow(Math.abs(a),3.2)*10;p.setXYZ(i,f(u),0,-f(v)+1.2);}
    const G=`uniform sampler2D uG;varying vec3 vW;
     float base(vec2 p){return .07*sin(p.x*.9+1.2)*cos(p.y*.8)+.035*sin(p.x*2.3+p.y*1.7)+.14*exp(-dot(p,p)*.5);}
     vec2 pl(vec2 p){vec2 t=(p-vec2(${GX.toFixed(2)},${GZ.toFixed(2)}))/${cell.toFixed(6)};vec2 i=floor(t),f=t-i; // smooth B-spline lookup
      vec2 f2=f*f,f3=f2*f,w0=(1.-3.*f+3.*f2-f3)/6.,w1=(4.-6.*f2+3.*f3)/6.,w3=f3/6.,w2=1.-w0-w1-w3,a=w0+w1,b=w2+w3,A=(i-.5+w1/a)/${GN}.,B_=(i+1.5+w3/b)/${GN}.;
      return (texture2D(uG,A).rg*a.x+texture2D(uG,vec2(B_.x,A.y)).rg*b.x)*a.y+(texture2D(uG,vec2(A.x,B_.y)).rg*a.x+texture2D(uG,B_).rg*b.x)*b.y;}
     float lum(vec2 p,float k){return ((fbm(vec3(p*1.1,7.))-.5)*.20+(fbm(vec3(p*2.6,1.))-.5)*.10+(fbm(vec3(p*6.5,4.))-.5)*.035)*k;}
     float H(vec2 p){float h=pl(p).x;return base(p)+h+lum(p,smoothstep(.03,.4,h));}`;
    const m=new T.Mesh(g,mat(G+`varying vec3 vN,vA;void main(){vec3 p=position;vec2 q=p.xz;float e=.09;vec2 c0=pl(q);float h=H(q);p.y=h;
     vN=vec3((H(q-vec2(e,0.))-H(q+vec2(e,0.)))/(2.*e),1.,(H(q-vec2(0.,e))-H(q+vec2(0.,e)))/(2.*e));
     float nb=(base(q+vec2(.34,0.))+pl(q+vec2(.34,0.)).x+base(q-vec2(.34,0.))+pl(q-vec2(.34,0.)).x+base(q+vec2(0.,.34))+pl(q+vec2(0.,.34)).x+base(q-vec2(0.,.34))+pl(q-vec2(0.,.34)).x)*.25;
     vA=vec3(clamp(1.-(nb-h)*2.3,.68,1.1),c0.y,h);vW=p;gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);}`,
    `varying vec3 vW,vN,vA;uniform vec4 uPl;void main(){vec2 p=vW.xz;float h=vA.z;
     float mic=1.-smoothstep(5.,9.,length(p));vec3 n=normalize(vN+vec3((noise(vW*17.)-.5)*.20*mic,0.,(noise(vW*17.+9.)-.5)*.20*mic));
     float r=length(p),under=mix(.42,1.,smoothstep(.3,2.5,r+h*.7)),ao=under*vA.x;
     vec2 q=(p-uPl.xy)/vec2(uPl.z*1.02,.34);ao*=1.-.42*exp(-pow(max(abs(q.x)-.46,0.)*7.,2.)-q.y*q.y)*smoothstep(uPl.w,-.1,h-.2);   // contact shadow of the plate
     vec3 g=vec3(1.,.70,.40)*uLit*(.40*exp(-r*r*.10)+.20*exp(-pow(distance(p,vec2(0.,2.6)),2.)*.2))+vec3(1.,.62,.32)*uLit*.38*exp(-pow((p.y+1.7)*.8,2.))*smoothstep(7.,3.,abs(p.x));
     float w=vA.y;float k=clamp(dot(n,KEY)*.62+.28,0.,1.);k=mix(k,1.,.35*pow(1.-max(0.,dot(n,normalize(cameraPosition-vW))),2.));vec3 c=mix(mix(vec3(.50,.63,.80),vec3(.96,.975,1.),k),mix(vec3(.16,.215,.345),vec3(.505,.58,.735),k),uNight)*mix(.68,1.,ao)+g*(.3+.7*n.y)*mix(.45,1.,ao);
     float sp=step(.985,hash(floor(vW*62.)))*pow(max(0.,sin(uTime*1.6+hash(floor(vW*62.)+3.)*40.)),8.);c+=sp*(.2+.3*uNight)*k;
     vec3 v=normalize(cameraPosition-vW);c=mix(c,c*vec3(.66,.82,.97),w*.75)+w*pow(max(0.,dot(n,normalize(KEY+v))),40.)*.5;
     vec3 hzc=mix(vec3(.74,.815,.885),vec3(.135,.19,.34),uNight);c=mix(c,hzc,smoothstep(6.,13.,length(p-vec2(0.,1.))));gl_FragColor=vec4(c+heatGlow(),1.);}`,
    {uniforms:{uG:{value:gTex},uPl:{value:new T.Vector4(0,3.1,2,.6)}}}));
    m.frustumCulled=false; scene.add(m); var groundMat=m.material;
    // The snow itself. Every simulated particle is drawn as a handful of flakes spread through the depth of the scene:
    // packed ones lie in the drift (and hide inside it), loose ones fly exactly where the simulation has them on screen.
    const KS=touch?5:8, n=SN*KS, P=new Float32Array(n*3), J=new Float32Array(n*3);
    for(let i=0;i<n;i++){P.set([i%SN,R(),R()],i*3);const a=R()*6.283,d=Math.sqrt(R());J.set([Math.cos(a)*d,Math.sin(a)*d,R()],i*3);}
    const sg=new T.BufferGeometry();sg.setAttribute('position',new T.BufferAttribute(P,3));sg.setAttribute('aJ',new T.BufferAttribute(J,3));
    var simArr=new Float32Array(SN*4), simTex=new T.DataTexture(simArr,SN,1,T.RGBAFormat,T.FloatType), uC={value:new T.Vector4(16,Z0,2.1,.04)};
    const sm=new T.Points(sg,mat(G+`uniform sampler2D uS;uniform vec4 uC;attribute vec3 aJ;varying vec3 vC;varying float vA,vS,vP;varying vec2 vR;
     void main(){vec4 s=texelFetch(uS,ivec2(int(position.x+.5),0),0);if(s.w<.25){gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=0.;return;}
      float z=mix(-2.5,5.9,position.y),k=(uC.x-z)/(uC.x-uC.y),a=smoothstep(.1,1.1,s.z),id=float(gl_VertexID);     // a: 0 lying in the drift, 1 in the air
      vec2 o=aJ.xy*mix(uC.w*1.8,.3,a);float X=(s.x+o.x)*k,pr=smoothstep(-3.7,-2.4,z)*smoothstep(6.5,4.6,z);
      float yg=base(vec2(X,z))+max(0.,s.y+o.y*.5)*pr,ya=uC.z+(s.y+o.y-uC.z)*k;vec3 w=vec3(X,mix(yg,ya,a),z);vW=w;
      vec4 v=viewMatrix*vec4(w,1.);gl_Position=projectionMatrix*v;float sz=mix(.09,.2,aJ.z)*mix(1.,.8,a);gl_PointSize=min(90.,sz*uPx/-v.z);vP=gl_PointSize;
      vS=mod(id,89.);float an=id*1.7+uTime*(mod(id,7.)-3.)*.5*a;vR=vec2(cos(an),sin(an));vA=mix(.62,.95,position.z);
      float r=length(w.xz),li=mix(.74,.9,position.z);vec3 g=vec3(1.,.70,.40)*uLit*(.40*exp(-r*r*.10)+.20*exp(-pow(distance(w.xz,vec2(0.,2.6)),2.)*.2)+.3*exp(-pow((z+1.7)*.8,2.)))*smoothstep(8.,2.,w.y);
      vC=mix(mix(vec3(.50,.63,.80),vec3(.975,.985,1.),li),mix(vec3(.20,.26,.40),vec3(.60,.675,.82),li),uNight)*mix(.9,1.05,aJ.z)+g*.8;}`,
     HANDFUL+`varying vec3 vC,vW;varying float vA,vS,vP;varying vec2 vR;void main(){vec2 q=gl_PointCoord-.5;if(length(q)>.5)discard;gl_FragColor=vec4(vC+heatGlow(),vA*handful(q,vR,vS,vP));}`,
     {uniforms:{uG:{value:gTex},uS:{value:simTex},uC},p:{transparent:true,depthWrite:false}}));
    sm.frustumCulled=false;sm.renderOrder=5;scene.add(sm);
  }
  const far=new T.Mesh(new T.PlaneGeometry(90,60).rotateX(-Math.PI/2).translate(0,-.7,-18),mat(`void main(){gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);}`,
  `void main(){gl_FragColor=vec4(mix(vec3(.74,.815,.885),vec3(.135,.19,.34),uNight),1.);}`)); scene.add(far);

  /* The home button: a white enamel plate stuck in the snow, so the drift can bury it for real */
  const plate={x:0,z:3.1,y:.45,w:2.2,h:.62,mesh:null,tex:null,hover:0}, uHov={value:0};
  function makePlate(){
    const c=document.createElement('canvas'),k=4,pw=224,ph=62;c.width=pw*k;c.height=ph*k;const x=c.getContext('2d');x.scale(k,k);
    x.fillStyle='#fff';x.fillRect(0,0,pw,ph);x.fillStyle=x.strokeStyle='#14284a';x.font='600 19px Onest, system-ui, sans-serif';x.textBaseline='middle';x.letterSpacing='-0.2px';
    const t=COPY.home,tw=x.measureText(t).width,x0=(pw-tw-34)/2;x.fillText(t,x0,ph/2+1);x.lineWidth=2.4;x.lineCap=x.lineJoin='round';const a=x0+tw+14,m=ph/2+.5;x.beginPath();x.moveTo(a,m);x.lineTo(a+17,m);x.moveTo(a+10.5,m-6.5);x.lineTo(a+17,m);x.lineTo(a+10.5,m+6.5);x.stroke();
    plate.tex?.dispose();plate.tex=new T.CanvasTexture(c);plate.tex.anisotropy=8;
    const W2=plate.w/2,H2=plate.h/2,r=plate.h*.3,s=new T.Shape();s.moveTo(-W2+r,-H2);s.lineTo(W2-r,-H2);s.absarc(W2-r,-H2+r,r,-Math.PI/2,0);s.lineTo(W2,H2-r);s.absarc(W2-r,H2-r,r,0,Math.PI/2);s.lineTo(-W2+r,H2);s.absarc(-W2+r,H2-r,r,Math.PI/2,Math.PI);s.lineTo(-W2,-H2+r);s.absarc(-W2+r,-H2+r,r,Math.PI,Math.PI*1.5);
    if(plate.mesh){scene.remove(plate.mesh);plate.mesh.geometry.dispose();plate.mesh.material.dispose();}
    plate.mesh=new T.Mesh(new T.ExtrudeGeometry(s,{depth:.1,bevelEnabled:true,bevelSize:.02,bevelOffset:-.02,bevelThickness:.02,bevelSegments:3,curveSegments:12}),mat(`varying vec3 vN,vL;void main(){vN=normal;vL=position;gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.);}`,
     `uniform sampler2D uT;uniform vec2 uS;uniform float uHv;varying vec3 vN,vL;void main(){vec3 n=normalize(vN);vec4 t=texture2D(uT,vL.xy/uS+.5);float f=step(.9,n.z);
      vec3 edge=vec3(.97)*(skyAmb()*(.8+.3*n.y)+keyCol()*max(0.,dot(n,KEY)));vec3 face=mix(t.rgb,t.rgb*vec3(.9,.94,1.),uHv);gl_FragColor=vec4(mix(edge*mix(.8,1.2,uNight),face,f)+heatGlow()*.5,1.);}`,{uniforms:{uT:{value:plate.tex},uS:{value:new T.Vector2(plate.w,plate.h)},uHv:uHov}}));
    plate.mesh.position.set(plate.x,plate.y,plate.z);scene.add(plate.mesh);
  }

  /* Sky + a far-off forest */
  {
    const sky=new T.Mesh(new T.PlaneGeometry(2,2),mat(`varying vec2 vU;void main(){vU=uv;gl_Position=vec4(position.xy,.9999,1.);}`,
    `varying vec2 vU;void main(){float y=(vU.y-uHor)/(1.-uHor);vec3 day=mix(vec3(.74,.815,.885),vec3(.40,.54,.70),smoothstep(-.02,.2,y));day=mix(day,vec3(.215,.345,.52),smoothstep(.12,.9,y));
     vec3 ni=mix(vec3(.135,.19,.34),vec3(.07,.115,.26),smoothstep(-.02,.35,y));ni=mix(ni,vec3(.03,.05,.14),smoothstep(.3,1.,y));
     vec2 q=floor(gl_FragCoord.xy/3.);float s=step(.9988,hash(vec3(q,1.)))*smoothstep(.45,.8,y)*uNight*(.4+.6*sin(uTime+hash(vec3(q,2.))*30.));
     gl_FragColor=vec4(mix(day,ni,uNight)+max(0.,s)*.7+(hash(vec3(gl_FragCoord.xy,uTime))-.5)/200.,1.);}`,{p:{depthWrite:false}}));
    sky.frustumCulled=false; sky.renderOrder=-10; scene.add(sky);
    const pine=document.createElement('canvas');pine.width=1024;pine.height=256;const c=pine.getContext('2d');c.filter='blur(2.5px)';c.fillStyle='#fff';
    for(let i=0;i<46;i++){const x=rr(0,1024),h=rr(70,215),w=h*rr(.2,.27);c.beginPath();c.moveTo(x,256-h);for(let k=1;k<=7;k++){const y=256-h+h*k/7;c.lineTo(x+w*k/7,y);c.lineTo(x+w*k/7*.66,y-2);}c.lineTo(x,256);for(let k=7;k>=1;k--){const y=256-h+h*k/7;c.lineTo(x-w*k/7*.66,y-2);c.lineTo(x-w*k/7,y);}c.fill();}
    const tx=new T.CanvasTexture(pine); tx.wrapS=T.RepeatWrapping;
    for(const [z,h,a,o] of [[-26,6.5,.45,.3],[-17,5.2,.75,0]]){
      const m=new T.Mesh(new T.PlaneGeometry(60,h).translate(0,h/2-.35,z),mat(`varying vec2 vU;void main(){vU=uv;gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);}`,
       `uniform sampler2D uT;varying vec2 vU;void main(){float a=texture2D(uT,vec2(vU.x*2.4+${o.toFixed(2)},vU.y)).a;vec3 c=mix(vec3(.40,.53,.68),vec3(.05,.085,.2),uNight);
        gl_FragColor=vec4(c,a*${a.toFixed(2)}*smoothstep(.02,.6,vU.y));}`,{uniforms:{uT:{value:tx}},p:{transparent:true,depthWrite:false}}));
      m.renderOrder=-5; scene.add(m);
    }
  }

  /* Loose snow: chunks, powder, meltwater, quiet snowfall */
  const NK=touch?320:620, chunks=new T.InstancedMesh(lump(1),mat(SNOWV+`void main(){vec4 w=instanceMatrix*vec4(position,1.);vN=normalize(mat3(instanceMatrix)*normal);vW=position*.2;vA=1.;vG=vec3(1.,.55,.25)*uLit*.16*exp(-dot(w.xz,w.xz)*.1);gl_Position=projectionMatrix*viewMatrix*w;}`,SNOWF),NK);
  chunks.frustumCulled=false; scene.add(chunks);
  const K=Array.from({length:NK},()=>({on:0,p:new T.Vector3(),v:new T.Vector3(),s:0,r:0,rv:0})); let ki=0;
  const NP=touch?2600:6000, pP=new Float32Array(NP*3), pV=new Float32Array(NP*3), pS=new Float32Array(NP*3); let pi=0; // size, alpha, kind(0 powder,1 water,2 falling flake)
  const NF=touch?360:800;
  for(let i=0;i<NP;i++){pP[i*3+1]=-50; if(i<NF){pP.set([rr(-7,7),rr(0,9),rr(-5,8)],i*3);pS.set([rr(.014,.036),rr(.6,1),2],i*3);}}
  const pg=new T.BufferGeometry(); const aPP=new T.BufferAttribute(pP,3),aPS=new T.BufferAttribute(pS,3); aPP.setUsage(T.DynamicDrawUsage);aPS.setUsage(T.DynamicDrawUsage);
  pg.setAttribute('position',aPP);pg.setAttribute('aS',aPS);
  const pts=new T.Points(pg,mat(`attribute vec3 aS;varying float vA,vK,vS,vP;varying vec2 vR;varying vec3 vG;void main(){float id=float(gl_VertexID);vS=mod(id,97.);float an=id*2.4+uTime*(mod(id,7.)-3.)*.5;vR=vec2(cos(an),sin(an));vec4 v=viewMatrix*vec4(position,1.);gl_Position=projectionMatrix*v;gl_PointSize=min(90.,aS.x*uPx/-v.z);vP=gl_PointSize;vA=aS.y*(aS.y>0.?1.:0.);vK=aS.z;
    vG=vec3(1.,.68,.40)*uLit*(.30*exp(-dot(position.xz,position.xz)*.10)+.28*exp(-pow((position.z+1.6)*.7,2.)))*smoothstep(7.5,1.5,position.y);}`,
   HANDFUL+`varying float vA,vK,vS,vP;varying vec2 vR;varying vec3 vG;void main(){vec2 q=gl_PointCoord-.5;float r=length(q)*2.;if(r>1.)discard;
    if(vK>.5&&vK<1.5){float a=smoothstep(1.,.7,length(q*vec2(2.6,2.)));gl_FragColor=vec4(mix(vec3(.75,.88,1.),vec3(1.,.86,.65),.4)+smoothstep(.3,0.,length(q+vec2(.08,.12)))*.5,a*.75*vA);return;}
    vec3 c=mix(vec3(.985,.99,1.),vec3(.58,.655,.80),uNight)+vG;float a=pow(1.-r,1.3);if(vK<.5&&vP<89.&&vA>.3)a=handful(q,vR,vS,vP);gl_FragColor=vec4(c,vA*a);}`,{p:{transparent:true,depthWrite:false}}));
  pts.frustumCulled=false; pts.renderOrder=6; scene.add(pts);
  function puff(x,y,z,vx,vy,vz,size,a,kind=0){ const i=NF+pi; pi=(pi+1)%(NP-NF); pP.set([x,y,z],i*3);pV.set([vx,vy,vz],i*3);pS.set([size,a,kind],i*3); }

  /* Camera rays against the drift */
  const ray=new T.Raycaster(), tmpN=new T.Vector2();
  function hitSnow(px,py,out){                  // where the pointer touches the snow; stops at the plate
    ray.setFromCamera(tmpN.set(px/W*2-1,1-py/H*2),cam);const o=ray.ray.origin,d=ray.ray.direction; if(d.z>=0)return false;
    for(let z=8;z>-3;z-=.05){const t=(z-o.z)/d.z,x=o.x+d.x*t,y=o.y+d.y*t; if(y<groundAt(x,z)){out.set(x,y,z);return true;}
      if(z<=plate.z+.12&&z>plate.z-.1&&Math.abs(x-plate.x)<plate.w/2&&Math.abs(y-plate.y)<plate.h/2){out.set(x,groundAt(x,z+.3),plate.z+.36);return pileAt(x,plate.z+.36)>.01;}}
    return false;}
  function buried(){                            // share of the plate hidden behind snow, as the viewer sees it
    let c=0,n=0;const o=cam.position;for(let a=-.45;a<=.46;a+=.1)for(let b=-.3;b<=.45;b+=.25){const x=plate.x+a*plate.w,y=plate.y+b*plate.h;n++;
      for(let k=0;k<30;k++){const z=plate.z+.13+k*.12,f=(z-plate.z)/(o.z-plate.z);if(groundAt(mix(x,o.x,f),z)>mix(y,o.y,f)){c++;break;}}} return c/n;}

  /* ───────── Input ───────── */
  const grav=new T.Vector2(0,-1), gravT=new T.Vector2(0,-1), kick=new T.Vector3();
  const ptr={x:-999,y:-999,down:false,vx:0,vy:0,t:0,still:0,id:null,moved:0}; let heat=0;
  let lastShake=-9, shaken=0;
  const shakeBy=(x,y,z)=>{kick.x+=x;kick.y+=y;kick.z+=z;};
  const onDown=e=>{ if(e.target.closest('button,header a'))return; ptr.down=true;ptr.id=e.pointerId;ptr.x=e.clientX;ptr.y=e.clientY;ptr.vx=ptr.vy=0;ptr.still=0;ptr.moved=0;ptr.t=now();ptr.tree=e.target===canvas&&spos.some((v,i)=>!(i&1)&&Math.hypot(v-e.clientX,spos[i+1]-e.clientY)<60);canvas.classList.add('held'); if(e.target===canvas)try{canvas.setPointerCapture(e.pointerId)}catch{} };
  const onMove=e=>{ if(ptr.down&&e.pointerId!==ptr.id)return;
    const n=now(),dt=Math.max(8,n-ptr.t)/1000; ptr.t=n; const dx=e.clientX-ptr.x,dy=e.clientY-ptr.y; ptr.x=e.clientX;ptr.y=e.clientY;
    if(Math.abs(dx)>400)return; const px=ptr.vx,py=ptr.vy; ptr.vx=mix(ptr.vx,dx/dt,.5);ptr.vy=mix(ptr.vy,dy/dt,.5); ptr.moved+=Math.hypot(dx,dy);
    if(ptr.down){ const ax=ptr.vx-px,ay=ptr.vy-py; if(ptr.tree){shakeBy(ax*.012,-ay*.008,0);jolt(-ax*.25,-ay*.2);} else if(Math.max(Math.hypot(ptr.vx,ptr.vy),Math.hypot(px,py))>700){shakeBy(-ax*.008,ay*.006,0);jolt(-ax*throwOn(ax,px),-ay);} } // slow moves only melt
    brushBranches(dx,dy,ptr.down?1:.45);
  };
  const up=()=>{ptr.down=false;canvas.classList.remove('held');};
  listen('pointerdown',e=>{takeOver(e);onDown(e);}); listen('pointermove',e=>{if(!demo.on)onMove(e);});
  for(const ev of ['pointerup','pointercancel','blur'])listen(ev,e=>{if(!demo.on)up(e);});
  listen('contextmenu',e=>e.preventDefault());
  const spos=Float32Array.from({length:NB*2},()=>-9999);
  function brushBranches(dx,dy,k){ const sp=Math.min(60,Math.hypot(dx,dy)); if(sp<3)return;
    for(let i=0;i<NB;i++){const d=Math.hypot(spos[i*2]-ptr.x,spos[i*2+1]-ptr.y); if(d<46){const b=B[i],f=(1-d/46)*k; if(Math.sin(b.a)<-.25)continue; b.wv+=dx*.05*f*(Math.sin(b.a)>0?-1:1);b.qv+=-dy*.05*f-sp*.015*f;}}
  }
  /* Phone sensors. Some phones report the opposite sign and ask for permission after a tap. */
  const flipped=/iP(hone|ad|od)/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
  let motion=false;
  let gLP=null;
  function onMotion(e){ const g=e.accelerationIncludingGravity; let a=e.acceleration; if(!g||g.x==null)return;
    if(!motion){motion=true;setCopy(stage,true);} const s=flipped?1:-1,t=(screen.orientation?.angle??window.orientation??0)*Math.PI/180,c=Math.cos(t),n=Math.sin(t);
    // many phones report only acceleration with gravity in it: track gravity slowly and treat the rest as the shake
    if(!gLP)gLP={x:g.x,y:g.y,z:g.z}; else for(const k of 'xyz')gLP[k]+=(g[k]-gLP[k])*.06;
    const raw=!a||a.x==null; if(raw)a={x:g.x-gLP.x,y:g.y-gLP.y,z:g.z-gLP.z};
    const X=s*(gLP.x*c-gLP.y*n)/9.81,Y=s*(gLP.x*n+gLP.y*c)/9.81,l=Math.hypot(X,Y); if(l>.3)gravT.set(X/Math.max(l,.8),Y/Math.max(l,.8));
    const ax=a.x*c-a.y*n,ay=a.x*n+a.y*c,m=Math.hypot(ax,ay,a.z);
    if(m>1.6){takeOver(e);const k=Math.min(1.6,.8+3/m);shakeBy(-s*ax*.6*k,-s*ay*.45*k,-s*a.z*.38*k);const kb=.3*ss(3.5,11,m);box.ix=clamp(box.ix-s*ax*kb,-4,4);box.iy=clamp(box.iy-s*ay*kb*.8,-3,3);} // the tree gets a little help with gentle shakes; the drift only answers a real one
  }
  let denied=false, asking=false; const needTap=()=>touch&&!motion&&!denied&&!asking&&typeof window.DeviceMotionEvent?.requestPermission==='function';
  const askMotion=()=>{ const no=()=>{denied=true;asking=false;setCopy(stage,true);}; asking=true; try{DeviceMotionEvent.requestPermission().then(r=>r==='granted'?listen('devicemotion',onMotion):no()).catch(no);}catch{no();} };
  listen('devicemotion',onMotion); // some browsers report at once, others only after the tap
  if(touch)for(const ev of ['touchend','click'])listen(ev,e=>{if(needTap()&&!e.target.closest?.('#act'))askMotion();}); // where the sensor needs permission, the first tap anywhere asks for it
  /* No sensor? Left and right arrow keys tilt the world */
  const keys={}; const tiltKeys=()=>{const a=((keys.ArrowRight?1:0)-(keys.ArrowLeft?1:0))*.5;gravT.set(Math.sin(a),-Math.cos(a));};
  listen('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){takeOver(e);keys[e.key]=1;tiltKeys();e.preventDefault();}});
  listen('keyup',e=>{if(keys[e.key]){keys[e.key]=0;tiltKeys();}});
  /* Shaking the browser window shakes everything inside it. Read once per frame; the snow gets the change in speed. */
  const box={ix:0,iy:0};                        // impulse on loose snow, world units per second
  let wx=window.screenX,wy=window.screenY,wvx=0,wvy=0;
  const soft=(v,m)=>m*Math.tanh(v/m);               // gentle moves count in full, wild ones level off
  const jolt=(dvx,dvy)=>{const k=1/ppu(0)*S.slosh;box.ix=soft(box.ix-dvx*k,7);box.iy=soft(box.iy+dvy*k*.6,4.5);};
  const throwOn=(dv,v)=>dv*v<0?S.carry:.75;     // stopping flings the snow onward more than starting drags it back, so one push carries it to the edge
  let wsx=wx,wsy=wy;
  function windowShake(dt){const x=window.screenX,y=window.screenY, jump=Math.abs(x-wx)>16000*dt||Math.abs(y-wy)>16000*dt; wx=x;wy=y; if(jump){wsx=x;wsy=y;wvx=wvy=0;return;}
    const sm=1-Math.exp(-dt/.025), ox=wsx,oy=wsy; wsx+=(x-wsx)*sm;wsy+=(y-wsy)*sm; const vx_=mix(wvx,(wsx-ox)/dt,sm),vy_=mix(wvy,(wsy-oy)/dt,sm);
    const ax=vx_-wvx,ay=vy_-wvy,k=throwOn(ax,wvx);wvx=vx_;wvy=vy_; if(Math.abs(ax)+Math.abs(ay)<400*dt)return; jolt(ax*k,ay);shakeBy(-ax*.0065,ay*.005,0); if(Math.abs(ax)>60){winMoved=true;takeOver();}}
  let winMoved=false;

  /* ───────── Copy ───────── */
  let stage=0, auto=0, regrow=0;
  const first=COPY.stages[0];
  const TXT=[
    [first.title,()=>first.keep||(motion?first.lines.phone:needTap()?first.lines.tap:touch?first.lines.touch:first.lines.desktop),()=>needTap()?first.actions.sensor:first.actions.shake],
    ...COPY.stages.slice(1).map(s=>[s.title,()=>s.line,()=>s.action]),
  ];
  /* The words swap at the bottom of a fade: .45 s out, new words after .43 s, .45 s in, on the curve of CSS "ease".
     The fade runs on the scene clock, not on a CSS transition, so a recorded frame never depends on real time. */
  const FADE=.45, SWAP=.43;
  let fade=null, copyA=1;
  const put=()=>{const t=TXT[stage];$('h').textContent=t[0];$('p').textContent=t[1]();$('act').textContent=t[2]();};
  function setCopy(s,quiet){ stage=s; if(quiet||calm){fade=null;copyA=1;return put();} fade={t0:time,from:copyA,low:0,put:false}; }
  function tickCopy(){ if(!fade)return; const e=time-fade.t0;
    if(e<SWAP)copyA=fade.from*(1-cssEase(e/FADE));
    else{ if(!fade.put){put();fade.put=true;fade.low=fade.from*(1-cssEase(SWAP/FADE));} copyA=mix(fade.low,1,cssEase((e-SWAP)/FADE)); if(e>=SWAP+FADE){copyA=1;fade=null;} } }
  const press=()=>{ if(stage===0)auto=1.5; else{regrow=1;setCopy(0);} };   // the button: shake the tree, or let it snow again
  $('act').onclick=()=>{ if(needTap()){askMotion();if(stage===0)return;} press(); };
  /* A note slides in above the home button (.3 s), stays 2.6 s and leaves */
  let note=null;
  const say=t=>{$('note').textContent=t;note={t0:time};};
  function drawNote(){ let a=0; if(note){const e=time-note.t0; a=calm?1:e<2.6?cssEase(e/.3):1-cssEase((e-2.6)/.3); if(e>2.9){note=null;a=0;}}
    const st=$('note').style; st.opacity=a; st.transform=`translate(-50%,${12*(1-a)}px)`; }
  document.querySelectorAll('[data-home]').forEach(a=>a.addEventListener('click',e=>{
    if(a.id==='home'&&e.detail&&(buried()>.5||ptr.moved>14||heat>.35)){ e.preventDefault(); if(buried()>.5)say(COPY.buriedNote); return; }   // a press that melted or dragged is not a click
    if(HOME_URL.startsWith('#')){ e.preventDefault(); say(COPY.homeNote); }     // a stand-in until HOME_URL in content.js is a real address
  },{signal:life.signal}));

  $('home').onpointerenter=()=>plate.hover=1; $('home').onpointerleave=()=>plate.hover=0;

  /* ───────── Sound, off until asked ───────── */
  const audio=createSound({log:rec});
  const setSound=on=>{audio.set(on);$('sound').textContent=on?COPY.soundOn:COPY.soundOff;$('sound').setAttribute('aria-pressed',on);};
  $('sound').onclick=()=>setSound(!audio.on);
  const thump=v=>audio.thump(time,v), bell=v=>audio.bell(time,v);
  setSound(soundOn);

  /* ───────── Demo ───────── */
  const demo=createDemo({
    size:()=>[W,H], stage:()=>stage, cursor:$('cursor'), button:$('act'), press,
    box:id=>{const r=$(id).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2,r.width,r.height];},
    move:(x,y)=>{onMove({clientX:x,clientY:y,pointerId:-1});const r=$('home').getBoundingClientRect();plate.hover=x>r.left&&x<r.right&&y>r.top&&y<r.bottom?1:0;},
    down:(x,y)=>onDown({clientX:x,clientY:y,pointerId:-1,target:$('home')}), up, hover:on=>plate.hover=on?1:0,
  },DEMO.autoplay&&!calm);
  const takeOver=e=>{ if(demo.on&&e?.isTrusted!==false)demo.stop(); };       // the first real press, key, shake or window move ends the demo

  /* ───────── Simulation ───────── */
  let finish=0, energy=0, shedding=0, time=0, queue=[], totalVol=C.reduce((s,c)=>s+c.vol,0);
  const snowVol=()=>totalVol+D.reduce((s,d)=>s+d.vol,0);
  const proj=new T.Matrix4();
  const toScreen=(v)=>{tmpV2.copy(v).applyMatrix4(proj);return [(tmpV2.x*.5+.5)*W,(.5-tmpV2.y*.5)*H];};
  function release(c,p,vx,vy,vz){ // a clump lets go
    c.amt=0; const big=c.s>.1;
    if(Math.random()<.04){const k=K[ki=(ki+1)%NK];k.on=1;k.p.copy(p);k.v.set(vx+rr(-.4,.4)+p.x*.35,vy*.3,vz+rr(-.4,.4)+p.z*.35);k.s=c.s*rr(.28,.5);k.r=R()*6;k.rv=rr(-5,5);}
    let n=c.vol/snowVol()*SN; n=Math.floor(n)+(Math.random()<n%1?1:0);        // its share of all the snow there is
    const k=(camD-Z0)/(camD-p.z), eye=cam.position.y, X=p.x*k, Y=eye+(p.y-eye)*k, sgn=Math.sign(X)||1;
    for(let i=0;i<n;i++)SIM.spawn(X+rr(-.15,.15),Y+rr(-.08,.12),vx*.5+sgn*rr(0,2.6)+rr(-1.3,1.3),vy*.3+rr(-.3,1.2));
    if(Math.random()<.35)puff(p.x,p.y,p.z,vx*.4+rr(-.5,.5),rr(0,.4),vz*.4+rr(0,.5),rr(.4,.8),rr(.09,.17));
    shaken=1;shedding=1.6; thump(c.s*4);
  }
  function melt(c,p,dt,k){ c.amt=Math.max(0,c.amt-dt*k); if(Math.random()<dt*9)puff(p.x,p.y-.05,p.z+.05,0,-.4,0,rr(.035,.06),1,1); return c.amt<=0; }

  function step(dt){
    demo.update(dt);
    time+=dt; U.uTime.value=time; grav.lerp(gravT,1-Math.exp(-dt*9));
    if(auto>0){auto-=dt;shakeBy(Math.sin(time*15)*(calm?1:2.6)*Math.min(1,auto*2),Math.sin(time*23)*.9,Math.cos(time*13)*.9);const e=Math.min(1,auto*2)*(calm?.3:1);box.ix+=Math.cos(time*8.5)*8.5*S.auto*dt*e;box.iy+=Math.max(0,Math.sin(time*17))*S.auto*9*dt*e;}
    const kx=clamp(kick.x,-14,14),ky=clamp(kick.y,-10,10),kz=clamp(kick.z,-10,10); kick.multiplyScalar(0);
    const force=Math.hypot(kx,ky,kz); if(force>.8)lastShake=time; energy+=(force*.55-energy)*(1-Math.exp(-dt*(force*.55>energy?30:5))); if(regrow>0)finish=0;
    // held tree leans after the hand
    // trunk
    const ax=-62*sway.x-2.6*sway.vx, az=-62*sway.z-2.6*sway.vz;
    sway.vx+=ax*dt+grav.x*22*dt+kx*.16;sway.vz+=az*dt+kz*.16; sway.vx=clamp(sway.vx,-5,5);sway.vz=clamp(sway.vz,-4,4); sway.x+=sway.vx*dt;sway.z+=sway.vz*dt; U.uSway.value.set(sway.x,sway.z);
    for(let i=queue.length;i--;)if(queue[i][0]<time){const [,b,f]=queue[i];B[b].qv-=f;queue.splice(i,1);}
    // branches
    const heatOn=heat>.05, wind=calm?0:Math.sin(time*.7)*.05;
    for(let i=0;i<NB;i++){const b=B[i],ca=Math.cos(b.a),sa=Math.sin(b.a),h=.62+.38*b.t;
      const Kq=95/(.5+b.L*.5), rest=-b.load*.2*(.4+b.L*.45)+(1-b.load)*.035;
      const ao=(kx*ca+kz*sa),at=(-kx*sa+kz*ca);
      b.qv+=(Kq*(rest-b.q)-3.6*b.qv)*dt+(ao*.2-ky*.3)*h*.8+ (ax*ca+az*sa)*-.012*dt*60*h;
      b.wv+=(Kq*.9*(wind*Math.sin(b.y*3+b.a)*.4-grav.x*sa*-.12-b.w)-3.4*b.wv)*dt-at*.26*h;
      b.qv=clamp(b.qv,-7,7);b.wv=clamp(b.wv,-7,7); b.q+=b.qv*dt;b.w+=b.wv*dt; b.q=clamp(b.q,-.75,.6);b.w=clamp(b.w,-.6,.6); b.now=0;
      bpoint(b,b.L*.75,0,0,tmpV);const s=toScreen(tmpV);spos[i*2]=s[0];spos[i*2+1]=s[1];
    }
    // clumps on branches
    const mr=S.meltRadius;
    for(let i=0;i<NC;i++){const c=C[i],b=B[c.b];
      if(regrow>0){c.amt=Math.min(1,c.amt+dt*(c.rise+.35)*.8);c.adh=c.adh0;}
      else if(c.amt>0){const u=c.x/b.L, e=(Math.abs(b.qv)*.75+Math.abs(b.wv)*.55)*(.35+.65*u)+Math.max(0,Math.abs(grav.x)-.26)*4;
        if(!c.stub&&e>.45)c.adh-=e*dt*.6/S.stick; if(finish&&!c.stub)c.adh-=dt*(1.2+c.rise*3);
        if(!c.stub&&e>c.adh&&Math.random()<dt*9){bpoint(b,c.x,c.y,c.z,tmpV);release(c,tmpV,-Math.sin(b.a)*b.wv*u*b.L*.5,b.qv*u*b.L*.5,Math.cos(b.a)*b.wv*u*b.L*.5);
          if(b.below.length&&Math.random()<.4)queue.push([time+rr(.12,.35),b.below[Math.random()*b.below.length|0],rr(.8,2.6)*c.s*6]);}
        else if(heatOn&&Math.abs(spos[c.b*2]-ptr.x)<mr*2.4&&Math.abs(spos[c.b*2+1]-ptr.y)<mr*2.4&&Math.sin(b.a)>-.45){bpoint(b,c.x,c.y,c.z,tmpV);const s=toScreen(tmpV),d=Math.hypot(s[0]-ptr.x,s[1]-ptr.y);
          if(d<mr)melt(c,tmpV,dt,heat*S.meltSpeed*(1-d/mr*.75)*1.3);}
      }
      b.now+=c.amt*c.vol; cA[i*4+1]=c.amt;
    }
    aAttr.needsUpdate=true;
    for(let i=0;i<NB;i++){const b=B[i];b.load=b.now/b.full;stateArr.set([b.q,b.w,b.load,0],(NB+i)*4);}
    // bulbs wake up once their snow is gone
    let lit=0; const left0=C.reduce((a,c)=>a+c.amt*c.vol,0)/totalVol; if(left0<.16&&regrow<=0&&stage===0)finish=Math.max(finish,time<0?0:1);
    for(let i=0;i<NL;i++){const l=L[i];let c=0;for(const q of l.near)c+=q.amt;c=l.near.length?c/l.near.length:0;
      const want=c<.45?1:0; if(want&&!l.target){l.target=1;l.delay=time+rr(.15,.9);} if(!want&&l.target&&c>.6)l.target=0;
      const was=l.on, go=l.target&&time>l.delay; l.on+=((go?1:0)-l.on)*(1-Math.exp(-dt*(go?7:5))); if(go&&was<.1&&l.on>=.1)bell(.6);
      let v=l.on; if(go&&time-l.delay<.35)v*=.55+.45*Math.sign(Math.sin(time*55+i)); lA[i*4+2]=v; lit+=l.on;
      stateArr.set([l.c.r*v,l.c.g*v,l.c.b*v,l.x],(NB*(2+l.k)+l.b)*4);}
    bulbAttr.needsUpdate=true; stateTex.needsUpdate=true; lit/=NL;
    // ornaments
    let dOn=0, i0=0;
    for(const d of D){
      if(d.star){const k=(d.by/6.2)**2;d.pivot.position.set(sway.x*k,d.by,sway.z*k);d.pivot.rotation.z=-sway.x*.5;}
      else{d.tv+=(-260*d.th-9*d.tv)*dt-kx*.012;d.th=clamp(d.th+d.tv*dt,-.03,.03);d.pivot.rotation.z=d.th;}
      d.pivot.updateMatrixWorld(); let left=0;
      const e=Math.max(0,Math.abs(grav.x)-.26)*3+(d.star?Math.abs(sway.vx)*2.4+energy*.5:energy);
      for(const c of d.caps){
        if(regrow>0){c.adh=c.adh0;if(c.amt<1){c.amt=Math.min(1,c.amt+dt*(c.rise+.3)*.8);d.dirty=true;}}
        else if(c.amt>0){
          if(!c.stub&&e>.5)c.adh-=e*dt*.5; if(finish&&!c.stub)c.adh-=dt*(1+c.rise*3);
          if(!c.stub&&e>c.adh&&Math.random()<dt*9){tmpV.set(c.px,c.py,c.pz).applyMatrix4(d.body.matrixWorld);release(c,tmpV,rr(-.4,.4),0,.5);d.dirty=true;}
          else if(heatOn){tmpV.set(c.px,c.py,c.pz).applyMatrix4(d.body.matrixWorld);const s=toScreen(tmpV),q=Math.hypot(s[0]-ptr.x,s[1]-ptr.y);if(q<mr){melt(c,tmpV,dt,heat*S.meltSpeed*1.3*(1-q/mr*.7));d.dirty=true;}}}
        left+=c.amt*c.vol;}
      const want=d.star?lit>.55:left/d.vol<.42; if(want&&!d.target){d.target=1;d.delay=time+.35;bell(1);} if(!want&&(d.star?lit<.3:left/d.vol>.6))d.target=0;
      const go=d.target&&time>d.delay; d.on+=((go?1:0)-d.on)*(1-Math.exp(-dt*(go?5:4))); let v=d.on; if(go&&time-d.delay<.6)v*=.5+.5*Math.sign(Math.sin(time*41+i0++)); d.u.uOn.value=v; if(d.n){for(let i=0;i<d.n;i++){const t0=time-d.delay-i*.075; let q=0; // bulbs come on one after another
        if(d.target&&t0>0)q=t0<.28?(Math.sin(t0*70+i*3)>-.2?.75:.15):1-.05*Math.sin(time*2.3+i*1.7); d.bv[i].z+=(q-d.bv[i].z)*(1-Math.exp(-dt*(q?26:7))); d.onA.array[i]=d.bv[i].z;}
        d.onA.needsUpdate=true; d.u.uOn.value=d.on;} d.u.uFr.value=left/d.vol; dOn+=d.on;
      if(d.dirty)drawCaps(d);
    }
    const all=clamp(lit*.7+dOn/D.length*.3); U.uLit.value=mix(U.uLit.value,all,1-Math.exp(-dt*3));
    const nt=ss(.16,.62,all); U.uNight.value+=(nt-U.uNight.value)*(1-Math.exp(-dt*1.1));
    if(regrow>0){regrow-=dt/3.2; SIM.clear(regrow<=0?1:dt*2.2); simDirty=true; for(let i=0;i<gw.length;i++)gw[i]*=1-dt*3; if(regrow<=0){shaken=0;restSnow();} if(Math.random()<.9)for(let i=0;i<14;i++)puff(rr(-2.4,2.4),rr(5.5,8.5),rr(-1.5,2.6),rr(-.2,.2),-1.6,0,rr(.04,.1),.9);}
    // falling chunks; some stay on the drift as clods
    for(let i=0;i<NK;i++){const k=K[i]; if(!k.on){tmpM.makeScale(0,0,0);chunks.setMatrixAt(i,tmpM);continue;}
      if(k.on===1){
        k.v.x+=grav.x*7.5*dt;k.v.y+=grav.y*7.5*dt;k.v.multiplyScalar(1-.6*dt);k.p.addScaledVector(k.v,dt);k.r+=k.rv*dt;
        if(Math.random()<dt*14)puff(k.p.x,k.p.y,k.p.z,rr(-.15,.15),k.v.y*.3,rr(-.15,.15),rr(.04,.1),.7);
        const gy=groundAt(k.p.x,k.p.z); if(Math.abs(k.p.x)>7)k.on=0; else if(k.p.y<gy+k.s*.2){
          for(let j=0;j<5;j++)puff(k.p.x,gy+.05,k.p.z,rr(-1.1,1.1),rr(.3,1.3),rr(-.7,1.),j?rr(.025,.06):rr(.25,.5),j?.9:.12);
          k.on=0;k.s*=rr(.45,.8);k.p.y=gy+k.s*.12;thump(k.s*4);}
      } else { const gy=groundAt(k.p.x,k.p.z); if(gy>k.p.y+k.s*.45){k.on=0;} else if(k.p.y>gy+k.s*.2)k.p.y=Math.max(gy+k.s*.12,k.p.y-dt*1.5); if(regrow>0)k.s*=1-dt*1.5; }
      tmpM.makeRotationZ(k.on===2?k.r*.15:k.r);const s=k.s;tmpM.scale(tmpV.set(s*1.1,s*1.15,s));tmpM.setPosition(k.p);chunks.setMatrixAt(i,tmpM);}
    chunks.instanceMatrix.needsUpdate=true;
    // powder in the air: it lags behind the window, hits the sides and the top, and settles back into the drift
    const tw=W/2, tn=Math.tan(Math.PI/12)*2/H, yMax=yTopAt;
    for(let i=0;i<NP;i++){const j=i*3;
      if(i<NF){if(calm)continue;pV[j]+=box.ix*.5;pV[j+1]+=box.iy*.4;const f=1-1.4*dt;pV[j]*=f;pV[j+1]*=f;
        pP[j]+=(Math.sin(time*.6+i)*.16+grav.x*.9+pV[j])*dt;pP[j+1]+=(grav.y*(.35+pS[j]*10)+pV[j+1])*dt;if(pP[j+1]<-.1){pP[j+1]=9;pP[j]=rr(-7,7);}if(pP[j+1]>9.2)pP[j+1]=0;if(pP[j]>7.4)pP[j]=-7.2;if(pP[j]<-7.4)pP[j]=7.2;continue;}
      if(pS[j+1]<=0)continue; const w=pS[j+2]===1, big=pS[j]>.24, dr=w?.1:big?2:.6+.7*((i*.7548777)%1), gg=w?9:big?.8:4.2;
      if(!w){const c=.5+.6*((i*.6180339)%1);pV[j]+=box.ix*c+Math.sin(time*3.1+i*2.4+pP[j+1]*2)*dt*2.6;pV[j+1]+=box.iy*c*.8+Math.cos(time*2.7+i*1.7+pP[j]*2)*dt*1.8;}
      pV[j]+=grav.x*gg*dt;pV[j+1]+=grav.y*gg*dt; const f=Math.max(0,1-dr*dt);pV[j]*=f;pV[j+1]*=f;pV[j+2]*=f;
      pP[j]+=pV[j]*dt;pP[j+1]+=pV[j+1]*dt;pP[j+2]+=pV[j+2]*dt;
      if(!w){const hw=tw*tn*(camD-pP[j+2])-.02-.5*((i*.5698403)%1)**3; if(pP[j]>hw||pP[j]<-hw){const sg=pP[j]>0?1:-1,u=Math.abs(pV[j]);pP[j]=sg*hw;pV[j]=-sg*u*rr(.08,.4);pV[j+1]+=u*rr(.02,.5);} const ym=yMax(pP[j+2]); if(pP[j+1]>ym&&pV[j+1]>0){pP[j+1]=ym;pV[j+1]*=-.3;pV[j]*=.8;}}
      if(big){pS[j]+=dt*.35;pS[j+1]-=dt*.12;}else if(!w)pS[j+1]-=dt*.22;
      if(pV[j+1]<0&&pP[j+1]<3.2&&pP[j+1]<groundAt(pP[j],pP[j+2])+.03)pS[j+1]=0;}
    aPP.needsUpdate=aPS.needsUpdate=true;
    // the snow body: gravity follows the phone, jolts come from the moving window
    const fr60=Math.max(.5,dt*60), jolt=Math.abs(box.ix)/fr60, up=box.iy/fr60, tiltX=grav.x*ss(.15,.3,Math.abs(grav.x)), gn=Math.hypot(tiltX,grav.y)||1; if(jolt>.25||up>.5)lastKick=time;
    if(jolt>.06||up>.3||force>.8||tiltX)lastJolt=time; shedding-=dt;
    if(SIM.step(dt,tiltX/gn,grav.y/gn,box.ix,box.iy,.8*ss(.25,.5,Math.abs(grav.x))))simDirty=true;   // the steeper the tilt, the more freely it runs downhill
    for(let i=0;i<gw.length;i++)if(gw[i]>0)gw[i]=gw[i]<.004?0:gw[i]*(1-dt*(SIM.asleep?.2:3));
    box.ix=box.iy=0;
    // heat under a resting finger
    const sp=Math.hypot(ptr.vx,ptr.vy); if(now()-ptr.t>60){ptr.vx*=.8;ptr.vy*=.8;}
    heat+=((ptr.down&&sp<420?1:0)-heat)*(1-Math.exp(-dt*(ptr.down?3.2:7)));
    U.uHeat.value.set(ptr.x*dpr3,(H-ptr.y)*dpr3,heat,S.meltRadius*dpr3);
    if(heat>.08&&ptr.down&&hitSnow(ptr.x,ptr.y,tmpV)){
      const k=(camD-Z0)/(camD-tmpV.z), rad=S.meltRadius*.8/ppu(Z0); meltAcc+=dt*heat*S.meltSpeed*.95/(3.46*SIM.r*SIM.r);   // an area of snow per second
      const took=SIM.melt(tmpV.x*k,rad,meltAcc|0); meltAcc-=meltAcc|0; if(took)simDirty=true;
      dab(tmpV.x,tmpV.z,0,S.meltRadius*.8/ppu(tmpV.z),dt*heat*2);
      if(Math.random()<dt*12)puff(tmpV.x+rr(-.25,.25),tmpV.y+.04,tmpV.z+.05,rr(-.1,.1),rr(.25,.6),.1,rr(.18,.4),.12);
    }
    if(simDirty){syncGround();SIM.pack(simArr);simTex.needsUpdate=true;simDirty=false;}
    // story
    if(regrow<=0){ if(stage===0&&left0<.06&&time-lastShake>.5)setCopy(1); if(stage===1&&buried()<.34&&time-lastKick>1.5&&(SIM.asleep||SIM.airborne()<SIM.count*.03))setCopy(2); }
    if(stage)maxB=Math.max(maxB,buried()); else maxB=0;
    uHov.value+=((plate.hover?1:0)-uHov.value)*(1-Math.exp(-dt*12));
    tickCopy();
  }
  let maxB=0,dpr3=1,quality=1,camD=15,viewTop=8,meltAcc=0;
  const ppu=z=>H/(2*Math.tan(Math.PI/12)*(camD-z)); // screen px per world unit at depth z
  const yTopAt=z=>cam.position.y+(viewTop-cam.position.y)*(camD-z)/camD; // world height of the top edge of the window at depth z

  function pixels(){dpr3=Math.min(devicePixelRatio||1,touch?1.75:2)*quality;gl.setPixelRatio(dpr3);gl.setSize(W,H,false);U.uRes.value.set(W*dpr3,H*dpr3);U.uPx.value=H*dpr3/(2*Math.tan(Math.PI/12));}
  function copyBottom(){                        // tallest of the three texts, so the scene never shifts when the copy changes
    const a=[$('h'),$('p'),$('act')],was=a.map(e=>e.textContent); let y=0;
    for(const t of TXT){a[0].textContent=t[0];a[1].textContent=t[1]();a[2].textContent=t[2]();for(const e of W>=600?a:a.slice(0,2))y=Math.max(y,e.getBoundingClientRect().bottom);}
    a.forEach((e,i)=>e.textContent=was[i]); return y; }
  function fit(){
    W=innerWidth;H=innerHeight;wide=W/H>=1.45; pixels();
    const t=Math.tan(Math.PI/12), eye=2.1; let vis, cy;              // visible height at the tree, and what sits at mid-screen
    const row=copyBottom();
    if(wide){vis=8.35;cy=3.1;} else {const head=clamp((row+14)/H,.2,.46);vis=Math.max(6.98/(1-head-.12),5.0/(W/H));cy=vis*.5-vis*.12;}
    const d=camD=vis/2/t; cam.aspect=W/H;cam.position.set(0,eye,d);cam.rotation.set(0,0,0); // level camera, shifted lens: verticals stay straight
    cam.setViewOffset(W,H,0,-(cy-eye)/vis*H,W,H); U.uHor.value=.5-(cy-eye)/vis;
    cam.updateProjectionMatrix();cam.updateMatrixWorld(); proj.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse);
    viewTop=cy+vis/2; SIM.init(W/ppu(Z0),yTopAt(Z0),SN); uC.value.set(camD,Z0,eye,SIM.r);
    for(let q=0;q<gh.length;q++){const x=GX+(q%GN)*cell,z=GZ+(q/GN|0)*cell;colMap[q]=SIM.column(x*(camD-Z0)/(camD-z));prof[q]=ss(-3.7,-2.4,z)*ss(6.5,4.6,z);}
    simDirty=true; layoutDigits({h:vis,cy},row+(W>=600?Math.max(40,H*.055):26));
    // plate: constant size on screen, planted in front of the branches
    const px=ppu(plate.z), bw=Math.min(224,W-64,H*.4), bh=bw*62/224; plate.w=bw/px;plate.h=bh/px;plate.y=baseH(0,plate.z)+plate.h/2-.02; makePlate();
    groundMat.uniforms.uPl.value.set(plate.x,plate.z,plate.w,plate.h);
    const a=toScreen(tmpV.set(-plate.w/2,plate.y+plate.h/2,plate.z+.1)), b=toScreen(tmpV.set(plate.w/2,plate.y-plate.h/2,plate.z+.1)), st=$('home').style;
    st.left=a[0]+'px';st.top=a[1]+'px';st.width=b[0]-a[0]+'px';st.height=b[1]-a[1]+'px';
  }
  let fitT; listen('resize',()=>{clearTimeout(fitT);fitT=setTimeout(()=>{if(innerWidth!==W||innerHeight!==H)fit();},90);}); // same size, nothing to rebuild
  function draw(){ if(simDirty){syncGround();SIM.pack(simArr);simTex.needsUpdate=true;simDirty=false;} if(gDirty)drawGround(); gl.render(scene,cam); const h=$('heat');h.style.opacity=heat*.9;h.style.transform=`translate(${ptr.x}px,${ptr.y}px) scale(${.6+heat*.4})`;
    $('copy').style.opacity=copyA; drawNote(); demo.draw(); }

  /* ───────── Start ───────── */
  setCopy(0,true); fit();
  if(!rec){ document.fonts?.load('600 19px Onest').then(fit,()=>{}); document.fonts?.ready.then(fit); }
  B.forEach(b=>{b.q=-.2*(.4+b.L*.45)}); step(1/60); draw(); document.documentElement.classList.add('live');
  if(rec){ fit(); fit(); }   // the live page lays out twice more as its fonts arrive; a recording does the same, so both draw from the same numbers
  else{let last=performance.now(),slow=0,fd=1/60;gl.setAnimationLoop(n=>{ // drop resolution if the device can't keep up
    const ms=n-last;last=n; windowShake(Math.max(.004,ms/1000)); if(ms<200)slow=mix(slow,ms>23?1:0,.03); if(slow>.6&&quality>.55){quality-=.2;slow=0;pixels();}
    let d=clamp(ms/1000,.004,.05); fd+=(d-fd)*.08; if(Math.abs(d-fd)<fd*.2)d=fd;   // the simulation moves exactly one screen frame per screen frame, so nothing stutters
    const k=Math.min(touch?2:3,Math.ceil(d*50-.001)); for(let i=0;i<k;i++)step(Math.min(d/k,1/45)); draw();});}

  return {
    step, draw,                                  // with ?rec: one step is 1/60 s, then draw
    get stage(){return stage}, get time(){return time}, sounds:audio.events, marks:demo.marks,
    dispose(){ life.abort(); clearTimeout(fitT); gl.setAnimationLoop(null); audio.close(); gl.dispose(); gl.forceContextLoss(); },
  };
}
