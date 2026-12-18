#!/usr/bin/env python3
"""Tovli Plan: init / validate / render. Standard-library renderer; optional jsonschema validation."""
from __future__ import annotations
import argparse
import html
import itertools
import json
import math
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
SCHEMA = ROOT / 'references' / 'plan.schema.json'
TLA_PLAN_VERSION = '1.1'
MODEL_VERSION = '1.2'
PLAN_VERSIONS = ('1.0', TLA_PLAN_VERSION, MODEL_VERSION)
TLA_NON_CODE = re.compile(r'"(?:\\.|[^"\\\r\n])*"|\\\*[^\r\n]*|\(\*')
TLA_BLOCK_DELIMITER = re.compile(r'\(\*|\*\)')


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'Cannot read JSON {path}: {exc}') from exc
    if not isinstance(data, dict):
        raise ValueError('Plan root must be a JSON object.')
    return data


def err(errors: list[str], where: str, message: str) -> None:
    errors.append(f'{where}: {message}')


def tla_code(source: str) -> str:
    """Keep code tokens for a name check, including across nested comments."""
    chunks = []
    cursor = 0
    while match := TLA_NON_CODE.search(source, cursor):
        chunks.append(source[cursor:match.start()])
        cursor = match.end()
        if match.group() == '(*':
            depth = 1
            while depth:
                delimiter = TLA_BLOCK_DELIMITER.search(source, cursor)
                if delimiter is None:
                    cursor = len(source)
                    break
                depth += 1 if delimiter.group() == '(*' else -1
                cursor = delimiter.end()
    chunks.append(source[cursor:])
    return ' '.join(chunks)


def validate_tla_graph(diagram: dict, node_ids: set[str], loc: str,
                       errors: list[str], warnings: list[str]) -> None:
    initial_ids = diagram.get('initial_state_ids')
    if (not isinstance(initial_ids, list) or not initial_ids
            or not all(isinstance(node, str) and node.strip() for node in initial_ids)):
        err(errors, loc, 'initial_state_ids must list one or more node IDs')
        return
    initial = set(initial_ids)
    if len(initial) != len(initial_ids):
        err(errors, loc, 'duplicate initial state IDs')
    unknown = initial - node_ids
    if unknown:
        err(errors, loc, f'initial state IDs not in nodes: {", ".join(sorted(unknown))}')
        return

    source = diagram.get('tla_source')
    if not isinstance(source, str) or not source.strip():
        err(errors, loc, 'tla_source must contain the TLA+ specification')
        return
    code = tla_code(source)
    successors: dict[str, list[str]] = {node: [] for node in node_ids}
    for i, edge in enumerate(diagram['edges']):
        successors[edge['from']].append(edge['to'])
        action = edge.get('label')
        if not isinstance(action, str) or not action.strip():
            err(errors, f'{loc}.edges[{i}]', 'label must name a TLA+ action')
            continue
        name = r'\s*!\s*'.join(re.escape(part.strip()) for part in action.split('!'))
        if not re.search(rf'(?<!\w){name}(?!\w)', code):
            warnings.append(f'{loc}.edges[{i}]: action {action!r} is absent from tla_source')

    reached = initial.copy()
    pending = list(initial)
    while pending:
        for child in successors[pending.pop()]:
            if child in reached:
                continue
            reached.add(child)
            pending.append(child)
    unreachable = node_ids - reached
    if unreachable:
        err(errors, loc, f'states unreachable from Init: {", ".join(sorted(unreachable))}')


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def unique_names(values):
    return (isinstance(values, list) and bool(values)
            and all(nonblank(value) for value in values) and len(set(values)) == len(values))


def check_items(items, fields, loc, errors):
    if not isinstance(items, list) or not items:
        err(errors, loc, 'expected a nonempty array')
        return False
    for index, item in enumerate(items):
        if not isinstance(item, dict) or not all(nonblank(item.get(key)) for key in fields):
            err(errors, f'{loc}[{index}]', 'expected nonblank ' + ', '.join(fields))
            return False
    if 'id' in fields and not unique_names([item['id'] for item in items]):
        err(errors, loc, 'duplicate IDs')
        return False
    return True


