"""The climbing art of the wake-up screen: python scripts/build_climb_art.py path/to/assets/branding/

Cuts web/chase/climb.webp (busts, halos, sleeves, a hand) out of Lumi's and Lux's sticker
art, and gives Lumi an angry face on web/chase/impact.webp. ending.js has where each part is on the sheet. Needs numpy, scipy, opencv."""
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
# ── Lumi shouts: skin where the calm eyes were, then her angry eyes and brows, and a shouting mouth
eyeL=[(428,655),(440,622),(480,603),(540,606),(578,636),(585,680),(566,722),(520,734),(468,725),(440,700)]; eyeR=[(676,672),(690,632),(730,606),(790,606),(826,640),(838,668),(812,712),(768,732),(715,728),(688,706)]
for e in ([(396,668),(396,628),(420,592),(470,585),(470,640),(446,672)],[(876,668),(876,628),(850,592),(805,585),(800,640),(826,672)]): inpaint(L,poly(S,e),6)
for e in ([(446,612),(480,588),(520,586),(565,596),(592,640),(588,690),(562,728),(500,738),(455,724),(440,680)],[(682,650),(700,610),(740,588),(800,586),(828,615),(832,690),(800,738),(730,738),(690,712)],[(600,785),(670,785),(670,825),(600,825)]): skin(L,e,(560,780))
I2=np.zeros((S[0],S[1],4),"uint8"); I2[:887]=I[:887,:1254]
mx=[(500,492),(520,494),(552,494),(570,503),(572,540),(574,598),(545,606),(490,604),(466,596),(468,560),(482,520)]
AL=[(338,708),(392,722),(470,718),(520,728),(592,760),(582,772),(566,776),(560,806),(540,838),(480,838),(428,836),(398,806),(378,756)]; AR=[(674,764),(700,744),(770,726),(860,718),(918,710),(884,756),(858,806),(832,836),(760,840),(700,834),(690,800),(690,776)]
paste(L,LA,poly(S,AL,2),470,775,490,672,.92,-9); paste(L,LA,poly(S,AR,2),790,775,774,666,.92,9)
def span(a,m):
    """fill m column by column from what is just above and below it, so strands of hair run on through"""
    for x in np.where(m.any(0))[0]:
        l,n=nd.label(m[:,x])
        for q in nd.find_objects(l):
            y0,y1=q[0].start,q[0].stop; u=a[max(0,y0-3):y0,x,:3].mean(0); v=a[y1:y1+3,x,:3].mean(0); t=((np.arange(y0,y1)-y0+1)/(y1-y0+1))[:,None]; a[y0:y1,x,:3]=(u*(1-t)+v*t).astype("uint8")
def brows(a,old,new,ink):
    flat=cv2.morphologyEx(cv2.cvtColor(a[...,:3],cv2.COLOR_RGB2GRAY),cv2.MORPH_BLACKHAT,np.ones((13,1),"uint8"))      # thin lines lying down: the old brow, not the hair
    for q in old: span(a,nd.binary_dilation((flat>7)&(poly(a.shape,q)>127),np.ones((3,3)),iterations=2))
    for q in new: m=poly(a.shape,smooth(q),.8)[...,None]/255.; a[...,:3]=(a[...,:3]*(1-m)+np.array(ink)*m).astype("uint8")
brows(L,[[(420,572),(470,548),(530,546),(584,556),(600,572),(590,594),(560,584),(530,568),(470,570),(424,592)],[(664,566),(676,554),(730,540),(790,542),(850,562),(848,578),(790,564),(730,568),(690,592),(668,590)]],
      [[(410,566),(480,592),(578,640),(574,650),(476,606)],[(846,556),(778,584),(682,636),(686,646),(782,598)]],(58,62,104))
