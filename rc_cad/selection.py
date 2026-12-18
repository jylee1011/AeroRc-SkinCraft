import math,itertools
def turns(row):
    v=[(q[1]-p[1],q[2]-p[2]) for p,q in zip(row,row[1:])]
    return {j:math.degrees(math.atan2(x*vz-z*vx,x*vx+z*vz)) for j,((x,z),(vx,vz)) in enumerate(zip(v,v[1:]),1)}
def locks(row,mode,mandatory=(),threshold=8):
    keep={0,len(row)-1,*mandatory}
    t=turns(row)
    if mode in 'TWQRV':
        sign=1 if sum(t.values())>=0 else -1
        keep.update(j for j,a in t.items() if sign*a<=-threshold)
    if mode in 'RV':
        mid=(row[0][2]+row[-1][2])/2
        keep.update(j for j,a in t.items() if abs(a)>=35 and row[j][2]>mid)
    if mode in 'WQV':
        keep.add(max(range(len(row)),key=lambda j:row[j][1]))
    return keep
def segdist(p,a,b):
    dy,dz=b[0]-a[0],b[1]-a[1]
    den=dy*dy+dz*dz
    t=max(0,min(1,((p[0]-a[0])*dy+(p[1]-a[1])*dz)/den)) if den else 0
    return math.hypot(p[0]-a[0]-dy*t,p[1]-a[1]-dz*t)
def choose(row,count,keep,trial=None):
    if not len(keep)<=count<=len(row):raise ValueError('protected point budget')
    ids=set(range(len(row)))
    if trial:
        choices=(sorted(keep.union(c)) for c in itertools.combinations(sorted(ids-keep),count-len(keep)))
        return min(choices,key=trial)
    keep=set(keep)
    def err(i):
        a=row[max(j for j in keep if j<i)]
        b=row[min(j for j in keep if j>i)]
        return segdist(row[i][1:],a[1:],b[1:])
    while len(keep)<count:keep.add(max(sorted(ids-keep),key=err))
    return sorted(keep)


def upper_reverse(row,mandatory=(),threshold=8):
    """Post-test hypothesis for ordered bottom-to-top half sections."""
    widest=max(range(len(row)),key=lambda j:row[j][1])
    return {0,len(row)-1,*mandatory}|{i for i in locks(row,'T',threshold=threshold) if i>widest}
