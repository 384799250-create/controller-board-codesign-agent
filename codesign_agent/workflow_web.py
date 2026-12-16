"""Optional loopback-only workflow UI; no model service or tool execution."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit, parse_qs

from .workflow import Store, preview


def server(project,port=8765):
    store=Store(project); store.load()
    assets=Path(__file__).parent/'web'; token=secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass

        def respond(self,body,kind='application/json; charset=utf-8',status=200):
            if isinstance(body,(dict,list)): body=json.dumps(body,ensure_ascii=False).encode('utf-8')
            if isinstance(body,str):body=body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers(); self.wfile.write(body)

        def host_ok(self):
            return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'

        def do_GET(self):
            if not self.host_ok(): return self.respond({'error':'Use the local 127.0.0.1 address'},status=403)
            route=urlsplit(self.path)
            try:
                if route.path=='/favicon.ico': return self.respond(b'',status=204)
                if route.path=='/api/state':
                    revision=parse_qs(route.query).get('revision',[None])[0]
                    return self.respond(store.view(int(revision) if revision else None))
                if route.path=='/api/discussion':
                    from .workflow_discussion import messages
                    return self.respond(messages(store,int(parse_qs(route.query)['revision'][0])))
                if route.path=='/api/studio':
                    from .workflow_canvas import view as studio_view
                    rev=parse_qs(route.query).get('revision',[None])[0]
                    return self.respond(studio_view(store,int(rev) if rev else None))
                if route.path in ('/','/records'):
                    page='studio.html' if route.path=='/' else 'workflow.html'
                    return self.respond((assets/page).read_text(encoding='utf-8').replace('__CSRF__',token),'text/html; charset=utf-8')
                if route.path in ('/studio.js','/studio.css','/studio-licenses.txt'):
                    path=assets/route.path[1:]
                    kind={'.js':'text/javascript','.css':'text/css','.txt':'text/plain'}[path.suffix]
                    return self.respond(path.read_bytes(),kind+'; charset=utf-8')
                if route.path.startswith('/api/assembly/'):
                    from .workflow_assembly import data
                    _,_,_,revision=route.path.split('/')
                    return self.respond(data(store,int(revision)))
                if route.path.startswith('/assembly/'):
                    from .workflow_assembly import view,download
                    _,_,revision,name=route.path.split('/')
                    if not name:
                        return self.respond(view(store,int(revision)),'text/html; charset=utf-8')
                    return self.respond(*download(store,int(revision),name))
                if route.path.startswith('/api/scope/'):
                    from .workflow_capture import listing,data
                    _,_,_,revision,*parts=route.path.split('/')
                    if not parts: return self.respond(listing(store,int(revision)))
                    if len(parts)==1: return self.respond(data(store,int(revision),parts[0]))
                    return self.respond({'error':'Unknown capture path'},status=404)
                if route.path.startswith('/scope/'):
                    from .workflow_capture import page,download
                    _,_,revision,*parts=route.path.split('/')
                    if parts==['']:
                        return self.respond(page(store,int(revision)),'text/html; charset=utf-8')
                    if len(parts)==2:
                        return self.respond(*download(store,int(revision),*parts))
                    return self.respond({'error':'Unknown capture path'},status=404)
                if route.path.startswith('/api/bench/'):
                    from .workflow_bench import data
                    _,_,_,revision=route.path.split('/')
                    return self.respond(data(store,int(revision)))
                if route.path.startswith('/bench/'):
                    from .workflow_bench import view,download
                    _,_,revision,name=route.path.split('/')
                    if not name:
                        return self.respond(view(store,int(revision)),'text/html; charset=utf-8')
                    return self.respond(*download(store,int(revision),name))
                if route.path.startswith('/api/circuit/'):
                    from .workflow_study import data
                    _,_,_,revision=route.path.split('/')
                    return self.respond(data(store,int(revision)))
                if route.path.startswith('/circuit/'):
                    from .workflow_study import view,sample
                    _,_,revision,*parts=route.path.split('/')
                    if parts==['']:
                        return self.respond(view(store,int(revision)),'text/html; charset=utf-8')
                    if len(parts)==2:
                        return self.respond(*sample(store,int(revision),*parts))
                    return self.respond({'error':'Unknown circuit path'},status=404)
                if route.path in ('/workflow.css','/workflow.js','/circuit.js','/circuit.css',
                                  '/workflow-study.js','/workflow-study.css','/bench.js','/bench.css',
                                  '/scope.js','/scope.css','/scope-plot.js','/assembly.js','/assembly.css'):
                    path=assets/route.path[1:]
                    return self.respond(path.read_bytes(),'text/css; charset=utf-8' if path.suffix=='.css' else 'text/javascript; charset=utf-8')
                if route.path.startswith('/artifact/'):
                    _,_,revision,stage,index=route.path.split('/')
                    state=store.load(int(revision)); row=next(r for r in state['stages'] if r['id']==stage)
                    if not index.isdecimal(): return self.respond({'error':'Invalid artifact index'},status=400)
                    proof=row['evidence'][int(index)];path=store.root/proof['path']
                    # Never execute imported HTML/SVG/JS under this app's origin.
                    kind='image/png' if path.suffix=='.png' else 'text/plain; charset=utf-8' if path.suffix in ('.json','.md','.txt','.enet') else 'application/octet-stream'
                    return self.respond(path.read_bytes(),kind)
                self.respond({'error':'Not found'},status=404)
            except (ValueError,KeyError,TypeError,OSError,IndexError,StopIteration) as error:
                self.respond({'error':str(error)},status=400)

        def do_POST(self):
            origin=f'http://127.0.0.1:{self.server.server_port}'
            if not self.host_ok() or self.headers.get('Origin')!=origin or self.headers.get('X-Workflow-Token')!=token:
                return self.respond({'error':'Invalid local request origin/token'},status=403)
            try:
                length=int(self.headers.get('Content-Length','0'))
                limit=180000 if self.path=='/api/layout' else 32000
                if not 0<length<=limit: return self.respond({'error':f'Request must be 1..{limit} bytes'},status=413)
                from .__main__ import _object
                data=json.loads(self.rfile.read(length).decode('utf-8'),object_pairs_hook=_object)
                if self.path=='/api/discussion':
                    from .workflow_discussion import post
                    return self.respond(post(store,data))
                if self.path=='/api/layout':
                    from .workflow_canvas import save_layout
                    return self.respond(save_layout(store,data))
                if self.path=='/api/preview':
                    _,affected=preview(store.load(),data)
                    return self.respond({'affected':affected})
                if self.path=='/api/change':
                    result=store.change(data)
                    return self.respond({'revision':result['revision'],'event':result['event']})
                self.respond({'error':'Not found'},status=404)
            except (ValueError,KeyError,TypeError,OSError,IndexError) as error:
                self.respond({'error':str(error)},status=409 if 'Revision conflict' in str(error) else 400)

    return ThreadingHTTPServer(('127.0.0.1',port),Handler)


def serve(project,port=8765):
    httpd=server(project,port)
    print(json.dumps({'status':'workflow_serving','url':f'http://127.0.0.1:{httpd.server_port}','project':str(Path(project).resolve())}),flush=True)
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close()
