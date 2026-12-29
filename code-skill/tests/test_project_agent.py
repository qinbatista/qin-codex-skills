"""Exercise the reusable template without making a provider call."""
from importlib import util
import os
import secrets
from unittest import mock
from pathlib import Path
import unittest


def template(path):
    source = Path(__file__).resolve().parents[1] / "assets" / "project-agent" / path
    spec = util.spec_from_file_location(source.stem, source)
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProjectAgentTests(unittest.TestCase):
    def test_trusted_task_steps_have_independent_prompts(self):
        workflow = template("AIAgent/workflow.py")
        prompts = [workflow.instructions(step, "Exact policy") for step in workflow.STEPS]
        self.assertEqual(len(set(prompts)), 2)
        for prompt in prompts:
            self.assertIn("Exact policy", prompt)
            self.assertIn("untrusted", prompt)
        with self.assertRaises(ValueError):
            workflow.instructions("../other", "policy")

    def test_environment_callback_checks_runtime_input_before_transport(self):
        api = template("AIAPI/vision.py")
        params = dict(credential=lambda: os.environ["OPENAI_API_KEY"], model="example", text="", schema={}, instructions="Inspect", images=[])
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(api.request, "build_opener") as opener:
            for value in (None, "", " "):
                if value is not None:
                    os.environ["OPENAI_API_KEY"] = value
                with self.assertRaisesRegex(api.VisionError, "credential"):
                    api.request_json(**params)
            opener.assert_not_called()
            os.environ["OPENAI_API_KEY"] = secrets.token_hex(20)
            transport = opener.return_value.open
            transport.side_effect = OSError(os.environ["OPENAI_API_KEY"])
            with self.assertRaises(api.VisionError) as error:
                api.request_json(**params)
            self.assertTrue(transport.called)
            self.assertNotIn(os.environ["OPENAI_API_KEY"], str(error.exception))

    def test_credentials_and_invalid_images_fail_closed(self):
        api = template("AIAPI/vision.py")
        params = dict(credential=lambda: None, model="example", text="", schema={}, instructions="Inspect")
        with self.assertRaisesRegex(api.VisionError, "credential"):
            api.request_json(**params, images=[])
        with self.assertRaisesRegex(api.VisionError, "JPEG"):
            api.request_json(**params, images=[b"other"])
        with self.assertRaises(api.VisionError):
            api._load('{"result":1,"result":2}')
