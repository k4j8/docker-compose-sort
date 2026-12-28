from __future__ import annotations

import argparse
import difflib
import os
import subprocess
import sys
import tempfile
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import CommentMark
from ruamel.yaml.tokens import CommentToken

yaml = YAML(typ="rt")
yaml.preserve_quotes = True
yaml.indent(mapping=2, sequence=4, offset=2)


def preserve_service_spacing(services: CommentedMap) -> None:
    # ruamel attaches blank lines to the preceding value, which may move
    # when we sort the fields. Pin them to the next service instead.
    names = list(services)
    for index, following in enumerate(names[1:]):
        node = services[names[index]]
        while isinstance(node, (CommentedMap, CommentedSeq)) and node:
            if node.anchor.value:
                break  # A shared value may also appear elsewhere.
            # End-of-line comments use slot 2 for a mapping value and 0
            # for a sequence item. The last field may itself be nested.
            if isinstance(node, CommentedMap):
                key, slot = next(reversed(node)), 2
            else:
                key, slot = len(node) - 1, 0
            comments = node.ca.items.get(key)
            if comments and comments[slot]:
                token = comments[slot]
                # Block scalars already include their closing newline.
                block = getattr(node[key], "style", None) in ("|", ">")
                text = ("\n" if block else "") + token.value
                prefix, gap, following_comments = text.partition("\n\n")
                if not gap:
                    break
                if prefix.strip():
                    token.value = prefix + "\n"
                else:
                    comments[slot] = None
                before = services.ca.items.setdefault(following, [None] * 4)
                separator = CommentToken("\n" + following_comments, CommentMark(0))
                before[1] = [separator] + (before[1] or [])
                break
            node = node[key]


def reorder_yaml_by_template(template_path: str, data_path: str) -> None:
    """
    Reorder the keys of a YAML file (data_path) to match the order of keys
    in a template YAML file (template_path), preserving parent hierarchy
    and comments.

    Any keys in the data file that are not in the template will be placed
    after the template keys in their original order.
    """
    with open(template_path, "r") as f:
        template = yaml.load(f)
    with open(data_path, "r") as f:
        try:
            data = yaml.load(f)
        except DuplicateKeyError:
            print('Invalid Docker Compose file.')
            sys.exit()

    def move_key_to_end(data_node, key):
        val = data_node.pop(key)
        data_node[key] = val  # reinsert at end in correct order
        return val

    def reorder_in_place(template_node: Any, data_node: CommentedMap) -> None:
        # If parent is not defined in template, do not sort
        if not isinstance(template_node, CommentedMap):
            for key in sorted(data_node):
                move_key_to_end(data_node, key)
            return

        wildcard_template = None
        if "ALL" in template_node:
            wildcard_template = template_node["ALL"]

        # For current level, keys in template first, then any extras
        desired_keys = [k for k in template_node if k != "ALL" and k in data_node]
        desired_keys += [k for k in data_node if k not in desired_keys]

        # Reorder keys in place without losing comments
        for key in desired_keys:
            if key in data_node:
                val = move_key_to_end(data_node, key)
                if isinstance(val, CommentedMap):
                    # If it is a dictionary, sort through its keys (recursion)
                    reorder_in_place(template_node.get(key, wildcard_template), val)

    if isinstance(data, CommentedMap) and isinstance(data.get("services"), CommentedMap):
        preserve_service_spacing(data["services"])
    reorder_in_place(template, data)

    # Diff
    if args.diff:
        if args.pager:
            # Print diff using user-defined pager
            with tempfile.NamedTemporaryFile() as f:
                yaml.dump(data, f)
                subprocess.run([args.pager, args.filepath, f.name], check=False)
        else:
            # Print diff using difflib
            with open(args.filepath) as src_file:
                src_text = src_file.readlines()
            with tempfile.NamedTemporaryFile(mode="w+") as f:
                yaml.dump(data, f)
                f.seek(0)
                dst_text = f.readlines()
            lines = list(difflib.unified_diff(src_text, dst_text))
            if len(lines) == 0:
                print("Diff: No changes.")
            else:
                for line in lines:
                    print(line, end="")

    # Output
    if args.write:
        with open(data_path, "w") as f:
            yaml.dump(data, f)
    elif not args.diff:
        yaml.dump(data, sys.stdout)


def main():
    parser = argparse.ArgumentParser(
        prog="docker-compose-sort",
        description="Opinionated sort for restructuring Docker Compose YAML sections to a standardized order. By default, output is written to stdout.",
    )
    # parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    parser.add_argument(
        "filepath",
        nargs="?",
        default="compose.yaml",
        help="Path to file to format, defaults to `compose.yaml` if not specified",
    )
    parser.add_argument("--diff", action="store_true", help="show diff")
    parser.add_argument("--pager", help="select diff pager")
    parser.add_argument("--write", action="store_true", help="edit file in-place")

    global args
    args = parser.parse_args()

    reorder_yaml_by_template(
        os.path.join(os.path.dirname(__file__), "template.yaml"), args.filepath
    )


if __name__ == "__main__":
    main()
