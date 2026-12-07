"""Plain-language, evidence-based run summaries; raw results remain available."""
import re


def retryable_browser_result(result):
    if 'retryable' in result:return bool(result['retryable'])
    return str(result.get('status','')).startswith(('BROWSER TIMEOUT','BROWSER STARTUP TIMEOUT','BROWSER EXECUTION TIMEOUT','BROWSER RUNTIME BLOCKED'))


def input_inventory(result):
    provided = list((result.get('supplied_inputs') or {}).get('files', []))
    provided.extend((result.get('mocks') or {}).get('provided_files', []))
    provided.extend(item for item in (result.get('mocks') or {}).get('manifest', [])
                    if item.get('origin') == 'MOCK INPUT ALIAS' and item.get('original'))
    supplied_files = list(dict.fromkeys(item.get('original') or item.get('file', '') for item in provided))
    mock_files = [f'{item.get("file", "(unknown file)")} ({item.get("origin", "mock")})'
                  for item in (result.get('mocks') or {}).get('manifest', [])]
    return {'supplied_files': supplied_files, 'mock_files': mock_files}


def summarize_attempt(result):
    status=str(result.get('status',''))
    log=str(result.get('log',''))
    manifests=(result.get('mocks') or {}).get('manifest',[])
    mock=bool(result.get('mock_used') or manifests or status.startswith('MOCK '))
    inventory = input_inventory(result)
    inputs=('Supplied files + mocks' if inventory['supplied_files'] else 'Mock data / helpers') if mock else 'Supplied inputs'
    matches=re.findall(r'(?m)^([\w.]+(?:Error|Exception|UnsupportedBrowserFeature)):\s*([^\n]*)',log)
    error,detail=matches[-1] if matches else (str(result.get('exception_type') or ''),'')
    native_errors=[message.strip() for message in re.findall(r'(?m)^MarimoExceptionRaisedError:\s*([^\n]+)',log) if not message.strip().startswith('An ancestor')]
    concrete=[item for item in matches if not item[0].endswith('MarimoExceptionRaisedError')]
    if concrete:error,detail=concrete[-1]
    elif native_errors:error,detail='Notebook cell error',native_errors[0]
    reason=(error.rsplit('.',1)[-1]+': '+detail).strip(': ')[:350] if error else ''
    runtime=result.get('runtime') or ('Browser Python' if 'BROWSER' in status or 'Browser' in str(result.get('mode','')) else 'Native Python' if result.get('mode') in ('Python script','Native marimo HTML export','Jupyter execution') else 'Not recorded')
    adaptations=result.get('browser_adaptations') or []
    out={'answer':'Unknown','category':'unknown','inputs':inputs,'runtime':runtime,'reason':reason,'next_step':'Inspect the execution log.','original_inputs_verified':False,
         'uses_mocks':mock, **inventory}
    if 'RUN SUCCEEDED' in status or 'RAN SUCCESSFULLY' in status or 'SMOKE TEST PASSED' in status:
        out.update(answer='Yes — with mocks' if mock else 'Yes — with supplied inputs',category='ran',reason='Entrypoint finished without an unhandled error.',next_step='No execution fix needed for this test. Review assignment coverage separately.')
        if mock: out['next_step']='This smoke test passed. Original-data behavior remains unverified.'
        if mock and inventory['supplied_files']:
            out['next_step']='This test passed with supplied file references and the listed substitutes. Review the mock list and assignment coverage; the substituted components remain unverified.'
        if 'Browser marimo cell adapter' in str(result.get('mode','')):
            out['reason']='All supported cells finished using the browser adapter; native marimo behavior was not tested.'
        if any(m.get('origin')=='BUNDLED MOCK MODEL API' for m in manifests):
            out.update(answer='Yes — with mock model API',inputs='Supplied files + synthetic model replies / other mocks' if inventory['supplied_files'] else 'Synthetic model replies + mock inputs',reason='Code finished using a model-API test double. No real model or AI inference ran.',next_step='This checks the caller’s execution path only; real model behavior and output quality remain unverified.')
    elif not status or status.startswith('NOT RUN'):
        out.update(answer='Not tested',category='not_run',inputs='None',reason='No execution attempt was made.',next_step='Select an entrypoint and run it.')
        if 'NO UNAMBIGUOUS' in status:
            out.update(reason='No single runnable entrypoint was selected or detected.',next_step='Supply executable Python source, or select the main script. Output snapshots alone cannot be executed.')
        elif 'UNKNOWN STUDENT' in status:
            out.update(reason='Files could not be assigned to a student.',next_step='Check Canvas file names before selecting an entrypoint.')
    elif 'Notebook dependencies not defined or exported:' in log:
        names=log.rsplit('Notebook dependencies not defined or exported:',1)[-1].splitlines()[0].strip()
        out.update(answer='Unknown — notebook dependency check',category='unknown',reason='The earlier adapter could not resolve declared cell arguments: '+names,
                   next_step='Run the updated browser checker or native follow-up to test whether the cell body actually reads these names. Inspect the recovery checklist; supplying mock files alone does not define notebook variables.')
    elif result.get('failure_kind')=='browser_startup_timeout':
        out.update(answer='Unknown — loading time limit',reason='Python or package loading reached its startup deadline; submitted code had not started.',next_step='Retry interrupted runs. Check browser memory and connectivity if loading keeps failing.')
    elif result.get('failure_kind')=='browser_execution_timeout':
        out.update(answer='Unknown — code time limit',reason='Submitted code reached its execution deadline after runtime loading finished.',next_step='Retry interrupted runs. If it persists, inspect performance or increase the execution limit.')
    elif result.get('failure_kind')=='browser_app_version_unavailable':
        out.update(answer='Unknown — app refresh needed',reason=log[:350] or 'The application version used by this tab is no longer available.',next_step=result.get('action') or 'Save the current report, refresh the app, and upload the ZIP again.')
    elif result.get('failure_kind')=='browser_job_error' and result.get('retryable') is False:
        out.update(answer='Unknown — browser job blocked',reason=log[:350] or 'The worker rejected the job inputs.',next_step='Inspect the retained archive/input error and review the current uploads again.')
    elif result.get('failure_kind') in ('browser_worker_error','browser_message_error','browser_job_error','browser_resource_limit'):
        phase=result.get('runtime_phase') or (result.get('browser_runtime') or {}).get('phase') or 'unknown phase'
        out.update(answer='Unknown — browser runtime stopped',reason=reason or f'The browser worker stopped during {phase}. '+log[:220],next_step='Retry interrupted runs. Inspect the retained phase/error details if the browser keeps stopping.')
    elif 'TIMEOUT' in status:
        out.update(answer='Unknown — time limit',reason='The native process reached its time limit.' if runtime.lower().startswith('native') else 'The worker reached its time limit; runtime loading is included.',next_step='Increase the time limit, then retry. No pass or failure of original code is established.')
    elif mock and any(m.get('format')=='synthetic prose' for m in manifests) and any(s in detail for s in ('substring not found','start and end markers','No chapter headings matched','phrase not found:')):
        out.update(answer='Unknown — mock text incompatible',reason='The code requires book-specific phrases, markers or chapter headings absent from the synthetic text.',next_step='Supply the matching original text. A larger synthetic corpus will not reproduce book-specific content.')
    elif 'INPUT / CODE MISMATCH' in status or result.get('failure_kind')=='mock_input_or_code_mismatch':
        out.update(answer='Unknown — input/code mismatch',reason=reason or 'A key or index expected by the code is missing from the mock inputs.',next_step='Check the expected keys/indices. Use compatible fixtures or original inputs; the traceback alone cannot identify whether code or mocks are at fault.')
    elif result.get('failure_kind')=='unsupported_mock_api':
        out.update(answer='Unknown — mock API unsupported',reason=reason or 'This call exceeds the reviewed fixture contract.',next_step=result.get('action') or 'Supply the original helper/model or a compatible fixture.')
    elif 'BLOCKED' in status or 'UNSUPPORTED' in status or 'UNAVAILABLE' in status:
        if runtime.lower().startswith('native'):
            out.update(answer='Unknown — native environment blocked',reason=reason or 'The native runtime could not provide a required package, model, file or network resource.',next_step='Inspect the native log. Install the verified dependency/model or supply the matching input in the optional ZIPs, then rerun in native Python. Browser retry settings do not resolve native environment failures.')
        elif status=='BROWSER RUNTIME BLOCKED':
            out.update(answer='Unknown — browser runtime stopped',reason=log[:350] if log.strip() and log.strip()!='Error' else 'The browser worker stopped without detailed diagnostics; this does not establish a student-code failure.',next_step='Retry interrupted runs with the updated checker to record the loading/execution phase.')
        elif 'ModuleNotFoundError' in log or 'ImportError' in log:
            out.update(answer='Unknown — dependency missing',reason=reason or 'A dependency is missing or unavailable in browser Python.',next_step='Supply the real helper or use a browser-compatible package. If it requires a native runtime, this browser test cannot determine the result.')
        elif 'FileNotFoundError' in log or 'No such file or directory' in log:
            out.update(answer='Unknown — input missing',reason=reason or 'A required input file was not available.',next_step='Supply that file or a compatible fixture. Automatic mocks do not cover every path or format.')
        else:
            out.update(answer='Unknown — browser limitation',reason=reason or 'The browser could not provide a required runtime feature.',next_step='This requires a supported browser API or native Python execution. Do not count it as failed student code.')
    elif 'ERROR' in status or 'FAILED' in status or 'SYNTAX' in status:
        out.update(answer='Error — mock test stopped' if mock else 'Error — test stopped',category='test_error',reason=reason or 'The tested entrypoint raised an error.',next_step='Inspect the traceback and reproduce with matching inputs. A mock-run error does not prove original-data failure.' if mock else 'Inspect the traceback for this tested input and runtime.')
    out['setup_adaptations']=[item.get('operation','Browser setup') for item in adaptations]
    out['setup_scope']='Adapted — native setup unverified' if adaptations else 'No setup adaptation recorded'
    if adaptations and out['category']=='ran':
        out.update(answer='Yes — adapted browser smoke test',reason='The application code finished with recorded browser setup substitutions. Native package installation, model download or system SSL behavior remains unverified.',
                   next_step='Review the setup substitutions and input mocks. This does not establish that the unchanged native program or original setup runs.')
    if result.get('synthetic_url_fallback') and out['category']=='ran':
        out['answer']='Yes — adapted browser smoke test' if adaptations else 'Yes — synthetic URL smoke test'
        out['reason']='A supplied-document URL alias could not satisfy the code’s text markers. The application finished on a fresh synthetic URL-input test; the earlier attempt is retained.'
        out['next_step']='Inspect original_input_attempt and the synthetic input manifest. The supplied document path and original native setup remain unverified.'
    return out