paste(L,I2[:,::-1].copy(),poly(S,[(1253-x,y) for x,y in mx],1.2),733,550,632,796,1.04)
# ── Lux shouts: angry eyes, one of them gold, fang out
for e in ([(368,690),(368,640),(400,590),(446,585),(450,640),(420,700)],[(885,690),(885,640),(850,590),(812,585),(806,640),(836,700)]): inpaint(X,poly(S,e),6)
for e in ([(442,636),(462,592),(520,578),(574,590),(604,640),(600,720),(570,756),(480,762),(430,745),(418,700)],[(672,650),(690,600),(740,580),(786,584),(822,622),(846,700),(828,748),(780,760),(710,756),(680,720)],[(575,745),(690,745),(690,882),(575,882)]): skin(X,e,(540,800))
g=XA.copy(); hs=cv2.cvtColor(g[...,:3],cv2.COLOR_RGB2HSV).astype(int); iris=poly(S,[(700,745),(715,735),(835,715),(835,820),(715,820),(700,790)])>0
hs[...,0]=np.where(iris&(hs[...,1]>(np.where(np.mgrid[:S[0],:S[1]][0]>775,75,125)))&(hs[...,2]>90),20,hs[...,0]); hs[...,2]=np.where(iris&(hs[...,1]>(np.where(np.mgrid[:S[0],:S[1]][0]>775,75,125)))&(hs[...,2]>90),np.minimum(255,hs[...,2]*1.08),hs[...,2]); g[...,:3]=cv2.cvtColor(np.clip(hs,0,255).astype("uint8"),cv2.COLOR_HSV2RGB)
el=[(355,692),(400,705),(480,715),(600,752),(590,790),(575,822),(480,836),(425,810),(395,770)]; er=[(668,750),(760,722),(860,685),(895,672),(870,735),(850,800),(780,822),(700,812)]
paste(X,g,poly(S,el,2),480,770,487,672,1.06); paste(X,g,poly(S,er,2),780,755,772,664,1.06)
paste(X,I2,poly(S,mx,1.2),520,550,632,815,1.22)
yy,xx=np.mgrid[:S[0],:S[1]]
ring=lambda cx,cy,rx,ry:((xx-cx)/rx)**2+((yy-cy)/ry)**2<=1
LUX=ring(628,131,264,70)&(yy<200); LUMI=ring(618,141,276,92)
def split(a,m):
    h=a.copy(); h[...,3]=np.where(m,h[...,3],0); return Image.fromarray(h)
split(X,LUX).save(TMP+"/haloLux.png")
h=np.array(Image.open(TMP+"/haloLux.png")); v=cv2.cvtColor(h[...,:3],cv2.COLOR_RGB2HSV).astype(int); v[...,0]=88; v[...,1]=v[...,1]*.72; v[...,2]=np.minimum(255,v[...,2]*1.12+8); h[...,:3]=cv2.cvtColor(v.astype("uint8"),cv2.COLOR_HSV2RGB); Image.fromarray(h).save(TMP+"/haloLumi.png")
rg=L[...,:3].astype(int); L[...,3]=np.where(LUMI&((yy<207)|((yy<240)&(rg[...,2]-rg[...,0]>75)&(rg[...,2]>185))),0,L[...,3]); L[...,3]=np.where((yy<222)&(yy>200)&((xx<530)|(xx>690))&(xx>380)&(xx<850)&(rg[...,1]-rg[...,0]>25),0,L[...,3])
X[...,3]=np.where(LUX|((yy<243)&(xx>595)&(xx<660)),0,X[...,3])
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
def trace(src,pts,name,ink,w=3):
    """cut src along pts, inking the edge so a cut through skin or cloth has a line too"""
    a=src.copy(); im=Image.fromarray(a[...,:3]).convert("RGB"); big=im.resize((im.width*2,im.height*2),Image.LANCZOS); d=ImageDraw.Draw(big); q=[(x*2,y*2) for x,y in pts]; d.line(q+q[:2],fill=ink,width=w*2,joint="curve")
    a[...,:3]=np.array(big.resize(im.size,Image.LANCZOS)); a[...,3]=255; piece(a,poly(a.shape,pts,.7),name)
# a hand lying over a heart, turned so its fingers hang down over an edge
H4=np.array(Image.open(B+"alt_model_art/lux/"+P+"lux_04_love.png").convert("RGBA"))
trace(H4,smooth([(252,905),(256,878),(272,862),(292,857),(310,855),(317,862),(311,872),(322,876),(345,876),(356,882),(354,892),(344,898),(362,901),(370,908),(366,916),(352,922),(368,924),(371,932),(364,941),(346,951),(318,962),(286,962),(262,946)]),"hand",(110,20,36))
Image.open(TMP+"/hand.png").rotate(-90,expand=True).save(TMP+"/hand.png")
XA4=np.array(Image.open(B+"alt_model_art/lux/"+P+"lux_06_angry.png").convert("RGBA")); L3=np.array(Image.open(B+"alt_model_art/lumi/"+P+"lumi_03_laugh.png").convert("RGBA"))
trace(XA4,[(697,1036),(720,1014),(770,988),(812,976),(836,975),(846,988),(856,1022),(864,1064),(900,1078),(935,1098),(956,1130),(960,1160),(950,1188),(925,1204),(880,1212),(820,1215),(765,1211),(736,1198),(722,1168),(732,1128),(724,1112),(712,1084)],"armLux",(22,8,18),4)
trace(L3,[(744,1040),(736,1000),(735,984),(755,966),(800,942),(840,922),(860,921),(872,938),(880,956),(915,955),(934,963),(944,984),(964,1030),(965,1046),(976,1084),(1004,1112),(1011,1136),(1008,1160),(996,1173),(950,1185),(870,1193),(800,1197),(794,1180),(786,1150),(786,1130),(770,1112),(752,1086),(750,1068),(760,1050)],"armLumi",(36,48,96),4)
for n in ("armLux","armLumi"): 
    a=np.array(Image.open(TMP+f"/{n}.png").rotate(180)); y=np.arange(a.shape[0])[:,None]      # the elbow end fades into the upper arm ending.js draws
    a[...,3]=(a[...,3]*np.clip((y-14)/46.,0,1)).astype("uint8"); Image.fromarray(a).save(TMP+f"/{n}.png")
