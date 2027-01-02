import unittest
from pathlib import Path

from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.importer.parser import parse_report


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestProfilerParser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.capture = FIXTURE.read_text(encoding="utf-8")
        cls.split_result = split_reports(cls.capture)
        cls.report = cls.split_result.reports[0]

        cls.session = parse_report(
            cls.report,
            cls.capture,
            FIXTURE.name,
        )

    def test_five_tasks_parsed(self):
        self.assertEqual(len(self.session.tasks), 5)

        self.assertEqual(
            [task.name for task in self.session.tasks],
            [
                "preempt_test",
                "yield_test",
                "arithmetic",
                "control",
                "method",
            ],
        )

    def test_wrapper_diagnostics(self):
        wrapper = self.session.wrapper_diagnostics

        self.assertEqual(wrapper.wrapper_entries, 40)
        self.assertEqual(wrapper.successful_matches, 40)
        self.assertEqual(wrapper.unmatched_calls, 0)

    def test_system_summary(self):
        system = self.session.system

        self.assertEqual(system.total_dispatches, 40)
        self.assertEqual(system.total_task_vm_cycles, 18444629)
        self.assertEqual(system.whole_benchmark_cycles, 18473433)
        self.assertEqual(system.non_task_residual_cycles, 28804)

    def test_task_execution(self):
        method = self.session.tasks[4]

        self.assertEqual(method.name, "method")
        self.assertEqual(method.execution.dispatches, 13)
        self.assertEqual(
            method.execution.total_vm_cycles,
            10469865,
        )
        self.assertEqual(
            method.outcomes.timeslice_expirations,
            12,
        )

    def test_scheduler_counters(self):
        preempt = self.session.tasks[0]
        yielded = self.session.tasks[1]

        self.assertEqual(
            preempt.outcomes.scheduler_preemption_requests,
            5,
        )
        self.assertEqual(yielded.outcomes.voluntary_yields, 10)

    def test_memory_and_allocation(self):
        self.assertEqual(self.session.memory.used_bytes_before, 12532)
        self.assertEqual(self.session.memory.used_bytes_after, 12448)

        allocation = self.session.allocation

        self.assertEqual(allocation.successful_allocations, 3001)
        self.assertEqual(allocation.free_operations, 3005)
        self.assertEqual(allocation.live_usable_bytes_before, 12300)
        self.assertEqual(allocation.block_walk_usable_bytes_after, 12232)

    def test_execution_and_opcodes(self):
        execution = self.session.execution

        self.assertEqual(execution.system_clock_hz, 84000000)
        self.assertEqual(execution.total_opcode_fetches, 140679)

        self.assertEqual(len(self.session.opcode_distribution), 20)
        self.assertEqual(len(self.session.opcode_cycle_cost), 20)

    def test_opcode_measurements(self):
        opcode = next(
            item for item in self.session.opcode_cycle_cost
            if item.name == "OP_SSEND"
        )

        self.assertEqual(opcode.executions, 3000)
        self.assertEqual(opcode.total_cycles, 3231940)
        self.assertAlmostEqual(opcode.average_cycles, 1077.31)

        self.assertEqual(
            self.session.total_measured_opcode_cycles,
            13885472,
        )

        self.assertEqual(
            self.session.opcode_cycle_measurement_scope,
            "dispatch + handler execution",
        )

    def test_source_information(self):
        source = self.session.source

        self.assertEqual(source.report_index, 1)
        self.assertEqual(source.start_line, 2)
        self.assertEqual(source.end_line, 230)
        self.assertEqual(source.capture_filename, FIXTURE.name)
        self.assertIsNotNone(source.capture_sha256)


if __name__ == "__main__":
    unittest.main()