def summarize_student(row):
    attempts=[summarize_attempt(e) for e in row.get('execution',[]) if isinstance(e,dict)]
    if row.get('scripts') == [] and not row.get('unmatched') and all(
        attempt['category'] == 'not_run' for attempt in attempts
    ):
        summary = summarize_attempt({})
        summary.update(
            answer='No runnable source in ZIP',
            reason='This submission contains no Python or Jupyter source file.',
            next_step='Download the original notebook and its data files from the submission, then review the updated ZIP.',
        )
        linked = row.get('linked_python_syntax', [])
        if any(result.get('status') in ('Parsed successfully', 'Syntax error') for result in linked):
            summary.update(
                answer='Syntax check only',
                reason='AutoGrader checked the syntax of linked Python source.',
                next_step='To run the submission, include its Python and data files in the ZIP and run it again.',
            )
        elif linked:
            summary.update(
                answer='Linked source unavailable',
                reason='AutoGrader could not download the linked Python source.',
                next_step='Use the linked syntax details to resolve access, then include the source and data files in the ZIP to run them.',
            )
        elif row.get('canvas_python_files'):
            summary.update(
                answer='Awaiting linked source',
                reason='The ZIP contains Canvas links to Python files.',
                next_step='Save the Canvas address in AutoGrader to check the linked files.',
            )
        return summary
    if not attempts:
        return summarize_attempt({})
    if len(attempts)==1:
        return attempts[0]
    priority={'test_error':3,'unknown':2,'not_run':1,'ran':0}
    chosen=max(attempts,key=lambda a:priority[a['category']]).copy()
    passed=sum(a['category']=='ran' for a in attempts)
    if passed!=len(attempts):
        chosen['reason']=f'{passed}/{len(attempts)} recorded attempts finished. '+chosen['reason']
    else:
        mock=any(a['uses_mocks'] for a in attempts)
        chosen['answer']='Yes — includes mock runs' if mock else 'Yes — with supplied inputs'
        chosen['reason']=f'All {len(attempts)} recorded attempts finished. Results apply only to their tested inputs/runtime.'
    chosen['inputs']='; '.join(dict.fromkeys(a['inputs'] for a in attempts))
    chosen['runtime']='; '.join(dict.fromkeys(a['runtime'] for a in attempts))
    chosen['setup_adaptations']=list(dict.fromkeys(value for a in attempts for value in a['setup_adaptations']))
    chosen['setup_scope']='Adapted — native setup unverified' if chosen['setup_adaptations'] else 'No setup adaptation recorded'
    chosen['uses_mocks']=any(a['uses_mocks'] for a in attempts)
    for key in ('supplied_files','mock_files'):
        chosen[key]=list(dict.fromkeys(value for a in attempts for value in a[key]))
    return chosen


def summarize_batch(rows):
    counts={'ran':0,'test_error':0,'unknown':0,'not_run':0}
    for row in rows: counts[summarize_student(row)['category']]+=1
    return counts
