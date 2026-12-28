"""Reads the types of a TypeScript file, and checks JSON against them. Only what web/src/api.ts needs.

It understands interfaces and type aliases with objects, arrays, unions, intersections, literals of strings,
generics, and Record. Anything else fails, so that no type passes unread.

A path such as Memory.falling.left_ms names a field of an interface, wherever the interface is used. expected() gives
all that a type allows, and check() records which of these a value had. A type that allows more than what is sent is
found by the difference.
"""

import re
from typing import NamedTuple

TOKEN = re.compile(r'\s+|//[^\n]*|/\*.*?\*/|("[^"]*"|\w+|\S)', re.DOTALL)
DECLARATION = re.compile(r"^(?:export )?(?:interface|type) (\w+)(?:<(\w+)>)?", re.MULTILINE)
SIMPLE = ("string", "number", "boolean", "null", "object")


class Field(NamedTuple):
    type: tuple
    is_optional: bool
    owner: str | None  # the interface that declares it. None: it is in an object without a name


class Types:
    """The types of one file. Each is a tuple, whose first item is its kind."""

    def __init__(self, source: str):
        found = list(DECLARATION.finditer(source))
        ends = [match.start() for match in found[1:]] + [len(source)]
        self._declared = {m[1]: (m[2], source[m.end() : end]) for m, end in zip(found, ends)}

    def named(self, name, argument=None):
        parameter, body = self._declared[name]
        parser = _Parser(self, body, {parameter: argument} if parameter else {})
        if parser.take("="):
            return parser.union()
        base = parser.named() if parser.take("extends") else None
        parser.expect("{")
        body = parser.body(name)
        return ("object", {**base[1], **body[1]}) if base else body


class _Parser:
    def __init__(self, types, text, arguments):
        self.types = types
        self.tokens = [token for token in TOKEN.findall(text) if token]
        self.arguments = arguments

    def take(self, token):
        if self.tokens and self.tokens[0] == token:
            return self.tokens.pop(0)
        return None

    def expect(self, token):
        if not self.take(token):
            raise ValueError(f"expected {token} before {self.tokens[:5]}")

    def union(self):
        self.take("|")
        members = [self.intersection()]
        while self.take("|"):
            members.append(self.intersection())
        return ("union", members) if len(members) > 1 else members[0]

    def intersection(self):
        found = self.postfix()
        while self.take("&"):
            other = self.postfix()
            found = ("object", {**found[1], **other[1]})
        return found

    def postfix(self):
        found = self.primary()
        while self.take("["):
            self.expect("]")
            found = ("array", found)
        return found

    def primary(self):
        if self.take("{"):
            return self.body()
        if self.take("("):
            found = self.union()
            self.expect(")")
            return found
        if self.tokens[0].startswith('"'):
            return ("literal", self.tokens.pop(0)[1:-1])
        return self.named()

    def named(self):
        name = self.tokens.pop(0)
        if name in SIMPLE:
            return (name,)
        if name in self.arguments:
            return self.arguments[name]
        if name == "Record":
            self.expect("<")
            self.expect("string")
            self.expect(",")
            values = self.union()
            self.expect(">")
            return ("record", values)
        argument = None
        if self.take("<"):
            argument = self.union()
            self.expect(">")
        return self.types.named(name, argument)

    def body(self, owner=None):
        """Read the fields of an object, after its {."""
        fields = {}
        while not self.take("}"):
            name = self.tokens.pop(0)
            is_optional = bool(self.take("?"))
            self.expect(":")
            fields[name] = Field(self.union(), is_optional, owner)
            if not self.take(";"):
                self.take(",")
        return ("object", fields)


def expected(type_, path):
    """Return every path that values of this type can have."""
    kind = type_[0]
    if kind == "union":
        return set().union(*(expected(member, path) for member in type_[1]))
    found = {f"{path} = {_label(type_)}"}
    if kind == "object" and len(type_) > 1:
        for name, field in type_[1].items():
            place = f"{field.owner or path}.{name}"
            found |= expected(field.type, place)
            if field.is_optional:
                found.add(f"{place} is left out")
    elif kind in ("array", "record"):
        found |= expected(type_[1], f"{path}[]")
    return found


def check(value, type_, path, seen):
    """Return what is wrong with the value, and add the paths that it has to seen."""
    members = type_[1] if type_[0] == "union" else [type_]
    member = next((member for member in members if _fits(value, member)), None)
    if member is None:
        return [f"{path} is {value!r}, but the type is {' | '.join(map(_label, members))}"]
    seen.add(f"{path} = {_label(member)}")
    if member[0] == "object" and len(member) > 1:
        return _check_fields(value, member[1], path, seen)
    if member[0] in ("array", "record"):
        items = value.values() if member[0] == "record" else value
        return [problem for item in items for problem in check(item, member[1], f"{path}[]", seen)]
    return []


def _check_fields(value, fields, path, seen):
    problems = [f"{path}.{name} is not in the type" for name in value if name not in fields]
    for name, field in fields.items():
        place = f"{field.owner or path}.{name}"
        if name in value:
            problems += check(value[name], field.type, place, seen)
        elif field.is_optional:
            seen.add(f"{place} is left out")
        else:
            problems.append(f"{place} is missing")
    return problems


def _label(type_):
    return f'"{type_[1]}"' if type_[0] == "literal" else type_[0]


def _fits(value, type_):
    """Whether the value is of this kind, without looking inside."""
    kind = type_[0]
    if kind == "literal":
        return value == type_[1]
    kinds = {
        "string": (str,),
        "number": (int, float),
        "boolean": (bool,),
        "null": (type(None),),
        "object": (dict,),
        "record": (dict,),
        "array": (list,),
    }
    return type(value) in kinds[kind]


def parse(types, text, arguments=None):
    """Read one type, such as `string | null`. types has named(name, argument) for the names in it."""
    parser = _Parser(types, text, arguments or {})
    found = parser.union()
    if parser.tokens:
        raise ValueError(f"cannot read {parser.tokens} in {text}")
    return found
