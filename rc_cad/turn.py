"""T41 single peak policy. All units mm."""
from math import isfinite

def recovery(ys):
    high=ys[0]
    loss=0
    for y in ys:
        high=max(high,y)
        loss=max(loss,high-y)
    return loss

def trend(j,pts,width):
    if len(pts)<3 or not all(isfinite(v) for p in pts for v in p):
        raise ValueError('invalid samples')
    ys=[p[1] for p in pts]
    k=ys.index(max(ys))
    dx=pts[k][0]-j['xs'][j['apex']]
    before=recovery(ys[:k+1])
    after=recovery(ys[k:][::-1])
    excess=ys[k]-width/2
    step=min(b[0]-a[0] for a,b in zip(pts,pts[1:]))
    return dict(dx=dx,excess=excess,before=before,after=after,minX=step,
                valid=step>0 and 0<k<len(ys)-1 and abs(dx)<=j['policy']['band'] and excess<=1e-6
                and max(before,after)<=.001)

