import json
import unittest

from mrubyc_profiler_studio.models.session import (
    SCHEMA_VERSION,
    ProfilingSession,
    TaskProfile,
    TaskExecution,
)


class TestSessionModel(unittest.TestCase):

    def test_schema_version(self):
        session = ProfilingSession()
        self.assertEqual(session.schema_version, SCHEMA_VERSION)

    def test_session_has_unique_id(self):
        first = ProfilingSession()
        second = ProfilingSession()

        self.assertNotEqual(
            first.metadata.session_id,
            second.metadata.session_id,
        )

    def test_json_serialization(self):
        session = ProfilingSession()

        encoded = session.to_json()
        decoded = json.loads(encoded)

        self.assertEqual(decoded["schema_version"], 1)
        self.assertIn("tasks", decoded)
        self.assertIn("opcode_distribution", decoded)

    def test_optional_values_are_null(self):
        session = ProfilingSession()
        decoded = json.loads(session.to_json())

        self.assertIsNone(decoded["execution"]["system_clock_hz"])
        self.assertIsNone(decoded["source"])

    def test_task_serialization(self):
        session = ProfilingSession()

        session.tasks.append(
            TaskProfile(
                index=0,
                name="arithmetic",
                execution=TaskExecution(
                    dispatches=6,
                    total_vm_cycles=4743336,
                ),
            )
        )

        decoded = json.loads(session.to_json())

        self.assertEqual(decoded["tasks"][0]["name"], "arithmetic")
        self.assertEqual(
            decoded["tasks"][0]["execution"]["total_vm_cycles"],
            4743336,
        )


if __name__ == "__main__":
    unittest.main()
