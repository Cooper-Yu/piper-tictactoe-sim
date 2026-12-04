# SPDX-License-Identifier: AGPL-3.0-only
"""Regression: Freehand cells must retain orientation and actual board dimensions."""
from pathlib import Path
import sys
import tempfile
import unittest

root = Path(__file__).resolve().parents[1]
for package in (root / 'application/source/app').iterdir():
    if package.is_dir():
        sys.path.insert(0, str(package))

from tictactoe_gui.server import CanvasSession
from tictactoe_gui.geometry import prepare_game_strokes


class GameGeometryTests(unittest.TestCase):
    def test_platform_cells_through_session(self):
        width, height = .13800363476103697, .17700523922875336
        with tempfile.TemporaryDirectory() as output:
            for row in range(3):
                for col in range(3):
                    with self.subTest(row=row, col=col):
                        session = CanvasSession(output, lambda session: None, vision_available=True)
                        session.width_mm, session.height_mm = width*1000, height*1000
                        session.canvas_flip = False
                        session.state.update(state='ready', game={
                            'revision': 1, 'phase': 'player', 'input_source': 'handwriting'})
                        u, v = (col+.5)/3, (row+.5)/3
                        session.submit('game_handwriting',
                            strokes=[[[u-.01, v-.01], [u+.01, v+.01]]],
                            game_request={'revision': 1})
                        points = session.jobs.get_nowait()['prepared'][0]['points']
                        actual = [(points[0][i]+points[-1][i])/2 for i in range(2)]
                        for value, center, length in zip(actual, (u, v), (width, height)):
                            expected = .5 + (center-.5)*(length-.004)/length
                            self.assertAlmostEqual(value, expected, places=12)

    def test_legacy_flip_is_preserved(self):
        strokes = [[[.1, .2], [.12, .22]]]
        legacy = prepare_game_strokes(strokes)
        self.assertEqual(legacy, prepare_game_strokes(strokes, flip=True))
        self.assertGreater(legacy[0]['points'][0][0], .5)


if __name__ == '__main__':
    unittest.main()
