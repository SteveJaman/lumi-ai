"""The climbing art of the wake-up screen: python scripts/build_climb_art.py path/to/assets/branding/

Cuts web/chase/climb.webp (busts, halos, gripping hands, pushing palms) out of Lumi's and Lux's sticker
art and web/chase/impact.webp. ending.js has where each part is on the sheet. Needs numpy, scipy, opencv."""
import os
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as nd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(sys.argv[1], "") if len(sys.argv) > 1 else sys.exit(__doc__)
TMP = tempfile.mkdtemp()


def head(f):
    im=Image.open(B+f).convert("RGBA"); a=np.array(im).astype(int); rgb=a[...,:3]; al=a[...,3]
    white=(rgb.min(2)>222)&(rgb.max(2)-rgb.min(2)<16)
    out=(al<200)
    lab,n=nd.label(white|out); ids=set(np.unique(lab[out]))-{0}; bg=np.isin(lab,list(ids))      # border white joined to the outside
    bg=nd.binary_dilation(bg,iterations=2)
    fg=~bg; lab,n=nd.label(fg); sz=nd.sum(fg,lab,range(1,n+1)); order=np.argsort(sz)[::-1]
    return a,lab,order,sz


def poly(shape,pts,blur=0):
    m=Image.new("L",(shape[1]*2,shape[0]*2)); ImageDraw.Draw(m).polygon([(x*2,y*2) for x,y in pts],fill=255); m=m.resize((shape[1],shape[0]),Image.LANCZOS)
    return np.array(m.filter(ImageFilter.GaussianBlur(blur)) if blur else m)
def bust(f,keep=(),big=500):
    a,lab,order,sz=head(f); m=lab==order[0]+1
    for p in keep: m|=(poly(m.shape,p)>127)&(a[...,3]>100)
    w=(a[...,:3].min(2)>243)&m; l,n=nd.label(w); s=nd.sum(w,l,range(1,n+1)); H,W=m.shape
    for i in range(n):
        y,x=nd.center_of_mass(l==i+1) if s[i]>big else (0,W/2)
        if (x<W*.19 or x>W*.81) and y>H*.3 and not any(poly(m.shape,p)[int(y),int(x)] for p in keep): m&=~nd.binary_dilation(l==i+1,iterations=2)
    al=np.array(Image.fromarray(np.where(m,255,0).astype("uint8")).filter(ImageFilter.GaussianBlur(1.1))).astype(int)
    a[...,3]=np.clip((al-70)*1.6,0,255); return a.astype("uint8")
def inpaint(a,mask,r=5): a[...,:3]=cv2.inpaint(a[...,:3].copy(),(mask>90).astype("uint8")*255,r,cv2.INPAINT_TELEA); return a
def skin(a,pts,at):
    c=np.median(a[at[1]-6:at[1]+6,at[0]-6:at[0]+6,:3].reshape(-1,3),0); m=poly(a.shape,pts,2)[...,None]/255.
    a[...,:3]=(a[...,:3]*(1-m)+c*m).astype("uint8"); return a
def paste(dst,src,mask,cx,cy,sx,sy,k,rot=0):
    """src pixel (cx,cy) lands on dst (sx,sy), scaled k"""
    M=cv2.getRotationMatrix2D((cx,cy),rot,k); M[:,2]+=(sx-cx,sy-cy); H,W=dst.shape[:2]
    s=cv2.warpAffine(src,M,(W,H),flags=cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC); m=cv2.warpAffine(mask,M,(W,H),flags=cv2.INTER_LINEAR)[...,None]/255.
    dst[...,:3]=(dst[...,:3]*(1-m)+s[...,:3]*m).astype("uint8"); return dst
