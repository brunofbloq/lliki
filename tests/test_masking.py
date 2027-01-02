"""How a stored command is shown: which values are masked and where they end (TASK-152, DEC-086)."""
from __future__ import annotations

import itertools
import os
import re
import runpy
import shlex
import time
import unittest
from pathlib import Path
from unittest import mock

runpy.run_path(str(Path(__file__).with_name("isolation.py")))  # before any other module of this folder

from lliki.core import masking

# What a value can contain. Each has the two parts, so that one that stays is seen.
VALUES = ("alphaBETA", "alpha BETA", "alpha,BETA", "alpha;BETA", "alpha'BETA", 'alpha"BETA', "alpha\nBETA", "alpha=BETA", "alpha:BETA",
          "alpha|BETA", "alpha&BETA", "alpha\\BETA", "alpha$(x)BETA", "-alpha BETA", " alpha BETA", "alpha [masked] BETA", "'alpha' \"BETA\"")
SECRET_NAMES = ("--token", "--api-token", "--apiToken", "--API_KEY", "--password", "--db-password", "-password", "--client-secret", "--auth",
                "--access-key-id", "--private-key", "--credentials", "--passphrase", "--token2", "--authtoken", "--cookie", "--tokens")
VARIABLES = ("TOKEN", "GITHUB_TOKEN", "PGPASSWORD", "MYSQL_PWD", "AWS_SECRET_ACCESS_KEY", "apiKey", "my.token")
HARMLESS = ("--tokenizer", "--tokenizer-name", "--tokenize", "--token-count", "--max-tokens", "--max-new-tokens", "--num_tokens", "--token-limit",
            "--keyboard", "--key", "--sort-key", "--monkey", "--author", "--compass", "--bypass", "--password-length", "--auth-type")


