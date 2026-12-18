"""Project folders for editable RC aircraft. Run with Python 3.12."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import zipfile

from rc_cad import __version__, prepare
from rc_cad.__main__ import check, read
from rc_cad.closure_plan import validate_recipe

home=Path(__file__).resolve().parent
release='1.0.0'
examples=('bell','a4f','f104','f4u','mig15')

def save(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf8')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def files(folder):
    return {f.relative_to(folder).as_posix():sha(f) for f in sorted(folder.rglob('*'))
            if f.is_file() and '__pycache__' not in f.parts}

def validate(path):
    spec=read(path)
    prepare(spec)
    if not spec.get('layout',{}).get('required'):
        raise ValueError('declare required exterior roles in layout.required')
    return spec

def integrity():
    for name,digest in read(home/'SHA256.json').items():
        if sha(home/name)!=digest:
            raise ValueError('modified release file: '+name)

def verify(run):
    record=read(run/'record.json')
    if record['status']!='checked' or files(run/'cad')!=record['files']:
        raise ValueError('incomplete or changed CAD output')
    result=check(run/'cad')
    if result['stage']!=record['stage'] or result.get('warnings'):
        raise ValueError('unexpected CAD stage or warnings')
    return record

def main():
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='action',required=True)
    commands.add_parser('doctor')
    for action in ['init','validate','preview','close','list','verify','export']:
        p=commands.add_parser(action)
        p.add_argument('project',type=Path)
        if action=='init':
            p.add_argument('--example',choices=examples,required=True)
        if action in ('verify','close','export'):
            p.add_argument('run')
    args=parser.parse_args()
    action=args.action
    integrity()
    if action=='doctor':
        for key in examples:
            spec=validate(home/'examples'/(key+'.json'))
            recipe=home/'examples'/(key+'-close.json')
            if recipe.exists():
                validate_recipe(read(recipe),spec['layout']['required'])
        print('AeroRc-SkinCraft',release,__version__,'5 examples checked offline')
        return
    folder=args.project.resolve()
    if folder.is_relative_to(home):
        raise ValueError('choose a project outside the tool directory')
    if action=='init':
        folder.mkdir(parents=True,exist_ok=False)
        for sub in ['references','design','runs','exports']:
            (folder/sub).mkdir()
        source=home/'examples'
        shutil.copyfile(source/(args.example+'.json'),folder/'design/layout.json')
        recipe=source/(args.example+'-close.json')
        if recipe.exists():
            shutil.copyfile(recipe,folder/'design/close.json')
        shutil.copyfile(home/'BRIEF.md',folder/'DESIGN.md')
        save(folder/'project.json',dict(project_id=uuid.uuid4().hex,template=args.example,
                                        created_with=release,unit='mm'))
        print(folder)
        return
    if not (folder/'project.json').is_file():
        raise ValueError("missing project.json - restore the entire project or use init in a new folder")
    project=read(folder/'project.json')
    runs=folder/'runs'
    if action=='list':
        for d in sorted(runs.iterdir()):
            if d.is_dir():
                print(d.name,read(d/'record.json')['status'] if (d/'record.json').exists() else 'incomplete')
        return
    source=folder/'design/layout.json'
    if action=='validate':
        print(validate(source)['layout']['required'])
        return
    parent=None
    if hasattr(args,'run'):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',args.run):
            raise ValueError('invalid run ID')
        parent=runs/args.run
        record=verify(parent)
        if action=='verify':
            print(record['stage'],parent/'cad/layout.f3d')
            return
        if action=='export':
            dest=folder/'exports'/(args.run+'.zip')
            members=['layout.f3d','view.png','plan.png','front.png','side.png']
            with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
                for name in members:
                    z.write(parent/'cad'/name,name)
                z.writestr('delivery.json',json.dumps(dict(stage=record['stage'],run=args.run,
                           release=record['release'],files={n:record['files'][n] for n in members}),indent=2))
            if record['stage']=='preview':
                print('Preview delivery: may contain open surfaces.')
            print(dest)
            return
        if record['stage']!='preview':
            raise ValueError('close requires a preview run')
        source=parent/'cad'
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run=runs/(stamp+'-'+action+'-'+uuid.uuid4().hex[:6])
    run.mkdir()
    entry=dict(project_id=project['project_id'],release=release,engine=__version__,utc=stamp,
               distribution=sha(home/'SHA256.json'),status='started',action=action,
               parent=parent.name if parent else None)
    save(run/'record.json',entry)
    try:
        shutil.copyfile(folder/'DESIGN.md',run/'DESIGN.md')
        save(run/'references.json',files(folder/'references'))
        cmd=[sys.executable,'-B','-m','rc_cad',action,str(source),'--out',str(run/'cad'),
             '--client',str(home/'bridge.py')]
        if action=='close':
            recipe=folder/'design/close.json'
            shutil.copyfile(recipe,run/'close.json')
            cmd.extend(['--recipe',str(run/'close.json')])
        else:
            shutil.copyfile(source,run/'layout.json')
            validate(run/'layout.json')
            cmd[5]=str(run/'layout.json')
        with (run/'execution.log').open('wb') as log:
            subprocess.run(cmd,cwd=home,stdout=log,stderr=subprocess.STDOUT,check=True)
        result=check(run/'cad')
        if result.get('warnings'):
            raise ValueError('Fusion warnings')
        entry.update(status='checked',stage=result['stage'],files=files(run/'cad'))
    except Exception as exc:
        entry.update(status='failed',error=str(exc))
        raise
    finally:
        save(run/'record.json',entry)
        print(run.name,entry['status'])
    print(run/'cad/layout.f3d')

if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f'AeroRc-SkinCraft: {exc}')
