"""Loopback-only preview server for a directory of synthetic captured email artifacts."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer

class Preview(SimpleHTTPRequestHandler):
 extensions_map={**SimpleHTTPRequestHandler.extensions_map,'.txt':'text/plain; charset=utf-8','.html':'text/html; charset=utf-8','.json':'application/json; charset=utf-8'}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--directory',required=True);p.add_argument('--port',type=int,default=3111);a=p.parse_args()
 ThreadingHTTPServer(('127.0.0.1',a.port),partial(Preview,directory=a.directory)).serve_forever()
