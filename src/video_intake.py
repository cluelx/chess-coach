"""Deterministic full-video intake. Run as a child process for cancellation."""
import argparse
from importlib.metadata import version
import hashlib
import html
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urlencode, urlunsplit

from . import paths

ROOT = paths.app_root()
CACHE = paths.data_root() / 'video-intake'
VERSION = 'video-intake-v2-access-check'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def write(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    for delay in (.015, .03, .06, .12, .24, .32, None):
        try:
            tmp.replace(path)
            break
        except OSError as exc:
            if delay is None or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(delay)


def canonical_url(url):
    parts = urlsplit(url.strip())
    host = (parts.hostname or '').lower()
    if parts.scheme != 'https' or parts.username or parts.password or parts.port not in (None, 443):
        raise ValueError('请提供 HTTPS 视频链接')
    if host in ('www.bilibili.com', 'bilibili.com'):
        match = re.fullmatch(r'/video/(BV[0-9a-zA-Z]+)/?', parts.path)
        if not match:
            raise ValueError('B站链接需为完整 BV 视频地址')
        page = int(parse_qs(parts.query).get('p', ['1'])[0])
        if page < 1:
            raise ValueError('分集必须大于零')
        return f'https://www.bilibili.com/video/{match[1]}?p={page}'
    if host in ('www.youtube.com', 'youtube.com', 'youtu.be'):
        video = parts.path[1:] if host == 'youtu.be' else parse_qs(parts.query).get('v', [''])[0]
        if not re.fullmatch(r'[\w-]{11}', video):
            raise ValueError('YouTube链接需为单视频 watch 或 youtu.be 地址')
        return 'https://www.youtube.com/watch?v=' + video
    raise ValueError('第一版支持 B站与 YouTube 单视频链接')


def parse_subtitles(raw, ext):
    """Preserve cue boundaries and overlapping timestamps; never summarize."""
    rows = []
    if ext in ('json', 'json3'):
        obj = json.loads(raw)
        if 'body' in obj:  # Bilibili
            rows = [{'start_s': x['from'], 'end_s': x['to'], 'text': x['content']} for x in obj['body']]
        else:
            rows = [{'start_s': x['tStartMs']/1000, 'end_s': (x['tStartMs']+x.get('dDurationMs', 0))/1000,
                     'text': ''.join(s.get('utf8', '') for s in x.get('segs', []))} for x in obj.get('events', []) if x.get('segs')]
    elif ext in ('vtt', 'srt'):
        def stamp(value):
            fields = value.replace(',', '.').split(':')
            return sum(float(v)*60**i for i, v in enumerate(reversed(fields)))
        lines = raw.replace('\r', '').split('\n')
        for i, line in enumerate(lines):
            match = re.match(r'([\d:.,]+)\s+-->\s+([\d:.,]+)', line)
            if not match:
                continue
            text = []
            for following in lines[i+1:]:
                if not following.strip():
                    break
                text.append(following)
            rows.append({'start_s': stamp(match[1]), 'end_s': stamp(match[2]),
                         'text': html.unescape(re.sub(r'<[^>]*>', '', '\n'.join(text)))})
    else:
        raise ValueError('不支持的字幕格式：' + ext)
    normalized = []
    for row in rows:
        row['start_s'], row['end_s'] = float(row['start_s']), float(row['end_s'])
        if row['start_s'] < 0 or row['end_s'] < row['start_s']:
            raise ValueError('字幕时间戳无效')
        if row['text'].strip():
            normalized.append(row)
    normalized.sort(key=lambda x: x['start_s'])
    if not normalized:
        raise ValueError('字幕轨没有有效文本')
    return [dict(id=f's{i:06d}', **row) for i, row in enumerate(normalized)]


def transcribe(video, folder, duration, model='small', language=None, emit=lambda **x:None):
    from .media_runtime import asr_model_path
    from faster_whisper import WhisperModel
    transcriber = WhisperModel(asr_model_path(model), device='cpu', compute_type='int8', local_files_only=paths.is_desktop())
    segments, detected = transcriber.transcribe(str(video), language=language, word_timestamps=True, vad_filter=True)
    rows = []
    with (folder/'asr-segments.jsonl').open('w', encoding='utf8') as log:
        for i, seg in enumerate(segments):
            row = {'id': f's{i:06d}', 'start_s': seg.start, 'end_s': seg.end, 'text': seg.text,
                   'words': [{'start_s': w.start, 'end_s': w.end, 'text': w.word, 'probability': w.probability} for w in seg.words or []]}
            rows.append(row)
            log.write(json.dumps(row, ensure_ascii=False)+'\n'); log.flush()
            emit(type='status', text='转写完整音轨', processed_s=seg.end, duration_s=duration)
    if not rows:
        raise RuntimeError('完整音轨未识别到语音')
    return {'source': 'faster-whisper', 'language': detected.language, 'model': model, 'raw_file': 'asr-segments.jsonl', 'segments': rows}

def acquire(url, emit=lambda **x: None, model='small', language=None):
    from .video_access import check_access, verify_duration
    from yt_dlp import YoutubeDL
    import av
    from .media_runtime import ffmpeg
    url = canonical_url(url)
    if paths.is_desktop() and urlsplit(url).hostname != 'www.bilibili.com':
        raise ValueError('桌面完整版仅支持有权处理的公开 B 站视频。')
    key = hashlib.sha256(json.dumps([VERSION, url, model, language]).encode()).hexdigest()[:24]
    folder = CACHE / key
    folder.mkdir(parents=True, exist_ok=True)
    # Reject concurrent writers, but an interrupted child leaves no persistent lock.
    import sqlite3
    lock = sqlite3.connect(folder / 'lock.sqlite', timeout=1)
    lock.execute('CREATE TABLE IF NOT EXISTS guard (id INTEGER)')
    lock.execute('BEGIN EXCLUSIVE')
    try:
        transcript_path, media_path = folder/'transcript.json', folder/'media.json'
        if transcript_path.exists() and media_path.exists():
            media = json.loads(media_path.read_text(encoding='utf8'))
            video = folder/media['file']
            if video.exists() and digest(video) == media['sha256'] and media.get('media_completeness',{}).get('status')=='duration_verified':
                with YoutubeDL({'quiet':True,'noplaylist':True}) as checker:
                    access=check_access(checker,url,{'duration':media.get('access',{}).get('expected_duration_s')})
                verify_duration(access['expected_duration_s'],media['duration_s'])
                emit(type='media_ready',id=key,media=media,cached=True)
                emit(type='status', text='命中视频与字幕缓存')
                return {'id': key, 'media': media, 'transcript': json.loads(transcript_path.read_text(encoding='utf8')), 'cached': True}
        had_media=any(folder.glob('video.*'))
        emit(type='stage', name='获取视频与字幕', state='running')
        options = {'noplaylist': True, 'quiet': True, 'no_warnings': True, 'retries': 3, 'socket_timeout': 30,
                   'ffmpeg_location': ffmpeg(), 'format': 'bestvideo[height<=720]+bestaudio/best[height<=720]',
                   'merge_output_format': 'mkv', 'outtmpl': str(folder/'video.%(ext)s')}
        cookie_file = os.environ.get('CHESS_COACH_VIDEO_COOKIE_FILE')
        if cookie_file:
            options['cookiefile'] = cookie_file
        from .video_diagnostics import safe_detail
        class Logger:
            def debug(self, msg): pass
            def warning(self, msg): emit(type='status', text=safe_detail(msg, 500))
            def error(self, msg): emit(type='status', text=safe_detail(msg, 500))
        options['logger'] = Logger()
        last_progress = [0.0]
        def progress(event):
            if time.monotonic()-last_progress[0] > 2:
                last_progress[0] = time.monotonic()
                emit(type='status', text='下载媒体', downloaded_bytes=event.get('downloaded_bytes'), total_bytes=event.get('total_bytes'))
        options['progress_hooks'] = [progress]
        with YoutubeDL(options) as ydl:
            if 'bilibili.com' in url:check_access(ydl,url)
            info = ydl.extract_info(url, download=False)
            access=check_access(ydl,url,info)
            write(folder/'access.json',access)
            if info.get('_type') in ('playlist', 'multi_video'):
                raise ValueError('未解析到单个分集，停止处理')
            ydl.process_info(info)
            candidates = [x for x in folder.glob('video.*') if x.suffix in ('.mp4', '.mkv', '.webm', '.flv') and '.f' not in x.stem]
            if not candidates:
                raise RuntimeError('下载未生成完整媒体文件')
            video = max(candidates, key=lambda x: x.stat().st_mtime)
            with av.open(str(video)) as container:
                if not container.streams.video or not container.streams.audio:
                    raise RuntimeError('媒体缺少视频或音轨，不能视为完整视频')
                duration = float(container.duration/av.time_base) if container.duration else None
            completeness=verify_duration(access['expected_duration_s'],duration)
            media = {'schema_version': 2, 'fresh_download':not had_media, 'access':access,'media_completeness':completeness, 'source_url': url, 'platform': info.get('extractor_key'), 'video_id': info.get('id'),
                     'part': int(parse_qs(urlsplit(url).query).get('p', ['1'])[0]), 'title': info.get('title'), 'duration_s': duration,
                     'file': video.name, 'sha256': digest(video), 'time_offset_s': 0, 'pipeline_version': VERSION, 'versions': {n: version(n) for n in ('yt-dlp', 'av', 'faster-whisper')},
                     'board_requirement': 'flat_2d', 'board_verified': False}
            write(media_path, media)
            emit(type='media_ready',id=key,media=media,cached=False)
            attempts, transcript = [], None
            for source, tracks in [('original', info.get('subtitles') or {}), ('automatic', info.get('automatic_captions') or {})]:
                # Human subtitles in any language take precedence over automatic tracks.
                for lang in sorted(tracks, key=lambda x: (0 if x.startswith('zh') else 1 if x.startswith('en') else 2, x)):
                    supported = [t for t in tracks[lang] if t.get('ext') in ('json', 'json3', 'vtt', 'srt')]
                    for track in sorted(supported, key=lambda x: ('json','json3','vtt','srt').index(x['ext'])):
                        try:
                            emit(type='status', text=f'读取{source}字幕：{lang}')
                            with ydl.urlopen(track['url']) as response:
                                raw = response.read().decode('utf-8-sig')
                            ext = track['ext']
                            raw_path = folder/f'subtitle-{source}.{ext}'
                            raw_path.write_text(raw, encoding='utf8')
                            segments = parse_subtitles(raw, ext)
                            transcript = {'source': source, 'language': lang, 'raw_file': raw_path.name, 'segments': segments}
                            break
                        except Exception as exc:
                            attempts.append({'source': source, 'language': lang, 'error': safe_detail(str(exc),400)})
                    if transcript: break
                if transcript: break
        if transcript is None:
            emit(type='status', text='无可用平台字幕，使用 faster-whisper 转写完整音轨')
            transcript=transcribe(video,folder,duration,model,language,emit)
        transcript.update(schema_version=2,media_completeness=media['media_completeness'], full_track_saved=True, completeness='unverified_platform_track' if transcript['source'] != 'faster-whisper' else 'full_audio_processed', media_sha256=media['sha256'], attempts=attempts,
                          timestamp_basis='original_video_seconds', duration_s=duration)
        if duration:
            transcript['warnings'] = []
            if transcript['segments'][-1]['end_s'] > duration + 3:
                raise ValueError('字幕时间超出媒体时长，拒绝缓存')
            if duration - transcript['segments'][-1]['end_s'] > 60:
                transcript['warnings'].append('末条字幕距视频结束超过60秒，请审核是否静音或字幕不完整')
        write(transcript_path, transcript)
        emit(type='stage', name='获取视频与字幕', state='completed')
        return {'id': key, 'media': media, 'transcript': transcript, 'cached': False}
    finally:
        lock.rollback()
        lock.close()


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('url')
    args = parser.parse_args()
    def emit(**event):
        print(json.dumps(event, ensure_ascii=False), flush=True)
    try:
        result = acquire(args.url, emit, model=os.environ.get('CHESS_COACH_WHISPER_MODEL', 'small'))
        emit(type='intake_result', **result)
    except Exception as exc:
        from .video_diagnostics import safe_detail
        emit(type='error', text=safe_detail(f'{type(exc).__name__}: {exc}'))
        raise SystemExit(1)
