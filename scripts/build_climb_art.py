"""The climbing art of the wake-up screen: python scripts/build_climb_art.py path/to/assets/branding/

Cuts web/chase/climb.webp (busts, halos, cuffs, a hand) out of Lumi's and Lux's sticker
art, and web/chase/impact.webp with blank faces. ending.js has where each part is on the sheet. Needs numpy, scipy, opencv."""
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
def smooth(pts,n=8):
    p=np.array(pts,float); o=[]
    for i in range(len(p)):
        a,b,c,e=p[i-1],p[i],p[(i+1)%len(p)],p[(i+2)%len(p)]
        for t in np.arange(n)/n: o.append(tuple(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-e)*t*t+(3*b-a-3*c+e)*t**3)))
    return o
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
Lh=bust("alt_model_art/lumi/"+P+"lumi_07_surprised.png"); LL=bust("alt_model_art/lumi/"+P+"lumi_03_laugh.png"); LA=np.array(Image.open(B+"alt_model_art/lumi/"+P+"lumi_06_angry.png").convert("RGBA"))
X=bust("discord/lux/emotes/alt_rig_sources/balanced_pack/lux_07_surprised.png",[[(828,1010),(880,880),(990,830),(1108,818),(1105,870),(1030,960),(1020,1040),(920,1075),(828,1040)]],350); XA=bust("alt_model_art/lux/"+P+"lux_06_angry.png")
I=np.array(Image.open(os.path.join(B,"..","..","design","chase-render","clean","impact.webp")).convert("RGBA"))    # both against the glass, as first drawn
S=L.shape
# ── Both faces are left blank (skin where the eyes, brows and mouth were): web/chase/face.js draws them
eyeL=[(428,655),(440,622),(480,603),(540,606),(578,636),(585,680),(566,722),(520,734),(468,725),(440,700)]; eyeR=[(676,672),(690,632),(730,606),(790,606),(826,640),(838,668),(812,712),(768,732),(715,728),(688,706)]
for e in ([(446,612),(480,588),(520,586),(565,596),(592,640),(588,690),(562,728),(500,738),(455,724),(440,680)],[(682,650),(700,610),(740,588),(800,586),(828,615),(832,690),(800,738),(730,738),(690,712)],[(600,785),(670,785),(670,825),(600,825)]): skin(L,e,(560,780))
for e in ([(396,668),(396,628),(420,592),(470,585),(470,640),(446,672)],[(876,668),(876,628),(850,592),(805,585),(800,640),(826,672)]): inpaint(L,poly(S,e),6)
def span(a,m):
    """fill m column by column from what is just above and below it, so strands of hair run on through"""
    for x in np.where(m.any(0))[0]:
        l,n=nd.label(m[:,x])
        for q in nd.find_objects(l):
            y0,y1=q[0].start,q[0].stop; u=a[max(0,y0-3):y0,x,:3].mean(0); v=a[y1:y1+3,x,:3].mean(0); t=((np.arange(y0,y1)-y0+1)/(y1-y0+1))[:,None]; a[y0:y1,x,:3]=(u*(1-t)+v*t).astype("uint8")
def nobrows(a,old):
    flat=cv2.morphologyEx(cv2.cvtColor(a[...,:3],cv2.COLOR_RGB2GRAY),cv2.MORPH_BLACKHAT,np.ones((13,1),"uint8"))      # thin lines lying down: the old brow, not the hair
    for q in old: span(a,nd.binary_dilation((flat>7)&(poly(a.shape,q)>127),np.ones((3,3)),iterations=2))
