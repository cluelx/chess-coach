import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import sdk_chat

class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=".tmp")
        self.patch=patch.object(sdk_chat,'RUNS',Path(self.tmp.name))
        self.patch.start()
    async def asyncTearDown(self):
        for task in list(sdk_chat.ACTIVE_RUNS.values()): task.cancel()
        await asyncio.gather(*list(sdk_chat.ACTIVE_RUNS.values()),return_exceptions=True)
        self.patch.stop();self.tmp.cleanup()
    async def test_disconnect_does_not_cancel_execution(self):
        import codebuddy_agent_sdk as sdk
        gate=asyncio.Event()
        async def query(**kwargs):
            await gate.wait()
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text='finished')],model='test')
        with patch.object(sdk,'query',query):
            response=await sdk_chat.chat(sdk_chat.ChatInput(message='question'))
            iterator=response.body_iterator
            initial=json.loads(await anext(iterator))
            await iterator.aclose()  # user navigated away
            run_id=initial['id']
            self.assertIn(run_id,sdk_chat.ACTIVE_RUNS)
            gate.set()
            await sdk_chat.ACTIVE_RUNS[run_id]
            run=sdk_chat.get_run(run_id)
            self.assertEqual(run['status'],'completed',run)
            self.assertEqual(run['output'],'finished')
    async def test_stop_persists_cancelled(self):
        import codebuddy_agent_sdk as sdk
        async def query(**kwargs):
            await asyncio.Event().wait()
            yield None
        with patch.object(sdk,'query',query):
            response=await sdk_chat.chat(sdk_chat.ChatInput(message='question'))
            initial=json.loads(await anext(response.body_iterator))
            await sdk_chat.stop_run(initial['id'])
            self.assertEqual(sdk_chat.get_run(initial['id'])['status'],'cancelled')
            await response.body_iterator.aclose()
    async def test_orphan_running_repaired(self):
        directory=sdk_chat.RUNS/('a'*32);directory.mkdir()
        (directory/'run.json').write_text(json.dumps({'id':'a'*32,'status':'running','started':0}))
        self.assertEqual(sdk_chat.get_run('a'*32)['status'],'interrupted')
        self.assertEqual(sdk_chat.get_run('a'*32)['events'],[])

if __name__=='__main__':unittest.main()

