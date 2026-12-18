"""Explicit longitudinal transition plans. Units mm; station indices start at zero."""
from .plan import need,numbers

def prepare_transition(p):
    required=set("version unit profiles joint vertical edit_index delta_y_mm angle_limit_deg".split())
    need(required<=set(p)<=required|{'outer_offset_mm','trim'} and p['unit']=='mm','transition keys or unit')
    rows=p['profiles']
    need(isinstance(rows,list) and len(rows)>=3,'profiles')
    n=len(rows)
    ids=p['joint']
    need(isinstance(ids,list) and len(ids)==n,'joint count')
    for i,(row,c) in enumerate(zip(rows,ids)):
        need(isinstance(row,list) and type(c)==int and 1<=c<len(row)-1 and all(numbers(v,3) for v in row),'joint index or xyz')
        need(all(x==row[0][0] and y>=0 for x,y,z in row) and row[0][1]==row[-1][1]==0 and row[c][1]>0,'half section')
        need(all(a[2]<b[2] for a,b in zip(row,row[1:])),'Z order')
        need(not i or row[0][0]>rows[i-1][0][0]+1e-4,'X order')
    v=p['vertical']
    need(isinstance(v,list) and len(v)>=2 and all(type(i)==int for i in v)
         and v==list(range(n-len(v),n)) and len(v)<n,'vertical suffix')
    i=p['edit_index']
    dy=p['delta_y_mm']
    need(type(i)==int and 0<=i<n and numbers([dy],1) and dy!=0 and rows[i][ids[i]][1]+dy>0,'edit')
    limit=p['angle_limit_deg']
    need(numbers([limit],1) and 0<limit<90,'angle limit')
    if 'outer_offset_mm' in p:
        off=p['outer_offset_mm']
        need(numbers([off],1) and off>max(0,dy),'outer offset')
    if 'trim' in p:
        t=p['trim']
        need('outer_offset_mm' in p and isinstance(t,dict) and set(t)=={'z_mm','split_x_mm','sequences'},'trim fields')
        x=t['split_x_mm']
        need(numbers([x],1) and rows[0][0][0]+.001<x<rows[-1][0][0]-.001,'split X')
        seq=t['sequences']
        need(isinstance(seq,list) and all(isinstance(s,list) and s and numbers(s,len(s)) for s in seq),'sequences')
        heights=[t['z_mm']]+[h for s in seq for h in s]
        need(numbers(heights,len(heights)) and all(row[0][2]<h<row[-1][2] for row in rows for h in heights),'cut height')
    return dict(p,ids=ids)

def master_rows(j):
    return [row[c] for row,c in zip(j['profiles'],j['joint'])]

def stages(j):
    """name, source archive, operation, trim height, rail displacement."""
    dy=j['delta_y_mm']
    yield 'skin',None,'skin',None,0
    yield 'rail','skin','skin',None,dy
    if 'outer_offset_mm' not in j:return
    yield 'follower','skin','follow',None,0
    yield 'follow_edit','follower','follow',None,dy
    yield 'follow_back','follow_edit','follow',None,0
    if 'trim' not in j:return
    t=j['trim']
    yield 'trim','follower','trim',t['z_mm'],0
    yield 'trim_rail','trim','trim',t['z_mm'],dy
    for i,seq in enumerate(t['sequences']):
        prev='trim'
        for k,z in enumerate(seq):
            name=f'cut_{i}_{k}'
            yield name,prev,'trim',z,0
            prev=name