class WordTests(unittest.TestCase):
    def hidden(self, text, *context):
        self.assertIn("[masked]", text, context)
        for part in ("alpha", "BETA"):
            self.assertNotIn(part, text, context)

    def test_a_value_ends_with_its_word(self):
        for value in VALUES:
            for name in SECRET_NAMES:
                self.assertEqual(masking.shown_words(["run", f"{name}={value}", "next"]), ["run", f"{name}={' ' if value[0] == ' ' else ''}[masked]", "next"])
                self.assertEqual(masking.shown_words(["run", name, value, "next"]), ["run", name, "[masked]", "next"])
            for name in VARIABLES:
                for word in (f"{name}={value}", f"--env={name}={value}", f"-D{name}={value}", f"-e{name}={value}", f"A=b {name}={value}",
                             f"https://example.com/?a=b&{name}={value}", f'{{"{name}": "{value}"}}', f"{name}: {value}"):
                    self.hidden(masking.shown(["run", word, "next"]), word)
                    self.assertTrue(masking.shown(["run", word, "next"]).endswith(" next"), word)
            for word in (f"Authorization: Bearer {value}", f"authorization:{value}", f"X-Api-Key: {value}", f"Bearer {value}", f"Cookie: a={value}"):
                self.hidden(masking.shown(["curl", "-H", word, "x"]), word)

    def test_values_with_another_form(self):
        for words in (["curl", "https://user:alpha/BETA@host/x"], ["curl", "https://user:alpha@BETA@host/x"], ["curl", "https://user:alpha BETA@host"],
                      ["curl", "ssh://alphaBETA@host"], ["curl", "-u", "user:alpha BETA"], ["curl", "--user=user:alpha:BETA"],
                      ["aws", "configure", "set", "aws_secret_access_key", "alpha BETA"], ["[", "$TOKEN", "=", "alpha BETA", "]"],
                      ["run", "-----BEGIN PRIVATE KEY-----\nalpha\nBETA"]):
            self.hidden(masking.shown(words), words)
        self.assertEqual(masking.shown_words(["curl", "https://user:a@b@host/x", "b"]), ["curl", "https://[masked]@host/x", "b"])

    def test_every_pair_of_rules_in_one_value(self):
        """The option tells what the word is; what the word holds, another rule's example, changes nothing."""
        holds = ("123:456", "alpha=BETA", "alpha:BETA", "alpha::BETA", "//alpha/BETA", "https://alpha:BETA@host", "https://host/alpha@BETA",
                 "token=alpha BETA", "secret: alpha BETA", "//token::alpha BETA", "Bearer alpha BETA", "/home/alpha BETA/x", "C:\\Users\\alpha\\BETA",
                 "-H alpha:BETA", "-u alpha:BETA", "--token alpha BETA", "sk-alphaBETA1234567", "1000:alpha", ":alpha", "=BETA", "\"alpha' BETA", "$(alpha) BETA")
        for value in holds:
            for options, kept in ((["-u", f"bob:{value}"], "bob:"), (["--user", f"bob:{value}"], "bob:"), ([f"--user=bob:{value}"], "--user=bob:"),
                                  ([f"-ubob:{value}"], "-ubob:"), (["-sSu", f"bob:{value}"], "bob:"), (["--proxy-user", f"bob:{value}"], "bob:"),
                                  (["-H", f"X-Api-Key:{value}"], "X-Api-Key:"), (["--header", f"X-Api-Key: {value}"], "X-Api-Key: "),
                                  ([f"--header=X-Api-Key:{value}"], "--header=X-Api-Key:"), ([f"-HX-Api-Key:{value}"], "-HX-Api-Key:"),
                                  ([f"-HAuth:{value}"], "-HAuth:"), (["-sH", f"Authorization::{value}"], "Authorization:"),
                                  (["--proxy-header", f"Cookie:{value}"], "Cookie:"), (["--token", value], ""), ([f"--token={value}"], "--token="),
                                  ([f"TOKEN={value}"], "TOKEN="), ([f"-DSSHKEY={value}"], "-DSSHKEY=")):
                with self.subTest(options=options):
                    found = masking.shown_words(["curl", *options, "next"])
                    self.assertEqual(found, ["curl", *options[:-1], f"{kept}[masked]", "next"])
                    line = masking.shown(shlex.join(["curl", *options, "next"]))
                    self.assertIn(line, (masking.shown(["curl", *options, "next"]), masking.shown(["curl", *options])))  # with $(, to the end
                    script = masking.shown(["sh", "-c", shlex.join(["curl", *options, "next"])])
                    for part in ("alpha", "BETA", "456"):
                        self.assertNotIn(part, script)

    # For each rule a part of a word that it masks, and the same part with nothing secret in it.
    PARTS = (("TOKEN=S", "x"), ("TOPsecret=S", "x"), ("api_key: S", "x"), ('{"token":"S"}', "{x}"), ("Bearer S", "x"), ("ghp_SABCDEFGHIJKLMN", "x"),
             ("AKIASABCDEFGHIJKLMNOP", "x"), ("https://bob:S@host/p", "https://host/p"), ("https://S@host", "https://host"), ("--token S", "--x y"),
             ("-auBOB:S", "-aBOB"), ("-4sXPOSTUbob:S", "-4bob"), ("-0HX-Api-Key:S", "-0A"), ("-H X-Api-Key:S", "-H A:b"), ("-u bob:S", "-u bob"), ("--user=bob:S", "--user=bob"), ("-----BEGIN PRIVATE KEY-----S-----END PRIVATE KEY-----", "x"))
    BEFORE = ([], ["-H"], ["-u"], ["--token"], ["TOKEN", "="], ["set", "token"], ["-o", "docker", "-u"], ["--name", "sh", "-c"])
    AT_START = ("", "-H", "-u", "--user=", "--header=", "-Hello:", "bob:", "X-Api-Key:", "--x=", "/home/me/", "--env ", "a::b ", "test_token::")

    def test_what_one_rule_masks_stays_masked_with_every_other_rule(self):
        """Every pair of rules in one word, in both orders: a second secret never uncovers the first."""
        seen = {}

        def shown(before, word, form):
            key = (tuple(before), word, form)
            if key not in seen:
                words = ["curl", *before, word, "z"]
                seen[key] = masking.shown((words, shlex.join(words), ["ssh", "h", shlex.join(words)], ["sh", "-c", shlex.join(words)])[form])
            return seen[key]

        tried = 0
        for number, (before, start, (one, no_one), (two, no_two), between) in enumerate(itertools.product(
                self.BEFORE, self.AT_START, self.PARTS, self.PARTS, (" ", "&", ",", "@", "/", "=", ":"))):
            if number % 5:  # a prime step, so that each pair comes with every context
                continue
            if re.match(r"-[-A-Za-z]", two) and not two.startswith("-----") and between != " ":  # only at the start of a word it is an option
                continue
            one, two, form = one.replace("S", "S1", 1), two.replace("S", "S2", 1), number // 5 % 4
            for part, other in (("S1", start + one + between + no_two), ("S2", start + no_one + between + two)):
                if part not in shown(before, other, form):
                    tried += 1
                    self.assertNotIn(part, shown(before, start + one + between + two, form), (before, start + one + between + two))
        self.assertGreater(tried, 20000)

    def test_the_examples_of_the_reviews(self):
        for words, shown in ((["curl", "-auBOB:alphaBETA"], "curl -auBOB:[masked]"), (["curl", "-auBOB:TOPsecret=alpha"], "curl -auBOB:[masked]"),
                             (["docker", "run", "-itu1:1", "image"], "docker run -itu1:[masked] image"), (["docker", "run", "-u1:1", "image"], "docker run -u1:1 image"),
                             (["curl", "-u", "-Hello:alphaBETA"], "curl -u -Hello:[masked]"), (["curl", "-o", "docker", "-u", "123:456"], "curl -o docker -u 123:[masked]"),
                             (["curl", "https://bob:TOPsecret=alpha@host"], "curl https://[masked]"), (["curl", "-Hghp_alphaBETA123456"], "curl -H[masked]"),
                             (["ssh", "host", "curl -u bob:alpha x"], "ssh host 'curl -u bob:[masked]'"), (["x", "--name", "sh", "-c", "token=alpha BETA"], "x --name sh -c token=[masked]"),
                             (["x", "-H", "Authorization:Bearer", "alpha"], "x -H Authorization:[masked] [masked]")):
            self.assertEqual(masking.shown(words), shown)
        self.assertEqual(masking.mask("see https://bob:ghp_alphaBETA123456@host token token=alpha"), "see https://[masked]@host token token=[masked]")

    def test_a_user_and_group_is_no_login_where_the_option_means_that(self):
        for words, masked in ((["docker", "run", "--rm", "--name", "x", "-v", "/a:/b", "-u", "1000:1000", "image"], False),
                              (["/usr/bin/podman", "exec", "--user", "0:0", "box"], False), (["docker.exe", "compose", "run", "--user=1:1", "web"], False),
                              (["docker", "run", "image", "curl", "-u", "1000:1000"], True), (["docker", "run", "-u", "bob:1000", "image"], True),
                              (["sudo", "env", "A=b", "docker", "exec", "-u", "1:1", "box"], False), (["sh", "-c", "cd x && docker run -u 1:1 i"], False),
                              (["docker", "-u", "1:1000"], True), (["docker", "login", "-u", "1:1000"], True), (["docker", "run", "--rm", "image", "-u", "1:1000"], True),
                              (["curl", "-o", "docker", "-u", "1:1000"], True), (["curl", "-o", "docker", "run", "-u", "1:1000"], True),
                              (["curl", "-u", "1000:1000", "x"], True), (["unknown", "-u", "1000:1000"], True)):
            self.assertEqual("[masked]" in masking.shown(words), masked, words)
        self.assertEqual(masking.shown_words(["curl", "-u", "alphaBETA:", "-u", "bob"]), ["curl", "-u", "[masked]", "-u", "bob"])

    def test_an_empty_value_and_a_harmless_name(self):
        for words in (["run", "--token="], ["run", "--token"], ["TOKEN=", "make"][:1], ["run", "--token", ""],
                      ["pytest", "tests/test_token.py::TestToken::test_x"], ["python", "-m", "unittest", "tests.test_token", "tests.test_b"],
                      ["pytest", "-k", "token", "x"], ["curl", "https://example.com:80/x", "a:b"], ["env", "PWD=/srv"]):
            self.assertEqual(masking.shown_words(words), words)
        for name in HARMLESS:
            for words in (["run", name, "english"], ["run", f"{name}=english"]):
                self.assertEqual(masking.shown_words(words), words)

    def test_the_script_of_a_shell_is_split_into_words(self):
        for shell in ("sh", "/bin/bash", "zsh", "bash.exe"):
            self.assertEqual(masking.shown([shell, "-c", "A=1 TOKEN='alpha BETA' make; ls"]), f"{shell} -c 'A=1 TOKEN=[masked] make; ls'")
        self.assertEqual(masking.shown(["bash", "-lc", "run --token alpha && ls"]), "bash -lc 'run --token [masked] && ls'")
        self.hidden(masking.shown(["sh", "-c", 'TOKEN="$(echo "alpha BETA")" make']))
        self.hidden(masking.shown(["ssh", "host", "TOKEN=alpha BETA make"]))  # the end is not known


