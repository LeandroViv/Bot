
import json, urllib.request

KEY="AIzaSyC9XL3ZjWddXya6X74dJoCTL-WEYFDNX30"

def buscar(query, params=None):
    url="https://music.youtube.com/youtubei/v1/search?key="+KEY
    body={"context":{"client":{"clientName":"WEB_REMIX","clientVersion":"1.20250101.01.00","hl":"es","gl":"AR"}},"query":query}
    if params: body["params"]=params
    req=urllib.request.Request(url,data=json.dumps(body).encode(),
        headers={"Content-Type":"application/json","User-Agent":"Mozilla/5.0",
                 "Origin":"https://music.youtube.com","Referer":"https://music.youtube.com/"})
    return json.loads(urllib.request.urlopen(req,timeout=30).read())

def walk(o, key, out):
    if isinstance(o, dict):
        if key in o: out.append(o[key])
        for v in o.values(): walk(v, key, out)
    elif isinstance(o, list):
        for v in o: walk(v, key, out)

def runs_txt(o):
    r=[]
    def w(x):
        if isinstance(x,dict):
            if "runs" in x:
                for run in x["runs"]: r.append(run.get("text",""))
            if "simpleText" in x: r.append(x["simpleText"])
            for v in x.values(): w(v)
        elif isinstance(x,list):
            for v in x: w(v)
    w(o); return "".join(r)