def validate_process(model, loc, errors):
    nodes, edges = model.get('nodes'), model.get('edges')
    if not check_items(nodes, ('id', 'label', 'kind'), loc + '.nodes', errors):
        return
    if not check_items(edges, ('from', 'to'), loc + '.edges', errors):
        return
    outgoing = {node['id']: [] for node in nodes}
    incoming = {node['id']: [] for node in nodes}
    for edge in edges:
        if edge['from'] not in outgoing or edge['to'] not in incoming:
            err(errors, loc, f'unknown sequence flow endpoint in {edge}')
            return
        if 'label' in edge and not nonblank(edge['label']):
            err(errors, loc, 'invalid sequence flow label')
            return
        outgoing[edge['from']].append(edge)
        incoming[edge['to']].append(edge)
    starts, ends = set(), set()
    for node in nodes:
        ident, kind = node['id'], node['kind']
        if kind not in ('start', 'end', 'task', 'exclusive', 'parallel'):
            err(errors, loc, f'unknown process node kind {kind!r}')
        if kind == 'start':
            starts.add(ident)
            if incoming[ident]:
                err(errors, loc, f'start {ident} has incoming flows')
        if kind == 'end':
            ends.add(ident)
            if outgoing[ident]:
                err(errors, loc, f'end {ident} has outgoing flows')
        if len(outgoing[ident]) > 1:
            if kind == 'exclusive':
                if not unique_names([edge.get('label') for edge in outgoing[ident]]):
                    err(errors, loc, f'exclusive split {ident} needs distinct branch labels')
            elif kind != 'parallel':
                err(errors, loc, f'use a gateway for the split at {ident}')
    for seeds, graph, target, description in (
        (starts, outgoing, 'to', 'unreachable from a start'),
        (ends, incoming, 'from', 'without a path to an end'),
    ):
        reached = seeds.copy()
        pending = list(seeds)
        while pending:
            for edge in graph[pending.pop()]:
                if edge[target] not in reached:
                    reached.add(edge[target])
                    pending.append(edge[target])
        missing = sorted(graph.keys() - reached)
        if missing:
            err(errors, loc, f'nodes {description}: {", ".join(missing)}')


def validate_case(model, loc, errors):
    items = model.get('items')
    if not check_items(items, ('id', 'label', 'kind', 'entry'), loc + '.items', errors):
        return
    if not nonblank(model.get('completion')):
        err(errors, loc, 'describe case completion')
    for item in items:
        if item['kind'] not in ('required', 'discretionary', 'milestone'):
            err(errors, loc, f"invalid case item kind for {item['id']}")
        if 'exit' in item and not nonblank(item['exit']):
            err(errors, loc, f"invalid exit criterion for {item['id']}")


def validate_table(model, loc, errors, warnings):
    inputs, rules = model.get('inputs'), model.get('rules')
    if not check_items(inputs, ('name',), loc + '.inputs', errors):
        return
    if not check_items(rules, ('id', 'then'), loc + '.rules', errors):
        return
    if model.get('hit_policy') not in ('UNIQUE', 'FIRST') or not nonblank(model.get('output')):
        err(errors, loc, 'expected a named output and UNIQUE or FIRST hit policy')
        return
    if not unique_names([column['name'] for column in inputs]):
        err(errors, loc, 'duplicate input names')
        return
    domains = [column.get('values') for column in inputs]
    if any(not unique_names(domain) or '-' in domain for domain in domains):
        err(errors, loc, "inputs require distinct string values excluding the wildcard '-'")
        return
    for rule in rules:
        cells = rule.get('when')
        if (not isinstance(cells, list) or len(cells) != len(inputs)
                or any(cell != '-' and cell not in domain for cell, domain in zip(cells, domains))):
            err(errors, loc, f"invalid input cells in rule {rule['id']}")
            return
    if math.prod(map(len, domains)) * len(rules) > 1_000_000:
        warnings.append(f'{loc}: table too large for exhaustive coverage and overlap checks')
        return
    winners = set()
    gap = conflict = None
    for values in itertools.product(*domains):
        matches = [rule['id'] for rule in rules if all(
            cell == '-' or cell == value for cell, value in zip(rule['when'], values))]
        if not matches:
            gap = gap or values
            continue
        winners.add(matches[0])
        if len(matches) > 1 and model['hit_policy'] == 'UNIQUE' and conflict is None:
            conflict = (values, matches)
    if conflict:
        err(errors, loc, f'overlapping UNIQUE rules for {conflict[0]}: {conflict[1]}')
    if gap:
        warnings.append(f'{loc}: uncovered input combination {gap}')
    if model['hit_policy'] == 'FIRST':
        for rule in rules:
            if rule['id'] not in winners:
                warnings.append(f"{loc}: shadowed FIRST rule {rule['id']}")


