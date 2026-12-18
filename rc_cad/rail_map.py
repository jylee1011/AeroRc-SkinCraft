"""Singly matched 3D fit points for ordered half sections. Units are mm."""
from math import dist, isfinite
def identify(data,stations,rails,tolerance=.001):
    rows=[]
    for k in rails:
        rp=data[k]['points']
        used=set()
        links={}
        for j,s,i,linked in data[k]['links']:
            if not linked or j in links:raise ValueError('invalid existing reference '+k)
            links[j]=(s,i)
        for s in stations:
            sp=data[s]['points']
            pairs=[(dist(p,q),i,j) for i,p in enumerate(sp) for j,q in enumerate(rp)
                   if dist(p,q)<=tolerance]
            if len(pairs)!=1:raise ValueError(f'{s} {k}: {len(pairs)} candidates')
            gap,i,j=pairs[0]
            if j in used:raise ValueError('reused rail point '+k)
            if j in links and links[j]!=(s,i):raise ValueError('wrong source '+k)
            used.add(j)
            rows.append(dict(rail=k,station=s,profile=i,node=j,gap=gap,existing=j in links))
        if used!=set(range(len(rp))) or not set(links)<=used:raise ValueError('unmapped points '+k)
    if len(set((r['station'],r['profile']) for r in rows))!=len(rows):
        raise ValueError('shared section point')
    return rows

RAILS=('Lower','Upper','Side')
def match(data,job,tol=.001):
    names=job['profiles']
    if not names or not isfinite(tol) or tol<=0 or job.get('width'):
        raise ValueError('requires positive tolerance, profiles and no width guides')
    for key in (*names,*RAILS):
        if any(len(p)!=3 or not all(map(isfinite,p)) for p in data[key]['points']):
            raise ValueError('invalid coordinates '+key)
    if job['rails']!=3 or len(names)!=len(set(names)):raise ValueError('three rails and unique stations required')
    clean=dict(data)
    extras={}
    original={}
    for k in RAILS:
        row=data[k]
        points=row['points']
        extra={}
        for p in job.get(k,[]):
            ids=[j for j,q in enumerate(points) if dist(p,q)<=tol]
            if len(ids)!=1 or ids[0] in extra:raise ValueError('ambiguous guide '+k)
            if any(dist(points[ids[0]],q)<=tol for s in names for q in data[s]['points']):
                raise ValueError('guide collides with section '+k)
            extra[ids[0]]=p
        extras[k]=sorted(extra)
        kept=original[k]=[i for i in range(len(points)) if i not in extra]
        if any(j not in kept for j,*_ in row['links']):raise ValueError('unexpected linked guide')
        clean[k]=dict(points=[points[j] for j in kept],
            links=[[kept.index(j),s,i,l] for j,s,i,l in row['links']])
    pairs=identify(clean,names,RAILS,tol)
    for p in pairs:p['node']=original[p['rail']][p['node']]
    return pairs,extras
