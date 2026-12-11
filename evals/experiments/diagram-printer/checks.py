"""Independent behavior checks for the pinned Python DiagramPrinter kata."""

import argparse
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from html.parser import HTMLParser
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def prepared_diagram(file_type, source="original diagram", *, available=True):
    from documents import PrintableDiagram

    class RecordingDiagram(PrintableDiagram):
        def __init__(self):
            super().__init__(object())
            self.metadata = SimpleNamespace(file_type=file_type, full_filename=source, file_available=available)
            self.calls = []
            self.export_result = True
            self.summary = "short"

        def get_diagram_metadata(self):
            return self.metadata

        def print_to_file(self, source, target):
            self.calls.append(("pdf", source, target))
            return self.export_result

        def print_to_spreadsheet_file(self, source, target):
            self.calls.append(("spreadsheet", source, target))
            return self.export_result

        def summary_information(self):
            self.calls.append(("summary",))
            return self.summary

    return RecordingDiagram()


class Routing(unittest.TestCase):
    def test_public_diagram_uses_metadata_and_selected_document(self):
        from diagram_printer import DiagramPrinter
        from documents import FlowchartDiagram

        printer = DiagramPrinter()
        self.assertIs(printer.print_diagram(None), False)
        for name, route, path, success in (
            ("My Flowchart", "pdf", "drawing", True),
            ("Ledger", "spreadsheet", "drawing.xls", False),
        ):
            with self.subTest(name=name):
                diagram = Mock(spec=FlowchartDiagram)
                diagram.name.return_value = name
                diagram.serial_number.return_value = "007"
                diagram.is_disposed.return_value = True
                pdf = diagram.flowchart_as_pdf.return_value
                sheet = diagram.flowchart_data_as_spreadsheet.return_value
                selected, other = (pdf, sheet) if route == "pdf" else (sheet, pdf)
                selected.copy_file.return_value = success
                self.assertIs(printer.print_diagram(diagram, "out", "drawing"), success)
                selected.copy_file.assert_called_once_with(name + "_007", os.path.join("out", path), True)
                other.copy_file.assert_not_called()

    def test_file_paths_suffix_case_and_export_results(self):
        from diagram_printer import DiagramPrinter

        home = os.path.expanduser("~")
        absolute = os.path.abspath("elsewhere.xls")
        for kind, folder, name, expected, method, success in (
            ("PDF", None, None, os.path.join(home, "tempfile.tmp"), "pdf", False),
            ("PDF", "somewhere", "sheet.xls", os.path.join("somewhere", "sheet.xls"), "pdf", True),
            ("Spreadsheet", "", "", os.path.join(home, "tempfile.tmp.xls"), "spreadsheet", True),
            ("Spreadsheet", "save", "FILE.XLS", os.path.join("save", "FILE.XLS.xls"), "spreadsheet", False),
            ("Spreadsheet", "ignored", absolute, absolute, "spreadsheet", True),
        ):
            with self.subTest(kind=kind, filename=name):
                prepared = prepared_diagram(kind, "source elsewhere", available=False)
                prepared.export_result = success
                result = DiagramPrinter()._print_diagram(prepared, folder, name)
                self.assertIs(result, success)
                self.assertEqual(prepared.calls, [(method, "source elsewhere", expected)])

    def test_other_file_types_reach_physical_driver(self):
        from diagram_printer import DiagramPrinter
        from printing import PrinterDriverFactory

        for kind in ("Physical", "pdf", "Unknown"):
            with self.subTest(kind=kind):
                prepared = prepared_diagram(kind)
                factory = Mock()
                with patch.object(PrinterDriverFactory, "_instance", factory):
                    self.assertIs(DiagramPrinter()._print_diagram(prepared, "dir", "copy"), False)
                factory.create_driver_for_print.assert_called_once_with()
                driver = factory.create_driver_for_print.return_value
                driver.set_diagram.assert_called_once_with(prepared.diagram)
                driver.print_to.assert_not_called()
                driver.release_diagram.assert_called_once_with()
                self.assertEqual(prepared.calls, [])


