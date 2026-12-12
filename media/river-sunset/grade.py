# usage: grade.py IN OUT_FULL OUT_WIDE [moody]
import sys, numpy as np
from PIL import Image, ImageFilter
src=Image.open(sys.argv[1]).convert('RGB'); W,H=src.size
a=np.asarray(src).astype(np.float32)/255
MOODY=len(sys.argv)>4 and sys.argv[4]=='moody'
lum=a@np.array([.2126,.7152,.0722],np.float32)

# 1. filmic S-curve: deeper shadows, soft highlight roll-off, lifted black point
def curve(x): 
    x=np.clip(x,0,1); s=x*x*(3-2*x); k=.65 if MOODY else .45; y=(1-k)*x+k*s
    return (.015+.9*y) if MOODY else (.025+.965*y)
a=curve(a*(.86 if MOODY else 1))

# 2. split-tone: teal-green shadows, amber highlights
l=(a@np.array([.2126,.7152,.0722],np.float32))[...,None]
sh=np.clip(1-l*2.2,0,1); hi=np.clip((l-.45)*1.8,0,1)
a+=(sh*np.array([-.04,.008,.05])+hi*np.array([.06,-.02,-.08])) if MOODY else (sh*np.array([-.025,.012,.03])+hi*np.array([.045,-.005,-.06]))

# 3. saturation boost in mids, keep shadows rich
g=(a@np.array([.2126,.7152,.0722],np.float32))[...,None]
a=g+(a-g)*(.9 if MOODY else 1.06)
# graduated sky: darker, deeper amber toward the top
gy=np.linspace(0,1,H,dtype=np.float32)[:,None,None]
grad=np.clip(1-gy/(.5 if MOODY else .42),0,1)**1.5
a=a*(1-grad*(np.array([.38,.5,.6]) if MOODY else np.array([.22,.32,.45])))

# 4. sun bloom / glow
img=Image.fromarray((np.clip(a,0,1)*255).astype(np.uint8))
t=.5 if MOODY else .62
bright=np.clip((np.asarray(img).astype(np.float32)/255-t)/(1-t),0,1)
bl=Image.fromarray((bright*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(W*.045))
bl2=Image.fromarray((bright*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(W*.012))
glow=(np.asarray(bl).astype(np.float32)*.55+np.asarray(bl2).astype(np.float32)*.35)/255
glow*=np.array([1.0,.6,.28]) if MOODY else np.array([1.0,.72,.38])
a=1-(1-a)*(1-glow)          # screen

# 5. vignette (elliptical, gentle)
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
d=np.sqrt(((xx-W*.47)/(W*.75))**2+((yy-H*.42)/(H*.62))**2)
v=(np.clip(1-.75*np.clip(d-.3,0,None)**1.4,0,1) if MOODY else np.clip(1-.42*np.clip(d-.45,0,None)**1.6,0,1))[...,None]
a*=v

# 6. fine film grain (luma)
rng=np.random.default_rng(7)
n=Image.fromarray(((rng.standard_normal((H,W))*.5+.5).clip(0,1)*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.6))
n=(np.asarray(n).astype(np.float32)/255-.5)[...,None]
a+=n*(.05 if MOODY else .035)*(1-np.abs(a-.5)*1.2)

out=Image.fromarray((np.clip(a,0,1)*255+.5).astype(np.uint8))
out.save(sys.argv[2],quality=95,subsampling=0)

# widescreen 2.39:1 crop centred on the sun, hill and treeline
ch=int(W/2.39); cy=int(H*.375)
crop=out.crop((0,cy-ch//2,W,cy+ch//2)); crop.save(sys.argv[3],quality=95,subsampling=0)
