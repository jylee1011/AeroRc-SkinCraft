"""Shared design acceptance thresholds, independent of Fusion."""
import math
from .plan import need
def evaluate(xs,rows,base,policy):
    need(len(xs)==len(rows)==len(base)>128,'envelope count')
    need(all(len(row)==5 and all(map(math.isfinite,row)) for row in rows+base),'invalid envelope')
    gap,x=min((q[4],u) for u,q in zip(xs,rows))
    stats={}
    for i,k in enumerate(['right','left','bottom','top']):
        ds=[a[i]-b[i] for a,b in zip(rows,base)]
        m=max(range(len(xs)),key=lambda n:abs(ds[n]))
        stats[k]=dict(rms=math.sqrt(sum(v*v for v in ds)/len(ds)),peak=abs(ds[m]),signed=ds[m],x=xs[m])
    return dict(gap=gap,gapX=x,above=gap>policy['gap'],outline=all(s['peak']<=policy['peak']+1e-6 and s['rms']<=policy['rms']+1e-6 for s in stats.values()),curves=stats)



def grid(j):
    a,b=min(j['xs'].values()),max(j['xs'].values())
    return sorted(set([a+(b-a)*k/128 for k in range(129)]+list(j['xs'].values())))

