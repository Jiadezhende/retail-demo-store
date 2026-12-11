"""Image skip decisions must match every target worker and locked image ID."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from .images import _node_images_ready
from . import DeploymentError


class NodeImageTests(unittest.TestCase):
    def test_skip_requires_all_workers_and_exact_id(self):
        expected = [{'localRef': 'retail-course/app:locked', 'imageId': 'sha256:expected'}]
        good = {'images': [{'repoTags': ['docker.io/retail-course/app:locked'], 'id': 'sha256:expected'}]}
        for second, ready in ((good, True), ({'images': []}, False),
                              ({'images': [dict(good['images'][0], id='sha256:old')]}, False)):
            with self.subTest(second=second):
                env = SimpleNamespace(
                    cluster_config={'nodes': [{'name': 'cp', 'role': 'control-plane'},
                                              {'name': 'w1', 'role': 'worker'},
                                              {'name': 'w2', 'role': 'worker'}]},
                    docker_run=Mock(side_effect=[json.dumps(good), json.dumps(second)]))
                self.assertEqual(_node_images_ready(env, expected), ready)
                self.assertEqual([c.args[1] for c in env.docker_run.call_args_list], ['w1', 'w2'])

    def test_inspection_failure_does_not_skip_import(self):
        env = SimpleNamespace(cluster_config={'nodes': [{'name': 'w1', 'role': 'worker'}]},
                              docker_run=Mock(side_effect=DeploymentError('unavailable')))
        self.assertFalse(_node_images_ready(env, [{'localRef': 'app', 'imageId': 'id'}]))
