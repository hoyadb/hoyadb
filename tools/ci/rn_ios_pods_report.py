"""Pure local Pod source-report classification. Never launches any payload."""
SCHEMA='hoyadb.pod.loaded-source/1'
PURPOSE='Ordinary owned Pod install source observation only'
PHASES={'at_exit','warm','after'}
KEYS={'schema','purpose','ruby_description','ruby_executable','gem_paths','input_sha256','identities_sha256','reporter_sha256',
      'entry_specs','entry_features','spec_snapshots','feature_snapshots','loaded_features','loaded_plugin_specs',
      'plugin_manager_observed','warm_delta','collection_delta','original_exit','collection_error_classes'}

def valid_specs(value):
    return type(value) is dict and all(type(n) is str and type(v) is dict and set(v)=={'version','specification_path','gem_directory'}
        and type(v['version']) is str and type(v['gem_directory']) is str
        and (v['specification_path'] is None or type(v['specification_path']) is str) for n,v in value.items())

def names(value):
    return type(value) is list and all(type(n) is str for n in value) and len(value)==len(set(value))

def shape(r):
    if type(r) is not dict or set(r)!=KEYS:return False
    if any(type(r[k]) is not str for k in ['schema','purpose','ruby_description','ruby_executable','input_sha256','identities_sha256','reporter_sha256']):return False
    if not valid_specs(r['entry_specs']) or not names(r['entry_features']) or not names(r['gem_paths']):return False
    for key in ['spec_snapshots','feature_snapshots']:
        if type(r[key]) is not dict or set(r[key])!=PHASES:return False
    if any(not valid_specs(v) for v in r['spec_snapshots'].values()) or any(not names(v) for v in r['feature_snapshots'].values()):return False
    if not valid_specs(r['loaded_plugin_specs']) or type(r['plugin_manager_observed']) is not bool:return False
    if type(r['loaded_features']) is not list:return False
    for f in r['loaded_features']:
        if type(f) is not dict or set(f)!={'feature','path','sha256'} or type(f['feature']) is not str:return False
        if f['path'] is not None and type(f['path']) is not str:return False
        if f['sha256'] is not None and (type(f['sha256']) is not str or len(f['sha256'])!=64 or any(c not in '0123456789abcdef' for c in f['sha256'])):return False
    if not names([f['feature'] for f in r['loaded_features']]):return False
    for key in ['warm_delta','collection_delta']:
        v=r[key]
        if type(v) is not dict or set(v)!={'added','removed'} or any(not names(n) for n in v.values()):return False
    e=r['original_exit']
    return (type(e) is dict and set(e)=={'kind','status','exception_class'} and type(e['kind']) is str
        and (e['status'] is None or type(e['status']) is int)
        and (e['exception_class'] is None or type(e['exception_class']) is str)
        and type(r['collection_error_classes']) is list and all(type(n) is str for n in r['collection_error_classes']))

def delta(before,after):
    return {'added':[n for n in after if n not in before],'removed':[n for n in before if n not in after]}

def validate(report,data,*,pod_exit):
    result={'metadata_complete':False,'metadata_known':False,'pod_graph_acceptance':False,'platform_acceptance':False,
            'source_integrity_requires_external_prepost_receipts':True,'unknown_spec_count':0,'unknown_feature_count':0,'problems':[]}
    if not shape(report):result['problems']=['report-shape'];return result
    ids=data['_identities'];targets=ids['target_specs'];bootstrap=ids['bootstrap_specs'];stdlib=ids['stdlib_specs']
    additional=data.get('additional_specs',{})
    allowed={**targets,**stdlib,**bootstrap,**additional};specs=report['spec_snapshots'];snapshots=report['feature_snapshots']
    unknown_specs={n for v in specs.values() for n,s in v.items() if allowed.get(n)!=s}
    unknown_specs.update(n for n,s in report['entry_specs'].items() if bootstrap.get(n)!=s)
    files={**data['expected_files'],data['reporter_path']:data['reporter_sha256']};core=ids['builtin_features']
    aliases=data.get('feature_aliases',{})
    def known(f):
        return ((f['path'] is None and f['sha256'] is None and f['feature'] in core)
                or (f['path'] is not None and aliases.get(f['feature'],f['feature'])==f['path'] and f['sha256'] is not None and files.get(f['path'])==f['sha256']))
    unknown_features={f['feature'] for f in report['loaded_features'] if not known(f)}
    actual_names={f['feature'] for f in report['loaded_features']}
    union=set(report['entry_features']).union(*snapshots.values());unknown_features.update(union-actual_names)
    required=set(bootstrap)|{'cocoapods','xcodeproj'}|set(data['expected_plugin_gems'])
    plugin_specs={n:targets[n] for n in data['expected_plugin_gems']}
    warm=delta(snapshots['at_exit'],snapshots['warm']);collection=delta(snapshots['warm'],snapshots['after'])
    checks={
      'runtime-or-input-identity':all(report[k]==data[k] for k in ['ruby_description','input_sha256','identities_sha256','reporter_sha256'])
        and report['ruby_executable']==data['ruby_path'] and report['gem_paths']==data['gem_paths'],
      'schema-or-purpose':report['schema']==SCHEMA and report['purpose']==PURPOSE,
      'entry-bootstrap':report['entry_specs']==bootstrap,
      'unknown-specs':not unknown_specs,'unknown-features':not unknown_features and union==actual_names,
      'missing-root-specs':all(required<=set(v) for v in specs.values()),
      'plugin-selection':report['plugin_manager_observed'] is True and report['loaded_plugin_specs']==plugin_specs
        and all(set(data['expected_plugins'])<=set(v) for v in snapshots.values()),
      'reporter-source':all(data['reporter_path'] in v for v in snapshots.values()),
      'collection-drift':snapshots['warm']==snapshots['after'] and specs['warm']==specs['after']
        and report['warm_delta']==warm and report['collection_delta']==collection and not warm['removed']
        and set(report['entry_features'])<=set(snapshots['at_exit']),
      'collection-errors':not report['collection_error_classes'],
    }
    result['problems']=[k for k,v in checks.items() if not v]
    result['metadata_known']=not result['problems']
    e=report['original_exit'];original_ok=(e=={'kind':'normal','status':None,'exception_class':None}
        or e=={'kind':'system_exit','status':0,'exception_class':'SystemExit'})
    if not(type(pod_exit) is int and pod_exit==0 and original_ok):result['problems'].append('pod-failed-or-unobserved')
    result.update(unknown_spec_count=len(unknown_specs),unknown_feature_count=len(unknown_features),
        selected_spec_count=len(specs['after']),target_spec_count=len(set(specs['after'])&set(targets)),
        inactive_target_count=len(set(targets)-set(specs['after'])),stdlib_spec_count=len(set(specs['after'])&set(stdlib)),
        additional_spec_count=len(set(specs['after'])&set(additional)),
        loaded_feature_count=len(report['loaded_features']),loaded_plugin_spec_count=len(report['loaded_plugin_specs']),
        warm_added_count=len(warm['added']),warm_removed_count=len(warm['removed']),
        collection_added_count=len(collection['added']),collection_removed_count=len(collection['removed']),
        collection_error_count=len(report['collection_error_classes']))
    result['metadata_complete']=not result['problems']
    return result
