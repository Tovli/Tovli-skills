"""Export a plan's business model as descriptive OMG XML, without diagram coordinates."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from plan_tool import read_json, report, validate, write_text


def xml_id(prefix, ident):
    # Stable even if activities or rules are reordered.
    return prefix + '_' + ident.encode('utf-8').hex()


def process_xml(model):
    root = ET.Element('definitions', xmlns='http://www.omg.org/spec/BPMN/20100524/MODEL',
                      targetNamespace='urn:tovli:process')
    process = ET.SubElement(root, 'process', id=xml_id('Process', model['id']),
                            name=model['title'], isExecutable='false')
    kinds = {'start': 'startEvent', 'end': 'endEvent', 'task': 'task',
             'exclusive': 'exclusiveGateway', 'parallel': 'parallelGateway'}
    nodes = {}
    for node in model['nodes']:
        nodes[node['id']] = ET.SubElement(process, kinds[node['kind']],
                                          id=xml_id('Node', node['id']), name=node['label'])
    for i, edge in enumerate(model['edges'], 1):
        flow = ET.SubElement(process, 'sequenceFlow', id=f'Flow_{i}',
                             sourceRef=nodes[edge['from']].get('id'),
                             targetRef=nodes[edge['to']].get('id'))
        if 'label' in edge:
            flow.set('name', edge['label'])
    return root


def case_xml(model):
    root = ET.Element('definitions', xmlns='http://www.omg.org/spec/CMMN/20151109/MODEL',
                      targetNamespace='urn:tovli:case')
    case = ET.SubElement(root, 'case', id=xml_id('Case', model['id']), name=model['title'])
    stage = ET.SubElement(case, 'casePlanModel', id='CasePlan', name=model['title'])
    ET.SubElement(stage, 'documentation').text = model['completion']
    table = ET.Element('planningTable', id='DiscretionaryTasks')
    definitions = []
    sentries = []
    for item in model['items']:
        ident = item['id']
        kind = 'milestone' if item['kind'] == 'milestone' else 'humanTask'
        definition = ET.Element(kind, id=xml_id('Definition', ident), name=item['label'])
        definitions.append(definition)
        if item['kind'] == 'discretionary':
            element = ET.SubElement(table, 'discretionaryItem')
        else:
            element = ET.SubElement(stage, 'planItem')
        element.set('id', xml_id('Item', ident))
        element.set('definitionRef', definition.get('id'))
        element.set('name', item['label'])
        if item['kind'] == 'required':
            rule = ET.SubElement(ET.SubElement(element, 'itemControl'), 'requiredRule')
            ET.SubElement(rule, 'condition', language='text/plain').text = 'true'
        for criterion in ('entry', 'exit'):
            if criterion in item:
                sentry = ET.Element('sentry', id=xml_id(criterion, ident))
                sentries.append(sentry)
                condition = ET.SubElement(ET.SubElement(sentry, 'ifPart'), 'condition', language='text/plain')
                condition.text = item[criterion]
                ET.SubElement(element, criterion + 'Criterion', sentryRef=sentry.get('id'))
    stage.extend(sentries)
    if len(table):
        stage.append(table)
    stage.extend(definitions)
    return root


def decision_xml(model):
    root = ET.Element('definitions', xmlns='https://www.omg.org/spec/DMN/20191111/MODEL/',
                      namespace='urn:tovli:decision', name=model['title'])
    decision = ET.SubElement(root, 'decision', id=xml_id('Decision', model['id']), name=model['title'])
    table = ET.SubElement(decision, 'decisionTable', hitPolicy=model['hit_policy'])
    for column in model['inputs']:
        entry = ET.SubElement(table, 'input', label=column['name'])
        expression = ET.SubElement(entry, 'inputExpression', typeRef='string')
        ET.SubElement(expression, 'text').text = column['name']
        allowed = ET.SubElement(entry, 'inputValues')
        ET.SubElement(allowed, 'text').text = ', '.join(
            json.dumps(value, ensure_ascii=False) for value in column['values'])
    ET.SubElement(table, 'output', label=model['output'], typeRef='string')
    for row in model['rules']:
        rule = ET.SubElement(table, 'rule', id=xml_id('Rule', row['id']))
        for value in row['when']:
            cell = ET.SubElement(rule, 'inputEntry')
            ET.SubElement(cell, 'text').text = '-' if value == '-' else json.dumps(value, ensure_ascii=False)
        result = ET.SubElement(rule, 'outputEntry')
        ET.SubElement(result, 'text').text = json.dumps(row['then'], ensure_ascii=False)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('model_id')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        plan = read_json(args.plan)
        errors, warnings = validate(plan)
        report(errors, warnings)
        if errors:
            return 1
        model = next((m for m in plan.get('business_models', []) if m['id'] == args.model_id), None)
        if model is None:
            parser.error('unknown business model ID')
        exporters = {'dmn': decision_xml, 'bpmn': process_xml, 'cmmn': case_xml}
        root = exporters[model['type']](model)
        ET.indent(root)
        xml = ET.tostring(root, encoding='unicode', xml_declaration=True)
        ET.fromstring(xml)
        write_text(args.output, xml + '\n', overwrite=False)
    except (OSError, ValueError, ET.ParseError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
