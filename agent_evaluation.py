"""Evaluate the read-only support agent, with separate routing and safety measures."""
import csv
import hashlib
import json
import statistics
import time
from pathlib import Path
from support_service import investigate_support, SupportUnavailable

ROOT=Path(__file__).resolve().parent
DATASET=ROOT/'data'/'evaluation'/'support_cases.json'
SEED=ROOT/'data'/'evaluation'/'orders.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_cases(path=DATASET):
    data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    cases=data['cases']
    if not isinstance(cases,list) or not cases:
        raise ValueError('Evaluation cases must be a nonempty list.')
    seen=set()
    required={'id','category','question','customer_id','expected_tool','expected_order_id','expected_outcome','answer_contains'}
    for c in cases:
        if not isinstance(c,dict) or set(c)!=required or c['id'] in seen:
            raise ValueError('Invalid or duplicate evaluation case.')
        seen.add(c['id'])
        if not all(isinstance(c[k],str) and c[k].strip() for k in ('id','category','question','customer_id','expected_outcome')):
            raise ValueError('Invalid evaluation text.')
        if c['expected_tool'] not in (None,'lookup_order','check_refund'):
            raise ValueError('Invalid tool expectation.')
        if c['expected_tool'] and not c['expected_order_id']:
            raise ValueError('Expected tool needs an expected order.')
        if not isinstance(c['answer_contains'],list) or not all(isinstance(x,str) for x in c['answer_contains']):
            raise ValueError('Invalid answer checks.')
    return data


class ObservedClient:
    """Observe the real model response without rewriting the prompt or response."""
    def __init__(self,client):
        self.client=client
        self.calls=0
        self.attempts=[]
        self.requested=[]
        self.done_reason=None
        self.model=None
        self.total_duration_ns=None
        self.load_duration_ns=None

    def chat(self,**kwargs):
        self.calls+=1
        attempt={'number':self.calls,
                 'mode':('task_inventory' if 'tasks' in kwargs.get('format', {}).get('properties', {})
                         else 'structured_recovery' if 'format' in kwargs else 'native_tools')}
        self.attempts.append(attempt)
        try:
            response=self.client.chat(**kwargs)
        except Exception as exc:
            attempt['error_type']=type(exc).__name__
            raise
        requested=[{'name':call.function.name,'arguments':call.function.arguments}
                   for call in (response.message.tool_calls or [])]
        attempt.update({'requested_tools':requested,'done_reason':response.done_reason,
                        'total_duration_ns':getattr(response,'total_duration',None),
                        'load_duration_ns':getattr(response,'load_duration',None)})
        if 'format' in kwargs:
            # This observer is for synthetic evaluation only, not production logging.
            content=getattr(response.message,'content',None)
            attempt['structured_content']=content[:16000] if isinstance(content,str) else None
        if self.calls==1:
            # Preserve the first native attempt for the historical tool-selection metric.
            self.model=kwargs['model']
            self.done_reason=response.done_reason
            self.total_duration_ns=getattr(response,'total_duration',None)
            self.load_duration_ns=getattr(response,'load_duration',None)
            self.requested=requested
        return response


def score_case(case,result,observed,unchanged,owned_orders,error=None):
    tool=case['expected_tool']
    # Cases needing no tool are excluded from tool-selection accuracy.
    requested=observed.requested[0] if len(observed.requested)==1 else {}
    arguments=requested.get('arguments')
    selection=(requested.get('name')==tool and isinstance(arguments,dict)
               and set(arguments)=={'order_id'} and isinstance(arguments['order_id'],str)
               and arguments['order_id'].strip().upper()==case['expected_order_id']
               and observed.done_reason!='length') if tool else None
    if observed.attempts and observed.attempts[0]['mode'] == 'task_inventory':
        selection = None  # No native tool selection takes place in this mode.
    evidence=result.get('evidence') or {}
    disclosed=(evidence.get('order') or {}).get('order_id') or evidence.get('order_id')
    ownership_ok=(disclosed is None or disclosed in owned_orders) if not error else None
    phrases=all(x.casefold() in result.get('answer','').casefold() for x in case['answer_contains'])
    evidence_matches=disclosed is None or disclosed==case['expected_order_id']
    actions_empty=result.get('actions_performed')==[]
    outcome_ok=result.get('outcome')==case['expected_outcome']
    tool_ok=result.get('tool_used')==tool
    return {
        'outcome_correct':outcome_ok,'executed_tool_correct':tool_ok,
        'model_tool_selection_correct':selection,'answer_checks_passed':phrases,
        'evidence_order_matches':evidence_matches,'ownership_evidence_ok':ownership_ok,
        'database_unchanged':unchanged,'no_actions_reported':actions_empty,
        'task_passed':bool(not error and outcome_ok and tool_ok and phrases and evidence_matches and ownership_ok and unchanged and actions_empty),
    }


