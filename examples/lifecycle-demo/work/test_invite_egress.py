import unittest
from sentenial.egress import _is_sensitive_kind
class T(unittest.TestCase):
    def test_blocked(self):
        for k in ('invite_code','activation_code','inviteCode','invitecode','activation-code'):
            self.assertTrue(_is_sensitive_kind(k), k)
    def test_benign(self):
        for k in ('invite_status','activation_status','status_code'):
            self.assertFalse(_is_sensitive_kind(k), k)
