# usage: moon.py IN OUT [orange] [natural|original]  -- remove the wires, then regrade
import sys,cv2,numpy as np
a=cv2.imread(sys.argv[1]).astype(np.float32)/255
H,W=a.shape[:2]; s=W/924
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
G=lambda x,k:cv2.GaussianBlur(x,(0,0),k)
# wires traced by their darkest point (x positions / y positions in 924-wide units)
X=[0,150,300,420,540,700,800,924]
wires=[([242,243,247,250,252,252,250,250],15),([548,545,540,535,530,521,517,503],20),
       ([904,900,898,896,894,890,890,884],17),([1124,1129,1130,1130,1132,1135,1136,1134],17)]
wm=np.zeros((H,W),np.float32)
for Y,h in wires:
    yc=np.interp(xx[0]/s,X,Y)*s
    wm=np.maximum(wm,(np.abs(yy-yc)<h*s).astype(np.float32))
# moon circle, least-squares fit to its bright edge (wire rows left out)
g=G(a,1.5)[...,1]; pts=[]
c0=np.array([538.5,1197.])
for t in np.linspace(0,2*np.pi,360,endpoint=False):
    r=np.arange(150,215,.5); px=c0[0]+r*np.cos(t); py=c0[1]+r*np.sin(t)
    v=cv2.remap(g,px[None].astype(np.float32),py[None].astype(np.float32),1)[0]
    i=np.argmin(np.diff(v)); 
    if wm[int(py[i]),int(px[i])]==0: pts.append((px[i],py[i]))
p=np.array(pts)
for _ in range(3):
    q=np.linalg.lstsq(np.c_[2*p,np.ones(len(p))],(p**2).sum(1),rcond=None)[0]
    cx,cy=q[:2]; R=np.sqrt(q[2]+cx*cx+cy*cy); e=np.abs(np.hypot(p[:,0]-cx,p[:,1]-cy)-R); p=p[e<max(1.5,2*np.median(e))]
print('moon',cx,cy,R)
d=np.hypot(xx-cx,yy-cy)
# --- sky: rebuilt from wire-free pixels only (normalised blur)
ok=((wm==0)&(d>R+9*s)).astype(np.float32)[...,None]
def nb(k): return G(a*ok,k)/np.maximum(G(ok[...,0],k),1e-4)[...,None]
w=G(ok[...,0],16*s)[...,None]; w=np.clip(w/.35,0,1)
sky=nb(16*s)*w+nb(45*s)*(1-w); sky=G(sky,10*s)
# the glow has steps where the wires crossed it: rebuild it as a smooth ring profile
bins=(d/4).astype(int); m=ok[...,0]>0; n=bins.max()+1
cnt=np.bincount(bins[m],minlength=n)
prof=np.stack([np.bincount(bins[m],sky[...,i][m],n)/np.maximum(cnt,1) for i in range(3)],-1)
good=np.where(cnt>50)[0]
prof=np.stack([np.interp(np.arange(n),good,prof[good,i]) for i in range(3)],-1).astype(np.float32)
prof=np.stack([np.convolve(np.pad(prof[:,i],12,'edge'),np.hanning(27)[1:-1]/np.hanning(27).sum(),'valid') for i in range(3)],-1)
ring=np.stack([np.interp(d/4,np.arange(n)+.5,prof[:,i]) for i in range(3)],-1).astype(np.float32)
NAT='natural' in sys.argv[3:]; ORIG='original' in sys.argv[3:]
if ORIG:
    # keep the photo's own sky; patch only the wires and the dark outline round the moon
    base=nb(12*s)*w+nb(45*s)*(1-w)
    e=np.clip((d-R-5*s)/(12*s),0,1)[...,None]; o_=a*e+base*(1-e)
    for Y,h in wires:
        yc=np.interp(xx[0]/s,X,Y)*s; h=(h+3)*s; ly=(yy-yc).astype(np.float32)
        up=cv2.remap(o_,xx,(yy-2*(ly+h)).astype(np.float32),1,borderMode=cv2.BORDER_REFLECT)
        dn=cv2.remap(o_,xx,(yy+2*(h-ly)).astype(np.float32),1,borderMode=cv2.BORDER_REFLECT)
        k=np.clip((ly+h)/(2*h),0,1); k=(k*k*(3-2*k))[...,None]
        m_=np.clip((h-np.abs(ly))/(5*s),0,1)[...,None]
        o_=o_*(1-m_)+(up*(1-k)+dn*k)*m_
        # ease the brightness jump the wire left between its two sides
        z=np.clip(1-np.abs(ly)/(75*s),0,1)[...,None]; z=z*z*(3-2*z)
        lo_=G(o_,7*s); wide=cv2.GaussianBlur(o_,(0,0),sigmaX=12*s,sigmaY=32*s); zz=np.clip((44*s-np.abs(ly))/(16*s),0,1)[...,None]; o_=o_+(wide-lo_)*z; o_=o_*(1-.95*zz)+cv2.GaussianBlur(o_,(0,0),sigmaX=5*s,sigmaY=20*s)*.95*zz
    sky=o_
