import unittest
from unittest.mock import patch, call
from tools import smb_start

class StartTests(unittest.TestCase):
    def test_start_order(self):
        with patch.object(smb_start, 'preflight') as pre, patch.object(smb_start, 'invoke') as run, patch.object(smb_start, 'wait_tcp') as wait:
            smb_start.start('10.0.0.5', 445, True)
        pre.assert_called_once_with('10.0.0.5',445,True)
        self.assertEqual(run.call_args_list, [call('prepare'),call('up','--bind','10.0.0.5','--port','445','--allow-network'),call('probe','--bind','10.0.0.5','--port','445','--allow-network')])
        wait.assert_called_once_with('10.0.0.5',445)

    def test_failed_preflight_does_not_mutate(self):
        with patch.object(smb_start, 'preflight', side_effect=RuntimeError('blocked')), patch.object(smb_start, 'invoke') as run:
            with self.assertRaises(RuntimeError): smb_start.start('127.0.0.1',445,False)
        run.assert_not_called()

    def test_failed_readiness_does_not_probe(self):
        with patch.object(smb_start,'preflight'), patch.object(smb_start,'invoke') as run, patch.object(smb_start,'wait_tcp',side_effect=RuntimeError('timeout')):
            with self.assertRaises(RuntimeError): smb_start.start('127.0.0.1',445,False)
        self.assertEqual(run.call_count,2)

    def test_failed_probe_propagates(self):
        with patch.object(smb_start,'preflight'), patch.object(smb_start,'wait_tcp'), patch.object(smb_start,'invoke',side_effect=[None,None,RuntimeError('probe failed')]):
            with self.assertRaises(RuntimeError): smb_start.start('127.0.0.1',445,False)

    def test_missing_tool_is_rejected(self):
        with patch.object(smb_start.os,'geteuid',return_value=0), patch.object(smb_start.shutil,'which',return_value=None):
            with self.assertRaisesRegex(RuntimeError,'docker'): smb_start.preflight('127.0.0.1',445,False)

    def test_nonroot_rejected(self):
        with patch.object(smb_start.os,'geteuid',return_value=1000):
            with self.assertRaisesRegex(RuntimeError,'root'): smb_start.preflight('127.0.0.1',445,False)

    def test_public_address_rejected(self):
        with patch.object(smb_start.os,'geteuid',return_value=0):
            with self.assertRaisesRegex(ValueError,'private'): smb_start.preflight('8.8.8.8',445,True)

if __name__ == '__main__': unittest.main()