nobrows(L,[[(420,572),(470,548),(530,546),(584,556),(600,572),(590,594),(560,584),(530,568),(470,570),(424,592)],[(664,566),(676,554),(730,540),(790,538),(850,562),(848,578),(790,564),(730,568),(690,592),(668,590)]])
for e in ([(442,636),(462,592),(520,578),(574,590),(604,640),(600,720),(570,756),(480,762),(430,745),(418,700)],[(672,650),(690,600),(740,580),(786,584),(822,622),(846,700),(828,748),(780,760),(710,756),(680,720)],[(575,745),(690,745),(690,882),(575,882)]): skin(X,e,(540,800))
for e in ([(368,690),(368,640),(400,590),(446,585),(450,640),(420,700)],[(885,690),(885,640),(850,590),(812,585),(806,640),(836,700)]): inpaint(X,poly(S,e),6)
for e in ([(412,578),(464,578),(464,600),(440,616),(412,624)],[(338,610),(404,610),(404,662),(338,662)],[(786,576),(838,576),(838,618),(810,606),(790,600)],[(848,604),(908,604),(908,668),(856,668)]): inpaint(X,poly(S,e),6)
nobrows(X,[[(425,482),(500,500),(590,548),(584,572),(500,540),(425,508)],[(688,552),(740,516),(830,480),(836,504),(750,548),(694,574)]])
yy,xx=np.mgrid[:S[0],:S[1]]
ring=lambda cx,cy,rx,ry:((xx-cx)/rx)**2+((yy-cy)/ry)**2<=1
LUX=ring(628,131,264,70)&(yy<200); LUMI=ring(618,141,276,92)
def split(a,m):
    h=a.copy(); h[...,3]=np.where(m,h[...,3],0); return Image.fromarray(h)
split(X,LUX).save(TMP+"/haloLux.png")
h=np.array(Image.open(TMP+"/haloLux.png")); v=cv2.cvtColor(h[...,:3],cv2.COLOR_RGB2HSV).astype(int); v[...,0]=88; v[...,1]=v[...,1]*.72; v[...,2]=np.minimum(255,v[...,2]*1.12+8); h[...,:3]=cv2.cvtColor(v.astype("uint8"),cv2.COLOR_HSV2RGB); Image.fromarray(h).save(TMP+"/haloLumi.png")
rg=L[...,:3].astype(int); L[...,3]=np.where(LUMI&((yy<207)|((yy<240)&(rg[...,2]-rg[...,0]>75)&(rg[...,2]>185))),0,L[...,3]); L[...,3]=np.where((yy<222)&(yy>200)&(xx<530)&(xx>380)&(rg[...,1]-rg[...,0]>25),0,L[...,3])
X[...,3]=np.where(LUX|((yy<243)&(xx>595)&(xx<660)),0,X[...,3])
L[1168:,:,3]=0; X[1168:,:,3]=0
for a in (L,X):
    l,n=nd.label(a[...,3]>40); a[...,3]=np.where(nd.binary_dilation(l==1+int(np.argmax(nd.sum(l>0,l,range(1,n+1)))),iterations=1),a[...,3],0)
    hole=nd.binary_fill_holes(a[...,3]>40)&(a[...,3]<200); l,n=nd.label(hole)
    for q in range(1,n+1):
        z=l==q; y,x=nd.center_of_mass(z)
        if z.sum()<900 and x<150 and 700<y<850: a[z,:3]=(236,206,222); a[z,3]=255
Image.fromarray(L).save(TMP+"/L.png"); Image.fromarray(X).save(TMP+"/X.png")
def cel(a,ink,out=5,firm=1.):
    """flat fills, firmer lines and a bold outline round the outside, like a chibi comedy cartoon"""
    c=cv2.pyrMeanShiftFiltering(cv2.cvtColor(a[...,:3],cv2.COLOR_RGB2BGR),6,24); c=cv2.cvtColor(c,cv2.COLOR_BGR2RGB); g=cv2.cvtColor(c,cv2.COLOR_RGB2GRAY)
    line=np.clip((cv2.morphologyEx(g,cv2.MORPH_BLACKHAT,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9))).astype(float)-14)/40,0,1)*firm; line=cv2.GaussianBlur(cv2.dilate(line,np.ones((2,2))),(0,0),.7)[...,None]
    c=c*(1-line*.72)+np.array(ink)*line*.72; al=a[...,3].astype(float)/255; r=a.copy()
    if out:
        big=cv2.GaussianBlur(cv2.dilate((al*255).astype("uint8"),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*out+1,2*out+1))),(0,0),.8)/255.; c=c*al[...,None]+np.array(ink)*(1-al[...,None]); r[...,3]=np.clip(np.maximum(big,al)*255,0,255)
    r[...,:3]=np.clip(c,0,255); return r
