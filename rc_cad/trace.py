"""Optional offline image processing. Pixel seeds run toward decreasing image X."""
import numpy as np
def follow(pix,start,tip):
    x,y=start
    if x<=tip[0] or y==tip[1]:
        raise ValueError('split into non-horizontal leftward spans')
    if min(x,tip[0],y,tip[1])<6 or x+6>=pix.shape[1] or max(y,tip[1])+6>=pix.shape[0]:
        raise ValueError('seed margin')
    sign=np.sign(tip[1]-y)
    size=x-tip[0]+abs(tip[1]-y)
    slices=np.append(np.arange(0,size,5),size)
    prev=np.array([0]);cost=np.zeros(1);hist=[]
    for k,s in enumerate(slices[1:],1):
        a=np.arange(max(0,s-abs(tip[1]-y)-6),min(s+15,x-tip[0]+6)+1)
        b=a if s<size else np.array([x-tip[0]])
        step=np.arange(-1,8)
        col=b[:,None]-step-prev[0]
        valid=(col>=0)&(col<len(prev))
        col=col.clip(0,len(prev)-1)
        val=cost[col]+.002*(step-2.5)**2
        if k>1:val+=.08*(step-speed[col])**2
        val[~valid]=np.inf
        idx=col[np.arange(len(b)),val.argmin(axis=1)]
        speed=b-prev[idx]
        cost=val.min(axis=1)+pix[y+sign*(s-b),x-b]/100
        hist.append((b,idx,s))
        prev=b
    if not np.isfinite(cost[0]):
        raise ValueError('no reachable path')
    j=0;pts=[]
    for b,idx,s in reversed(hist):
        pts.append([x-b[j],y+sign*(s-b[j])])
        j=idx[j]
    return [start]+pts[::-1]



def pixels(path,blur=1,cutoff=0):
    from PIL import Image,ImageFilter,ImageOps
    with Image.open(path) as image:
        im=image.convert('L')
        if cutoff:
            im=ImageOps.autocontrast(im,cutoff=cutoff)
        return np.array(im.filter(ImageFilter.GaussianBlur(blur)))


def trace(pix,lower,upper=None):
    def branch(seeds):
        if len(seeds)<2:
            raise ValueError('missing endpoints')
        path=[seeds[0]]
        for a,b in zip(seeds,seeds[1:]):
            path.extend(follow(pix,a,b)[1:])
        return path
    path=branch(lower)
    if upper:
        if tuple(upper[-1])!=tuple(lower[-1]):
            raise ValueError('tip mismatch')
        path.extend(branch(upper)[-2::-1])
    r=np.array([np.convolve(np.pad(c,2,mode='edge'),[.2]*5,'valid') for c in np.array(path).T]).T
    r[[0,-1]]=np.array(path)[[0,-1]]
    return r


def calibrate(path,origin,scale,skew=0,clip=None):
    """Straighten scanner skew. Clip two branches or anchor a single keel."""
    if scale<=0:
        raise ValueError('scale')
    x,y=path.T
    u=origin[0]-x
    v=origin[1]-y
    if clip is None:
        u=u-skew*v
        u[0]=0
        row=np.stack([u,v+skew*u],1)
        if np.any(np.diff(u)<=0):
            raise ValueError('ambiguous Y, review anchors')
    else:
        row=np.stack([u-skew*v,v+skew*u],1)
        idx=np.where(row[:,0]>=clip)[0]
        if not len(idx) or idx[0]==0 or idx[-1]==len(row)-1 or np.any(np.diff(idx)!=1):
            raise ValueError('ambiguous clipping')
        i,j=idx[[0,-1]]
        def cut(k,l):
            return row[k]+(clip-row[k,0])/(row[l,0]-row[k,0])*(row[l]-row[k])
        row=np.vstack([cut(i-1,i),row[i:j+1],cut(j+1,j)])
    return (row*scale).tolist()


def guided(a,im,threshold=135):
    """Manual polyline with local normal search for dark ink."""
    import math
    if len(a)<2 or any(min(x,y)<8 or x>=im.shape[1]-8 or y>=im.shape[0]-8 for x,y in a):
        raise ValueError('guide margin')
    hits=[]
    for p,q in zip(a,a[1:]):
        l=math.dist(p,q)
        if not l:
            raise ValueError('duplicate guide')
        norm=np.array([q[1]-p[1],p[0]-q[0]])/l
        for x in np.linspace(p,q,math.ceil(l/2),endpoint=False):
            pts=x+np.arange(-8,9)[:,None]*norm
            u,v=np.rint(pts).astype(int).T
            dark=im[v,u]<threshold
            if dark.any():
                weights=np.exp(-np.arange(-8,9)**2/40)*dark
                hits.append(np.average(pts,axis=0,weights=weights))
            else:hits.append(x)
    hits.append(a[-1])
    data=np.array(hits)
    # Filter line thickness and small intersections.
    return np.array([np.convolve(np.pad(c,4,mode='edge'),[1/9]*9,mode='valid') for c in data.T]).T

