"""declared_names.py: the names that one line of source declares, read with a table of declaration patterns per file
suffix. Standard library only. Owner of the declaration tables; import `declared_names`, never copy a pattern."""
import re

JS_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "function", "return", "with", "else", "do", "try",
                      "new", "throw", "when", "synchronized", "await", "yield", "typeof", "super"})

JS_MODIFIERS = r"(?:(?:export|default|declare|abstract|async|public|private|protected|static|readonly|override)\s+)*"
JAVA_MODIFIERS = (r"(?:(?:public|private|protected|static|final|abstract|sealed|non-sealed|default|synchronized|"
                  r"native)\s+)")
KOTLIN_MODIFIERS = (r"(?:(?:public|private|protected|internal|open|override|abstract|final|suspend|inline|data|sealed|"
                    r"const|lateinit|companion|enum|annotation|operator|infix|tailrec)\s+)*")
RUST_MODIFIERS = r"(?:pub(?:\([^)]*\))?\s+)?(?:(?:async|unsafe|const|extern(?:\s+\"[^\"]*\")?)\s+)*"
JAVA_TYPE = r"[\w<>\[\].,?]+"

JS_DECLARATIONS = [
    rf"^\s*{JS_MODIFIERS}function\s*\*?\s*(?P<name>[\w$]+)",
    rf"^\s*{JS_MODIFIERS}(?:const|let|var)\s+(?!enum\b)(?P<name>[\w$]+)",
    rf"^\s*{JS_MODIFIERS}(?:const\s+)?(?:class|interface|enum|namespace)\s+(?P<name>[\w$]+)",
    rf"^\s*{JS_MODIFIERS}type\s+(?P<name>[\w$]+)\s*[=<]",
    rf"^\s*{JS_MODIFIERS}(?:(?:get|set)\s+)?\*?(?P<name>[\w$]+)\s*(?:<[^>]*>)?\s*\([^)]*\)\s*(?::\s*[^=;{{]+)?\{{\s*$",
    rf"^\s*{JS_MODIFIERS}(?P<name>[\w$]+)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*(?::[^=]+)?=>",
]
DECLARATIONS_OF_SUFFIX = {
    ".py": [r"^\s*(?:async\s+)?def\s+(?P<name>\w+)", r"^\s*class\s+(?P<name>\w+)",
            r"^(?P<name>[A-Za-z_]\w*)\s*(?::[^=]+)?=(?!=)"],
    ".go": [r"^func\s+(?:\([^)]*\)\s*)?(?P<name>\w+)", r"^type\s+(?P<name>\w+)", r"^(?:const|var)\s+(?P<name>\w+)"],
    ".rs": [rf"^\s*{RUST_MODIFIERS}(?:fn|struct|enum|trait|type|mod|static|const|union)\s+(?P<name>\w+)"],
    ".java": [rf"^\s*{JAVA_MODIFIERS}*(?:class|interface|enum|record)\s+(?P<name>\w+)",
              rf"^\s*{JAVA_MODIFIERS}+(?:<[^>]+>\s+)?{JAVA_TYPE}\s+(?P<name>\w+)\s*\(",
              rf"^\s*{JAVA_MODIFIERS}+{JAVA_TYPE}\s+(?P<name>\w+)\s*[=;]"],
    ".kt": [rf"^\s*{KOTLIN_MODIFIERS}(?:fun|val|var|class|interface|object|typealias)\s+(?:<[^>]*>\s+)?"
            rf"(?:[\w.]+\.)?(?P<name>\w+)"],
    ".rb": [r"^\s*def\s+(?:self\.)?(?P<name>\w+[?!]?)", r"^\s*(?:class|module)\s+(?P<name>\w+)",
            r"^\s*(?P<name>[A-Z]\w*)\s*=(?!=)"],
}
for _suffix in JS_SUFFIXES:
    DECLARATIONS_OF_SUFFIX[_suffix] = JS_DECLARATIONS
DECLARATION_PATTERNS = {suffix: [re.compile(pattern) for pattern in patterns]
                        for suffix, patterns in DECLARATIONS_OF_SUFFIX.items()}


def declared_names(line, suffix):
    """The names that one line of a file with this suffix declares, as written; [] when it declares none."""
    names = []
    for pattern in DECLARATION_PATTERNS.get(suffix, ()):
        found = pattern.match(line)
        if found and found.group("name") not in KEYWORDS and found.group("name") not in names:
            names.append(found.group("name"))
    return names


def declares(text, suffix, symbol):
    if symbol not in text:
        return False
    return any(symbol in declared_names(line, suffix) for line in text.splitlines())
