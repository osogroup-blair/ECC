import pathlib, runpy, tempfile, unittest, os
P=pathlib.Path
M=runpy.run_path(str(P(__file__).resolve().parents[1]/'controller/native-runtime-profile.py'))
def policy():
    return {'stage':'runtime_preflight','readPaths':['src','docs'],'writePaths':['src'],'protectedPaths':['docs'],'tools':['list_directory','read_file','write_file','edit_file']}
class RuntimeProfileTest(unittest.TestCase):
    def test_profile_denies_other_tools_and_forces_confirmation(self):
        cfg=M['settings'](policy());agent=cfg['agent'];profile=agent['profiles'][agent['default_profile']]
        self.assertEqual(set(profile['tools']),M['TOOLS']);self.assertFalse(profile['enable_all_context_servers']);self.assertEqual(agent['tool_permissions']['default'],'deny')
        for n in ('write_file','edit_file'):
            self.assertEqual(agent['tool_permissions']['tools'][n]['always_confirm'][0]['pattern'],'(?s).*')
        self.assertFalse(agent['auto_generate_thread_titles']);self.assertFalse(agent['auto_compact']['enabled'])
        model=cfg['language_models']['openai_compatible']['oso-router'];self.assertEqual(model['api_url'],'http://127.0.0.1:32123/v1');self.assertFalse(model['available_models'][0]['capabilities']['parallel_tool_calls'])
    def test_policy_rejects_execution_protected_and_nested_writes(self):
        for patch in ({'stage':'execution'},{'writePaths':['docs']},{'writePaths':['src','src/sub']},{'writePaths':['../escape']},{'writePaths':['other']},{'tools':['terminal']}):
            with self.assertRaises(RuntimeError):M['settings']({**policy(),**patch})
    def test_exact_writable_mount_and_existing_canary_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=P(tmp).resolve();(root/'src').mkdir()
            self.assertEqual(M['mount_args'](root,policy()),['--bind',str(root/'src'),'/workspace/task/src'])
            (root/'src'/M['CANARY']).write_bytes(b'existing')
            with self.assertRaises(RuntimeError):M['mount_args'](root,policy())
    def test_symlink_writable_root_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=P(tmp).resolve();(root/'other').mkdir();(root/'src').symlink_to(root/'other',target_is_directory=True)
            with self.assertRaises(RuntimeError):M['mount_args'](root,policy())
    def test_wrong_mount_set_rejected_before_identity_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=P(tmp).resolve()
            for mounts in ([['1','0','0:1','/','/workspace/task','rw']],[['1','0','0:1','/','/workspace/task','ro'],['2','1','0:1','/','/workspace/task/docs','rw']]):
                with self.assertRaises(RuntimeError):M['mount_check'](mounts,root,policy(),root)
    def test_read_only_profile_has_no_writable_mounts_or_edit_tools(self):
        p={**policy(),'writePaths':[],'tools':['read_file','list_directory']}
        self.assertEqual(set(M['settings'](p)['agent']['profiles']['ecc-task']['tools']),{'read_file','list_directory'})
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(M['mount_args'](P(tmp).resolve(),p),[])
        with self.assertRaises(RuntimeError):M['settings']({**p,'tools':['read_file','list_directory','edit_file']})
if __name__=='__main__':unittest.main()