P="emotes/balanced_pack/"
L=bust("alt_model_art/lumi/"+P+"lumi_01_neutral.png",[[(300,1080),(950,1080),(955,1186),(280,1186)],[(840,1010),(860,900),(960,830),(1072,795),(1070,850),(1010,950),(1015,1000),(900,1030)]])
Lh=bust("alt_model_art/lumi/"+P+"lumi_07_surprised.png"); LL=bust("alt_model_art/lumi/"+P+"lumi_03_laugh.png")
X=bust("discord/lux/emotes/alt_rig_sources/balanced_pack/lux_07_surprised.png",[[(828,1010),(880,880),(990,830),(1108,818),(1105,870),(1030,960),(1020,1040),(920,1075),(828,1040)]],350); XA=bust("alt_model_art/lux/"+P+"lux_06_angry.png")
I=np.array(Image.open(os.path.join(ROOT,"web","chase","impact.webp")).convert("RGBA"))
S=L.shape
# ── Lumi laughs: skin where the open eyes were, then the closed smiling eyes and open mouth of her laugh
eyeL=[(428,655),(440,622),(480,603),(540,606),(578,636),(585,680),(566,722),(520,734),(468,725),(440,700)]; eyeR=[(676,672),(690,632),(730,606),(790,606),(826,640),(838,668),(812,712),(768,732),(715,728),(688,706)]
for e in ([(396,668),(396,628),(420,592),(470,585),(470,640),(446,672)],[(876,668),(876,628),(850,592),(805,585),(800,640),(826,672)]): inpaint(L,poly(S,e),6)
for e in ([(446,612),(480,588),(520,586),(565,596),(592,640),(588,690),(562,728),(500,738),(455,724),(440,680)],[(682,650),(700,610),(740,588),(800,586),(828,615),(832,690),(800,738),(730,738),(690,712)],[(600,785),(670,785),(670,825),(600,825)]): skin(L,e,(560,780))
Limg=Image.fromarray(L); L=np.array(Limg)
def dark(src,box,th=150):
    x0,y0,x1,y1=box; g=src[...,:3].min(2).astype(int); m=np.zeros(S[:2],"uint8"); q=np.clip((th-g[y0:y1,x0:x1])*5,0,255).astype("uint8"); m[y0:y1,x0:x1]=q
    l,n=nd.label(m>60); s=nd.sum(m>60,l,range(1,n+1)); return np.where(nd.binary_dilation(l==int(np.argmax(s))+1,iterations=2),m,0).astype("uint8")
paste(L,LL,dark(LL,(340,655,580,760),140),465,712,496,676,.92); paste(L,LL,dark(LL,(680,655,910,760),140),790,712,768,676,.92)
mouth=[(562,772),(600,782),(655,782),(694,772),(694,840),(672,888),(630,914),(588,890),(564,840)]
paste(L,LL,poly(S,mouth,1),628,838,634,792,.80)
# ── Lux shouts: angry eyes, one of them gold, fang out
for e in ([(368,690),(368,640),(400,590),(446,585),(450,640),(420,700)],[(885,690),(885,640),(850,590),(812,585),(806,640),(836,700)]): inpaint(X,poly(S,e),6)
for e in ([(442,636),(462,592),(520,578),(574,590),(604,640),(600,720),(570,756),(480,762),(430,745),(418,700)],[(672,650),(690,600),(740,580),(786,584),(822,622),(846,700),(828,748),(780,760),(710,756),(680,720)],[(575,745),(690,745),(690,882),(575,882)]): skin(X,e,(540,800))
g=XA.copy(); hs=cv2.cvtColor(g[...,:3],cv2.COLOR_RGB2HSV).astype(int); iris=poly(S,[(700,745),(715,735),(835,715),(835,820),(715,820),(700,790)])>0
hs[...,0]=np.where(iris&(hs[...,1]>(np.where(np.mgrid[:S[0],:S[1]][0]>775,75,125)))&(hs[...,2]>90),20,hs[...,0]); hs[...,2]=np.where(iris&(hs[...,1]>(np.where(np.mgrid[:S[0],:S[1]][0]>775,75,125)))&(hs[...,2]>90),np.minimum(255,hs[...,2]*1.08),hs[...,2]); g[...,:3]=cv2.cvtColor(np.clip(hs,0,255).astype("uint8"),cv2.COLOR_HSV2RGB)
el=[(355,692),(400,705),(480,715),(600,752),(590,790),(575,822),(480,836),(425,810),(395,770)]; er=[(668,750),(760,722),(860,685),(895,672),(870,735),(850,800),(780,822),(700,812)]
paste(X,g,poly(S,el,2),480,770,487,672,1.06); paste(X,g,poly(S,er,2),780,755,772,664,1.06)
I2=np.zeros((S[0],S[1],4),"uint8"); I2[:887]=I[:887,:1254]
mx=[(500,492),(520,494),(552,494),(570,503),(572,540),(574,598),(545,606),(490,604),(466,596),(468,560),(482,520)]
paste(X,I2,poly(S,mx,1.2),520,550,632,815,1.22)
yy,xx=np.mgrid[:S[0],:S[1]]
def split(a,m):
    h=a.copy(); h[...,3]=np.where(m,h[...,3],0); return Image.fromarray(h)
