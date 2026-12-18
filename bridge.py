"""Local Fusion MCP adapter for rc_cad-generated run.py files."""
import argparse
import http.client
import json
from pathlib import Path

def call(action, path, timeout):
    headers = {'Content-Type':'application/json', 'Accept':'application/json, text/event-stream'}
    def post(method, params, seq):
        req = dict(jsonrpc='2.0', method=method, params=params)
        if seq:
            req['id'] = seq
        con = http.client.HTTPConnection('127.0.0.1', 27182, timeout=timeout)
        try:
            con.request('POST','/mcp',json.dumps(req),headers)
            resp = con.getresponse()
            if not 200 <= resp.status < 300:
                raise RuntimeError((resp.status,resp.read(512)))
            if not seq:
                return
            if resp.getheader('Mcp-Session-Id'):
                headers['Mcp-Session-Id'] = resp.getheader('Mcp-Session-Id')
            if 'event-stream' in resp.getheader('Content-Type',''):
                data=[]
                for raw in resp:
                    line=raw.decode().rstrip()
                    if line.startswith('data:'):
                        data.append(line[5:])
                    if not line and data:
                        message=json.loads('\n'.join(data))
                        if message.get('id')==seq:
                            break
                        data=[]
                else:
                    raise RuntimeError('incomplete event stream')
            else:
                message=json.load(resp)
            if message.get('id')!=seq or 'error' in message:
                raise RuntimeError(message)
            return message['result']
        finally:
            con.close()
    server=post('initialize',dict(protocolVersion='2025-03-26',capabilities={},
                clientInfo=dict(name='aerorc-skincraft',version='1.0.0')),1)
    headers['MCP-Protocol-Version']=server['protocolVersion']
    post('notifications/initialized',{},0)
    tools=post('tools/list',{},2)
    if not any(t['name']=='fusion_mcp_execute' for t in tools['tools']):
        raise RuntimeError('Fusion script tool unavailable')
    if action=='tools':
        return server
    if path is None or path.name!='run.py':
        raise ValueError('expected generated run.py')
    result=post('tools/call',dict(name='fusion_mcp_execute',
        arguments=dict(featureType='script',object=dict(script=path.read_text(encoding='utf-8-sig')))),3)
    if result.get('isError'):
        raise RuntimeError(result)
    for item in result.get('content',[]):
        try:
            payload=json.loads(item.get('text',''))
        except ValueError:
            continue
        if isinstance(payload,dict) and payload.get('success') is False:
            raise RuntimeError(payload)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--timeout',type=int,default=30)
    p.add_argument('action',choices=['tools','execute'])
    p.add_argument('path',type=Path,nargs='?')
    a=p.parse_args()
    print(json.dumps(call(a.action,a.path,a.timeout),indent=2))
