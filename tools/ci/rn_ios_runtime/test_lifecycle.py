"""Pure lifecycle controls; no simulator, process, listener or application runs."""
import json
from pathlib import Path
import unittest
import lifecycle as l

UDID='12345678-1234-1234-1234-123456789ABC'
OLD='AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA'
RUNTIME='com.apple.CoreSimulator.SimRuntime.iOS-26-5'
TYPE='com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro'
BUNDLE='dev.hoyadb.phase7.rn.consumer'


class Backend:
    def __init__(self):self.calls=[];self.created=False;self.booted=False;self.pid=200;self.fail=None;self.events=[]
    def __call__(self,args,seconds,environment=None):
        self.calls.append((args,seconds,environment))
        if self.fail==args[0]:raise ValueError('fixed-failure')
        if args[:2]==['list','runtimes']:
            return json.dumps({'runtimes':[{'identifier':RUNTIME,'version':'26.5','buildversion':'23F77','isAvailable':True,'supportedArchitectures':['x86_64'],'supportedDeviceTypes':[{'identifier':TYPE}]}]}).encode()
        if args[:2]==['list','devices']:
            devices=[{'udid':OLD,'name':'preexisting','state':'Shutdown','isAvailable':True}]
            if self.created:devices.append({'udid':UDID,'name':'hoyadb-rn-owned','state':'Booted' if self.booted else 'Shutdown','isAvailable':True})
            return json.dumps({'devices':{RUNTIME:devices}}).encode()
        if args[0]=='create':self.created=True;return (UDID+'\n').encode()
        if args[0]=='boot':self.booted=True
        if args[0]=='launch':self.pid+=1;return f'{BUNDLE}: {self.pid}\n'.encode()
        return b''
    def reports(self,mode,pid):self.events.append(('report',mode,pid));return {'validated':True}


class LifecycleTests(unittest.TestCase):
    def run_one(self,b=None,**changes):
        b=b or Backend();args={'call':b,'reports':b.reports,'finish':lambda:{'complete':True},'verify_app':lambda device:True,'pid_gone':lambda pid:True,'app':Path('/owned/HoyaConsumer.app'),'name':'hoyadb-rn-owned'};args.update(changes)
        return l.run_device(**args),b

    def test_three_distinct_launches_restart_and_only_created_device_cleanup(self):
        result,b=self.run_one()
        self.assertTrue(result['runtime_complete']);self.assertTrue(result['cleanup_complete'])
        self.assertEqual([x[1] for x in b.events],['all','writer','reader'])
        self.assertEqual(len(set(x[2] for x in b.events)),3)
        launches=[r for r in b.calls if r[0][0]=='launch']
        self.assertEqual([r[2] for r in launches],[{'SIMCTL_CHILD_HOYA_RN_MODE':m} for m in ['all','writer','reader']])
        for args,_seconds,_env in b.calls:
            self.assertNotIn('booted',args);self.assertNotIn('erase',args)
            if args[0] in ['boot','bootstatus','install','launch','terminate','uninstall','shutdown','delete']:self.assertEqual(args[1],UDID)
        self.assertEqual([x[0][0] for x in b.calls][-3:],['uninstall','shutdown','delete'])

    def test_failure_retains_owned_cleanup_without_touching_existing_device(self):
        b=Backend();b.fail='install';result,_=self.run_one(b)
        self.assertFalse(result['runtime_complete']);self.assertTrue(result['cleanup_complete'])
        self.assertIn(['delete',UDID],[x[0] for x in b.calls])
        self.assertFalse(b.events)

    def test_failed_post_create_list_still_deletes_exact_new_uuid(self):
        b=Backend();ordinary=b.__call__
        def call(args,seconds,environment=None):
            if args[:2]==['list','devices'] and b.created:raise ValueError('post-create-list')
            return ordinary(args,seconds,environment)
        result,_=self.run_one(b,call=call)
        self.assertFalse(result['runtime_complete']);self.assertEqual(result['created_device'],UDID)
        self.assertIn(['delete',UDID],[x[0] for x in b.calls])
        self.assertNotIn(['delete',OLD],[x[0] for x in b.calls])

    def test_partial_boot_failure_still_attempts_owned_shutdown_before_delete(self):
        b=Backend();ordinary=b.__call__
        def call(args,seconds,environment=None):
            if args[0]=='boot':b.booted=True;raise ValueError('partial-boot')
            return ordinary(args,seconds,environment)
        result,_=self.run_one(b,call=call)
        self.assertFalse(result['runtime_complete'])
        self.assertEqual([x[0] for x in b.calls][-2:],[['shutdown',UDID],['delete',UDID]])

    def test_preexisting_create_response_cannot_be_enrolled_or_deleted(self):
        b=Backend();ordinary=b.__call__
        def call(args,seconds,environment=None):
            if args[0]=='create':return (OLD+'\n').encode()
            return ordinary(args,seconds,environment)
        result,_=self.run_one(b,call=call)
        self.assertFalse(result['runtime_complete'])
        self.assertFalse(any(x[0][0] in ['boot','delete'] for x in b.calls))

    def test_missing_or_wrong_runtime_never_creates_or_substitutes(self):
        b=Backend();ordinary=b.__call__
        def call(args,seconds,environment=None):
            if args[:2]==['list','runtimes']:return b'{"runtimes":[]}'
            return ordinary(args,seconds,environment)
        result,_=self.run_one(b,call=call)
        self.assertFalse(result['runtime_complete']);self.assertFalse(b.created)

    def test_report_failure_duplicate_pid_or_live_old_process_rejects(self):
        for case in ['report','duplicate','still-live']:
            with self.subTest(case=case):
                b=Backend();changes={}
                if case=='report':changes['reports']=lambda _m,_p:False
                if case=='still-live':changes['pid_gone']=lambda _p:False
                if case=='duplicate':
                    ordinary=b.__call__
                    def call(args,seconds,environment=None):
                        if args[0]=='launch':return f'{BUNDLE}: 200\n'.encode()
                        return ordinary(args,seconds,environment)
                    changes['call']=call
                result,_=self.run_one(b,**changes)
                self.assertFalse(result['runtime_complete'])
                self.assertIn(['delete',UDID],[x[0] for x in b.calls])

    def test_cleanup_failure_cannot_be_hidden_by_valid_reports(self):
        b=Backend();b.fail='uninstall';result,_=self.run_one(b)
        self.assertFalse(result['runtime_complete']);self.assertFalse(result['cleanup_complete'])
        self.assertIn(['shutdown',UDID],[x[0] for x in b.calls]);self.assertIn(['delete',UDID],[x[0] for x in b.calls])

    def test_installed_app_identity_must_be_verified_before_any_launch(self):
        result,b=self.run_one(verify_app=lambda _d:False)
        self.assertFalse(result['runtime_complete']);self.assertFalse(b.events)
        self.assertNotIn('launch',[x[0][0] for x in b.calls])


if __name__=='__main__':unittest.main()
