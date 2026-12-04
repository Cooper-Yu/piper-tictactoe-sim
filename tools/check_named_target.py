"""Named-target RPC lifecycle regression; no robot movement or ROS graph needed."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

path = (Path(__file__).resolve().parents[1] /
    'application/source/app/tictactoe_motion/tictactoe_motion/basic_motion/joint_motion/plan.py')
spec = importlib.util.spec_from_file_location('named_target_plan', path)
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)

class Driver:
    def __init__(self):
        self.services = {}
        self.client = self
        self.created = self.requests = 0
        self.value = 0.0

    def create_client(self, service_type, name):
        assert name == '/move_group/get_parameters'
        self.created += 1
        return self

    def service_is_ready(self):
        return True

    def until(self, predicate):
        assert predicate()

    def call_async(self, request):
        assert request.names == ['robot_description_semantic']
        self.requests += 1
        joints = ''.join(f'<joint name="joint{i}" value="{self.value}"/>' for i in range(1,7))
        xml = '<robot><group_state group="arm" name="clear">'+joints+'</group_state></robot>'
        return SimpleNamespace(values=[SimpleNamespace(string_value=xml)])

    def result(self, future):
        return future

    def fk(self, joints):
        return ('fk-result', tuple(joints.values()))

class NamedTargetTests(unittest.TestCase):
    def test_repeated_queries_use_one_client(self):
        driver = Driver()
        for _ in range(50):
            joints, target = plan.named_target(driver, 'clear')
            self.assertEqual(len(joints), 6)
            self.assertEqual(target[0], 'fk-result')
        self.assertEqual(driver.created, 1)
        self.assertEqual(driver.requests, 50)

    def test_reusing_client_does_not_cache_semantic_values(self):
        driver = Driver()
        plan.named_target(driver, 'clear')
        driver.value = .1
        joints, target = plan.named_target(driver, 'clear')
        self.assertEqual(set(joints.values()), {.1})
        self.assertEqual(target[1], (.1,)*6)
        self.assertEqual(driver.created, 1)

if __name__ == '__main__':
    unittest.main()