# one of Lux's curls is ragged where her sticker's edge was cut away: fill the gap with the curl's own pink
q=poly(S,[(156,710),(139,750),(124,770),(86,816),(50,816),(70,792),(87,773),(122,737)],1.2)/255.; X[...,:3]=(X[...,:3]*(1-q[...,None])+np.median(X[802:810,100:108,:3].reshape(-1,3),0)*q[...,None]).astype("uint8"); X[q>.4,3]=255
# white sticker border left between the strands of hair
for x0,y0,x1,y1 in ((150,745,238,890),(1086,815,1125,915),(1045,940,1090,1000)):
    c=X[y0:y1,x0:x1]; w=nd.binary_dilation(nd.binary_opening((c[...,:3].min(-1)>232)&(c[...,3]>0),np.ones((3,3))),np.ones((3,3)),iterations=2); c[w,3]=0
L=cel(L,(38,42,88),4,.12); X=cel(X,(44,12,28),4,.12); yc=205+24*((np.arange(S[1])-640)/190.)**2; L[...,3]=np.where((yy<yc[None])&(abs(xx-640)<215)&(yy<232)&(rg[...,1]-rg[...,0]>-40),0,L[...,3])
L[1168:,:,3]=0; X[1168:,:,3]=0; Image.fromarray(L).save(TMP+"/L.png"); Image.fromarray(X).save(TMP+"/X.png")
# ── hands
def piece(a,m,name):
    r=a.copy(); r[...,3]=np.minimum(r[...,3],m); im=Image.fromarray(r); bb=im.getchannel("A").point(lambda v:255*(v>20)).getbbox(); im.crop(bb).save(TMP+f"/{name}.png"); print(name,bb)
def trace(src,pts,name,ink,w=3):
    """cut src along pts, inking the edge so a cut through skin or cloth has a line too"""
    a=src.copy(); im=Image.fromarray(a[...,:3]).convert("RGB"); big=im.resize((im.width*2,im.height*2),Image.LANCZOS); d=ImageDraw.Draw(big); q=[(x*2,y*2) for x,y in pts]; d.line(q+q[:2],fill=ink,width=w*2,joint="curve")
    a[...,:3]=np.array(big.resize(im.size,Image.LANCZOS)); a[...,3]=255; piece(a,poly(a.shape,pts,.7),name)
# a hand lying over a heart, turned so its fingers hang down over an edge
H4=np.array(Image.open(B+"alt_model_art/lux/"+P+"lux_04_love.png").convert("RGBA"))
trace(H4,smooth([(252,905),(256,878),(272,862),(292,857),(310,855),(317,862),(311,872),(322,876),(345,876),(356,882),(354,892),(344,898),(362,901),(370,908),(366,916),(352,922),(368,924),(371,932),(364,941),(346,951),(318,962),(286,962),(262,946)]),"hand",(110,20,36))
Image.open(TMP+"/hand.png").rotate(-90,expand=True).save(TMP+"/hand.png")
XA4=np.array(Image.open(B+"alt_model_art/lux/"+P+"lux_06_angry.png").convert("RGBA")); L3=np.array(Image.open(B+"alt_model_art/lumi/"+P+"lumi_03_laugh.png").convert("RGBA"))
# the cuffs of her resting arms, levelled and turned over: the hand comes out at the bottom
trace(XA4,[(697,1036),(720,1014),(770,988),(812,976),(836,975),(846,988),(856,1022),(862,1062),(824,1078),(780,1096),(730,1122),(722,1108),(712,1084)],"cuffLux",(22,8,18),4)
trace(L3,[(744,1040),(736,1000),(735,984),(755,966),(800,942),(840,922),(860,921),(872,938),(880,956),(915,955),(934,963),(944,984),(964,1030),(962,1044),(900,1070),(840,1100),(792,1130),(770,1112),(752,1086),(750,1068),(760,1050)],"cuffLumi",(36,48,96),4)
for n in ("cuffLux","cuffLumi"): q=Image.open(TMP+f"/{n}.png").rotate(180-25,expand=True,resample=Image.BICUBIC); q.crop(q.getchannel("A").point(lambda v:255*(v>20)).getbbox()).save(TMP+f"/{n}.png")
# ── one sheet for the browser
K=900/1254; W=1900; sheet=Image.new("RGBA",(W,1160)); meta={}
def put(n,im,k,x,y,crop=None):
    im=im.crop(crop) if crop else im; q=im.resize((round(im.width*k),round(im.height*k)),Image.LANCZOS); sheet.paste(q,(x,y)); meta[n]=[x,y,q.width,q.height]
