#!/usr/bin/env python3
"""Unit tests for the artifact-quality loop's deterministic core."""

import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

import improve
import slides


MAPPING = {
    "ab": {"A": "champion", "B": "candidate"},
    "ba": {"A": "candidate", "B": "champion"},
}


def response(winner, gap="Candidate makes the decision legible."):
    return {
        "WINNER": winner,
        "DECISIVE_GAP": gap,
        "EVIDENCE": ["B/01.png: the action is visible in the title."],
        "WHAT_MUST_NOT_REGRESS": ["Keep the source label."],
    }


class ImproveTest(unittest.TestCase):
    def test_swapped_orders_resolve_to_the_same_candidate(self):
        result = improve.resolve_pair(response("B"), response("A"), MAPPING, True)
        self.assertEqual(result["winner"], "candidate")
        self.assertTrue(result["orderInvariant"])
        self.assertTrue(result["promotable"])

    def test_position_bias_becomes_a_tie_and_cannot_promote(self):
        result = improve.resolve_pair(response("B"), response("B"), MAPPING, True)
        self.assertEqual(result["winner"], "tie")
        self.assertFalse(result["orderInvariant"])
        self.assertFalse(result["promotable"])

    def test_deterministic_failure_blocks_an_otherwise_clear_win(self):
        result = improve.resolve_pair(response("B"), response("A"), MAPPING, False)
        self.assertEqual(result["winner"], "candidate")
        self.assertFalse(result["promotable"])

    def test_response_contract_rejects_scalar_scoring_shape(self):
        with self.assertRaises(ValueError):
            improve.validate_response({"WINNER": "A", "score": 91})

    def test_source_hash_changes_only_when_source_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            (root / "deck.html").write_text("<h1>A</h1>")
            (root / "renders").mkdir()
            (root / "renders" / "01.png").write_bytes(b"generated")
            first, _ = improve.tree_manifest(root)
            (root / "renders" / "01.png").write_bytes(b"different generated")
            (root / "deck.model.json").write_text('{"generated":true}')
            second, _ = improve.tree_manifest(root)
            self.assertEqual(first, second)
            (root / "deck.html").write_text("<h1>B</h1>")
            third, _ = improve.tree_manifest(root)
            self.assertNotEqual(first, third)

    def test_reference_preview_preserves_original_and_records_crop(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            original = root / "original.png"
            preview = root / "preview.png"
            Image.new("RGB", (100, 80), "red").save(original)
            before = improve.sha256_file(original)
            metadata = improve.image_preview(original, preview, "10,20,30,40")
            self.assertEqual(improve.sha256_file(original), before)
            self.assertEqual(metadata["sourceDimensions"], [100, 80])
            self.assertEqual(metadata["previewDimensions"], [30, 40])

    def test_deck_discovery_ignores_immutable_run_snapshots(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            live = root / "01-fixture"
            snapshot = live / ".deckkit" / "improvement" / "runs" / "one" / "champion" / "source"
            live.mkdir(parents=True)
            snapshot.mkdir(parents=True)
            (live / "deck.html").write_text("<title>Live</title>")
            (snapshot / "deck.html").write_text("<title>Snapshot</title>")
            with mock.patch.object(slides, "ROOT", root):
                found = [deck for deck in slides.find_decks() if root in deck.dir.parents]
            self.assertEqual([deck.dir for deck in found], [live])

    def test_edge_update_accepts_only_a_byte_identical_render(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            (root / "deck.html").write_text("<title>Metadata changed</title>")
            deck = SimpleNamespace(dir=root, rel="01-fixture")
            current_hash, _ = improve.tree_manifest(root)
            improve.atomic_json(improve.state_path(deck), {
                **improve.default_state(),
                "qualified": True,
                "champion": {
                    "sourceHash": "sha256:old",
                    "renderHash": "sha256:render",
                    "snapshot": str(root / "old"),
                },
            })
            manifest = {
                "sourceHash": current_hash,
                "renderHash": "sha256:render",
                "capturedAt": improve.now(),
                "gates": {"audit": True, "check": True, "reproducible_capture": True},
            }
            with mock.patch.object(improve, "capture", return_value=manifest):
                self.assertEqual(improve.cmd_edge_update(deck, "font map"), 0)
            state = improve.load_json(improve.state_path(deck))
            self.assertEqual(state["champion"]["sourceHash"], current_hash)


if __name__ == "__main__":
    unittest.main()