def validate_models(plan, step_ids, errors, warnings):
    models = plan.get('business_models', [])
    if models and not check_items(models, ('id', 'title', 'type'), 'business_models', errors):
        return
    for i, model in enumerate(models):
        loc = f'business_models[{i}]'
        if model['type'] == 'bpmn':
            validate_process(model, loc, errors)
        elif model['type'] == 'cmmn':
            validate_case(model, loc, errors)
        elif model['type'] == 'dmn':
            validate_table(model, loc, errors, warnings)
        else:
            err(errors, loc, 'expected bpmn, cmmn or dmn')
    traces = plan.get('traceability', [])
    if not traces:
        return
    records = plan['steps'].get('records', [])
    if not isinstance(records, list):
        err(errors, 'steps.records', 'expected an array')
        return
    if records and not check_items(records, ('id', 'kind', 'title', 'url'), 'steps.records', errors):
        return
    record_ids = {record['id'] for record in records}
    model_ids = {model['id'] for model in models}
    for i, row in enumerate(traces):
        loc = f'traceability[{i}]'
        if not isinstance(row, dict) or not nonblank(row.get('step_id')) or row['step_id'] not in step_ids:
            err(errors, loc, 'expected a known step_id')
            continue
        if 'model_ids' not in row and 'record_ids' not in row:
            err(errors, loc, 'link at least one model or record')
        for key, known in [('model_ids', model_ids), ('record_ids', record_ids)]:
            if key in row and (not unique_names(row[key]) or not known.issuperset(row[key])):
                err(errors, loc, f'{key} must contain distinct known IDs')


def check_sources(plan, path, project_root, errors):
    """Check the local sources of traced records only when explicitly requested."""
    root = project_root.resolve()
    used = {ident for row in plan.get('traceability', []) for ident in row.get('record_ids', [])}
    if not used:
        return
    for record in plan['steps'].get('records', []):
        ident = record['id']
        if ident not in used:
            continue
        url = record['url'].split('#', 1)[0]
        if re.match(r'https?://', url, re.I):
            continue
        if not url or ':' in url or url.startswith(('/', '\\')):
            err(errors, ident, 'expected a project-relative source path')
            continue
        target = (path.parent / url).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            err(errors, ident, f'missing or out-of-project source {url}')
            continue
        try:
            content = target.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as exc:
            err(errors, ident, f'cannot read source {url}: {exc}')
            continue
        if not re.search(rf'(?<![\w.-]){re.escape(ident)}(?![\w-]|\.\w)', content):
            err(errors, ident, f'ID missing from {url}')