put("lux",Image.open(TMP+"/X.png"),K,0,0,(0,130,1254,1168)); put("lumi",Image.open(TMP+"/L.png"),K,950,0,(0,130,1254,1168))
put("haloLux",Image.open(TMP+"/haloLux.png"),K,0,760,(360,60,900,200)); put("haloLumi",Image.open(TMP+"/haloLumi.png"),K,400,760,(360,60,900,200))
put("hand",Image.open(TMP+"/hand.png"),1.4,0,880); put("cuffLux",Image.open(TMP+"/cuffLux.png"),.95,200,880); put("cuffLumi",Image.open(TMP+"/cuffLumi.png"),.95,500,880)
sheet=sheet.crop((0,0,1850,1140)); sheet.save(os.path.join(ROOT,"web","chase","climb.webp"),quality=90,method=6,alpha_quality=95); print(sheet.size,meta)
# ── the two against the glass, blank faces too
def skinI(e,at): c=np.median(I[at[1]-6:at[1]+6,at[0]-6:at[0]+6,:3].reshape(-1,3),0); m=poly(I.shape,e,2)[...,None]/255.; I[...,:3]=(I[...,:3]*(1-m)+c*m).astype("uint8")
def patch(q): I[...,:3]=cv2.inpaint(I[...,:3].copy(),(poly(I.shape,q)>127).astype("uint8")*255,5,cv2.INPAINT_TELEA)
nobrows(I,[[(1140,392),(1180,362),(1246,344),(1250,356),(1186,376),(1146,402)],[(1370,340),(1420,336),(1470,348),(1468,360),(1420,350),(1372,354)],[(355,316),(400,312),(480,294),(484,306),(400,336),(355,332)],[(566,296),(640,322),(680,328),(680,342),(630,338),(566,310)]])
for q in ([(280,404),(318,376),(352,392),(362,362),(388,350),(400,374),(350,410),(346,470),(326,440)],[(748,430),(712,442),(692,468),(690,420),(640,384),(648,366),(706,388),(704,402),(722,408)],[(1100,466),(1134,452),(1136,480),(1104,482)],[(1488,416),(1530,424),(1520,440),(1488,446)]): patch(q)
for e,at in (([(336,410),(360,386),(400,370),(440,374),(470,400),(484,440),(470,464),(400,474),(350,478),(338,450)],(530,470)),([(574,420),(600,384),(640,374),(676,390),(696,430),(690,470),(650,488),(590,470),(574,448)],(530,470)),([(490,488),(566,488),(584,530),(584,606),(550,620),(480,614),(452,596),(470,530)],(540,482)),
  ([(1122,478),(1134,452),(1160,432),(1200,428),(1240,440),(1258,462),(1236,478),(1190,476),(1150,482),(1128,494)],(1306,474)),([(1364,452),(1384,424),(1420,404),(1460,402),(1486,418),(1496,432),(1488,446),(1450,446),(1400,450),(1376,460)],(1306,474)),([(1262,512),(1290,492),(1330,488),(1376,494),(1382,530),(1374,580),(1350,612),(1320,620),(1290,606),(1268,560)],(1320,480))): skinI(e,at)
half=I.copy(); half[:,:887]=cel(I,(44,12,28),0,0)[:,:887]; half[:,887:]=cel(I,(38,42,88),0,0)[:,887:]
Image.fromarray(half).save(os.path.join(ROOT,"web","chase","impact.webp"),quality=90,method=6,alpha_quality=95)
