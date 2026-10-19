#!/usr/bin/env python3
"""Workspace identities stay outside the shared toolkit without losing profile rules."""
import json
import os
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import paths
import profiles

class WorkspaceConfigTests(unittest.TestCase):
    def test_absent_config_is_generic(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paths, 'PRIVATE', Path(tmp)):
            self.assertEqual(paths.workspace_config(), {})
            self.assertEqual(profiles.canonical_id('house'), 'house')
            self.assertEqual(profiles.for_contract({}).id, 'house')

    def test_workspace_alias_keeps_all_profile_checks(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paths, 'PRIVATE', Path(tmp)):
            (Path(tmp) / 'workspace.json').write_text(json.dumps({
                'profile_aliases': {'legacy-house': 'house'}, 'default_brand': 'Example firm'}))
            old = profiles.Profile('legacy-house')
            current = profiles.Profile('house')
            self.assertEqual(old.id, current.id)
            self.assertEqual(old.checks, current.checks)
            self.assertEqual(old.firm_rules, current.firm_rules)
            self.assertEqual(old.params, current.params)
            self.assertEqual(profiles.for_contract({'writing_profile': 'legacy-house'}).id, 'house')
            self.assertEqual(paths.workspace_config()['default_brand'], 'Example firm')

    def test_invalid_config_is_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paths, 'PRIVATE', Path(tmp)):
            (Path(tmp) / 'workspace.json').write_text('[]')
            with self.assertRaises(ValueError):
                paths.workspace_config()

    def test_decks_never_land_inside_the_kit(self):
        # A fresh clone has no decks/ beside it. `slides new` run from the clone
        # must not write a deck into the toolkit repo.
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', clear=False) as env:
            env.pop('SLIDES_DECKS', None)
            kit = Path(tmp).resolve() / 'deckkit'
            (kit / 'tools').mkdir(parents=True)
            cwd = os.getcwd()
            try:
                for where in (kit, kit / 'tools'):
                    os.chdir(where)
                    with patch.object(paths, 'KIT', kit):
                        self.assertEqual(paths._decks_root(), kit.parent / 'decks')
            finally:
                os.chdir(cwd)

    def test_session_transcripts_follow_this_workspace(self):
        # Claude Code names a project folder after its path, with every
        # character other than a letter or digit turned into '-'.
        import prompts
        workspace = re.sub(r'[^A-Za-z0-9]', '-', str(paths.KIT.parent))
        self.assertEqual(prompts.SESSIONS, Path.home() / '.claude' / 'projects' / workspace)

if __name__ == '__main__':
    unittest.main()
