"""Regression checks for the actual host release verifier, not live Docker/SMB."""
import unittest
from unittest.mock import patch, call
from tools import verify


class VerifyReleaseGateTests(unittest.TestCase):
    def test_empty_suite_rejected(self):
        self.assertFalse(verify.suite_passed(unittest.TestResult()))

    def test_skipped_suite_rejected(self):
        result = unittest.TestResult()
        result.testsRun = 2
        result.skipped.append((None, 'not executed'))
        self.assertFalse(verify.suite_passed(result))

    def test_expected_failure_rejected(self):
        result = unittest.TestResult()
        result.testsRun = 1
        result.expectedFailures.append((None, 'known defect'))
        self.assertFalse(verify.suite_passed(result))

    def test_clean_suite_accepted(self):
        result = unittest.TestResult()
        result.testsRun = 3
        self.assertTrue(verify.suite_passed(result))

    def test_smb_compose_failure_blocks_aggregate(self):
        with patch.object(verify.shutil, 'which', return_value='/usr/bin/docker'), patch.object(
            verify, 'command_test', side_effect=[{'status': 'PASS'}, {'status': 'FAIL'}]
        ) as command:
            result = verify.compose_checks()
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['smb']['status'], 'FAIL')
        self.assertEqual(command.call_args_list, [
            call(['docker', 'compose', '-f', 'vps/compose.yaml', 'config', '--quiet']),
            call(['docker', 'compose', '-f', 'vps/compose.yaml', '-f', 'vps/compose.smb.yaml', '--profile', 'smb', 'config', '--quiet']),
        ])

    def test_both_compose_checks_pass(self):
        with patch.object(verify.shutil, 'which', return_value='/usr/bin/docker'), patch.object(
            verify, 'command_test', return_value={'status': 'PASS'}
        ):
            self.assertEqual(verify.compose_checks()['status'], 'PASS')

    def test_missing_docker_explicitly_not_run(self):
        with patch.object(verify.shutil, 'which', return_value=None), patch.object(verify, 'command_test') as command:
            result = verify.compose_checks()
        command.assert_not_called()
        self.assertEqual(result['status'], 'NOT_RUN')
        self.assertEqual(result['base']['status'], 'NOT_RUN')
        self.assertEqual(result['smb']['status'], 'NOT_RUN')
