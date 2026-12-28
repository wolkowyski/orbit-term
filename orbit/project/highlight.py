"""A light touch of color for the files that are looked at: comments, texts, numbers, the words of each language and the
names of the values. What is a comment depends on the language: «//» is one in JavaScript, and part of an address in a
list of packages."""

import re
from functools import lru_cache
from typing import NamedTuple

from orbit import stacks
from orbit.ui import style

DOUBLE, SINGLE = r'"(?:\\.|[^"\\])*"', r"'(?:\\.|[^'\\])*'"
LETTER = r"'(?:\\[^']+|[^'\\])'"  # where a lone ' means something else, like the lifetimes of Rust
NUMBER = r"(?<![\w.])(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d+)*(?:[eE][+-]?\d+)?)[a-zA-Z%]{0,3}(?![\w.]*\w)"
HASH, SPACED_HASH = r"\#", r"(?:^|(?<=\s))\#"
SLASHES, C_BLOCK, MARKUP = r"(?<!:)//", ("/*", "*/"), ("<!--", "-->")
YES_NO = "true false null none nil undefined "


class Grammar(NamedTuple):
    """comments: what starts one that ends with its line.  blocks: (start, end) of the ones of many lines.  texts: how
    they are written.  long: the ones of many lines.  names: what has a value after it, or is a title."""

    words: str = ""
    comments: tuple = ()
    blocks: tuple = ()
    texts: tuple = (DOUBLE, SINGLE)
    long: tuple = ()
    names: str = ""
    numbers: bool = True
    any_case: bool = False


