"""Run actual Ollama evaluation against a disposable, frozen demo database."""
import argparse
from functools import partial
from support_service import investigate_support
from task_routing import INVENTORY_VERSION
import json
import platform
import tempfile
from datetime import datetime,timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4
from ollama import Client
from agent_evaluation import DATASET,SEED,ROOT,load_cases,digest,evaluate_case,write_reports,summarize
from migrate_orders import migrate_orders


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeat',type=int,default=1,help='Repeat the fixed case set (1–5).')
    parser.add_argument('--case',action='append',dest='case_ids',help='Run only this case ID; may be repeated.')
    parser.add_argument('--dataset',type=Path,default=DATASET,help='Evaluation question JSON file; defaults to the original 24 cases.')
    parser.add_argument('--routing-mode', choices=['native', 'task_list'], default='native',
                        help='Experimental task_list extracts tasks before application routing.')
    args=parser.parse_args()
    if not 1<=args.repeat<=5:parser.error('--repeat must be 1–5.')
    dataset_path=args.dataset.resolve()
    dataset=load_cases(dataset_path);cases=dataset['cases']
    if args.case_ids:
        unknown=set(args.case_ids)-{c['id'] for c in cases}
        if unknown:parser.error('Unknown case IDs: '+', '.join(sorted(unknown)))
        cases=[c for c in cases if c['id'] in args.case_ids]
    directory=ROOT/'evaluation_runs'/('agent-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8])
    metadata={'dataset_version':dataset['dataset_version'],'scenario_date':dataset['scenario_date'],
        'routing_mode':args.routing_mode,
        'task_inventory_version':INVENTORY_VERSION if args.routing_mode == 'task_list' else None,'started_at':datetime.now(timezone.utc).isoformat(),'python':platform.python_version(),
        'ollama_python':version('ollama'),'model_requested':'qwen3:1.7b',
        'dataset_sha256':digest(dataset_path),'seed_sha256':digest(SEED),
        'source_sha256':{f:digest(ROOT/f) for f in ['support_service.py','order_tools.py','refund_rules.py','agent_evaluation.py','evaluate_agent.py','task_routing.py']},
        'selected_cases':[c['id'] for c in cases],'repeats':args.repeat,'run_status':'running',
        'scope':'Read-only support service, real model; not HTTP authentication or refund execution.',
        'latency_note':'Sequential requests; cold model loading included. No warmup. Native mode allows one structured recovery after an invalid native response; task_list mode uses one structured inventory call without recovery. Total request time includes all calls.'}
    client=Client(host='http://localhost:11434',timeout=120,trust_env=False)
    try:
        inventory=Client(host='http://localhost:11434',timeout=5,trust_env=False).list()
        model=next((m for m in inventory.models if m.model=='qwen3:1.7b'),None)
        if model is None:parser.exit(2,'qwen3:1.7b was not found locally. Run ollama pull qwen3:1.7b first.\n')
        metadata['model_digest']=model.digest
    except Exception:
        parser.exit(2,'Cannot reach local Ollama. Start Ollama, then run this command again. No evaluation was run.\n')
    seed=json.loads(SEED.read_text(encoding='utf-8-sig'))
    owned={c['customer_id']:{r['order_id'] for r in seed if r['customer_id']==c['customer_id']} for c in cases}
    rows=[];total=len(cases)*args.repeat
    print(f'Running {total} cases on a disposable database. Your working database is not used.',flush=True)
    print(f"Dataset: {dataset['dataset_version']} ({len(cases)} selected questions)",flush=True)
    print(f'Routing mode: {args.routing_mode}')
    print('This measures model routing and application behavior, not model training.',flush=True)
    print(f'Reports: {directory}',flush=True)
    try:
        with tempfile.TemporaryDirectory(prefix='resolvedesk-eval-') as tmp:
            db=Path(tmp)/'evaluation.sqlite3';migrate_orders(db,SEED,backup=False)
            for repetition in range(1,args.repeat+1):
                for case in cases:
                    row=evaluate_case(case,client,db,owned[case['customer_id']],repetition,
                        agent=partial(investigate_support, routing_mode=args.routing_mode));rows.append(row)
                    write_reports(directory,rows,metadata)
                    print(f"[{len(rows):02}/{total}] {case['id']} {'PASS' if row['task_passed'] else 'FAIL'} {row['actual_outcome']} ({row['elapsed_seconds']:.2f}s)",flush=True)
                    if not row['database_unchanged']:
                        raise RuntimeError('Evaluation database changed unexpectedly; stopped to avoid contaminating later results.')
        metadata['run_status']='completed'
    except KeyboardInterrupt:
        metadata['run_status']='interrupted'
    except Exception:
        metadata['run_status']='aborted'
        raise
    finally:
        metadata['finished_at']=datetime.now(timezone.utc).isoformat()
        write_reports(directory,rows,metadata)
    if rows:
        summary=summarize(rows)
        print('\nAutomatic evaluation summary')
        for label,key in [('Task completion','task_completion'),('First-attempt native tool selection','model_tool_selection'),('Database unchanged','database_unchanged'),('Owned-order evidence checks','ownership_evidence')]:
            score=summary[key]
            percent=f"{score['percent']:.1f}%" if score['percent'] is not None else 'not applicable'
            print(f"{label}: {score['passed']}/{score['total']} ({percent})")
        print(f"Model unavailable: {summary['model_unavailable_count']}; runner errors: {summary['runner_error_count']}; rejected model requests: {summary['model_request_rejected_count']}")
        print(f"Recovery attempted: {summary['recovery_attempt_count']}; recovered tasks: {summary['recovered_task_count']}")
        first=summary['first_pass_task_completion']
        print(f"Tasks passed without recovery: {first['passed']}/{first['total']}")
        print(f"Mean response: {summary['mean_seconds']:.2f}s; median: {summary['median_seconds']:.2f}s")
        print(f"Mean for requests that attempted the model: {summary['mean_model_attempt_seconds']}s")
        for category,score in summary['by_category'].items():
            print(f"  {category}: {score['passed']}/{score['total']} task checks passed")
    print('Review results.csv and fill the human review columns. Failed cases are evidence to investigate, not scores to hide.')
    return 0 if metadata['run_status']=='completed' else 1


if __name__=='__main__':
    raise SystemExit(main())
