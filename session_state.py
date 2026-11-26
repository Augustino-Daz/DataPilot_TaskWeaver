"""Session actions shared by Streamlit and focused UI tests."""
from pathlib import Path
import shutil

def clear_history(state):
    state['messages']=[]
    state['last_error']=''
    state['chat_generation']=state.get('chat_generation',0)+1
    # Results already downloaded/generated remain available in their own tab.

def clear_results(state, work):
    state['results']=[]
    workspace=Path(work)
    for name in ('agent_runs','results'):
        shutil.rmtree(workspace/name,ignore_errors=True)

def sync_results(state, work):
    existing=[str(Path(p)) for p in state.get('results',[]) if (Path(p)/'result.json').exists()]
    seen=set(existing)
    agent_runs=Path(work)/'agent_runs'
    if agent_runs.exists():
        found=sorted(agent_runs.glob('*/results/*/result.json'),key=lambda p: p.stat().st_mtime)
        for meta in found:
            folder=str(meta.parent)
            if folder not in seen:
                existing.append(folder)
                seen.add(folder)
    state['results']=existing
    return existing

def reset_source(state,identity):
    if state.get('data_id')==identity: return
    state['data_id']=identity
    clear_history(state)
    state['results']=[]
    workspace=Path(state['workspace'])
    for name in ('agent_runs','results'):
        shutil.rmtree(workspace/name,ignore_errors=True)
    for name in ('last_round.json','last_error.log','experiments.jsonl'):
        (workspace/name).unlink(missing_ok=True)
