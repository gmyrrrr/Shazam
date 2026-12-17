"""Offline checks for synchronized lyric lookup."""

import io
import json
import unittest
from unittest.mock import patch

import karaoke


class LyricsTests(unittest.TestCase):
    def test_timestamps(self):
        rows = karaoke.parse_lrc("[ar:Example]\n[01:00.5][00:02,25]Text\nplain")
        self.assertEqual(rows, [(2.25, "Text"), (60.5, "Text")])

    @patch("karaoke.urllib.request.urlopen")
    def test_match_preference(self, request):
        records = [
            dict(trackName="Other", artistName="A", syncedLyrics="[00:01]Other"),
            dict(
                trackName="Demo!",
                artistName="A",
                syncedLyrics="[00:02]Demo",
                duration=90,
            ),
        ]
        request.return_value = io.BytesIO(json.dumps(records).encode())
        self.assertEqual(karaoke.fetch_lyrics("demo", "A"), ([(2, "Demo")], 90))

    @patch("karaoke.urllib.request.urlopen")
    def test_missing_lyrics(self, request):
        request.return_value = io.BytesIO(b'[{"syncedLyrics":null}]')
        self.assertEqual(karaoke.fetch_lyrics("demo", "A"), ([], 0))
