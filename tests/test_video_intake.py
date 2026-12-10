import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.video_intake import canonical_url, parse_subtitles


class SubtitleTests(unittest.TestCase):
    def test_bilibili_part_and_youtube_identity(self):
        self.assertEqual(canonical_url('https://www.bilibili.com/video/BV1qh4y1R7Bd/?p=24&t=100'), 'https://www.bilibili.com/video/BV1qh4y1R7Bd?p=24')
        self.assertEqual(canonical_url('https://youtu.be/abcdefghijk?t=30'), 'https://www.youtube.com/watch?v=abcdefghijk')
        for url in ['http://www.bilibili.com/video/BV123', 'https://localhost/a', 'https://www.bilibili.com/video/BV123?p=0']:
            with self.assertRaises(ValueError): canonical_url(url)

    def test_overlapping_and_late_cues_are_preserved(self):
        cues = parse_subtitles('WEBVTT\n\n00:00:01.100 --> 00:00:03.400\n<b>马</b>捉双\n\n00:00:02.000 --> 00:00:04.000\n重叠\n\n01:10:00.500 --> 01:10:02.600\n结尾\n', 'vtt')
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[-1]['end_s'], 4202.6)
        self.assertEqual(cues[0]['text'], '马捉双')
        self.assertEqual(cues[1]['start_s'], 2)

    def test_json_tracks_and_invalid_timestamps(self):
        cues = parse_subtitles(json.dumps({'body':[{'from':2.3,'to':5.7,'content':'讲解'}]}), 'json')
        self.assertEqual(cues[0]['start_s'], 2.3)
        cues = parse_subtitles(json.dumps({'events':[{'tStartMs':100,'dDurationMs':500,'segs':[{'utf8':'hello'}]}]}), 'json3')
        self.assertEqual(cues[0]['end_s'], .6)
        with self.assertRaises(ValueError): parse_subtitles('', 'vtt')
        with self.assertRaises(ValueError): parse_subtitles('1\n00:00:02,000 --> 00:00:01,000\nx\n', 'srt')

    def test_artifact_traversal_rejected(self):
        from src.sdk_chat import video_artifact
        from fastapi import HTTPException
        with self.assertRaises(HTTPException): video_artifact('../private', 'media')



class PipelineTests(unittest.TestCase):
    def test_subtitle_priority_cache_and_asr(self):
        import types, io
        from src import video_intake as mod
        for expected in ('original', 'automatic', 'faster-whisper'):
            with self.subTest(source=expected), tempfile.TemporaryDirectory() as tmp:
                class YDL:
                    def __init__(self, options): self.options=options
                    def __enter__(self): return self
                    def __exit__(self,*a): pass
                    def process_info(self,info):pass
                    def extract_info(self,*a,**k):
                        Path(self.options['outtmpl'].replace('%(ext)s','mkv')).write_bytes(b'media')
                        track={'zh':[{'ext':'json','url':'https://example.com/sub'}]}
                        return {'duration':20,'subtitles':track if expected=='original' else {},'automatic_captions':track if expected=='automatic' else {}}
                    def urlopen(self,*a): return io.BytesIO(b'{"body":[{"from":1,"to":19,"content":"text"}]}')
                class Container:
                    duration=20_000_000
                    streams=types.SimpleNamespace(video=[1],audio=[1])
                    def __enter__(self):return self
                    def __exit__(self,*a):pass
                class ASR:
                    def __init__(self,*a,**k):pass
                    def transcribe(self,*a,**k):return iter([types.SimpleNamespace(start=1,end=19,text='text',words=[])]),types.SimpleNamespace(language='zh')
                with patch('src.video_access.check_access',return_value={'status':'public','expected_duration_s':20}),patch.object(mod,'CACHE',Path(tmp)),patch('yt_dlp.YoutubeDL',YDL),patch('av.open',return_value=Container()),patch('faster_whisper.WhisperModel',ASR):
                    result=mod.acquire('https://www.bilibili.com/video/BV123?p=2')
                    self.assertEqual(result['transcript']['source'],expected)
                    self.assertEqual(result['media']['part'],2)
                    self.assertFalse(result['media']['board_verified'])
                    self.assertTrue(mod.acquire('https://www.bilibili.com/video/BV123?p=2')['cached'])

if __name__ == '__main__': unittest.main()
