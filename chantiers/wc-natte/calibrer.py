import numpy as np, json
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
W,H=1512,2016
# monde : X droite (0 = joint central des carreaux), Y vers le fond (0 = 1er joint), Z haut
T=[(-.6,0,280,1648),(-.3,0,510,1643),(0,0,744,1638),(.3,0,978,1632),(-.9,.3,181,1430),(-.6,.3,370,1428),(-.3,.3,557,1424),(0,.3,744,1421),(.3,.3,927,1418),(-.9,.6,275,1287),(-.6,.6,435,1284),(-.3,.6,590,1282),(0,.6,744,1279),(.3,.6,900,1276),(-.6,.9,478,1182),(-.3,.9,610,1180),(0,.9,743,1177),(.3,.9,870,1174),(-.6,1.2,512,1102),(-.3,1.2,625,1101),(0,1.2,741,1098),(.3,1.2,857,1097),(-.6,1.5,535,1043),(-.3,1.5,640,1043),(0,1.5,741,1041),(.3,1.5,843,1038),(0,1.8,741,990)]
G={0:[(60,1490),(265,1255),(350,1150),(440,1040)],1:[(30,1600),(200,1370),(300,1250),(350,1170),(448,1000)],2:[(25,1530),(100,1430),(205,1285),(300,1160),(425,995)]}
D={0:[(905,1050),(950,1170),(1000,1360),(1050,1510),(1100,1680)],1:[(955,1000),(1000,1120),(1050,1260),(1100,1370),(1150,1500),(1200,1660),(1250,1790)],2:[(1000,1160),(1045,1275),(1110,1415),(1205,1625)]}
CG={0:(437,1040),1:(448,1000),2:(425,995)}; CD={0:(670,1045),1:(695,998),2:(675,992)}; BK={0:(760,1018),1:(750,968),2:(743,964)}; FR={0:(640,1955),1:(640,2003),2:(640,1985)}
RU=[(-.4,557),(-.3,622),(-.2,686),(-.1,749),(0,813),(.1,877),(.2,942),(.3,1006),(.4,1072)]
def proj(c,f,P,k1=0):
    P=np.atleast_2d(P); r=R.from_rotvec(c[:3]).as_matrix(); q=(P-c[3:6])@r.T; x,y=q[:,0]/q[:,2],q[:,1]/q[:,2]; d=1+k1*(x*x+y*y)
    return np.c_[W/2+f*x*d,H/2+f*y*d]
def inv(c,f,p,k1=0):
    p=np.atleast_2d(p).astype(float); u=(p-[W/2,H/2])/f; x=u.copy()
    for _ in range(12): x=u/(1+k1*(x**2).sum(1))[:,None]
    r=R.from_rotvec(c[:3]).as_matrix(); d=np.c_[x,np.ones(len(x))]@r; t=-c[5]/d[:,2]; return c[3:6]+d*t[:,None]
def res(v,full=False):
    f=v[0]*1000;k=v[1]; C=[v[2+6*i:8+6*i] for i in range(3)]; xg,xd,yc,yb,xc,yf,xr,yr=v[20:28]; o=[]
    a=np.array(T); o.append((proj(C[2],f,np.c_[a[:,:2],np.zeros(len(a))],k)-a[:,2:]).ravel())
    for i in range(3):
        def pt(p,x=None,y=None):
            q=inv(C[i],f,p,k)[0]; q2=np.array([q[0] if x is None else x,q[1] if y is None else y,0]); return proj(C[i],f,q2,k)[0]-p
        for p in G[i]: o.append(pt(p,x=xg))
        for p in D[i]: o.append(pt(p,x=xd))
        o.append(pt(CG[i],x=xg,y=yc)); o.append(pt(CD[i],x=xc,y=yc)); o.append(pt(BK[i],y=yb)); o.append(pt(FR[i],y=yf)*.3)
    for d,x in RU: o.append(proj(C[1],f,[xr+d,yr,0],k)[0]-(x,1503))
    o=np.concatenate(o); return o
# départ : caméra à 1.5 m, devant, inclinée
def pose(x,y,z,pitch): # axes caméra : x droite, y bas, z avant
    p=np.radians(pitch); fw=[0,np.cos(p),-np.sin(p)]; dn=[0,-np.sin(p),-np.cos(p)]; return np.r_[R.from_matrix(np.array([[1,0,0],dn,fw])).as_rotvec(),x,y,z]
best=None
for f in (.8,1.0,1.3):
  for pi in (35,50):
    v0=np.r_[f,0,pose(0,-.9,1.5,pi),pose(0,-.9,1.5,pi),pose(0,-.9,1.5,pi),-1.05,.6,1.75,2,-.2,-.3,.1,.2]
    try: s=least_squares(res,v0,loss='soft_l1',f_scale=3,max_nfev=300)
    except Exception as e: print(e); continue
    print(f,pi,s.cost)
    if best is None or s.cost<best.cost: best=s
v=best.x; r=res(v); print('rms',np.sqrt((r**2).mean()),'max',abs(r).max(),'f',v[0]*1000,'k',v[1]); print('salle',v[20:].round(3)); 
for i in range(3): print(i,v[2+6*i:8+6*i].round(3))
print('rms carreaux',np.sqrt((r[:54]**2).mean()))
json.dump(dict(f=v[0]*1000,k=v[1],cams=[list(v[2+6*i:8+6*i]) for i in range(3)],salle=list(v[20:])),open('cal.json','w'))