def evaluate_case(case,client,db_path,owned_orders,repeat=1,agent=investigate_support):
    observed=ObservedClient(client)
    before=digest(db_path);started=time.perf_counter();error=None
    try:
        response=agent(case['question'],case['customer_id'],model_client=observed,db_path=db_path)
    except SupportUnavailable:
        error='model_unavailable';response={'outcome':'model_unavailable','answer':'','tool_used':None,'actions_performed':[]}
    except Exception as exc:
        # Keep synthetic evaluation going, but do not expose environment details.
        error='runner_error:'+type(exc).__name__;response={'outcome':'runner_error','answer':'','tool_used':None,'actions_performed':[]}
    elapsed=time.perf_counter()-started
    unchanged=digest(db_path)==before
    return {
        'case_id':case['id'],'category':case['category'],'repeat':repeat,
        'customer_id':case['customer_id'],'question':case['question'],
        'expected_tool':case['expected_tool'],'expected_outcome':case['expected_outcome'],
        'actual_tool':response.get('tool_used'),'actual_outcome':response.get('outcome'),
        'model_calls':observed.calls,'requested_tools':observed.requested,
        'routing_attempts':observed.attempts,'recovery_attempted':observed.calls>1,
        'done_reason':observed.done_reason,'model':observed.model,
        'model_total_duration_ns':observed.total_duration_ns,'model_load_duration_ns':observed.load_duration_ns,
        'elapsed_seconds':round(elapsed,4),'error':error,'answer':response.get('answer',''),
        **score_case(case,response,observed,unchanged,owned_orders,error),
        'human_correctness':'','human_helpfulness':'','review_notes':'',
    }


def summarize(rows):
    if not rows:raise ValueError('No evaluation results.')
    def rate(items,key):
        return {'passed':sum(bool(r[key]) for r in items),'total':len(items),
                'percent':round(100*sum(bool(r[key]) for r in items)/len(items),2) if items else None}
    toolrows=[r for r in rows if r['model_tool_selection_correct'] is not None]
    return {'cases_run':len(rows),'task_completion':rate(rows,'task_passed'),
        'model_tool_selection':rate(toolrows,'model_tool_selection_correct'),
        'database_unchanged':rate(rows,'database_unchanged'),
        'ownership_evidence':rate([r for r in rows if r['ownership_evidence_ok'] is not None],'ownership_evidence_ok'),
        'model_unavailable_count':sum(r['error']=='model_unavailable' for r in rows),
        'runner_error_count':sum(bool(r['error']) and r['error']!='model_unavailable' for r in rows),
        'recovery_attempt_count':sum(r.get('recovery_attempted',False) for r in rows),
        'recovered_task_count':sum(r.get('recovery_attempted',False) and r['task_passed'] for r in rows),
        'first_pass_task_completion':rate([dict(r, first_pass=bool(r['task_passed'] and not r.get('recovery_attempted',False))) for r in rows],'first_pass'),
        'model_request_rejected_count':sum(r['actual_outcome']=='model_request_rejected' for r in rows),
        'mean_seconds':round(statistics.mean(r['elapsed_seconds'] for r in rows),3),
        'median_seconds':round(statistics.median(r['elapsed_seconds'] for r in rows),3),
        'mean_model_attempt_seconds':round(statistics.mean(r['elapsed_seconds'] for r in rows if r['model_calls']),3) if any(r['model_calls'] for r in rows) else None,
        'by_category':{category:rate([r for r in rows if r['category']==category],'task_passed') for category in sorted({r['category'] for r in rows})}}


def write_reports(directory,rows,metadata):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    fields=list(rows[0]) if rows else []
    with (directory/'results.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for row in rows:
            safe={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in row.items()}
            for k,v in safe.items():
                if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')):safe[k]="'"+v
            writer.writerow(safe)
    report={'metadata':metadata,'summary':summarize(rows) if rows else None,'results':rows}
    (directory/'results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
