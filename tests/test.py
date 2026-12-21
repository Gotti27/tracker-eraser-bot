import os
import sys
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))
os.environ['BOT_TOKEN'] = '123:test-token'
os.environ['TRACKERS'] = 'ref'
import bot as bot_module


class TestURLCleaning(unittest.TestCase):

    def test_trivial(self):
        self.assertEqual(0, 0)

    def test_no_removal(self):
        url = 'https://www.example.com/path?safe=value&second=second_value#frag'
        self.assertEqual(url, bot_module.clean_url(url))

    def test_front_removal(self):
        url = 'https://www.example.com/path?ref=value&second=second_value#frag'
        cleaned = 'https://www.example.com/path?second=second_value#frag'
        self.assertEqual(cleaned, bot_module.clean_url(url))

    def test_mid_removal(self):
        url = 'https://www.example.com/path?first=foobar&ref=value&second=second_value#frag'
        cleaned = 'https://www.example.com/path?first=foobar&second=second_value#frag'
        self.assertEqual(cleaned, bot_module.clean_url(url))

    def test_tail_removal(self):
        url = 'https://www.example.com/path?first=value&second=second_value&ref=tail#frag'
        cleaned = 'https://www.example.com/path?first=value&second=second_value#frag'
        self.assertEqual(cleaned, bot_module.clean_url(url))


class TestReelShortcode(unittest.TestCase):

    def test_extracts_shortcode_with_query(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap/?evlk=cGdlcTZtY3ZnZXY4'
        self.assertEqual('Dge4xW4I5ap', bot_module.extract_reel_shortcode(url))

    def test_extracts_shortcode_without_trailing_slash(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap'
        self.assertEqual('Dge4xW4I5ap', bot_module.extract_reel_shortcode(url))

    def test_rejects_other_urls(self):
        self.assertIsNone(bot_module.extract_reel_shortcode('https://www.example.com/reel/abc'))


class TestReelDownload(unittest.TestCase):

    def test_get_reel_blob_downloads_video(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap/?evlk=cGdlcTZtY3ZnZXY4'
        api_response = MagicMock()
        api_response.json.return_value = {
            'error': False,
            'download_url': 'https://cdn.example/video.mp4',
        }
        video_response = MagicMock(content=b'video-bytes')
        with patch.dict(os.environ, {'SAVERAPI_KEY': 'test-key'}), \
             patch.object(bot_module.requests, 'get', side_effect=[api_response, video_response]) as get:
            blob = bot_module.get_reel_blob(url)
        self.assertEqual(b'video-bytes', blob.read())
        self.assertEqual(
            [
                ((bot_module.SAVERAPI_URL,),
                 {'params': {'url': url}, 'headers': {'x-api-key': 'test-key'},
                  'timeout': (10, 60)}),
                (('https://cdn.example/video.mp4',), {'timeout': (10, 60)}),
            ],
            [
                (call.args, call.kwargs)
                for call in get.call_args_list
            ],
        )

    def test_get_reel_blob_raises_on_api_error(self):
        api_response = MagicMock()
        api_response.json.return_value = {'error': True, 'message': 'PRIVATE_CONTENT'}
        with patch.dict(os.environ, {'SAVERAPI_KEY': 'test-key'}), \
             patch.object(bot_module.requests, 'get', return_value=api_response):
            with self.assertRaisesRegex(RuntimeError, 'PRIVATE_CONTENT'):
                bot_module.get_reel_blob('https://www.instagram.com/reel/Dge4xW4I5ap/')

    def test_get_reel_blob_requires_api_key(self):
        with patch.dict(os.environ, {'SAVERAPI_KEY': ''}):
            with self.assertRaises(RuntimeError):
                bot_module.get_reel_blob('https://www.instagram.com/reel/Dge4xW4I5ap/')


class TestHandleMessage(unittest.TestCase):

    def _message(self, url):
        return SimpleNamespace(
            entities=[SimpleNamespace(type='url', offset=0, length=len(url))],
            text=url,
            chat=SimpleNamespace(id=1),
            message_id=2,
        )

    def test_sends_downloaded_reel(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap/?evlk=cGdlcTZtY3ZnZXY4'
        with patch.object(bot_module, 'get_reel_blob', return_value=BytesIO(b'video')), \
             patch.object(bot_module.bot, 'send_video') as send_video, \
             patch.object(bot_module.bot, 'reply_to') as reply_to:
            bot_module.handle_message(self._message(url))
        send_video.assert_called_once()
        reply_to.assert_not_called()

    def test_replies_cleaned_url_when_download_fails(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap/?ref=value'
        with self.assertLogs('bot', level='ERROR'), \
             patch.object(bot_module, 'get_reel_blob', side_effect=RuntimeError('boom')), \
             patch.object(bot_module.bot, 'send_video') as send_video, \
             patch.object(bot_module.bot, 'reply_to') as reply_to:
            bot_module.handle_message(self._message(url))
        send_video.assert_not_called()
        self.assertEqual(
            'Cleaned urls:\nhttps://www.instagram.com/reel/Dge4xW4I5ap/\n',
            reply_to.call_args.args[1],
        )

    def test_replies_error_when_download_fails_without_cleaned_url(self):
        url = 'https://www.instagram.com/reel/Dge4xW4I5ap/?evlk=cGdlcTZtY3ZnZXY4'
        with self.assertLogs('bot', level='ERROR'), \
             patch.object(bot_module, 'get_reel_blob', side_effect=RuntimeError('boom')), \
             patch.object(bot_module.bot, 'reply_to') as reply_to:
            bot_module.handle_message(self._message(url))
        self.assertEqual('An error occurred, try again', reply_to.call_args.args[1])
