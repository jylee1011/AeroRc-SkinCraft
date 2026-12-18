"""Independent symmetric panels, positive Y half-span targets in mm."""
from math import isfinite


def positive(x):
    return type(x) in (float, int) and isfinite(x) and x > 0


def contract(spec, steps):
    w = spec['wing']
    if not isinstance(w, dict) or not {'role','intent'} <= set(w) <= {'role','intent','half_spans_mm','dynamic','left'}:
        raise ValueError('wing fields')
    role = w['role']
    if not isinstance(role, str) or role not in spec.get('roles', {}):
        raise ValueError('wing tip role required')
    tip = spec['roles'][role].get('station')
    if (spec['axis'] != 'y' or spec['mirror'] or not tip or
            any(min(s.values()) < 0 or s[tip] != max(s.values()) for s in steps)):
        raise ValueError('wing requires independent panels and outer positive Y station')
    values = [s[tip] for s in steps]
    if w['intent'] == 'envelope':
        values = w.get('half_spans_mm', values)
    elif w['intent'] != 'station' or 'half_spans_mm' in w:
        raise ValueError('choose station or envelope, only envelope takes half_spans_mm')
    if not isinstance(values, list) or len(values) != len(steps) or not all(map(positive, values)):
        raise ValueError('positive half-spans required for source and every edit')
    rule = dict(role=role, intent=w['intent'], targets_mm=values)
    if type(w.get('dynamic', False)) is not bool:
        raise ValueError('dynamic must be boolean')
    if w.get('dynamic'):
        rule['dynamic'] = True
    if 'left' in w:
        refs = w['left']
        if (not w.get('dynamic') or not isinstance(refs, dict) or set(refs) != {'projection','offset'}
                or not all(isinstance(v,str) and v.strip() and v != spec['roles'][role][k]
                           for k,v in refs.items())):
            raise ValueError('left requires dynamic and distinct projection and offset names')
        rule['left'] = dict(refs)
    return rule


def reference_errors(match, role):
    if match['status'] != 'unique':
        return ['left-body:'+match['status']]
    row = match['roles'][role]
    errors = []
    if row.get('face') != 'ok' or not row.get('lineage'):
        errors.append('left-face:'+role)
    if row.get('edge') != 'ok' or not all(row.get(k) for k in ('link','reference')):
        errors.append('left-edge:'+role)
    return errors


def assess(rows, positions, rule, index):
    target = rule['targets_mm'][index]
    intent = rule['intent']
    errors = []
    result = dict(intent=intent, target_mm=target, errors=errors)
    sides = ('left','right')
    for side in sides:
        if rows[side]['candidates'] != 1:
            errors.append('wing-panel:'+side)
    if not rows['distinct']:
        errors.append('wing-pair')
    if errors:
        return result
    for side in sides:
        row = rows[side]
        station = row['station_mm']
        extent = row['envelope_mm']
        if len(station) != 2 or not all(map(positive, [*station, extent])):
            raise ValueError('invalid wing measurement')
        values = station if intent == 'station' else [extent]
        delta = [x-target for x in values]
        result[side] = dict(errors_mm=delta)
        if max(map(abs,delta)) >= .001:
            errors.append('wing-'+intent+':'+side)
        sections = row['sections']
        if set(sections) != set(positions):
            errors.append('wing-sections:'+side)
        for k, y in positions.items():
            a = sections.get(k)
            if not a or a['n'] <= 0 or a['hits'] != a['n'] or len(a['y']) != 2 or not all(
                    abs(v-y) < .001 for v in a['y']):
                errors.append('wing-skin:'+side+':'+k)
    left, right = [rows[s]['envelope_mm'] for s in sides]
    result.update(span_mm=left+right, asymmetry_mm=abs(left-right))
    if result['asymmetry_mm'] >= .001:
        errors.append('wing-asymmetry')
    return result