class TextTests(unittest.TestCase):
    def test_a_shell_line_is_shown_like_its_words(self):
        for value in VALUES:
            for words in (["run", f"--token={value}", "next"], ["run", "--token", value, "next"], ["env", f"A_TOKEN={value}", "next"],
                          ["curl", "-H", f"Authorization: Bearer {value}", "next"], ["sh", "-c", f"exit 1 # {value}", "_", f"--token={value}"]):
                line = shlex.join(words)
                for text in (line, masking.shown(words), masking.masked(words)):  # what runs, and what is stored already
                    found = masking.shown(text)
                    self.assertIn("[masked]", found, line)
                    self.assertNotIn(f"={value}", found)
                    if words[0] != "sh":
                        self.assertNotIn("alpha", found, line)
                        self.assertNotIn("BETA", found, line)
                self.assertEqual(masking.shown(masking.shown(words)), masking.shown(words))

    def test_the_end_of_a_value_in_text(self):
        for text, shown in (
                ("TOKEN='a b' run x", "TOKEN=[masked] run x"), ('TOKEN="a \\" b" run x', "TOKEN=[masked] run x"),
                (r"TOKEN=a\ b run x", "TOKEN=[masked] run x"), ("TOKEN=a'b c'd run", "TOKEN=[masked] run"), ("run --token=x,y;ls", "run --token=[masked];ls"),
                ("run --token x && ls", "run --token [masked] && ls"), ("run --token; ls", "run --token; ls"),
                ("run --token \\\n  x y", "run --token \\\n  [masked] y"), ("a\nTOKEN=x\nb", "a\nTOKEN=[masked]\nb"),
                # not clear, so to the end
                ("TOKEN='a b", "TOKEN=[masked]"), ('TOKEN=$(cat "a b") run', "TOKEN=[masked]"), ("TOKEN=`cat a` run", "TOKEN=[masked]"),
                ('TOKEN="$(echo "a b")" run', "TOKEN=[masked]"), ("TOKEN=(a b) run", "TOKEN=[masked]"), ("TOKEN=${A:-b c} run", "TOKEN=[masked]"),
                ("TOKEN=$'a\\'b c' run", "TOKEN=[masked]"), ("set TOKEN=a b", "set TOKEN=[masked]"), ('$env:TOKEN = "a b"; c', "$env:TOKEN = [masked]"),
                ("curl -H Authorization: Bearer a b", "curl -H Authorization: [masked]"), ("cat <<E\ntoken=a b\nE", "cat <<E\ntoken=[masked]"),
                # nothing to hide, so nothing changes
                ("echo \"it's\"  'x'  $(ls)", None), ("echo it's", None), ("cat a\\ b > c 2>&1", None), (r"type C:\tools\x", None)):
            with self.subTest(text=text):
                self.assertEqual(masking.shown(text), shown or text)

    def test_a_long_line_takes_linear_time(self):
        def seconds(part, size):
            """CPU time and the best of three, so that a busy computer does not count."""
            text, times = part * (size // len(part)), []
            for _ in range(3):
                started = time.process_time()
                for form in (text, [text], ["sh", "-c", text]):
                    masking.shown(form)
                masking.mask(text)
                times.append(time.process_time() - started)
            return min(times)

        for part in ("a", "=", "token=", "token: ", "--token ", "://", "https://a:b@", "@", "/home/", "/home/x", " -a/home/", "'", '"', "\\", "$", "<",
                     "[", " ", "bearer ", "-----BEGIN "):
            # Four times the text: 4 times the time when it is linear, 16 times when it is quadratic.
            # The fixed part is for short times, which some clocks measure in steps of 16 ms.
            self.assertLess(seconds(part, 40000), 8 * seconds(part, 10000) + 0.25, part)

    def test_output_is_masked_by_the_whole_name_too(self):
        self.assertEqual(masking.mask("run --tokenizer english --token abc,def end"), "run --tokenizer english --token [masked] end")
        self.assertEqual(masking.mask("max_tokens=5 token=abc,def;x end"), "max_tokens=5 token=[masked] end")


class CutTests(unittest.TestCase):
    def test_a_cut_never_shows_a_part_of_a_mask_or_of_a_secret(self):
        from lliki.core import changesummary, overview
        from lliki.core.contextexport import one_line

        for length in range(40, 200):
            text = masking.shown(["x" * length, "--token=alpha BETA", "y" * 200])
            for found in (one_line(text, 120), changesummary._Lists().code(text), overview._short(text), masking.cut(text, length + 12)):
                self.assertNotRegex(found.replace("[masked]", "").replace("[cut]", ""), r"alpha|BETA|\[", length)
            self.assertLessEqual(len(masking.cut(text, 100)), 100)
        self.assertEqual(masking.cut("a [masked]", 10), "a [masked]")
        self.assertEqual(masking.cut("a [masked]", 9), "a ")


class HomeTests(unittest.TestCase):
    def test_the_whole_account_folder_goes(self):
        for name in ("x", "First Last", "a.b-c", "O'Brien", "semi;colon", "a,b", "jos\u00e9", "(x)"):
            for base, sep in (("/home/", "/"), ("/Users/", "/"), ("C:\\Users\\", "\\"), ("C:/Users/", "/"), ("c:\\users\\", "\\"), ("/mnt/c/Users/", "/"),
                              ("/var/home/", "/")):
                path, short = f"{base}{name}{sep}a b{sep}c", f"~{sep}a b{sep}c"
                for before in ("", "--out=", "-I", "-isystem", "host:", "file://", "a="):
                    with self.subTest(path=before + path):
                        self.assertEqual(masking.shown_words(["run", before + path, "next"]), ["run", before + short, "next"])
                        found = masking.shown(shlex.join(["run", before + path, "next"]))
                        self.assertEqual(shlex.split(found.replace("~", "HOME")), ["run", before + short.replace("~", "HOME"), "next"])
                self.assertEqual(masking.shown_words([base + name]), ["~"])
        self.assertEqual(masking.shown_words(["/home/a b:/home/c d/e:/srv"]), ["~:~/e:/srv"])
        self.assertEqual(masking.shown(["sh", "-c", "cat '/Users/First Last/a' /home/x/b"]), "sh -c 'cat ~/a ~/b'")

    def test_the_own_home_folder_in_another_place(self):
        with mock.patch.dict(os.environ, {"HOME": "/srv/First Last", "USERPROFILE": "/srv/First Last"}):
            self.assertEqual(masking.shown_words(["/srv/First Last/a b", "--x=/srv/First Last", "/srv/First Last2/a", "/srv/First"]),
                             ["~/a b", "--x=~", "/srv/First Last2/a", "/srv/First"])

    def test_what_is_no_home_folder(self):
        for word in ("tests/home/x/y", "https://example.com/home/page", "./home/x", "/srv/home/x", "/homes/x", "/home", "home/x"):
            self.assertEqual(masking.shown_words([word]), [word])


if __name__ == "__main__":
    unittest.main()
