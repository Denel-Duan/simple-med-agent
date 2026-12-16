"""Optional authenticated PFN209 origin service. Put behind HTTPS for cloud access."""
import argparse
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tier1',type=Path,required=True)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    token=os.environ.get('RHDL_INFERENCE_TOKEN','')
    if len(token)<24:parser.error('Set a strong RHDL_INFERENCE_TOKEN of at least24characters in the environment.')
    sys.path.insert(0,str(args.tier1.resolve()))
    import tabular_compat
    from predict import FormulationTool
    tool=FormulationTool()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from rhdl_tier1.runtime import Tier1,clean_recipe
    fields=Tier1()
    class Handler(BaseHTTPRequestHandler):
        def respond(self,status,data):
            body=json.dumps(data,allow_nan=False).encode()
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

        def do_GET(self):
            self.respond(200 if self.path=='/health' else 404,
                {'model_version':'rhdl-tier1-20261216','model_kind':'PFN209'})

        def do_POST(self):
            authorization=self.headers.get('Authorization','')
            if not hmac.compare_digest(authorization,'Bearer '+token):
                self.respond(401,{'error':'Unauthorized'});return
            if self.path!='/predict':self.respond(404,{'error':'Not found'});return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=1000000:raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(length))
                if data.get('model_version')!='rhdl-tier1-20261216':raise ValueError('Model version mismatch')
                recipes=data.get('recipes')
                if not isinstance(recipes,list) or not 1<=len(recipes)<=8:raise ValueError('Provide 1–8recipes')
                samples=[clean_recipe({k:r.get(k) for k in fields.fields},fields.numeric) for r in recipes]
            except (ValueError,TypeError,AttributeError):
                self.respond(400,{'error':'Invalid recipes or model version'});return
            try:
                predicted=tool.predict(samples,size_model='pfn209_531')
                self.respond(200,{'model_version':'rhdl-tier1-20261216','model_kind':'PFN209',
                    'predictions':predicted.to_dict('records')})
            except Exception:
                self.respond(503,{'error':'Inference unavailable'})

        def log_message(self,format,*values):
            # No request payloads, tokens or secret settings in server logs.
            return
    server=HTTPServer((args.host,args.port),Handler)
    server.timeout=180
    print(f'PFN209 origin listening on {args.host}:{args.port}; HTTPS reverse proxy required for cloud access.',flush=True)
    server.serve_forever()


if __name__=='__main__':main()
