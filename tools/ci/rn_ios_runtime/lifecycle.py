"""Fixed owned iOS simulator lifecycle; no action occurs during import/tests.

The caller supplies finite pinned simctl calls, strict receiver callbacks and
installed app identity checks. This module never discovers/adopts another
app/device, resets a store, substitutes a runtime, or directly signals app PIDs.
"""
import re
import report_validator as reports_contract

RUNTIME = 'com.apple.CoreSimulator.SimRuntime.iOS-26-5'
DEVICE_TYPE = 'com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro'
BUNDLE = 'dev.hoyadb.phase7.rn.consumer'
UUID = r'[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}'


def require(value, problem):
    if not value: raise ValueError(problem)


def decoded(raw):
    require(type(raw) is bytes and len(raw) <= 16 * 1024 * 1024, 'simctl-json-size')
    return reports_contract.decode(raw)


def device_rows(raw):
    data = decoded(raw)
    require(type(data) is dict and type(data.get('devices')) is dict, 'device-list')
    rows = []
    for runtime, entries in data['devices'].items():
        require(type(entries) is list, 'device-list')
        for entry in entries:
            require(type(entry) is dict and re.fullmatch(UUID, entry.get('udid', '')), 'device-identity')
            rows.append(dict(entry, runtime=runtime))
    require(len({row['udid'] for row in rows}) == len(rows), 'duplicate-device')
    return rows


def run_device(call, reports, finish, verify_app, pid_gone, app, name):
    state = {'runtime_complete': False, 'cleanup_complete': True, 'launches': [],
             'created_device': None, 'cleanup_errors': []}
    owned, installed, booted, active = None, False, False, None
    try:
        require(re.fullmatch('hoyadb-rn-[A-Za-z0-9_-]{1,64}', name), 'owned-device-name')
        runtimes = decoded(call(['list', 'runtimes', '--json'], 30))
        matches = [row for row in runtimes.get('runtimes', []) if row.get('identifier') == RUNTIME]
        require(len(matches) == 1, 'runtime-unavailable')
        runtime = matches[0]
        require(runtime.get('version') == '26.5' and runtime.get('buildversion') == '23F77'
                and runtime.get('isAvailable') is True and 'x86_64' in runtime.get('supportedArchitectures', [])
                and DEVICE_TYPE in [row.get('identifier') for row in runtime.get('supportedDeviceTypes', [])], 'runtime-profile')
        before = device_rows(call(['list', 'devices', '--json'], 30))
        require(not any(row.get('name') == name for row in before), 'device-name-exists')
        created = call(['create', name, DEVICE_TYPE, RUNTIME], 60).decode('ascii').strip()
        require(re.fullmatch(UUID, created) and created not in {row['udid'] for row in before}, 'fresh-device-identity')
        # A verified fresh create response establishes this command's ownership
        # even if the following metadata query fails. Never adopt a prior UUID.
        owned = created
        state['created_device'] = owned
        after = device_rows(call(['list', 'devices', '--json'], 30))
        selected = [row for row in after if row['udid'] == created]
        require(len(selected) == 1 and selected[0].get('name') == name and selected[0]['runtime'] == RUNTIME
                and selected[0].get('state') == 'Shutdown' and selected[0].get('isAvailable') is True, 'created-device-unobserved')
        # A partial boot failure still needs an owned shutdown attempt.
        booted = True
        call(['boot', owned], 60)
        call(['bootstatus', owned, '-b'], 300)
        installed = True  # A failed/partial install still requires owned cleanup.
        call(['install', owned, str(app)], 120)
        require(verify_app(owned) is True, 'installed-app-identity')
        for mode in reports_contract.MODES:
            raw = call(['launch', owned, BUNDLE], 60, {'SIMCTL_CHILD_HOYA_RN_MODE': mode})
            match = re.fullmatch(re.escape(BUNDLE) + r': ([1-9][0-9]{0,9})\s*', raw.decode('ascii'))
            require(match is not None, 'launch-pid')
            pid = int(match[1])
            require(pid not in [row['pid'] for row in state['launches']], 'separate-process-unobserved')
            active = pid
            state['launches'].append({'mode': mode, 'pid': pid})
            report = reports(mode, pid)
            require(type(report) is dict and report.get('validated') is True, 'report-incomplete')
            call(['terminate', owned, BUNDLE], 30)
            require(pid_gone(pid) is True, 'prior-process-still-observed')
            active = None
        result = finish()
        require(type(result) is dict and result.get('complete') is True, 'receiver-incomplete')
        state['reports'] = result
        state['runtime_complete'] = True
    except BaseException as error:
        state['error_type'] = type(error).__name__
    finally:
        if owned is not None:
            commands = []
            if active is not None: commands.append(['terminate', owned, BUNDLE])
            if installed: commands.append(['uninstall', owned, BUNDLE])
            if booted: commands.append(['shutdown', owned])
            commands.append(['delete', owned])
            for command in commands:
                try: call(command, 60)
                except BaseException as error: state['cleanup_errors'].append(type(error).__name__)
            state['cleanup_complete'] = not state['cleanup_errors']
            if not state['cleanup_complete']: state['runtime_complete'] = False
    return state