C_WORDS = YES_NO + (
    "if else for while do switch case default break continue return goto struct enum union typedef const static "
    "extern void int char long short float double unsigned signed bool sizeof include define ifdef ifndef endif "
)
CLASS_WORDS = C_WORDS + (
    "class interface extends implements public private protected abstract final new this super try catch finally "
    "throw throws import package namespace using template typename virtual override operator var val let in is as "
    "async await get set record sealed when where fun object companion data open lateinit suspend func guard protocol "
    "extension init self defer foreach string byte decimal readonly ref out yield lock with trait def match given "
    "@interface @implementation @end @property @class @protocol "
)
JS_WORDS = YES_NO + (
    "const let var function return if else for while do switch case default break continue class extends new this "
    "super import from export async await yield try catch finally throw typeof instanceof in of delete void static "
    "get set interface type enum implements readonly public private protected as satisfies namespace declare "
    "abstract keyof "
)
PYTHON = Grammar(
    "def class return if elif else for while import from as with try except finally raise yield async await lambda not "
    "and or in is pass break continue global nonlocal del assert match case None True False self",
    (HASH,),
    long=(('"""', '"""'), ("'''", "'''")),
)
C, CLASSES = (
    Grammar(C_WORDS, (SLASHES,), (C_BLOCK,)),
    Grammar(CLASS_WORDS, (SLASHES,), (C_BLOCK,), long=(('"""', '"""'),)),
)
JS = Grammar(JS_WORDS, (SLASHES,), (C_BLOCK,), long=(("`", "`"),))
TAGS = r"</?[A-Za-z][\w:.-]*|(?<=[\w\"'/])/?>"
PAGE = Grammar(blocks=(MARKUP,), texts=(DOUBLE,), names=TAGS, numbers=False)
PAGE_AND_CODE = JS._replace(blocks=(MARKUP, C_BLOCK), names=TAGS)
SHELL = Grammar(
    "if then else elif fi for while until do done case esac function in return exit export local set unset echo source",
    (SPACED_HASH,),
)
LISP = Grammar(
    "defun defmacro defn def let fn lambda if cond when loop recur ns require setq do nil t", (";",), (), (DOUBLE,)
)
SETTINGS = Grammar(comments=(r"(?:^|(?<=\s))[\#;]",), names=r"^\s*\[.*\]|^\s*[\w.\"'-]+(?=\s*[=:])")
PLAIN = Grammar(texts=(), numbers=False)
OF_LANGUAGE = {
    "Python": PYTHON,
    "JavaScript": JS,
    "TypeScript": JS,
    "Vue": PAGE_AND_CODE,
    "Svelte": PAGE_AND_CODE,
    "Astro": PAGE_AND_CODE,
    "HTML": PAGE,
    "XML": PAGE,
    "CSS": Grammar("important", (r"(?:^|(?<=\s))//",), (C_BLOCK,), names=r"@[\w-]+|[\w-]+(?=\s*:\s)"),
    "Rust": Grammar(
        YES_NO + "fn let mut pub struct enum impl trait use mod match if else for while loop return self Self as where "
        "const static move ref async await dyn unsafe crate super type in break continue extern macro_rules",
        (SLASHES,),
        (C_BLOCK,),
        (DOUBLE, LETTER),
    ),
    "Go": Grammar(
        YES_NO + "func package import var const type struct interface map chan go defer return if else for range "
        "switch case default break continue select fallthrough goto",
        (SLASHES,),
        (C_BLOCK,),
        (DOUBLE, LETTER),
        (("`", "`"),),
    ),
    **dict.fromkeys(("Java", "Kotlin", "Scala", "C#", "Dart", "Swift", "Objective-C"), CLASSES),
    "C": C,
    "C++": CLASSES._replace(texts=(DOUBLE, LETTER), long=()),
    "Zig": Grammar(C_WORDS + "fn pub var comptime try catch defer error test usingnamespace orelse", (SLASHES,)),
    "PHP": Grammar(CLASS_WORDS + "function echo php require use elseif fn global", (SLASHES, HASH), (C_BLOCK,)),
    "F#": Grammar(
        YES_NO + "let rec mutable match with fun function type module open if then else elif for in do member",
        (SLASHES,),
        (("(*", "*)"),),
        (DOUBLE, LETTER),
    ),
    "OCaml": Grammar(
        YES_NO + "let rec match with fun function type module open if then else for in do done begin end val of and",
        (),
        (("(*", "*)"),),
        (DOUBLE, LETTER),
    ),
    "Visual Basic": Grammar(
        "dim as sub function end if then else for each next while class module public private return imports new true "
        "false nothing and or not",
        ("'",),
        (),
        (DOUBLE,),
        any_case=True,
    ),
    "Ruby": Grammar(
        YES_NO + "def end class module if elsif else unless while until do return yield require begin rescue ensure "
        "self and or not in then case when puts attr_accessor",
        (SPACED_HASH,),
        (("=begin", "=end"),),
    ),
    "Elixir": Grammar(
        YES_NO + "def defp defmodule defstruct do end if else unless case cond when fn use import alias require with "
        "receive after rescue try raise",
        (SPACED_HASH,),
        long=(('"""', '"""'),),
    ),
    "Erlang": Grammar("module export import case of end if when fun receive after try catch", ("%",)),
    "Prolog": Grammar("is dynamic module use_module not fail true false", ("%",), (C_BLOCK,)),
    "LaTeX": Grammar(comments=(r"(?<!\\)%",), texts=(), names=r"\\[A-Za-z@]+", numbers=False),
    "Haskell": Grammar(
        "module import where let in do case of if then else data type newtype class instance deriving qualified as "
        "hiding otherwise infixl infixr True False",
        (r"--(?=[\s\w|-]|$)",),
        (("{-", "-}"),),
        (DOUBLE, LETTER),
    ),
    "Clojure": LISP,
    "Lisp": LISP._replace(blocks=(("#|", "|#"),)),
    "Pascal": Grammar(
        "program unit uses var const type begin end if then else for to downto do while repeat until case of procedure "
        "function record array class interface implementation nil true false and or not div mod",
        (SLASHES,),
        (("{", "}"), ("(*", "*)")),
        (r"'(?:[^']|'')*'",),
        any_case=True,
    ),
    "Smalltalk": Grammar("self super true false nil thisContext", (), (('"', '"'),), (r"'(?:[^']|'')*'",)),
    "Lua": Grammar(
        "local function end if then else elseif for in do while repeat until return nil true false and or not break",
        (r"--(?!\[\[)",),
        (("--[[", "]]"),),
        long=(("[[", "]]"),),
    ),
    "R": Grammar("function if else for while in return TRUE FALSE NULL NA library next break", (HASH,)),
    "Julia": Grammar(
        "function end if else elseif for while return module using import struct mutable const let begin do true false "
        "nothing in",
        (HASH,),
        (("#=", "=#"),),
        (DOUBLE, LETTER),
        (('"""', '"""'),),
    ),
    "SQL": Grammar(
        "select from where insert into values update set delete create alter drop table view index primary foreign key "
        "references not null unique default check constraint join inner left right full outer on as and or in like "
        "between is exists group by order having limit offset union all distinct case when then else end begin commit "
        "rollback trigger function procedure returns return declare if with asc desc cascade",
        ("--",),
        (C_BLOCK,),
        any_case=True,
    ),
    "Shell": SHELL,
    "PowerShell": Grammar(
        "function param if else elseif foreach for while do switch return try catch finally throw begin process end in",
        (SPACED_HASH,),
        (("<#", "#>"),),
        any_case=True,
    ),
    "Batch": Grammar(
        "echo set if else for in do goto call exit setlocal endlocal pause exist not defined errorlevel",
        (r"^\s*(?:rem\b|::)",),
        (),
        (DOUBLE,),
        any_case=True,
    ),
    "Terraform": Grammar(
        YES_NO + "resource variable output module provider terraform data locals for_each count",
        (HASH, SLASHES),
        (C_BLOCK,),
        names=r"^\s*\w+(?=\s*=[^=])",
    ),
    "GDScript": PYTHON._replace(words=PYTHON.words + " func var const extends signal onready export enum static null"),
    "Assembly": Grammar(comments=(";", r"(?:^|(?<=\s))\#", SLASHES), names=r"^\s*[\w.$]+(?=:)"),
    "Markdown": Grammar(
        blocks=(MARKUP,), texts=(r"`[^`]+`",), long=(("```", "```"),), names=r"^#{1,6}\s.*", numbers=False
    ),
    "YAML": Grammar(YES_NO + "yes no on off", (SPACED_HASH,), names=r"^\s*(?:- +)*[\w./$\"'-]+(?=\s*:(?:\s|$))|^---$"),
    "TOML": Grammar(
        YES_NO, (HASH,), long=(('"""', '"""'), ("'''", "'''")), names=r"^\s*\[.*?\]+|^\s*[\w.\"'-]+(?=\s*=)"
    ),
    "JSON": Grammar(YES_NO, (SLASHES,), (C_BLOCK,), (DOUBLE,), names=DOUBLE + r"(?=\s*:)"),
    "Jupyter": Grammar(YES_NO, texts=(DOUBLE,), names=DOUBLE + r"(?=\s*:)"),
}
# The files that their name tells better than their extension.
OF_NAME = (
    (r"(requirements|constraints).*\.(txt|in)$", Grammar(comments=(SPACED_HASH,), names=r"^\s*-{1,2}[\w-]+")),
    (r"cmakelists\.txt$|.*\.cmake$", Grammar(comments=(HASH,), texts=(DOUBLE,), names=r"^\s*\w+(?=\s*\()")),
    (
        r"(dockerfile|containerfile)(\..*)?$|.*\.dockerfile$",
        Grammar(comments=(r"^\s*\#",), names=r"^\s*[A-Z]+(?=\s)", numbers=False),
    ),
    (r"(gnu)?makefile$|.*\.mk$|justfile$", SHELL._replace(names=r"^[\w./%-]+(?=\s*:(?!=))|^\w+(?=\s*[:?+]?=)")),
    (r"\.(git|docker|npm|eslint|prettier)ignore$|\.gitattributes$|codeowners$", PLAIN._replace(comments=(r"^\#",))),
    (r".*\.(ini|cfg|conf|properties|editorconfig|service|desktop)$|\.(editorconfig|npmrc|gitconfig)$", SETTINGS),
    (r"\.env(\..*)?$", SETTINGS._replace(comments=(SPACED_HASH,))),
    (r"(gemfile|rakefile|podfile|vagrantfile)$|.*\.(gemspec|rake)$", OF_LANGUAGE["Ruby"]),
    (r"\.(bash|zsh)\w*$|.*\.(zsh|fish)$|pkgbuild$", SHELL),
    (r"go\.(mod|sum)$", Grammar("module go require replace exclude", (SLASHES,), numbers=False)),
    (r".*\.(svg|xaml|csproj|vbproj|fsproj|props|targets|plist|xhtml|htm|qrc|ui)$", PAGE),
    (r".*\.(jsonc|json5|webmanifest)$", OF_LANGUAGE["JSON"]),
    (r".*\.(pyi|pyw|pyx)$", PYTHON),
    (r".*\.(gradle|groovy|qml|proto)$", CLASSES),
)


