import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import db, personal, game_import as gi

WHITE = '[White "Alice"]\n[Black "Bob"]\n\n1. e4 e5 *'
BLACK = '[White "Bob"]\n[Black "Alice"]\n\n1. d4 d5 *'


class ImportTests(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        isolated_db = patch.object(db, 'DB_PATH', str(Path(data.name) / 'test.db'))
        isolated_db.start()
        self.addCleanup(isolated_db.stop)
        db.init_db()

    def test_castling_spellings_and_annotations(self):
        fen = 'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1'
        for move, uci in [('O-O', 'e1g1'), ('O-O-O', 'e1c1'),
                          ('0-0', 'e1g1'), ('0-0-0', 'e1c1'),
                          ('O-O!', 'e1g1'), ('O-O-O?!', 'e1c1')]:
            with self.subTest(move=move):
                games, errors = personal.parse_batch(f'[SetUp "1"]\n[FEN "{fen}"]\n\n1. {move} *')
                self.assertFalse(errors)
                self.assertEqual(games[0]['moves'], [uci])

    def test_castling_with_check(self):
        for fen, move in [('5k2/8/8/8/8/8/8/4K2R w K - 0 1', 'O-O+'),
                          ('3k4/8/8/8/8/8/8/R3K3 w Q - 0 1', 'O-O-O+')]:
            with self.subTest(move=move):
                games, errors = personal.parse_batch(f'[SetUp "1"]\n[FEN "{fen}"]\n\n1. {move} *')
                self.assertFalse(errors)
                self.assertEqual(len(games), 1)

    def test_illegal_castling_is_still_rejected(self):
        for move in ['O-O', 'O-O-O', 'O-O-O-O']:
            with self.subTest(move=move):
                games, errors = personal.parse_batch(f'1. e4 e5 2. {move} *')
                self.assertFalse(games)
                self.assertTrue(errors)

    def test_mixed_colours_and_unmatched(self):
        games, errors = gi.prepare(WHITE + '\n\n' + BLACK, 'alice')
        self.assertEqual([g['player'] for g in games], ['white', 'black'])
        self.assertFalse(errors)
        unresolved, errors = gi.prepare(WHITE, 'other')
        self.assertFalse(errors)
        self.assertTrue(unresolved[0]['needs_resolution'])
        self.assertIsNone(unresolved[0]['player'])

    def test_idempotent_storage_and_annotations(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db, 'DB_PATH', str(Path(temp) / 'test.db')):
            db.init_db()
            with db.db() as conn:
                conn.executescript(personal.SCHEMA)
            text = WHITE.replace('e4', 'e4 {[%clk 0:05:00] [%eval 0.2]}') + '\n\n' + BLACK
            body = gi.ImportIn(pgn=text, username='Alice')
            self.assertEqual(gi.save_games(body)['imported'], 2)
            self.assertEqual(gi.save_games(body)['duplicates'], 2)
            rows = db.query('SELECT player,pgn FROM personal_game ORDER BY created_at')
            self.assertEqual([r['player'] for r in rows], ['white', 'black'])
            self.assertIn('%clk', rows[0]['pgn'])
            self.assertIn('%eval', rows[0]['pgn'])

    def test_chesscom_latest_months_and_count(self):
        responses = [json.dumps({'archives':['https://api.chess.com/pub/player/alice/games/2026/11','https://api.chess.com/pub/player/alice/games/2026/12']}), json.dumps({'games':[{'pgn':WHITE,'end_time':2}]}), json.dumps({'games':[{'pgn':BLACK,'end_time':1}]})]
        with patch.object(gi, 'get', side_effect=responses) as get:
            text = gi.download(gi.DownloadIn(platform='chesscom',username='Alice',count=2))
            self.assertIn(WHITE, text)
            self.assertIn(BLACK, text)
            self.assertTrue(get.call_args_list[1].args[0].endswith('/2026/12'))

    def test_invalid_username_and_bad_pgn(self):
        with self.assertRaises(ValueError):
            gi.download(gi.DownloadIn(platform='lichess',username='https://evil.test'))
        games, errors = gi.prepare('1. e4 e9 *')
        self.assertFalse(games)
        self.assertTrue(errors)

    def test_lichess_parameters(self):
        with patch.object(gi, 'get', return_value=WHITE) as get:
            gi.download(gi.DownloadIn(platform='lichess', username='Alice',count=10))
            self.assertIn('max=10', get.call_args.args[0])
            self.assertIn('clocks=true', get.call_args.args[0])


if __name__ == '__main__':
    unittest.main()
