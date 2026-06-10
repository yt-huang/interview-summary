import json, os, time, urllib.request, urllib.error

BASE=os.getenv('TEST_BASE_URL','http://127.0.0.1:8030')
USER=os.getenv('TEST_USER','admin@cpaas.io')
PASS=os.getenv('TEST_PASS','')

def req(method,path,body=None,token=None):
    data=json.dumps(body).encode() if body is not None else None
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    r=urllib.request.Request(BASE+path,data=data,headers=headers,method=method)
    try:
        with urllib.request.urlopen(r,timeout=10) as resp: return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode())

def wait():
    for _ in range(30):
        try:
            urllib.request.urlopen(BASE+'/api/health',timeout=2); return
        except Exception: time.sleep(1)
    raise RuntimeError('server not ready')

def token():
    req('POST','/api/auth/register',{'username':USER,'password':PASS})
    r=req('POST','/api/auth/login',{'username':USER,'password':PASS})
    assert r.get('ok'), r
    return r['token']

def test_interview_crud_and_analysis():
    wait(); t=token()
    body={'company':'测试云公司','position':'云原生测试工程师','interview_date':'2026-06-10','round_name':'一面','interview_type':'视频','result_status':'待反馈','jd_text':'Kubernetes CKS GPU HAMI pytest 自动化测试','raw_notes':'1. Pod Pending 怎么排查？\n2. HPA unknown 怎么办？','questions':[{'question':'Pod Pending 怎么排查？','answer':'我会 describe pod 看 events，再看资源、亲和性、污点、PVC。'}]}
    r=req('POST','/api/interviews',body,t); assert r.get('ok'), r
    iid=r['id']
    r=req('GET','/api/interviews/'+iid,token=t); assert r.get('ok') and r['item']['company']=='测试云公司'
    r=req('POST',f'/api/interviews/{iid}/analyze',{},t); assert r.get('ok') and r['analysis']['score']>0
    r=req('GET','/api/interviews/'+iid,token=t); assert r['item']['optimized_summary'] and r['questions'][0]['optimized_answer']
    r=req('DELETE','/api/interviews/'+iid,token=t); assert r.get('ok')