split(X,(yy<196)&(xx>360)&(xx<895)).save(TMP+"/haloLux.png")
h=np.array(Image.open(TMP+"/haloLux.png")); v=cv2.cvtColor(h[...,:3],cv2.COLOR_RGB2HSV).astype(int); v[...,0]=88; v[...,1]=v[...,1]*.72; v[...,2]=np.minimum(255,v[...,2]*1.12+8); h[...,:3]=cv2.cvtColor(v.astype("uint8"),cv2.COLOR_HSV2RGB); Image.fromarray(h).save(TMP+"/haloLumi.png")
rg=L[...,:3].astype(int); L[...,3]=np.where((xx>345)&(xx<900)&((yy<207)|((yy<236)&(rg[...,2]-rg[...,0]>75)&(rg[...,2]>185))),0,L[...,3])
X[...,3]=np.where(((yy<196)&(xx>360)&(xx<895))|((yy<243)&(xx>595)&(xx<660)),0,X[...,3])
L[1168:,:,3]=0; X[1168:,:,3]=0
for a in (L,X):
    l,n=nd.label(a[...,3]>40); a[...,3]=np.where(nd.binary_dilation(l==1+int(np.argmax(nd.sum(l>0,l,range(1,n+1)))),iterations=1),a[...,3],0)
    hole=nd.binary_fill_holes(a[...,3]>40)&(a[...,3]<200); l,n=nd.label(hole)
    for q in range(1,n+1):
        z=l==q; y,x=nd.center_of_mass(z)
        if z.sum()<900 and x<150 and 700<y<850: a[z,:3]=(236,206,222); a[z,3]=255
Image.fromarray(L).save(TMP+"/L.png"); Image.fromarray(X).save(TMP+"/X.png")
# ── hands
def piece(a,m,name):
    r=a.copy(); r[...,3]=np.minimum(r[...,3],m); im=Image.fromarray(r); bb=im.getchannel("A").point(lambda v:255*(v>20)).getbbox(); im.crop(bb).save(TMP+f"/{name}.png"); print(name,bb)
LL0=np.array(Image.open(B+"alt_model_art/lumi/"+P+"lumi_03_laugh.png").convert("RGBA")); XA0=np.array(Image.open(B+"alt_model_art/lux/"+P+"lux_06_angry.png").convert("RGBA"))
piece(LL0,poly(S,[(388,905),(389,872),(400,856),(420,843),(442,837),(462,845),(485,857),(507,874),(526,893),(529,915),(521,945),(504,968),(505,988),(480,1057),(353,990),(377,922),(394,916)]),"gripLumi")
piece(XA0,poly(S,[(401,935),(405,908),(420,890),(450,879),(472,888),(492,891),(512,905),(532,912),(541,932),(540,950),(543,972),(533,1008),(550,1032),(533,1112),(392,1040),(410,973),(424,966),(408,952)]),"gripLux")
def palm(seed,box,cuff,name):
    rgb=I[...,:3].astype(int); sk=(rgb[...,0]>205)&(rgb[...,0]-rgb[...,2]>12)&(rgb[...,1]>120)&(I[...,3]>200); q=np.zeros(sk.shape,bool); q[box[1]:box[3],box[0]:box[2]]=sk[box[1]:box[3],box[0]:box[2]]
    q=nd.binary_erosion(q,iterations=1); l,n=nd.label(q); m=l==l[seed[1],seed[0]]; m=nd.binary_fill_holes(nd.binary_dilation(m,iterations=5)); m=np.array(Image.fromarray((m*255).astype("uint8")).filter(ImageFilter.GaussianBlur(1)))
    piece(I,m,name)
palm((700,680),(560,480,880,770),[(603,700),(606,745),(640,775),(690,793),(770,785),(812,745),(800,700),(780,740),(700,750),(640,735)],"palmLux")
palm((1090,660),(925,480,1240,750),[(1003,690),(1000,740),(1030,772),(1080,797),(1140,790),(1170,758),(1180,722),(1160,706),(1130,740),(1080,742),(1040,725)],"palmLumi")
# ── one sheet for the browser
K=900/1254; W=1900; sheet=Image.new("RGBA",(W,1160)); meta={}
def put(n,im,k,x,y,crop=None):
    im=im.crop(crop) if crop else im; q=im.resize((round(im.width*k),round(im.height*k)),Image.LANCZOS); sheet.paste(q,(x,y)); meta[n]=[x,y,q.width,q.height]
put("lux",Image.open(TMP+"/X.png"),K,0,0,(0,130,1254,1168)); put("lumi",Image.open(TMP+"/L.png"),K,950,0,(0,130,1254,1168))
put("haloLux",Image.open(TMP+"/haloLux.png"),K,0,760,(360,60,900,200)); put("haloLumi",Image.open(TMP+"/haloLumi.png"),K,400,760,(360,60,900,200))
put("gripLux",Image.open(TMP+"/gripLux.png"),1.1,0,880); put("gripLumi",Image.open(TMP+"/gripLumi.png"),1.1,200,880); put("palmLux",Image.open(TMP+"/palmLux.png"),.9,420,880); put("palmLumi",Image.open(TMP+"/palmLumi.png"),.9,720,880)
sheet=sheet.crop((0,0,1850,1140)); sheet.save(os.path.join(ROOT,"web","chase","climb.webp"),quality=90,method=6,alpha_quality=95); print(sheet.size,meta)
