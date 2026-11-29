"""Checks for declared_names.py, which reads the names a line of source declares. DECLARED_NAMES_SCRIPT overrides the
module path; it defaults to the one in the tree these tests sit in."""
import importlib.util
import os
import pathlib
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("DECLARED_NAMES_SCRIPT") or toolkit_paths.LIB_DIR / "declared_names.py")
module_spec = importlib.util.spec_from_file_location("declared_names", SCRIPT)
declared_names = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(declared_names)


class DeclaredNamesTest(unittest.TestCase):
    def test_each_suffix_family_reads_its_declaration_and_keywords_declare_nothing(self):
        cases = [
            (".ts", "export async function fetchWidget(id: string) {", ["fetchWidget"]),
            (".tsx", "const loadWidget = async (id) => {", ["loadWidget"]),
            (".js", "export class WidgetStore {", ["WidgetStore"]),
            (".ts", "while (x) {", []),
            (".ts", "switch (x) {", []),
            (".py", "async def fetch_widget(x):", ["fetch_widget"]),
            (".go", "func (s *Server) HandleOrder(x int) {", ["HandleOrder"]),
            (".rs", "pub async fn fetch_widget() {", ["fetch_widget"]),
            (".java", "public static Widget fetchWidget(int id) {", ["fetchWidget"]),
            (".kt", "suspend fun fetchWidget(id: Int) {", ["fetchWidget"]),
            (".rb", "def self.fetch_widget(id)", ["fetch_widget"]),
            (".py", "class WidgetStore:", ["WidgetStore"]),
            (".ts", "export type WidgetId = string;", ["WidgetId"]),
            (".ts", "  async fetchWidget(id: string): Promise<W> {", ["fetchWidget"]),
            (".ts", "  handleClick = (event) => {", ["handleClick"]),
            (".ts", "export const enum WidgetKind {", ["WidgetKind"]),
            (".js", "function* widgetIds() {", ["widgetIds"]),
            (".java", "private static final int MAX_WIDGETS = 3;", ["MAX_WIDGETS"]),
            (".kt", "fun String.toWidget(): Widget {", ["toWidget"]),
            (".rb", "module WidgetHelpers", ["WidgetHelpers"]),
            (".rb", "MAX_WIDGETS = 3", ["MAX_WIDGETS"]),
        ]
        for suffix, line, expected in cases:
            self.assertEqual(expected, declared_names.declared_names(line, suffix), f"{suffix}: {line}")

    def test_a_suffix_with_no_table_declares_nothing(self):
        self.assertEqual([], declared_names.declared_names("def fetch_widget():", ".txt"))


if __name__ == "__main__":
    unittest.main()