def grammar_of(name):
    base = name.rpartition("/")[2].lower()
    for pattern, grammar in OF_NAME:
        if re.match(pattern, base):
            return grammar
    return OF_LANGUAGE.get(stacks.language_of(base), PLAIN)


@lru_cache
def _pattern(grammar):
    """All of it as one expression: what begins first wins, so nothing inside of a text is taken for a comment."""
    parts, words = [], "|".join(map(re.escape, grammar.words.split()))
    openings = [re.escape(start) for start, _ in (*grammar.blocks, *grammar.long)]
    for group, options in (
        ("cyan", [grammar.names] if grammar.names else []),
        ("open", sorted(openings, key=len, reverse=True)),
        ("gray", [f"(?:{start}).*" for start in grammar.comments]),
        ("green", grammar.texts),
        ("yellow", [NUMBER] if grammar.numbers else []),
        ("word", [rf"(?<![\w.$@-])(?:{words})(?![\w-])"] if words else []),
    ):
        if options:
            parts.append(f"(?P<{group}>{'|'.join(options)})")
    return re.compile("|".join(parts), re.I if grammar.any_case else 0) if parts else None


def painted(lines, name):
    """The lines of a file with their colors. A comment or a text of many lines goes on in the next ones."""
    grammar = grammar_of(name)
    pattern = _pattern(grammar)
    if pattern is None:
        return list(lines)
    ends = {start: (end, "gray") for start, end in grammar.blocks} | {
        start: (end, "green") for start, end in grammar.long
    }
    found, inside = [], None  # inside: (how what is open ends, its color)
    for line in lines:
        row, at = "", 0
        while at < len(line):
            if inside:
                end, color = inside
                stop = line.find(end, at)
                stop, inside = (len(line), inside) if stop < 0 else (stop + len(end), None)
                row, at = row + style.color(color, line[at:stop]), stop
                continue
            match = pattern.search(line, at)
            if match is None:
                break
            row += line[at : match.start()]
            text, at = match.group(), match.end()
            if match.lastgroup == "open":
                end, color = ends[text]
                stop = line.find(end, at)
                if stop < 0:
                    inside, stop = (end, color), len(line)
                else:
                    stop += len(end)
                text, at = line[match.start() : stop], stop
                row += style.color(color, text)
            else:
                row += style.color("cyan" if match.lastgroup == "word" else match.lastgroup, text)
        found.append(row + line[at:])
    return found