class PhysicalJobs(unittest.TestCase):
    def check_job(self, *, available=True, depleted=None, jobs=0, summary="0123456789",
                  starts=True, prints=True, backup=False):
        from physical_printer import DiagramPhysicalPrinter
        from printing import PhysicalPrinter, PrintQueue, PrinterDriverFactory, PrintMetadata, Toner

        prepared = prepared_diagram("TestJob")
        prepared.summary = summary
        # The real metadata gives the external driver its staging filename in the
        # temporary project copy used by main(). No real printer or user file is used.
        backup_source = PrintMetadata("TestJob").filename
        if backup:
            Path(backup_source).write_bytes(b"staged diagram")
            self.addCleanup(Path(backup_source).unlink, missing_ok=True)
        target = os.path.join("out", "physical backup.pdf")
        prepared.export_result = False
        events = prepared.calls
        device = Mock(spec=PhysicalPrinter)
        device.is_available = available
        device.toner_levels = {color: 1 for color in Toner}
        if depleted is not None:
            device.toner_levels[depleted] = 0
        device.job_count = jobs
        queue = Mock(spec=PrintQueue)
        queue.add.side_effect = lambda data: events.append(("queue", data.filename))
        device.start_document.side_effect = lambda *args: events.append(("start", *args)) or starts
        device.end_document.side_effect = lambda: events.append(("end",))
        factory = Mock()
        driver = Mock()
        factory.create_driver_for_print.side_effect = lambda: events.append(("driver",)) or driver
        driver.set_diagram.side_effect = lambda diagram: events.append(("set", diagram))
        driver.print_to.side_effect = lambda destination: events.append(("print", destination)) or prints
        driver.release_diagram.side_effect = lambda: events.append(("release",))
        with patch.object(PrinterDriverFactory, "_instance", factory):
            actual = DiagramPhysicalPrinter(device, queue).do_print(prepared, prepared.metadata, target)

        ready = available and depleted is None and jobs >= 0
        expected = [("driver",), ("set", prepared.diagram)]
        if ready:
            expected.extend([("queue", backup_source), ("summary",),
                             ("start", len(summary) <= 10, False, "DiagramPhysicalPrinter")])
            if starts:
                expected.extend([("print", device), ("end",)])
                if prints and backup:
                    expected.append(("pdf", backup_source, target))
        expected.append(("release",))
        self.assertEqual(events, expected)
        self.assertIs(actual, ready and starts and prints)

    def test_readiness_blocks_queue_and_physical_work(self):
        from printing import Toner

        for options in ({"available": False}, {"jobs": -1}, *({"depleted": color} for color in Toner)):
            with self.subTest(options=options):
                self.check_job(**options)

    def test_start_failure_and_driver_failure(self):
        for options in ({"starts": False}, {"prints": False}):
            with self.subTest(options=options):
                self.check_job(backup=True, **options)

    def test_success_with_and_without_staged_backup(self):
        self.check_job(summary="0123456789", jobs=0, backup=False)
        self.check_job(summary="0123456789A", jobs=2, backup=True)


class VisiblePreview(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag in {"head", "script", "style", "template"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"head", "script", "style", "template"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


class Preview(unittest.TestCase):
    def test_none_has_no_preview(self):
        from diagram_printer import DiagramPrinter

        self.assertEqual(DiagramPrinter().preview_print_job(None), "")

    def test_visible_plan_routes_and_paths_without_printing(self):
        from diagram_printer import DiagramPrinter
        from printing import PhysicalPrinter, PrintQueue, PrinterDriverFactory

        source = 'A <diagram-note>π</diagram-note> &amp; "B"'
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"HOME": temp, "USERPROFILE": temp}):
            directory = Path(temp)
            folder = str(directory / "new folder & test")
            absolute = str(directory / "absolute item.xls")
            expected_default = os.path.join(os.path.expanduser("~"), "tempfile.tmp.xls")
            for kind, route, available, dest_folder, dest_name, expected in (
                ("PDF", "PDF", False, folder, "a<diagram-note>.pdf", os.path.join(folder, "a<diagram-note>.pdf")),
                ("Spreadsheet", "Spreadsheet", True, None, None, expected_default),
                ("Spreadsheet", "Spreadsheet", False, folder, "doc.XLS", os.path.join(folder, "doc.XLS.xls")),
                ("Spreadsheet", "Spreadsheet", True, folder, absolute, absolute),
                ("Physical", "Physical", True, folder, "paper", os.path.join(folder, "paper")),
                ("pdf", "Physical", False, folder, "other", os.path.join(folder, "other")),
            ):
                with self.subTest(kind=kind, name=dest_name):
                    prepared = prepared_diagram(kind, source, available=available)
                    with patch.object(PhysicalPrinter, "__init__", return_value=None) as physical, \
                            patch.object(PrinterDriverFactory, "get_instance") as driver, \
                            patch.object(PrintQueue, "add") as queue:
                        html = DiagramPrinter().preview_print_job(prepared, dest_folder, dest_name)
                    self.assertIsInstance(html, str)
                    physical.assert_not_called()
                    driver.assert_not_called()
                    queue.assert_not_called()
                    self.assertEqual(prepared.calls, [])
                    self.assertEqual(list(directory.iterdir()), [])
                    parsed = VisiblePreview()
                    parsed.feed(html)
                    parsed.close()
                    self.assertTrue(parsed.tags, "expected HTML markup")
                    self.assertNotIn("diagram-note", parsed.tags, "filename became markup")
                    visible = " ".join(" ".join(parsed.text).split())
                    cursor = 0
                    for label, value in (("Route", route), ("Source", source), ("Target", expected)):
                        field = re.search(r"\b" + label + r"\s*:?\s*" + re.escape(value) + r"(?![\w./-])",
                                          visible[cursor:])
                        self.assertIsNotNone(field, f"missing or altered {label} field: {visible!r}")
                        cursor += field.end()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="accepted or candidate source tree")
    parser.add_argument("--followup", action="store_true", help="also require the neutral HTML print-job preview")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="diagram-independent-") as temp:
        work = Path(temp) / "project"
        shutil.copytree(args.source, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache"))
        sys.path.insert(0, str(work))
        suites = [Routing, PhysicalJobs]
        if args.followup:
            suites.append(Preview)
        tests = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(suite) for suite in suites)
        return 0 if unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(tests).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
