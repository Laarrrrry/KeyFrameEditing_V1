import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai
import command_builder
import style_editor


class Connections(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(ai, "CONFIG", Path(temp.name)/"private"/"ai.json"))
        self.enterContext(patch.dict(os.environ, {}, clear=True))

    def test_menu_and_off_switch(self):
        with patch("builtins.input",side_effect=["1","1","my-model","1","0"]), \
             patch("getpass.getpass",return_value="test-secret"), \
             patch("sys.stdout",new_callable=io.StringIO) as log:
            command_builder.ai_settings()
        data = ai.load()
        self.assertEqual(ai.CONFIG.stat().st_mode & 0o777,0o600)
        self.assertEqual(ai.connection(data)[3],"test-secret")
        self.assertNotIn("test-secret",log.getvalue()+json.dumps(ai.status(data)))
        with patch("builtins.input",side_effect=["2","0"]), patch("sys.stdout",new_callable=io.StringIO):
            command_builder.ai_settings()
        os.environ["KEYFRAME_MODEL"]="old"
        with patch("ai.HTTPSConnection") as client:
            with self.assertRaisesRegex(ValueError,"disabled"):
                ai.ask(ai.load(),"",{})
            client.assert_not_called()

    def test_provider_shapes(self):
        answer = '{"ok":true}'
        chat = dict(choices=[dict(message=dict(content=answer))])
        cases = [
            ("openai","/v1/chat/completions","Authorization",chat),
            ("claude","/v1/messages","x-api-key",dict(content=[dict(type="text",text=answer)])),
            ("gemini","/v1beta/models/demo:generateContent","x-goog-api-key",
             dict(candidates=[dict(content=dict(parts=[dict(text=answer)]))])),
            ("compatible","/v1/chat/completions",None,chat),
            ("ollama","/api/chat",None,dict(message=dict(content=answer))),
        ]
        for provider,path,auth,response in cases:
            with self.subTest(provider=provider), patch("ai.HTTPSConnection" if auth else "ai.HTTPConnection") as client:
                data = dict(enabled=True,provider=provider,profiles={provider:dict(model="demo",key="secret" if auth else "")})
                result = client.return_value.getresponse.return_value
                result.status = 200
                result.read.return_value = json.dumps(response)
                self.assertTrue(ai.ask(data,"instructions",{"event":"example"})["ok"])
                method,route,body,headers = client.return_value.request.call_args.args
                self.assertEqual((method,route),("POST",path))
                self.assertIn("example",body)
                self.assertNotIn("secret",body+route)
                if auth:
                    self.assertIn("secret",headers[auth])
                else:
                    self.assertNotIn("Authorization",headers)
                result.status = 401
                with self.assertRaisesRegex(ValueError,"401"):
                    ai.ask(data,"",{})

    def test_server_change(self):
        for root in ("http://example.com","https://user:pass@example.com","https://example.com?key=x"):
            with self.assertRaises(ValueError):
                ai.endpoint("compatible",root)
        with self.assertRaises(ValueError):
            ai.endpoint("openai","https://example.com")
        data = dict(enabled=True,provider="compatible",profiles={"compatible":dict(model="demo",key="old")})
        ai.save(data)
        with patch("builtins.input",side_effect=["1","5","http://localhost:8080/v1","","1","0"]), \
             patch("getpass.getpass",return_value=""),patch("sys.stdout",new_callable=io.StringIO):
            command_builder.ai_settings()
        self.assertFalse(ai.connection(ai.load())[3])
        studio = object.__new__(style_editor.Studio)
        studio.scenes = studio.contexts = [{}]
        with self.assertRaisesRegex(ValueError,"changed"):
            studio.story_request("/suggest",dict(index=0,destination=ai.status(data)))
