"""Prove this UI integration leaves scientific assets and the chat pipeline unchanged."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
BASE='5cccc5efbbf282d7a2142b68afec96b0f09f5839'


def original(path):
    return subprocess.check_output(['git','show',BASE+':'+path],cwd=ROOT)


def main():
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only',BASE,'rhdl_tier1/assets'],cwd=ROOT).decode().splitlines()
    paths += ['rhdl_tier1/runtime.py','rhdl_tier1/features.py','rhdl_tier1/phospholipid_input.py',
              'rhdl_tier1/forward_fields.py','models/rhdl_model_bundle.pkl','data/rHDL脂质组成表最新版.xlsx']
    hashes={}
    for path in paths:
        current=(ROOT/path).read_bytes()
        assert current==original(path),path+' changed'
        hashes[path]=hashlib.sha256(current).hexdigest()
    before=ast.parse(original('app.py').decode('utf-8'))
    after=ast.parse((ROOT/'app.py').read_text(encoding='utf-8'))
    names=['get_secret','run_agent','build_system_prompt',
           'render_workspace_chat','render_sidebar','render_workspace_topbar']
    def functions(tree):
        return {node.name:ast.dump(node,include_attributes=False) for node in tree.body if isinstance(node,ast.FunctionDef)}
    old,new=functions(before),functions(after)
    for name in names:assert old[name]==new[name],name+' changed'
    original_chat=next(n for n in before.body if isinstance(n,ast.FunctionDef) and n.name=='render_chat_panel')
    current_chat=copy.deepcopy(next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='render_chat_panel'))
    # Only the native history-container height and its page-layout selector may change.
    current_chat.body=[n for n in current_chat.body if not (isinstance(n,ast.Assign) and
        isinstance(n.targets[0],ast.Name) and n.targets[0].id=='core_page')]
    original_height=next(n.value for n in original_chat.body if isinstance(n,ast.Assign) and
        isinstance(n.targets[0],ast.Name) and n.targets[0].id=='chat_history')
    for n in current_chat.body:
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='chat_history':
            n.value=copy.deepcopy(original_height)
    assert ast.dump(current_chat,include_attributes=False)==ast.dump(original_chat,include_attributes=False)
    result=dict(status='PASS',baseline=BASE,protected_sha256=hashes,
                unchanged_function_bodies=names,chat_renderer_only_delta='native container height on core pages',
                chat_live_provider_test=False,
                scope='Byte equality and AST checks; no new model-performance claim')
    dest=ROOT/'docs/panel-integration';dest.mkdir(parents=True,exist_ok=True)
    (dest/'unchanged_boundaries.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','protected_files':len(paths),'unchanged_functions':names}),flush=True)


if __name__=='__main__':main()