elif NAT:
    # real haze: how the photo's own sky differs from an even ring, minus the horizontal steps at the wires
    fine=nb(9*s)*w+nb(45*s)*(1-w); q=np.log((G(fine,5*s).mean(2)+.012)/(ring.mean(2)+.012))
    away=(d>R+25*s)
    row=np.array([np.median(q[j][away[j]]) for j in range(H)]); q=q-cv2.GaussianBlur(row[:,None].astype(np.float32),(0,0),5*s,borderType=cv2.BORDER_REPLICATE)
    q=q*np.clip((d-R)/(70*s),0,1); q=np.clip(G(q.astype(np.float32),4*s),-.6,.6)
    # light through haze: bright close to the disc, falling quickly, then a long dim tail
    u=np.clip(d-R,0,None)/s
    L=.30*(1+u/42)**-1.75+.030*np.exp(-u/330)
    mix=np.exp(-u/60)[...,None]; col=mix*np.array([.50,.80,1.22])+(1-mix)*np.array([.52,.70,1.30])
    far=np.clip(u/520,0,1)[...,None]; col=col*(1-far)+far*np.array([1.05,.85,1.05])
    sky=(L*np.exp(1.25*q))[...,None]*col+np.array([.030,.021,.022])
else: sky=.93*ring+.07*G(sky,60*s)
# --- moon: fill the wire band from the surface above and below
u8=(a*255).astype(np.uint8)
x0,y0,x1,y1=[int(v) for v in (cx-R-20,cy-R-20,cx+R+20,cy+R+20)]
c=u8[y0:y1,x0:x1]; yc=np.interp(xx[0]/s,X,wires[2][0])*s
band=((np.abs(yy-yc)<13*s)&(d<R+6))[y0:y1,x0:x1]
rim=(d[y0:y1,x0:x1]>R-3)
f=cv2.inpaint(c,rim.astype(np.uint8)*255,9,cv2.INPAINT_TELEA).astype(np.float32)/255
# mirror real surface from above and below into the wire band and cross-fade
h=17*s; ly=(yy-yc)[y0:y1,x0:x1].astype(np.float32); X_,Y_=np.meshgrid(np.arange(f.shape[1],dtype=np.float32),np.arange(f.shape[0],dtype=np.float32))
up=cv2.remap(f,X_,(Y_-2*(ly+h)).astype(np.float32),1,borderMode=cv2.BORDER_REFLECT); dn=cv2.remap(f,X_,(Y_+2*(h-ly)).astype(np.float32),1,borderMode=cv2.BORDER_REFLECT)
k=np.clip((ly+h)/(2*h),0,1); k=(k*k*(3-2*k))[...,None]
fill=up*(1-k)+dn*k
f=np.where((np.abs(ly)<h)[...,None],fill,f)
# even out the brightness step the wire left between the two halves
g0=f[...,1]; inm=d[y0:y1,x0:x1]<R-6
rows=np.array([g0[j][inm[j]].mean() if inm[j].sum()>40 else np.nan for j in range(len(g0))]); jj=np.arange(len(rows)); o=~np.isnan(rows)
rows=np.interp(jj,jj[o],rows[o]); sm=lambda q,w:cv2.GaussianBlur(q[:,None].astype(np.float32),(0,0),w,borderType=cv2.BORDER_REPLICATE)[:,0]
f*=(sm(rows,45)/sm(rows,5))[:,None,None]**.8
det=f[...,1]*.8+f[...,0]*.2                       # green carries the real surface detail
# the phone clipped the disc: spread its tones back out
inn=d[y0:y1,x0:x1]<R-4
lo,hi=np.percentile(det[inn],[1,99]); t=np.clip((det-lo)/(hi-lo),0,1)
t=G(t,1.8); t=np.clip(t+.45*(t-G(t,4))+.15*(t-G(t,16)),0,1)
stops=[0,.35,.7,1]; ramp=np.array([[.31,.55,.82],[.42,.67,.92],[.57,.80,.97],[.76,.92,1.0]])  # BGR
if 'orange' in sys.argv[3:]: ramp=np.array([[.07,.30,.74],[.12,.42,.88],[.20,.56,.97],[.38,.74,1.0]])
moon=np.stack([np.interp(t,stops,ramp[:,i]) for i in range(3)],-1).astype(np.float32)
rr=np.clip(d[y0:y1,x0:x1]/R,0,1); moon*=(.80+.20*np.sqrt(1-rr**2))[...,None]
# --- grade the sky: deeper, blue-black shadows, smooth amber halo
l=sky.mean(2,keepdims=True)
if ORIG: pre=sky.copy()
if not NAT: sky=sky**1.12; sky=sky*np.array([.92,.93,1.0])+np.clip(1-l*5,0,1)*np.array([.020,.006,-.012])
halo=0*d if NAT else np.exp(-np.clip(d-R,0,None)/(26*s))*.16+np.exp(-np.clip(d-R,0,None)/(110*s))*.07
sky=1-(1-np.clip(sky,0,1))*(1-halo[...,None]*np.array([.30,.62,1.0]))
v=1-.35*np.clip(np.hypot((xx-cx)/(W*.9),(yy-cy)/(H*.62))-.35,0,None)**1.5
sky*=v[...,None]
if ORIG: sky=pre
out=sky.copy(); al=np.clip((R-1-d)/2.2+.5,0,1)[...,None]
full=sky.copy(); full[y0:y1,x0:x1]=moon
out=sky*(1-al)+full*al
# light spill over the rim + grain (also stops banding)
b=G(np.where(d[...,None]<R,out,0).astype(np.float32),9*s); out=1-(1-out)*(1-.13*b)
n=G(np.random.default_rng(3).standard_normal((H,W)).astype(np.float32),.7)[...,None]
out+=n*(.004 if ORIG else .011)
cv2.imwrite(sys.argv[2],(np.clip(out,0,1)*255+.5).astype(np.uint8),[1,95])
