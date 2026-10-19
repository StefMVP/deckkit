"""Avoid misdiagnosing valid embedded fonts using an unsupported renderer."""
import unittest
from unittest.mock import patch
import subprocess
from test_pptx import require_embedded_font_import

class RendererCapabilityTests(unittest.TestCase):
    def probe(self, version):
        with patch('test_pptx.subprocess.run', return_value=subprocess.CompletedProcess([],0,version,'')):
            return require_embedded_font_import('/test/soffice')
    def test_old_renderer_rejected(self):
        with self.assertRaisesRegex(SystemExit, '25.8'):
            self.probe('LibreOffice 24.2.7.2 abc')
    def test_supported_versions(self):
        for v in ['25.8.0.1', '26.2.1.2']:
            self.assertIn(v,self.probe('LibreOffice '+v+' abc'))
    def test_unknown_version_rejected(self):
        with self.assertRaisesRegex(SystemExit,'Unknown'):
            self.probe('')

if __name__=='__main__':unittest.main()