# ── one sheet for the browser
K=900/1254; W=1900; sheet=Image.new("RGBA",(W,1160)); meta={}
def put(n,im,k,x,y,crop=None):
    im=im.crop(crop) if crop else im; q=im.resize((round(im.width*k),round(im.height*k)),Image.LANCZOS); sheet.paste(q,(x,y)); meta[n]=[x,y,q.width,q.height]
put("lux",Image.open(TMP+"/X.png"),K,0,0,(0,130,1254,1168)); put("lumi",Image.open(TMP+"/L.png"),K,950,0,(0,130,1254,1168))
put("haloLux",Image.open(TMP+"/haloLux.png"),K,0,760,(360,60,900,200)); put("haloLumi",Image.open(TMP+"/haloLumi.png"),K,400,760,(360,60,900,200))
put("hand",Image.open(TMP+"/hand.png"),1.4,0,880); put("armLux",Image.open(TMP+"/armLux.png"),.95,200,880); put("armLumi",Image.open(TMP+"/armLumi.png"),.95,500,880)
sheet=sheet.crop((0,0,1850,1140)); sheet.save(os.path.join(ROOT,"web","chase","climb.webp"),quality=90,method=6,alpha_quality=95); print(sheet.size,meta)
# ── the same angry face on her against the glass
W2=np.zeros((I.shape[0],1254,4),"uint8"); W2[:]=I[:,I.shape[1]-1254:]; ox=I.shape[1]-1254
G=lambda pts:[(x-ox,y) for x,y in pts]
def shift(src,mask,frm,to,k,rot=0):
    M=cv2.getRotationMatrix2D(frm,rot,k); M[:,2]+=(to[0]-ox-frm[0],to[1]-frm[1]); z=(W2.shape[1],W2.shape[0])
    q=cv2.warpAffine(src,M,z,flags=cv2.INTER_AREA); m=cv2.warpAffine(mask,M,z)[...,None]/255.; W2[...,:3]=(W2[...,:3]*(1-m)+q[...,:3]*m).astype("uint8")
for e,at in (([(1122,478),(1134,452),(1160,432),(1200,428),(1240,440),(1258,462),(1236,478),(1190,476),(1150,482),(1128,494)],(1306,474)),([(1364,452),(1384,424),(1420,404),(1460,402),(1486,418),(1496,432),(1488,446),(1450,446),(1400,450),(1376,460)],(1306,474)),([(1262,512),(1290,492),(1330,488),(1376,494),(1382,530),(1374,580),(1350,612),(1320,620),(1290,606),(1268,560)],(1320,480))): skin(W2,G(e),(at[0]-ox,at[1]))
shift(LA,poly(S,AL,2),(470,775),(1186,458),.66,-5); shift(LA,poly(S,AR,2),(790,775),(1444,434),.66,16)
shift(I2[:,::-1].copy(),poly(S,[(1253-x,y) for x,y in mx],1.2),(733,550),(1322,560),1.0,5)
brows(W2,[G([(1140,392),(1180,362),(1246,344),(1250,356),(1186,376),(1146,402)]),G([(1370,340),(1420,336),(1470,348),(1468,360),(1420,350),(1372,354)])],
      [G([(1136,376),(1190,384),(1262,414),(1260,424),(1188,398)]),G([(1484,360),(1430,374),(1360,410),(1363,419),(1434,388)])],(58,62,104))
for q in ([(1106,464),(1130,463),(1130,479),(1106,479)],[(1500,422),(1530,422),(1530,448),(1500,448)]): span(W2,poly(W2.shape,G(q))>127)      # corners of the old smile
I[:,ox:,:3]=W2[...,:3]; Image.fromarray(I).save(os.path.join(ROOT,"web","chase","impact.webp"),quality=90,method=6,alpha_quality=95)
