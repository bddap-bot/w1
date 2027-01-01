"""Minimal reader and writer for KiCad's s-expression files."""
import re

TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+')


def parse(text):
    stack = [[]]
    for token in TOKEN.findall(text):
        if token == '(':
            stack.append([])
        elif token == ')':
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(token)
    return stack[0][0]


def dump(node, depth=0):
    if not isinstance(node, list):
        return node
    flat = '(' + ' '.join(dump(n) for n in node) + ')'
    if len(flat) < 110:
        return flat
    pad = '\n' + '  ' * (depth + 1)
    head = [n for n in node if not isinstance(n, list)]
    rest = [n for n in node if isinstance(n, list)]
    return '(' + ' '.join(head) + ''.join(pad + dump(n, depth + 1) for n in rest) + ')'


def find(node, key):
    return [n for n in node if isinstance(n, list) and n and n[0] == key]


def one(node, key):
    found = find(node, key)
    return found[0] if found else None


def text(atom):
    return atom[1:-1] if atom.startswith('"') else atom
