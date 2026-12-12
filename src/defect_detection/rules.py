"""Rule checks for the defect categories of the first version (DIP-24).

null_dereference
    A local variable gets a value that can be null (the null literal, a
    ternary with a null branch, a method of the same file that can return
    null, or a library method that is documented to return null, such as
    BufferedReader.readLine) and is later used with "." or "[]" without
    any null check of that variable in the method.

The check looks at one method at a time and follows the code from top to
bottom; it does not follow branches. It is simple on purpose: its results
are features for the model and give the category of a result. It is not
the final verdict.
"""

from dataclasses import dataclass

from tree_sitter import Node

from defect_detection.java_parser import Method, ParsedFile, node_text

NULL_DEREFERENCE = "null_dereference"
CATEGORIES = [NULL_DEREFERENCE]

# library methods that return null in documented cases
NULLABLE_LIBRARY_CALLS = {
    "readLine",  # end of stream
    "getProperty",  # property not set
    "getenv",  # variable not set
    "listFiles",  # not a directory or I/O error
    "getResource",
    "getResourceAsStream",
    "getParentFile",
}

NULL_CHECK_CALLS = {"isNull", "nonNull", "requireNonNull", "requireNonNullElse"}


@dataclass
class Finding:
    """One result of a rule check."""

    category: str
    method: str  # full name of the method
    line: int  # counted from 1
    variable: str  # empty if the value has no variable
    message: str


def check_file(parsed: ParsedFile) -> list[Finding]:
    """Run the rule checks on every method of a parsed file."""
    nullable = nullable_methods(parsed)
    findings = []
    for method in parsed.methods:
        findings += check_method(method, nullable)
    return findings


def check_method(method: Method, nullable_methods: set[str] = frozenset()) -> list[Finding]:
    return find_null_dereferences(method, nullable_methods)


def nullable_methods(parsed: ParsedFile) -> set[str]:
    """Names of the methods of the file that contain "return null"."""
    names = set()
    for method in parsed.methods:
        for node in _own_nodes(method.node):
            if node.type == "return_statement" and any(c.type == "null_literal" for c in node.named_children):
                names.add(method.name)
                break
    return names


# ---------- null dereference ----------


def find_null_dereferences(method: Method, nullable_methods: set[str] = frozenset()) -> list[Finding]:
    assignments = []  # (end position, variable, can be null)
    dereferences = []  # (start position, variable, node)
    checked = set()  # variables that have a null check somewhere

    for node in _own_nodes(method.node):
        if node.type == "variable_declarator":
            name, value = node.child_by_field_name("name"), node.child_by_field_name("value")
            if name is not None and value is not None:
                assignments.append((value.end_byte, node_text(name), _can_be_null(value, nullable_methods)))
        elif node.type == "assignment_expression":
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            if left is not None and left.type == "identifier" and right is not None:
                assignments.append((node.end_byte, node_text(left), _can_be_null(right, nullable_methods)))
        variable = _dereferenced_variable(node)
        if variable:
            dereferences.append((node.start_byte, variable, node))
        variable = _checked_variable(node)
        if variable:
            checked.add(variable)

    findings = []
    reported = set()
    for position, variable, node in sorted(dereferences, key=lambda d: d[0]):
        if variable in checked or variable in reported:
            continue
        earlier = [a for a in assignments if a[1] == variable and a[0] <= position]
        if earlier and earlier[-1][2]:
            reported.add(variable)
            findings.append(
                Finding(
                    category=NULL_DEREFERENCE,
                    method=method.full_name,
                    line=node.start_point.row + 1,
                    variable=variable,
                    message=f"'{variable}' can be null here and is used without a null check",
                )
            )
    return findings


def _can_be_null(value: Node, nullable_methods: set[str]) -> bool:
    value = _unwrap(value)
    if value.type == "null_literal":
        return True
    if value.type == "ternary_expression":
        branches = [value.child_by_field_name("consequence"), value.child_by_field_name("alternative")]
        return any(b is not None and _unwrap(b).type == "null_literal" for b in branches)
    if value.type == "method_invocation":
        name = node_text(value.child_by_field_name("name"))
        if name in NULLABLE_LIBRARY_CALLS:
            return True
        # a method of this file: only a call without an object or on "this",
        # otherwise items.clone() would match a clone() method of the file
        receiver = value.child_by_field_name("object")
        return name in nullable_methods and (receiver is None or receiver.type == "this")
    return False


def _dereferenced_variable(node: Node) -> str | None:
    """The variable that the node uses with "." or "[]", if any."""
    target = None
    if node.type in ("method_invocation", "field_access"):
        target = node.child_by_field_name("object")
    elif node.type == "array_access":
        target = node.child_by_field_name("array")
    elif node.type == "enhanced_for_statement":
        target = node.child_by_field_name("value")
    if target is not None and target.type == "identifier":
        return node_text(target)
    return None


def _checked_variable(node: Node) -> str | None:
    """The variable that the node checks for null, if any."""
    if node.type == "binary_expression":
        operator = node.child_by_field_name("operator").type
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        if operator in ("==", "!=") and "null_literal" in (left.type, right.type):
            other = right if left.type == "null_literal" else left
            other = _unwrap(other)
            if other.type == "identifier":
                return node_text(other)
            if other.type == "assignment_expression":  # (line = reader.readLine()) != null
                target = other.child_by_field_name("left")
                if target is not None and target.type == "identifier":
                    return node_text(target)
    elif node.type == "instanceof_expression":
        left = node.child_by_field_name("left")
        if left is not None and left.type == "identifier":
            return node_text(left)
    elif node.type == "method_invocation" and node_text(node.child_by_field_name("name")) in NULL_CHECK_CALLS:
        arguments = node.child_by_field_name("arguments")
        first = arguments.named_children[0] if arguments is not None and arguments.named_children else None
        if first is not None and first.type == "identifier":
            return node_text(first)
    return None


# ---------- helpers ----------


def _unwrap(node: Node) -> Node:
    while node.type in ("parenthesized_expression", "cast_expression"):
        inner = node.child_by_field_name("value") or (node.named_children[-1] if node.named_children else None)
        if inner is None:
            break
        node = inner
    return node


def _own_nodes(root: Node):
    """All nodes of a method in source order, without the code of anonymous classes."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        children = [
            c for c in node.children if not (c.type == "class_body" and node.type == "object_creation_expression")
        ]
        stack.extend(reversed(children))
