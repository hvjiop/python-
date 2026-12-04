# -*- coding: utf-8 -*-
"""Prototype parser for Shixiseng Nuxt SSR state."""
import json
import re
import requests


class JsParser:
    def __init__(self, s, env=None):
        self.s = s
        self.i = 0
        self.env = env or {}

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == q:
                return "".join(out)
            if c != "\\":
                out.append(c)
                continue
            e = self.s[self.i]
            self.i += 1
            if e == "u":
                out.append(chr(int(self.s[self.i:self.i + 4], 16)))
                self.i += 4
            elif e == "x":
                out.append(chr(int(self.s[self.i:self.i + 2], 16)))
                self.i += 2
            elif e == "n":
                out.append("\n")
            elif e == "r":
                out.append("\r")
            elif e == "t":
                out.append("\t")
            elif e == "b":
                out.append("\b")
            elif e == "f":
                out.append("\f")
            else:
                out.append(e)
        raise ValueError("unterminated string")

    def ident(self):
        m = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", self.s[self.i:])
        if not m:
            raise ValueError(f"expected ident at {self.i}: {self.s[self.i:self.i+30]!r}")
        self.i += len(m.group(0))
        return m.group(0)

    def value(self):
        c = self.peek()
        if c in "\"'":
            return self.string()
        if c == "[":
            self.i += 1
            arr = []
            while True:
                if self.peek() == "]":
                    self.i += 1
                    return arr
                arr.append(self.value())
                if self.peek() == ",":
                    self.i += 1
                elif self.peek() == "]":
                    self.i += 1
                    return arr
        if c == "{":
            self.i += 1
            obj = {}
            while True:
                if self.peek() == "}":
                    self.i += 1
                    return obj
                if self.peek() in "\"'":
                    k = self.string()
                else:
                    k = self.ident()
                if self.peek() != ":":
                    raise ValueError(f"expected : at {self.i}: {self.s[self.i:self.i+30]!r}")
                self.i += 1
                obj[k] = self.value()
                if self.peek() == ",":
                    self.i += 1
                elif self.peek() == "}":
                    self.i += 1
                    return obj
        if c.isdigit() or (c == "-" and self.s[self.i + 1].isdigit()):
            m = re.match(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", self.s[self.i:])
            self.i += len(m.group(0))
            return float(m.group(0)) if "." in m.group(0) else int(m.group(0))
        word = self.ident()
        if word == "true":
            return True
        if word == "false":
            return False
        if word == "null":
            return None
        if word == "void":
            self.ws()
            if self.s[self.i] == "0":
                self.i += 1
                return None
        return self.env.get(word, word)


def parse_page(html):
    m = re.search(r"__NUXT__=\(function\(([^)]*)\)\{", html)
    if not m:
        return None
    params = [p.strip() for p in m.group(1).split(",")]
    # find the invocation tail: })(args);
    start = html.find("__NUXT__")
    end = html.find("</script>", start)
    script = html[start:end]
    inv = script.rfind("}(")
    args_text = script[inv + 2:]
    if args_text.endswith(");"):
        args_text = args_text[:-2]
    p = JsParser(args_text)
    args = []
    while True:
        args.append(p.value())
        if p.peek() == ",":
            p.i += 1
            continue
        break
    env = dict(zip(params, args))
    # locate jobs array
    j = script.find("interns:{data:[")
    if j < 0:
        return None
    p = JsParser(script, env)
    p.i = j + len("interns:{data:")
    return p.value(), env


if __name__ == "__main__":
    H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    html = requests.get("https://www.shixiseng.com/interns?page=1&type=intern", headers=H, timeout=25).content.decode("utf-8", "replace")
    jobs, env = parse_page(html)
    print("jobs", len(jobs))
    print(json.dumps(jobs[0], ensure_ascii=False, indent=1)[:4000])
    print("keys", sorted({k for job in jobs for k in job}))
