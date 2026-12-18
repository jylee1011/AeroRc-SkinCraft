"""Evaluate geometric samples after reopening. Distances are in mm."""
from statistics import mean
from .selection import segdist
from .plan import need

def distance(point,poly):
    return min(segdist(point,a,b) for a,b in zip(poly,poly[1:]))

def stats(values):
    return dict(n=len(values),mae=mean(values),peak=max(values)) if values else None

def evaluate(job,raw,edited=False):
    need(raw['healthy'] and raw['bodies']==1 and raw['roles']==[len(job['profiles']),job['rails']],"failed loft or selection")
    at={r[0]:r for r in raw['checks']}
    need(sorted(at)==job['check_x'],"missing cuts")
    residuals=[]
    for x,view,target in job['checks']:
        actual=at[x][{'upper':1,'lower':2,'width':3,'top':3,'belly':3}[view]]
        residuals.append(dict(x=x,view=view,target=target,actual=actual,error=actual-target))
    errors={'selected':[],'omitted':[],'held':[]}
    for n,row in job['sections'].items():
        for i,(_,y,z) in enumerate(row):
            if edited and n==job['profiles'][0] and i==job['ids'][n][1]:z+=job['edit_mm']
            label='held' if n not in job['ids'] else ('selected' if i in job['ids'][n] else 'omitted')
            errors[label].append(distance((y,z),raw['sections'][n]))
    need(max(errors['selected'])<.01,"selected point misses actual surface")
    return dict(silhouette=stats([abs(r['error']) for r in residuals]),residuals=residuals,
                **{name:stats(v) for name,v in errors.items()})
