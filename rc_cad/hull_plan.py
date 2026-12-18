"""Single-valued starboard sections, explicit guard policy, all lengths in mm."""
import math
from .plan import need, numbers
from .complex_plan import resample


def rank_sections(rows, pool):
    """Greedy chord residual of chine Y/Z and keel Z. Only candidates participate."""
    ids = sorted(pool, key=lambda n: rows[n][0])
    need(len(ids) >= 2 and all(rows[a][0] < rows[b][0] for a,b in zip(ids,ids[1:])), 'candidate X')
    def vector(n):
        x,y,z,h = rows[n]
        return y,z,h[0]
    chosen = [ids[0],ids[-1]]
    history = []
    while len(chosen) < len(ids):
        scores = {}
        for a,b in zip(chosen,chosen[1:]):
            lo,hi = rows[a][0],rows[b][0]
            for n in ids:
                if lo < rows[n][0] < hi:
                    t = (rows[n][0]-lo)/(hi-lo)
                    scores[n] = math.dist(vector(n), [(1-t)*l+t*r for l,r in zip(vector(a),vector(b))])
        chosen.append(max(scores,key=scores.get))
        chosen.sort(key=lambda n: rows[n][0])
        history.append(dict(scores=scores,stations=chosen[:]))
    return history


def protected_profile(points, guide, slope=None, *, spacing=.2, clearance=.45):
    """Keep all supplied landmarks, add arc midpoint and local seam protection."""
    middle = resample(guide,16)[8]
    row = sorted(points+[middle])
    if slope is None:
        for p in resample(guide,32)[1:3]:
            if min(abs(p[0]-q[0]) for q in row)>clearance:
                row.append(p)
    else:
        dy = min(spacing,row[1][0]*.45)
        row.append([dy,row[0][1]+dy*slope])
    row.sort()
    return dict(yz=row,mid=row.index(middle))


def states(step):
    z = [0]*3
    return dict(base=z,keel=[step,0,0],undoK=z,width=[0,step,0],undoW=z,
                height=[0,0,step],undoH=z,negative=[-step]*3,reset=z,
                combo=[step]*3,reopen=[step]*3,restore=z)


def prepare_hull(p):
    keys = 'version unit sections xs extra edit fade step stitch limits targets common'.split()
    need(set(p)==set(keys) and p['unit']=='mm','v5 fields or units')
    xs,ids = p['xs'],list(p['sections'])
    need(len(ids)>=3 and all(isinstance(k,str) and k in xs for k in ids),'sections')
    need(numbers(list(xs.values()),len(xs)) and len(set(xs.values()))==len(xs),'X')
    ids.sort(key=xs.get)
    need(xs[ids[0]]==min(xs.values()) and xs[ids[-1]]==max(xs.values()),'check range')
    need(p['edit'] in ids[1:-1],'edit station')
    need(numbers(p['fade'],2) and 0<=p['fade'][0]<p['fade'][1],'fade')
    need(numbers([p['step'],p['stitch']],2) and min(p['step'],p['stitch'])>0,'edit or stitch')
    limits=p['limits']
    need(set(limits)==set('width common rms peak cy cz input tol'.split()) and
         numbers(list(limits.values()),8) and min(limits.values())>0,'limits')
    need(set(p['targets'])==set(xs) and p['common'] and set(p['common'])<=set(xs)-set(ids)
         and len(set(p['common']))==len(p['common']),'evaluation groups')
    arr,mid=[],[]
    for n in xs:
        target=p['targets'][n]
        need(len(target)>=2 and all(numbers(q,2) for q in target) and target[0][0]==0 and
             all(a[0]<b[0] for a,b in zip(target,target[1:])),'height targets + chine')
    for n in ids:
        s=p['sections'][n]
        row,i=s['yz'],s['mid']
        need(all(numbers(q,2) for q in row) and type(i)==int and 0<i<len(row)-1,'middle')
        need(row[0][0]==0 and all(a[0]<b[0] for a,b in zip(row,row[1:])), 'section Y')
        if n==p['edit']:
            need(row[i][0]>=p['fade'][1]>row[1][0] and
                 min([row[-1][1],row[-1][0]-row[-2][0]]+[z for y,z in row if y<p['fade'][1]])>p['step'],'dimension range')
        arr.append([[xs[n],*pt] for pt in row])
        mid.append(i)
    need(all(numbers(q,3) and min(xs.values())<q[0]<max(xs.values()) and q[1]>0
             for q in p['extra']),'chine guards')
    rail=sorted([a[-1] for a in arr]+p['extra'])
    need(all(a[0]<b[0] for a,b in zip(rail,rail[1:])),'duplicate rail X')
    return dict(p,ids=ids,profiles=arr,middle=mid,station=ids.index(p['edit']),
                chine=[rail.index(a[-1]) for a in arr],commands=states(p['step']))


def feature_profile(row, landmarks=3, segments=16):
    """Lower to upper, align the width maximum and optional diagonal supports."""
    need(landmarks in (3,5) and segments>0 and segments%(landmarks-1)==0,'feature budget')
    m=max(range(len(row)),key=lambda i:row[i][0])
    need(0<m<len(row)-1,'width extremum')
    ids=[0,m,len(row)-1]
    if landmarks==5:
        a=max(range(m),key=lambda i:row[i][0]-row[i][1])
        b=max(range(m,len(row)),key=lambda i:sum(row[i]))
        need(0<a<m<b<len(row)-1,'collapsed supports')
        ids=[0,a,m,b,len(row)-1]
    stride=segments//(landmarks-1)
    points=[row[0]]
    for a,b in zip(ids,ids[1:]):
        points.extend(resample(row[a:b+1],stride)[1:])
    return points,list(range(0,segments+1,stride))


def minimum_case(cases,*,rms,peak,chine,contact):
    """Choose among measured half skins, never infer CAD accuracy from chord loss."""
    def passed(m):
        return not m['missing'] and m['count']>0 and m['rms']<=rms and m['peak']<=peak and max(m['cy'],m['cz'])<=chine
    def valid(q):
        if not q.get('healthy'):
            return False
        t=q['train']
        return (passed(q['common']) and passed(q['unused']) and t['count']>0 and not t['missing']
                and max(t['peak'],t['cy'],t['cz'])<=contact)
    eligible=[k for k,q in cases.items() if valid(q)]
    need(eligible,'no qualified case')
    return sorted(eligible,key=lambda k:(len(cases[k]['stations']),cases[k]['common']['peak'],cases[k]['common']['rms']))