def validate(plan: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    # Check the format before interpreting any of its fields.
    if 'schema_version' not in plan:
        return ['schema_version: missing plan format version'], warnings
    version = plan['schema_version']
    if version not in PLAN_VERSIONS:
        supported = ', '.join(PLAN_VERSIONS)
        return [f'schema_version: unsupported plan format {version!r}. '
                f'Supported versions are {supported}. Update tovli-plan for newer formats.'], warnings
    diagrams = plan.get('diagrams', [])
    if not isinstance(diagrams, list):
        return ['diagrams: expected an array'], warnings
    if version == '1.0' and any(
        isinstance(diagram, dict) and diagram.get('type') == 'tla_plus' for diagram in diagrams
    ):
        return [f'schema_version: TLA+ diagrams require format {TLA_PLAN_VERSION}. '
                f'Set schema_version to {TLA_PLAN_VERSION!r} for this plan.'], warnings

    for key in ('business_models', 'traceability'):
        if key in plan and version != MODEL_VERSION:
            return [f'{key} requires format {MODEL_VERSION}'], warnings
        if not isinstance(plan.get(key, []), list):
            return [f'{key}: expected an array'], warnings

    # A full JSON Schema validation is run when jsonschema is available.
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError:
        warnings.append('Install jsonschema for full type/format validation: python -m pip install jsonschema')
        required = {'metadata', 'overview', 'plan_now', 'decide', 'steps', 'history'}
        for k in sorted(required):
            if k not in plan:
                err(errors, '/', f'missing required key {k}')
    else:
        schema = read_json(SCHEMA)
        checker = FormatChecker()
        for e in sorted(Draft202012Validator(schema, format_checker=checker).iter_errors(plan), key=lambda x: str(list(x.path))):
            loc = '/'+ '/'.join(str(x) for x in e.path)
            err(errors, loc, e.message)
    if errors:
        return errors, warnings
    md = plan.get('metadata') or {}
    dec = plan.get('decide') or {}
    st = plan.get('steps') or {}
    hist = plan.get('history') or {}
    pn = plan.get('plan_now') or {}
    questions = dec.get('questions') or []
    defaults = dec.get('defaults') or []
    direct = dec.get('direct_decisions') or []
    out = dec.get('out_this_round') or []
    phases = st.get('phases') or []
    all_items: list[tuple[str, str]] = []
    def collect(items: list[dict], loc: str) -> None:
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            ident = item.get('id')
            if ident:
                all_items.append((str(ident), f'{loc}[{i}]'))
    for loc, arr in [('decide.questions', questions), ('decide.defaults', defaults),
        ('decide.direct_decisions', direct), ('decide.out_this_round', out),
        ('steps.phases', phases), ('steps.risks', st.get('risks') or []),
        ('history.events', hist.get('events') or []),
        ('plan_now.visual_examples', pn.get('visual_examples') or []),
        ('plan_now.success_measures', pn.get('success_measures') or []),
        ('plan_now.assumptions', pn.get('assumptions') or []), ('diagrams', diagrams)]:
        collect(arr, loc)
    if version == MODEL_VERSION:
        collect(plan.get('business_models', []), 'business_models')
        if plan.get('traceability') and isinstance(st.get('records'), list):
            collect(st['records'], 'steps.records')
    occurrences: dict[str, str] = {}
    for identifier, location in all_items:
        if identifier in occurrences:
            err(errors, location, f'duplicate ID {identifier!r}, first seen in {occurrences[identifier]}')
        else:
            occurrences[identifier] = location
    step_ids = {x.get('id') for x in phases if isinstance(x, dict)}
    decision_ids = {x.get('id') for a in (questions, defaults, direct) for x in a if isinstance(x, dict)}
    other_ids = set(occurrences)
    if version == MODEL_VERSION:
        validate_models(plan, step_ids, errors, warnings)
    for i, q in enumerate(questions):
        if not isinstance(q,dict): continue
        opts = [o.get('id') for o in q.get('options', []) if isinstance(o, dict)]
        if len(opts) != len(set(opts)):
            err(errors,f'decide.questions[{i}]','duplicate option IDs')
        for key in ('my_pick_option_id','selected_option_id'):
            x = q.get(key)
            if x and x not in opts:
                err(errors,f'decide.questions[{i}]',f'{key}={x!r} does not identify an option')
        if q.get('status')=='settled':
            if not q.get('selected_option_id') and not (q.get('note') or '').strip():
                err(errors,f'decide.questions[{i}]','settled question has neither a selected option nor a recorded answer in note')
            if not q.get('decided_by') or not q.get('decided_at'):
                warnings.append(f'decide.questions[{i}]: settled decision lacks who/when provenance')
        if q.get('status')=='open' and q.get('selected_option_id'):
            warnings.append(f'decide.questions[{i}]: choice recorded but question remains open; verify its status')
        for sid in q.get('related_step_ids',[]):
            if sid not in step_ids:
                err(errors,f'decide.questions[{i}]',f'unknown related step {sid!r}')
    for i, d in enumerate(defaults):
        if not isinstance(d,dict): continue
        opts = {o.get('id') for o in d.get('options',[]) if isinstance(o,dict)}
        for key in ('default_option_id','selected_option_id'):
            x=d.get(key)
            if x and x not in opts:
                err(errors,f'decide.defaults[{i}]',f'{key}={x!r} does not identify an option')
        if d.get('status') == 'proposed' and d.get('selected_option_id'):
            warnings.append(f'decide.defaults[{i}]: selected option exists but default still proposed')
        if d.get('status') in ('implicitly_accepted','explicitly_accepted','overridden'):
            if not d.get('accepted_by') or not d.get('accepted_at'):
                warnings.append(f'decide.defaults[{i}]: accepted default needs who/when provenance')
            if d.get('status')=='implicitly_accepted':
                warnings.append(f'decide.defaults[{i}]: implicit acceptance requires an explicitly agreed rule documented in history')
            if d.get('status')=='overridden' and d.get('selected_option_id')==d.get('default_option_id'):
                warnings.append(f'decide.defaults[{i}]: override equals default; check status')
    graph: dict[str,list[str]]={x:[] for x in step_ids if x}
    for i,s in enumerate(phases):
        if not isinstance(s,dict): continue
        sid=s.get('id')
        for dep in s.get('depends_on',[]):
            if dep not in step_ids:
                err(errors,f'steps.phases[{i}]',f'unknown prerequisite step {dep!r}')
            elif dep==sid:
                err(errors,f'steps.phases[{i}]','step depends on itself')
            else: graph[sid].append(dep)
        for d in s.get('decision_ids',[]):
            if d not in decision_ids:
                err(errors,f'steps.phases[{i}]',f'unknown decision reference {d!r}')
        if s.get('status')=='done' and not (s.get('done_when') or '').strip():
            warnings.append(f'steps.phases[{i}]: done step has no completion criterion')
        if s.get('status') in ('in_progress','done') and s.get('commitment_status') == 'proposed':
            warnings.append(f'steps.phases[{i}]: execution status indicates work, but step is only proposed')
        if s.get('commitment_status')=='committed' and not s.get('owner'):
            warnings.append(f'steps.phases[{i}]: committed step has no accountable owner')
    visited: dict[str,int]={}
    def visit(n: str):
        v=visited.get(n,0)
        if v==1: raise ValueError(n)
        if v==2: return
        visited[n]=1
        for child in graph.get(n,[]): visit(child)
        visited[n]=2
    try:
        for step in graph: visit(step)
    except ValueError as exc:
        err(errors,'steps.phases',f'cycle in dependencies involving {exc}')
    for i, diag in enumerate(diagrams):
        loc = f'diagrams[{i}]'
        if not isinstance(diag, dict):
            err(errors, loc, 'diagram must be an object')
            continue
        diagram_error_count = len(errors)
        nodes, edges = diag.get('nodes'), diag.get('edges')
        if not isinstance(nodes, list) or not isinstance(edges, list):
            err(errors, loc, 'nodes and edges must be arrays')
            continue
        node_ids = {node['id'] for node in nodes
                    if isinstance(node, dict) and isinstance(node.get('id'), str)}
        if len(node_ids) != len(nodes):
            err(errors, loc, 'missing or duplicate node IDs')
        for j, edge in enumerate(edges):
            edge_loc = f'{loc}.edges[{j}]'
            if not isinstance(edge, dict):
                err(errors, edge_loc, 'edge must be an object')
                continue
            for key in ('from', 'to'):
                endpoint = edge.get(key)
                if not isinstance(endpoint, str) or endpoint not in node_ids:
                    err(errors, edge_loc, f'{key}={endpoint!r} not in nodes')
        if diag.get('type') == 'tla_plus' and len(errors) == diagram_error_count:
            validate_tla_graph(diag, node_ids, loc, errors, warnings)
        for d in diag.get('related_decision_ids',[]):
            if d not in decision_ids: err(errors,loc,f'unknown decision {d!r}')
    for i,vis in enumerate(pn.get('visual_examples') or []):
        for ann in vis.get('decision_annotations') or []:
            if ann.get('decision_id') not in decision_ids:
                err(errors,f'plan_now.visual_examples[{i}]',f'unknown decision annotation {ann.get("decision_id")!r}')
    for i,j in enumerate(pn.get('user_journey') or []):
        for d in j.get('linked_decision_ids') or []:
            if d not in decision_ids: err(errors,f'plan_now.user_journey[{i}]',f'unknown decision {d!r}')
    for i,r in enumerate(st.get('risks') or []):
        for s in r.get('linked_step_ids') or []:
            if s not in step_ids: err(errors,f'steps.risks[{i}]',f'unknown step {s!r}')
    ask=md.get('immediate_ask') or {}
    if ask.get('status')=='none' and any(q.get('status')=='open' and q.get('blocking',True) for q in questions):
        warnings.append('metadata.immediate_ask: says none, but one or more blocking decisions remain open')
    for ref in ask.get('linked_ids',[]):
        if ref not in other_ids: warnings.append(f'metadata.immediate_ask: linked ID {ref!r} is not defined')
    versions=hist.get('versions') or []
    if versions and md.get('version')!=versions[-1].get('version'):
        err(errors,'metadata.version',f"{md.get('version')!r} disagrees with latest recorded version {versions[-1].get('version')!r}")
    return errors,warnings


def write_text(path: Path, content: str, *, overwrite: bool) -> None:
    output = path.open('w' if overwrite else 'x', encoding='utf-8')
    try:
        with output:
            output.write(content)
    except (OSError, KeyboardInterrupt):
        if not overwrite:
            path.unlink()
        raise


def render(plan: dict, target: Path, *, overwrite: bool = True):
    template=(ASSETS/'plan-viewer.html').read_text(encoding='utf-8')
    if template.count('__PLAN_DATA__')!=1:
        raise ValueError('HTML template must contain exactly one __PLAN_DATA__ placeholder')
    # JSON in a script[type=application/json] requires escaping HTML-significant bytes.
    embedded=json.dumps(plan,ensure_ascii=False,separators=(',',':'))
    embedded=(embedded.replace('&','\\u0026').replace('<','\\u003c')
              .replace('>','\\u003e').replace('\u2028','\\u2028').replace('\u2029','\\u2029'))
    rendered=template.replace('__PLAN_DATA__',embedded)
    title=plan.get('metadata',{}).get('title') or 'Work plan'
    rendered=rendered.replace('<title>Tovli Plan</title>',
        '<title>'+html.escape(str(title))+' | Planning Canvas</title>',1)
    target.parent.mkdir(parents=True,exist_ok=True)
    write_text(target, rendered, overwrite=overwrite)
    return target


def report(errors,warnings):
    for issue in errors: print('ERROR: '+issue,file=sys.stderr)
    for issue in warnings: print('WARNING: '+issue,file=sys.stderr)
    if not errors: print(f'Validated: 0 errors, {len(warnings)} warning(s).')


def next_plan_number(directory: Path) -> int:
    highest = 0
    for path in directory.iterdir():
        if path.suffix.lower() not in {'.json', '.html'} or not path.is_file():
            continue
        match = re.fullmatch(r'PLAN-([0-9]+)(?:-.+)?', path.stem, re.IGNORECASE)
        if match is None and path.suffix.lower() == '.json':
            # Plans created with the original explicit-path command may only carry an ID in JSON.
            try:
                metadata = read_json(path).get('metadata')
            except ValueError:
                continue
            if isinstance(metadata, dict):
                match = re.fullmatch(r'PLAN-([0-9]+)', str(metadata.get('id')), re.IGNORECASE)
        if match:
            highest = max(highest, int(match[1]))
    return highest + 1


def write_plan(data: dict, path: Path, *, force: bool = False) -> int:
    out = path.with_suffix('.html')
    if path == out:
        raise ValueError('Expected a JSON path, received an HTML path')
    for target in (path, out):
        if target.exists() and not force:
            raise ValueError(f'{target} already exists (use --force to replace)')
    errors, warnings = validate(data)
    report(errors, warnings)
    if errors:
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n', overwrite=force)
    try:
        render(data, out, overwrite=force)
    except (OSError, ValueError, KeyboardInterrupt):
        if not force:
            path.unlink()
        raise
    print(f'Created {path} and {out}')
    return 0


def init_numbered_plan(data: dict, directory: Path) -> int:
    title = unicodedata.normalize('NFKC', data['metadata']['title'])
    slug = '-'.join(re.findall(r'[^\W_]+', title.lower()))[:80].rstrip('-')
    if not slug:
        raise ValueError('The plan title must contain a letter or number')

    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / '.tovli-plan-init.lock'
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError(f'Numbered plan creation is already locked in {directory}. Retry when it finishes.') from exc
    try:
        plan_id = f'PLAN-{next_plan_number(directory):03d}'
        data['metadata']['id'] = plan_id
        return write_plan(data, directory / f'{plan_id}-{slug}.json')
    finally:
        lock.rmdir()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest='command',required=True)
    init=cmds.add_parser('init',help='Create a plan JSON and matching HTML viewer')
    destination=init.add_mutually_exclusive_group(required=True)
    destination.add_argument('path',nargs='?',type=Path,help='Explicit destination JSON path')
    destination.add_argument('--directory',type=Path,help='Planning directory for automatic numbering')
    init.add_argument('--title',help='Plan title (required with --directory)')
    init.add_argument('--id',help='Custom plan ID for an explicit JSON path')
    init.add_argument('--date',default=date.today().isoformat())
    init.add_argument('--force',action='store_true')
    v=cmds.add_parser('validate',help='Validate a plan JSON file')
    v.add_argument('path',type=Path)
    v.add_argument('--project-root', type=Path, help='Check traced local source files and IDs within this project')
    v.add_argument('--strict',action='store_true',help='Warnings also make validation fail')
    r=cmds.add_parser('render',help='Generate the standalone HTML viewer for a plan JSON file')
    r.add_argument('path',type=Path)
    r.add_argument('--out',type=Path,help='HTML destination (default: same filename stem as the JSON)')
    r.add_argument('--strict',action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.command=='init':
            if args.directory is not None and (not args.title or args.id is not None or args.force):
                init.error('--directory requires --title and cannot be used with --id or --force')
            data=read_json(ASSETS/'plan.template.json')
            if args.id is not None:
                data['metadata']['id']=args.id
            if args.title is not None:
                data['metadata']['title']=args.title
            data['metadata']['as_of']=args.date
            data['plan_now']['as_of']=args.date
            data['history']['versions']=[{'version':'v1','date':args.date,'stage':'Discovering','change_summary':'Initialized blank planning template'}]
            if args.directory is not None:
                return init_numbered_plan(data, args.directory)
            return write_plan(data, args.path, force=args.force)
        else:
            plan=read_json(args.path)
            errors, warnings = validate(plan)
            if not errors and args.command == 'validate' and args.project_root:
                check_sources(plan, args.path, args.project_root, errors)
            report(errors, warnings)
            if errors or (args.strict and warnings): return 1
            if args.command=='render':
                out=args.out or args.path.with_suffix('.html')
                render(plan,out)
                print(f'Rendered {out}')
    except (ValueError,OSError) as exc:
        print(f'ERROR: {exc}',file=sys.stderr)
        return 2
    return 0

if __name__=='__main__':
    sys.exit(main())
